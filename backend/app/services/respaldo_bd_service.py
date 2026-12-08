"""Genera respaldos de PostgreSQL (pg_dump) y los sube a Google Drive con rclone."""

import asyncio
import glob
import gzip
import hashlib
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import uuid
from datetime import datetime
from typing import Optional
from urllib.parse import unquote, urlparse

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.respaldos import RespaldoBaseDatos
from app.services.respaldo_comun import (
    _BACKEND_DIR,
    _REPO_ROOT,
    _slug_seguro,
    aplicar_retencion,
    aplicar_subida_drive_modelo,
    eliminar_respaldo_con_archivos,
    guardar_config_json,
    leer_config_json,
    normalizar_campos_agenda_drive,
    obtener_estado_rclone,
    subir_respaldo_existente,
)

logger = logging.getLogger(__name__)

CONFIG_BD_PATH = os.path.join(_BACKEND_DIR, "data", "respaldos_bd_config.json")
DEFAULT_BACKUP_BD_ROOT = os.path.join(_REPO_ROOT, "backups", "base_datos")

DEFAULT_RESPALDO_BD_CONFIG = {
    "habilitado": True,
    "frecuencia": "diario",
    "hora_ejecucion": "03:00",
    "dia_semana": 6,
    "comprimir": True,
    "retencion_dias": 30,
    "drive_habilitado": False,
    "rclone_remote": "gdrive",
    "rclone_carpeta": "Respaldos-BaseDatos",
}


_BACKUP_BD_LOCK = asyncio.Lock()


def obtener_directorio_respaldos_bd() -> str:
    """Devuelve y crea si hace falta la carpeta local donde se guardan los respaldos de BD."""
    base = (settings.BACKUPS_BD_DIR or "").strip()
    root = os.path.abspath(base) if base else DEFAULT_BACKUP_BD_ROOT
    os.makedirs(root, exist_ok=True)
    return root


def parsear_database_url(url_raw: str | None = None) -> dict:
    """Extrae host, puerto, usuario, contraseña y base de datos desde la URL de conexión."""
    raw = (url_raw or settings.DATABASE_URL or "").strip()
    if raw.startswith("postgresql+asyncpg://"):
        raw = "postgresql://" + raw[len("postgresql+asyncpg://") :]
    elif raw.startswith("postgresql+psycopg2://"):
        raw = "postgresql://" + raw[len("postgresql+psycopg2://") :]
    elif raw.startswith("postgres://"):
        raw = "postgresql://" + raw[len("postgres://") :]

    parsed = urlparse(raw)
    if parsed.scheme != "postgresql" or not parsed.hostname:
        raise ValueError("DATABASE_URL no tiene un formato PostgreSQL válido.")

    return {
        "host": parsed.hostname,
        "port": parsed.port or 5432,
        "user": unquote(parsed.username or "postgres"),
        "password": unquote(parsed.password or ""),
        "database": unquote((parsed.path or "").lstrip("/") or "postgres"),
    }


def obtener_configuracion_respaldos_bd() -> dict:
    """Lee la configuración vigente de respaldos de base de datos."""
    return leer_config_json(CONFIG_BD_PATH, DEFAULT_RESPALDO_BD_CONFIG)


def guardar_configuracion_respaldos_bd(datos: dict) -> dict:
    """Actualiza y guarda en disco los parámetros de respaldos de base de datos."""
    cfg = obtener_configuracion_respaldos_bd()
    actualizado = {
        **cfg,
        **normalizar_campos_agenda_drive(cfg, datos),
        "comprimir": bool(datos.get("comprimir", cfg["comprimir"])),
    }
    return guardar_config_json(CONFIG_BD_PATH, actualizado)


def resolver_archivo_respaldo_bd(
    respaldo: RespaldoBaseDatos, _tipo: str | None = None
) -> tuple[str, str]:
    """Valida y devuelve la ruta segura en disco de un archivo de respaldo."""
    nombre = respaldo.archivo
    if not nombre:
        raise FileNotFoundError("El respaldo no tiene un archivo SQL generado.")

    root = os.path.realpath(obtener_directorio_respaldos_bd())
    candidato = os.path.realpath(os.path.join(root, nombre))
    if not candidato.startswith(root + os.sep) or not os.path.isfile(candidato):
        raise FileNotFoundError("Archivo de respaldo no encontrado en el servidor.")
    return candidato, nombre


