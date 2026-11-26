import asyncio
import glob
import gzip
import hashlib
import json
import logging
import os
import shutil
import subprocess
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import unquote, urlparse

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.respaldos import RespaldoBaseDatos
from app.services.respaldo_service import (
    _BACKEND_DIR,
    _REPO_ROOT,
    _slug_seguro,
    _subir_archivos_rclone_sync,
    limpiar_carpeta_drive,
    limpiar_nombre_remote,
    obtener_estado_rclone,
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
    base = (settings.BACKUPS_BD_DIR or "").strip()
    root = os.path.abspath(base) if base else DEFAULT_BACKUP_BD_ROOT
    os.makedirs(root, exist_ok=True)
    return root


def parsear_database_url(url_raw: str | None = None) -> dict:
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
    cfg = dict(DEFAULT_RESPALDO_BD_CONFIG)
    if os.path.isfile(CONFIG_BD_PATH):
        try:
            with open(CONFIG_BD_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                cfg.update({k: data[k] for k in DEFAULT_RESPALDO_BD_CONFIG if k in data})
        except Exception as exc:
            logger.warning("No se pudo leer configuración de respaldos BD: %s", exc)
    return cfg


def guardar_configuracion_respaldos_bd(datos: dict) -> dict:
    cfg = obtener_configuracion_respaldos_bd()
    actualizado = {
        **cfg,
        "habilitado": bool(datos.get("habilitado", cfg["habilitado"])),
        "frecuencia": datos.get("frecuencia", cfg["frecuencia"]),
        "hora_ejecucion": datos.get("hora_ejecucion", cfg["hora_ejecucion"]),
        "dia_semana": int(datos.get("dia_semana", cfg["dia_semana"])),
        "comprimir": bool(datos.get("comprimir", cfg["comprimir"])),
        "retencion_dias": int(datos.get("retencion_dias", cfg["retencion_dias"])),
        "drive_habilitado": bool(datos.get("drive_habilitado", cfg["drive_habilitado"])),
        "rclone_remote": limpiar_nombre_remote(datos.get("rclone_remote", cfg["rclone_remote"])),
        "rclone_carpeta": limpiar_carpeta_drive(datos.get("rclone_carpeta", cfg["rclone_carpeta"])),
    }
    os.makedirs(os.path.dirname(CONFIG_BD_PATH), exist_ok=True)
    tmp_path = CONFIG_BD_PATH + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(actualizado, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, CONFIG_BD_PATH)
    return actualizado


def resolver_archivo_respaldo_bd(respaldo: RespaldoBaseDatos) -> tuple[str, str]:
    nombre = respaldo.archivo
    if not nombre:
        raise FileNotFoundError("El respaldo no tiene un archivo SQL generado.")

    root = os.path.realpath(obtener_directorio_respaldos_bd())
    candidato = os.path.realpath(os.path.join(root, nombre))
    if not candidato.startswith(root + os.sep) or not os.path.isfile(candidato):
        raise FileNotFoundError("Archivo de respaldo no encontrado en el servidor.")
    return candidato, nombre


def _encontrar_pg_dump() -> Optional[str]:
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
    host = params_db["host"]
    port = str(params_db["port"])
    user = params_db["user"]
    password = params_db["password"]
    database = params_db["database"]
    contenedor = (settings.POSTGRES_DOCKER_CONTAINER or "tsee_postgres").strip()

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
        cmd = [
            docker_bin,
            "exec",
            "-e",
            f"PGPASSWORD={password}",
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

    proc = subprocess.run(cmd, capture_output=True, env=env, timeout=300)
    if proc.returncode != 0 or len(proc.stdout or b"") < 40:
        err_txt = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
        if password:
            err_txt = err_txt.replace(password, "***")
        raise RuntimeError(f"pg_dump falló (código {proc.returncode}): {err_txt[:500]}")

    sql_bytes = proc.stdout
    datos_finales = gzip.compress(sql_bytes, compresslevel=6) if comprimir else sql_bytes

    os.makedirs(os.path.dirname(ruta_destino), exist_ok=True)
    tmp_path = f"{ruta_destino}.{uuid.uuid4().hex[:6]}.tmp"
    with open(tmp_path, "wb") as f:
        f.write(datos_finales)
    os.replace(tmp_path, ruta_destino)

    return {
        "metodo": metodo,
        "archivo": os.path.basename(ruta_destino),
        "ruta": ruta_destino,
        "tamano_bytes": len(datos_finales),
        "sha256": hashlib.sha256(datos_finales).hexdigest(),
    }


async def _intentar_subida_drive_bd(respaldo: RespaldoBaseDatos, cfg: dict) -> None:
    if not cfg.get("drive_habilitado"):
        respaldo.drive_estado = "omitido"
        respaldo.drive_error = None
        return

    try:
        ruta, _ = resolver_archivo_respaldo_bd(respaldo)
    except FileNotFoundError:
        respaldo.drive_estado = "omitido"
        respaldo.drive_error = "No hay archivo local válido para subir."
        return

    ok, destino, err = await asyncio.to_thread(
        _subir_archivos_rclone_sync,
        [ruta],
        cfg.get("rclone_remote", "gdrive"),
        cfg.get("rclone_carpeta", "Respaldos-BaseDatos"),
        "",
    )
    respaldo.drive_destino = destino
    if ok:
        respaldo.drive_estado = "subido"
        respaldo.drive_subido_en = datetime.now(timezone.utc)
        respaldo.drive_error = None
    else:
        respaldo.drive_estado = "error"
        respaldo.drive_error = err


async def aplicar_retencion_bd_local(db: AsyncSession, dias_retencion: int) -> int:
    if dias_retencion <= 0:
        return 0
    limite = datetime.now(timezone.utc) - timedelta(days=dias_retencion)
    res = await db.execute(
        select(RespaldoBaseDatos).order_by(RespaldoBaseDatos.creado_en.desc(), RespaldoBaseDatos.id.desc())
    )
    todos = res.scalars().all()

    ultimo_bueno_id: Optional[int] = next((x.id for x in todos if x.estado == "ok"), None)
    eliminados = 0
    for item in todos:
        if item.id == ultimo_bueno_id:
            continue
        fecha = item.creado_en
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=timezone.utc)
        if fecha >= limite:
            continue
        try:
            ruta, _ = resolver_archivo_respaldo_bd(item)
            os.remove(ruta)
        except FileNotFoundError:
            pass
        except Exception as exc:
            logger.warning("No se pudo eliminar archivo antiguo de respaldo BD %s: %s", item.id, exc)
        await db.delete(item)
        eliminados += 1

    if eliminados:
        await db.flush()
    return eliminados


async def ejecutar_respaldo_bd(
    db: AsyncSession | None = None,
    *,
    origen: str = "manual",
    usuario_id: Optional[int] = None,
) -> dict:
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
    cfg = cfg or obtener_configuracion_respaldos_bd()
    cfg_forzado = {**cfg, "drive_habilitado": True}
    await _intentar_subida_drive_bd(respaldo, cfg_forzado)
    await db.flush()
    await db.refresh(respaldo)
    return respaldo


async def eliminar_respaldo_bd(respaldo: RespaldoBaseDatos, db: AsyncSession) -> None:
    try:
        ruta, _ = resolver_archivo_respaldo_bd(respaldo)
        os.remove(ruta)
    except FileNotFoundError:
        pass
    await db.delete(respaldo)
    await db.flush()