def _encontrar_pg_dump() -> Optional[str]:
    """Busca el ejecutable pg_dump en la configuración, PATH o rutas comunes del sistema."""
    candidatos = []
    if settings.PG_DUMP_BIN and settings.PG_DUMP_BIN.strip():
        candidatos.append(settings.PG_DUMP_BIN.strip())
    en_path = shutil.which("pg_dump")
    if en_path:
        candidatos.append(en_path)
    candidatos.extend(glob.glob(r"C:\Program Files\PostgreSQL\*\bin\pg_dump.exe"))
    candidatos.extend(["/usr/bin/pg_dump", "/usr/local/bin/pg_dump"])

    for ruta in candidatos:
        if ruta and os.path.isfile(ruta):
            return ruta
    return None


def _encontrar_docker() -> Optional[str]:
    """Busca el ejecutable de Docker instalado en el equipo."""
    candidatos = []
    en_path = shutil.which("docker")
    if en_path:
        candidatos.append(en_path)
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        candidatos.append(
            os.path.join(local_app, "Programs", "Docker", "Docker", "resources", "bin", "docker.exe")
        )
    candidatos.extend([
        r"C:\Program Files\Docker\Docker\resources\bin\docker.exe",
        "/usr/bin/docker",
        "/usr/local/bin/docker",
    ])
    for ruta in candidatos:
        if ruta and os.path.isfile(ruta):
            return ruta
    return None


def _contenedor_postgres_corriendo(docker_bin: str, contenedor: str) -> bool:
    """Verifica si el contenedor Docker de PostgreSQL está activo."""
    try:
        res = subprocess.run(
            [docker_bin, "inspect", "-f", "{{.State.Running}}", contenedor],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return res.returncode == 0 and (res.stdout or "").strip().lower() == "true"
    except Exception:
        return False


def obtener_estado_herramienta_bd() -> dict:
    """Indica si hay pg_dump local o vía Docker disponible para respaldar la base."""
    contenedor = (settings.POSTGRES_DOCKER_CONTAINER or "tsee_postgres").strip()
    pg_dump_bin = _encontrar_pg_dump()
    if pg_dump_bin:
        return {
            "disponible": True,
            "metodo": "pg_dump",
            "contenedor_docker": contenedor,
            "detalle": f"Cliente pg_dump nativo disponible ({pg_dump_bin}).",
        }

    docker_bin = _encontrar_docker()
    if docker_bin and _contenedor_postgres_corriendo(docker_bin, contenedor):
        return {
            "disponible": True,
            "metodo": "docker_pg_dump",
            "contenedor_docker": contenedor,
            "detalle": f"Respaldo mediante contenedor PostgreSQL '{contenedor}'.",
        }

    return {
        "disponible": False,
        "metodo": None,
        "contenedor_docker": contenedor,
        "detalle": (
            f"No se encontró 'pg_dump' local ni el contenedor Docker '{contenedor}' en ejecución. "
            "Instala PostgreSQL client tools o inicia Docker."
        ),
    }


def _generar_dump_sync(params_db: dict, ruta_destino: str, comprimir: bool) -> dict:
    """Ejecuta pg_dump (local o en Docker), comprime si aplica y guarda el archivo con SHA-256."""
    host = params_db["host"]
    port = str(params_db["port"])
    user = params_db["user"]
    password = params_db["password"]
    database = params_db["database"]
    contenedor = (settings.POSTGRES_DOCKER_CONTAINER or "tsee_postgres").strip()

    env_file_tmp: Optional[str] = None
    pg_dump_bin = _encontrar_pg_dump()
    if pg_dump_bin:
        metodo = "pg_dump"
        cmd = [
            pg_dump_bin,
            "--no-owner",
            "--no-privileges",
            "--clean",
            "--if-exists",
            "-h",
            host,
            "-p",
            port,
            "-U",
            user,
            "-d",
            database,
        ]
        env = {**os.environ, "PGPASSWORD": password}
    else:
        docker_bin = _encontrar_docker()
        hosts_locales = ("localhost", "127.0.0.1", "::1", contenedor)
        if not docker_bin or host not in hosts_locales or not _contenedor_postgres_corriendo(docker_bin, contenedor):
            raise RuntimeError(
                f"No hay cliente pg_dump instalado y el contenedor '{contenedor}' no está corriendo."
            )
        metodo = "docker_pg_dump"
        fd, env_file_tmp = tempfile.mkstemp(prefix="tsee_pg_", suffix=".env")
        try:
            try:
                os.chmod(env_file_tmp, 0o600)
            except OSError:
                pass
            with os.fdopen(fd, "w", encoding="utf-8") as ef:
                ef.write(f"PGPASSWORD={password}\n")
        except Exception:
            try:
                os.remove(env_file_tmp)
            except OSError:
                pass
            raise
        cmd = [
            docker_bin,
            "exec",
            "--env-file",
            env_file_tmp,
            contenedor,
            "pg_dump",
            "--no-owner",
            "--no-privileges",
            "--clean",
            "--if-exists",
            "-U",
            user,
            "-d",
            database,
        ]
        env = os.environ.copy()

    os.makedirs(os.path.dirname(ruta_destino), exist_ok=True)
    tmp_path = f"{ruta_destino}.{uuid.uuid4().hex[:6]}.tmp"
    stderr_path = f"{tmp_path}.err"
    bytes_sql = 0
    stderr_bytes = b""
    returncode = -1
    excedido = False
    proc = None
    try:
        # stderr va a archivo: con PIPE, más de 64 KB de errores bloquea ambos procesos.
        with open(stderr_path, "wb") as err_out:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err_out, env=env)

            def _matar_por_timeout() -> None:
                """Mata pg_dump si el temporizador vence mientras leemos la salida."""
                nonlocal excedido
                excedido = True
                try:
                    proc.kill()
                except OSError:
                    pass

            temporizador = threading.Timer(300, _matar_por_timeout)
            temporizador.start()
            try:
                with open(tmp_path, "wb") as raw_out:
                    if comprimir:
                        with gzip.GzipFile(filename="", mode="wb", compresslevel=6, fileobj=raw_out) as gz_out:
                            while True:
                                bloque = proc.stdout.read(65536)
                                if not bloque:
                                    break
                                bytes_sql += len(bloque)
                                gz_out.write(bloque)
                    else:
                        while True:
                            bloque = proc.stdout.read(65536)
                            if not bloque:
                                break
                            bytes_sql += len(bloque)
                            raw_out.write(bloque)
                returncode = proc.wait()
            finally:
                temporizador.cancel()
                if proc.stdout:
                    proc.stdout.close()

        if excedido:
            raise RuntimeError("pg_dump excedió el tiempo máximo de 300 segundos.")
        with open(stderr_path, "rb") as err_in:
            stderr_bytes = err_in.read()
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        raise
    finally:
        try:
            if os.path.exists(stderr_path):
                os.remove(stderr_path)
        except OSError:
            pass
        if env_file_tmp:
            try:
                os.remove(env_file_tmp)
            except OSError:
                pass

    if returncode != 0 or bytes_sql < 40:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        err_txt = stderr_bytes.decode("utf-8", errors="replace").strip()
        if password:
            err_txt = err_txt.replace(password, "***")
        raise RuntimeError(f"pg_dump falló (código {returncode}): {err_txt[:500]}")

    hasher = hashlib.sha256()
    tamano_bytes = 0
    with open(tmp_path, "rb") as f_in:
        while True:
            bloque = f_in.read(65536)
            if not bloque:
                break
            tamano_bytes += len(bloque)
            hasher.update(bloque)

    try:
        os.chmod(tmp_path, 0o600)
    except OSError:
        pass
    os.replace(tmp_path, ruta_destino)

    return {
        "metodo": metodo,
        "archivo": os.path.basename(ruta_destino),
        "ruta": ruta_destino,
        "tamano_bytes": tamano_bytes,
        "sha256": hasher.hexdigest(),
    }


async def _intentar_subida_drive_bd(respaldo: RespaldoBaseDatos, cfg: dict) -> None:
    """Sube el respaldo recién generado a Google Drive si la integración está activada."""
    rutas: list[str] = []
    if cfg.get("drive_habilitado"):
        try:
            ruta, _ = resolver_archivo_respaldo_bd(respaldo)
            rutas.append(ruta)
        except FileNotFoundError:
            pass
    await aplicar_subida_drive_modelo(
        respaldo,
        rutas,
        cfg,
        "Respaldos-BaseDatos",
        msg_sin_archivos="No hay archivo local válido para subir.",
    )


def _ids_ultimo_exitoso(todos) -> set[int]:
    """Conserva el respaldo exitoso más reciente de la base de datos."""
    ultimo_bueno_id = next((x.id for x in todos if x.estado == "ok"), None)
    return {ultimo_bueno_id} if ultimo_bueno_id is not None else set()


async def aplicar_retencion_bd_local(db: AsyncSession, dias_retencion: int) -> int:
    """Borra respaldos locales más antiguos que la retención, conservando siempre el último exitoso."""
    return await aplicar_retencion(
        db,
        RespaldoBaseDatos,
        dias_retencion,
        conservar_fn=_ids_ultimo_exitoso,
        resolver_fn=resolver_archivo_respaldo_bd,
        tipos=("sql",),
        etiqueta="respaldo BD",
    )


async def ejecutar_respaldo_bd(
    db: AsyncSession | None = None,
    *,
    origen: str = "manual",
    usuario_id: Optional[int] = None,
) -> dict:
    """Genera un respaldo completo de PostgreSQL, lo sube a Drive si aplica y depura los antiguos."""
    async with _BACKUP_BD_LOCK:
        cfg = obtener_configuracion_respaldos_bd()
        params_db = parsear_database_url()
        comprimir = bool(cfg.get("comprimir", True))
        marca = datetime.now().strftime("%Y%m%d_%H%M%S")
        sufijo = uuid.uuid4().hex[:6]
        ext = "sql.gz" if comprimir else "sql"
        nombre_archivo = f"{marca}_{sufijo}_{_slug_seguro(params_db['database'], max_len=40)}.{ext}"
        ruta_destino = os.path.join(obtener_directorio_respaldos_bd(), nombre_archivo)

        sesion_propia = db is None
        if sesion_propia:
            db = AsyncSessionLocal()

        try:
            respaldo = RespaldoBaseDatos(
                nombre_base=params_db["database"],
                origen=origen,
                metodo="pg_dump",
                creado_por_usuario_id=usuario_id,
            )

            try:
                info = await asyncio.to_thread(_generar_dump_sync, params_db, ruta_destino, comprimir)
                respaldo.metodo = info["metodo"]
                respaldo.archivo = info["archivo"]
                respaldo.tamano_bytes = info["tamano_bytes"]
                respaldo.sha256 = info["sha256"]
                respaldo.estado = "ok"
                await _intentar_subida_drive_bd(respaldo, cfg)
            except Exception as exc:
                logger.warning("Error al generar respaldo BD (%s): %s", params_db["database"], exc)
                respaldo.estado = "error"
                respaldo.drive_estado = "omitido"
                respaldo.error_detalle = str(exc)[:600]

            db.add(respaldo)
            await db.flush()
            await db.refresh(respaldo)

            depurados = await aplicar_retencion_bd_local(db, int(cfg.get("retencion_dias", 30)))
            if sesion_propia:
                await db.commit()

            return {"respaldo": respaldo, "depurados": depurados}
        except Exception:
            if sesion_propia:
                await db.rollback()
            raise
        finally:
            if sesion_propia:
                await db.close()


async def subir_respaldo_bd_existente_a_drive(
    respaldo: RespaldoBaseDatos,
    db: AsyncSession,
    cfg: Optional[dict] = None,
) -> RespaldoBaseDatos:
    """Reintenta la subida a Google Drive de un respaldo local ya generado."""
    cfg = cfg or obtener_configuracion_respaldos_bd()
    return await subir_respaldo_existente(
        respaldo,
        db,
        cfg=cfg,
        intentar_fn=_intentar_subida_drive_bd,
    )


async def eliminar_respaldo_bd(respaldo: RespaldoBaseDatos, db: AsyncSession) -> None:
    """Elimina del disco y de la base de datos un respaldo específico."""
    await eliminar_respaldo_con_archivos(
        respaldo,
        db,
        resolver_fn=resolver_archivo_respaldo_bd,
        tipos=("sql",),
    )
