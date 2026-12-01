"""Extrae respaldos (.rsc y .backup) de routers MikroTik por SSH/SFTP."""

import asyncio
import glob
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
import paramiko
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.routers import RespaldoMikrotik, Router
from app.schemas.routers import RouterConexionDTO
from app.services.router_resolver import _construir_dto

logger = logging.getLogger(__name__)

_BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_REPO_ROOT = os.path.abspath(os.path.join(_BACKEND_DIR, ".."))
CONFIG_PATH = os.path.join(_BACKEND_DIR, "data", "respaldos_mikrotik_config.json")
KNOWN_HOSTS_PATH = os.path.join(_BACKEND_DIR, "data", "ssh_known_hosts")
DEFAULT_BACKUP_ROOT = os.path.join(_REPO_ROOT, "backups", "mikrotik")


class _TofuHostKeyPolicy(paramiko.MissingHostKeyPolicy):
    """Guarda automáticamente la clave SSH del router la primera vez que se conecta."""

    def __init__(self, path: str) -> None:
        self._path = path

    def missing_host_key(self, client: paramiko.SSHClient, hostname: str, key: paramiko.PKey) -> None:
        """Agrega y guarda en disco la clave del router si aún no estaba registrada."""
        client.get_host_keys().add(hostname, key.get_name(), key)
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        client.save_host_keys(self._path)

DEFAULT_RESPALDO_CONFIG = {
    "habilitado": True,
    "frecuencia": "diario",
    "hora_ejecucion": "02:30",
    "dia_semana": 6,
    "incluir_binario": True,
    "incluir_sensibles": True,
    "retencion_dias": 30,
    "drive_habilitado": False,
    "rclone_remote": "gdrive",
    "rclone_carpeta": "Respaldos-MikroTik",
}

_REMOTE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_BACKUP_ROUTER_LOCKS: dict[int, asyncio.Lock] = {}


def _obtener_lock_router(router_id: Optional[int]) -> asyncio.Lock:
    """Devuelve un candado por router para evitar dos respaldos simultáneos al mismo equipo."""
    clave = int(router_id or 0)
    lock = _BACKUP_ROUTER_LOCKS.get(clave)
    if lock is None:
        lock = asyncio.Lock()
        _BACKUP_ROUTER_LOCKS[clave] = lock
    return lock


def obtener_directorio_respaldos() -> str:
    """Devuelve y crea si no existe la carpeta local de respaldos de routers."""
    base = (settings.BACKUPS_MIKROTIK_DIR or "").strip()
    root = os.path.abspath(base) if base else DEFAULT_BACKUP_ROOT
    os.makedirs(root, exist_ok=True)
    return root


def _slug_seguro(texto: str, max_len: int = 60) -> str:
    """Convierte un nombre en un texto seguro para usarlo en nombres de carpetas y archivos."""
    limpio = re.sub(r"[^A-Za-z0-9._-]+", "_", (texto or "").strip()).strip("._-")
    return (limpio or "router")[:max_len]


def limpiar_nombre_remote(remote: str | None) -> str:
    """Valida y limpia el nombre del destino configurado en rclone."""
    val = (remote or "").strip().rstrip(":")
    if not val:
        return "gdrive"
    if not _REMOTE_RE.match(val):
        raise ValueError("El nombre del remoto rclone solo puede contener letras, números, '-', '_' y '.'.")
    return val


def limpiar_carpeta_drive(carpeta: str | None) -> str:
    """Normaliza la ruta de carpeta en Google Drive descartando caracteres peligrosos."""
    raw = (carpeta or "").strip().replace("\\", "/")
    partes = [p.strip() for p in raw.split("/") if p.strip() and p.strip() not in (".", "..")]
    for p in partes:
        if any(ch in p for ch in ('"', "'", "`", "$", ";", "|", "&", "\n", "\r", "\x00")):
            raise ValueError("La carpeta de Drive contiene caracteres no permitidos.")
    return "/".join(partes)


def leer_config_json(ruta: str, defaults: dict) -> dict:
    """Lee un archivo JSON de configuración aplicando valores por defecto."""
    cfg = dict(defaults)
    if os.path.isfile(ruta):
        try:
            with open(ruta, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                cfg.update({k: data[k] for k in defaults if k in data})
        except Exception as exc:
            logger.warning("No se pudo leer configuración (%s): %s", ruta, exc)
    return cfg


def guardar_config_json(ruta: str, contenido: dict) -> dict:
    """Guarda un archivo JSON de configuración de forma atómica usando un archivo temporal."""
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp_path = f"{ruta}.{uuid.uuid4().hex[:6]}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(contenido, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, ruta)
    return contenido


def normalizar_campos_agenda_drive(cfg: dict, datos: dict) -> dict:
    """Normaliza los campos comunes de programación, retención y subida a Drive."""
    return {
        "habilitado": bool(datos.get("habilitado", cfg["habilitado"])),
        "frecuencia": datos.get("frecuencia", cfg["frecuencia"]),
        "hora_ejecucion": datos.get("hora_ejecucion", cfg["hora_ejecucion"]),
        "dia_semana": int(datos.get("dia_semana", cfg["dia_semana"])),
        "retencion_dias": int(datos.get("retencion_dias", cfg["retencion_dias"])),
        "drive_habilitado": bool(datos.get("drive_habilitado", cfg["drive_habilitado"])),
        "rclone_remote": limpiar_nombre_remote(datos.get("rclone_remote", cfg["rclone_remote"])),
        "rclone_carpeta": limpiar_carpeta_drive(datos.get("rclone_carpeta", cfg["rclone_carpeta"])),
    }


def obtener_configuracion_respaldos() -> dict:
    """Lee la configuración vigente de respaldos de routers MikroTik."""
    return leer_config_json(CONFIG_PATH, DEFAULT_RESPALDO_CONFIG)


def guardar_configuracion_respaldos(datos: dict) -> dict:
    """Actualiza y guarda en disco la configuración de respaldos de routers."""
    cfg = obtener_configuracion_respaldos()
    actualizado = {
        **cfg,
        **normalizar_campos_agenda_drive(cfg, datos),
        "incluir_binario": bool(datos.get("incluir_binario", cfg["incluir_binario"])),
        "incluir_sensibles": bool(datos.get("incluir_sensibles", cfg["incluir_sensibles"])),
    }
    return guardar_config_json(CONFIG_PATH, actualizado)


def resolver_archivo_respaldo(respaldo: RespaldoMikrotik, tipo: str) -> tuple[str, str]:
    """Valida y devuelve la ruta segura en disco del archivo .rsc o .backup de un respaldo."""
    if tipo == "rsc":
        nombre = respaldo.archivo_rsc
    elif tipo == "backup":
        nombre = respaldo.archivo_backup
    else:
        raise ValueError("Tipo de archivo inválido. Use 'rsc' o 'backup'.")

    if not nombre or not respaldo.subcarpeta:
        raise FileNotFoundError(f"El respaldo no cuenta con archivo .{tipo} local.")

    root = os.path.realpath(obtener_directorio_respaldos())
    candidato = os.path.realpath(os.path.join(root, respaldo.subcarpeta, nombre))
    if not candidato.startswith(root + os.sep) or not os.path.isfile(candidato):
        raise FileNotFoundError(f"Archivo .{tipo} no encontrado en el servidor.")
    return candidato, nombre


def _encontrar_rclone() -> Optional[str]:
    """Busca el ejecutable rclone en la configuración, PATH o rutas habituales."""
    candidatos = []
    if settings.RCLONE_BIN and settings.RCLONE_BIN.strip():
        candidatos.append(settings.RCLONE_BIN.strip())
    en_path = shutil.which("rclone")
    if en_path:
        candidatos.append(en_path)

    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        candidatos.extend([
            os.path.join(local_app, "Microsoft", "WinGet", "Links", "rclone.exe"),
            os.path.join(local_app, "Programs", "rclone", "rclone.exe"),
        ])
        candidatos.extend(
            glob.glob(os.path.join(local_app, "Microsoft", "WinGet", "Packages", "Rclone.Rclone*", "*", "rclone.exe"))
        )

    candidatos.extend([
        r"C:\Program Files\rclone\rclone.exe",
        r"C:\rclone\rclone.exe",
        "/usr/bin/rclone",
        "/usr/local/bin/rclone",
    ])

    for ruta in candidatos:
        if ruta and os.path.isfile(ruta):
            return ruta
    return None


def obtener_estado_rclone(remote_esperado: str | None = None) -> dict:
    """Verifica si rclone está instalado y si el remoto de Drive aparece configurado."""
    rclone_bin = _encontrar_rclone()
    objetivo = (remote_esperado or obtener_configuracion_respaldos()["rclone_remote"]).strip().rstrip(":")
    if not rclone_bin:
        return {
            "instalado": False,
            "ruta_binario": None,
            "version": None,
            "remotos": [],
            "remoto_configurado_ok": False,
            "detalle_error": "rclone no está instalado o no se encontró en el servidor.",
        }

    try:
        ver = subprocess.run(
            [rclone_bin, "version"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        primera_linea = (ver.stdout or "").splitlines()[0].strip() if ver.stdout else None

        rem = subprocess.run(
            [rclone_bin, "listremotes"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if rem.returncode != 0:
            err = (rem.stderr or rem.stdout or "Error al consultar remotos rclone").strip()
            return {
                "instalado": True,
                "ruta_binario": rclone_bin,
                "version": primera_linea,
                "remotos": [],
                "remoto_configurado_ok": False,
                "detalle_error": err[:300],
            }

        remotos = [line.strip().rstrip(":") for line in (rem.stdout or "").splitlines() if line.strip()]
        return {
            "instalado": True,
            "ruta_binario": rclone_bin,
            "version": primera_linea,
            "remotos": remotos,
            "remoto_configurado_ok": bool(objetivo and objetivo in remotos),
            "detalle_error": None if (not objetivo or objetivo in remotos) else f"El remoto '{objetivo}' no aparece en 'rclone listremotes'.",
        }
    except Exception as exc:
        return {
            "instalado": True,
            "ruta_binario": rclone_bin,
            "version": None,
            "remotos": [],
            "remoto_configurado_ok": False,
            "detalle_error": str(exc)[:300],
        }


def _subir_archivos_rclone_sync(
    rutas_locales: list[str],
    remote: str,
    carpeta: str,
    subcarpeta: str,
) -> tuple[bool, str, Optional[str]]:
    """Copia uno o más archivos locales hacia la carpeta remota usando rclone."""
    remote_limpio = limpiar_nombre_remote(remote)
    carpeta_limpia = limpiar_carpeta_drive(carpeta)
    partes_destino = [p for p in (carpeta_limpia, subcarpeta.strip("/")) if p]
    ruta_remota = f"{remote_limpio}:{'/'.join(partes_destino)}"

    rclone_bin = _encontrar_rclone()
    if not rclone_bin:
        return False, ruta_remota, "rclone no está instalado en el servidor."

    existentes = [r for r in rutas_locales if r and os.path.isfile(r)]
    if not existentes:
        return False, ruta_remota, "No hay archivos locales válidos para subir."

    for archivo in existentes:
        res = subprocess.run(
            [
                rclone_bin,
                "copy",
                archivo,
                ruta_remota,
                "--retries",
                "2",
                "--low-level-retries",
                "3",
                "--contimeout",
                "15s",
            ],
            capture_output=True,
            text=True,
            timeout=180,
        )
        if res.returncode != 0:
            detalle = (res.stderr or res.stdout or f"rclone terminó con código {res.returncode}").strip()
            return False, ruta_remota, detalle[:500]

    return True, ruta_remota, None


def _exec_ros_ssh(ssh: paramiko.SSHClient, comando: str, timeout: int = 45) -> tuple[str, str]:
    """Ejecuta un comando en RouterOS por SSH y devuelve su salida y error."""
    _stdin, stdout, stderr = ssh.exec_command(comando, timeout=timeout)
    stdout.channel.settimeout(timeout)
    out = stdout.read().decode("utf-8", errors="replace")
    err = stderr.read().decode("utf-8", errors="replace")
    return out, err


def _es_error_sintaxis_ros(texto: str) -> bool:
    """Detecta respuestas típicas de comando inválido o no soportado en RouterOS."""
    low = (texto or "").lower()
    return any(
        patron in low
        for patron in ("syntax error", "expected end of command", "bad command name", "no such item")
    )


def _extraer_archivos_router_sync(
    router_dto: RouterConexionDTO,
    subcarpeta: str,
    prefijo_archivo: str,
    incluir_binario: bool,
    incluir_sensibles: bool,
) -> dict:
    """Conecta por SSH al router, exporta el script .rsc y descarga el .backup por SFTP."""
    backup_root = obtener_directorio_respaldos()
    carpeta_destino = os.path.join(backup_root, subcarpeta)
    os.makedirs(carpeta_destino, exist_ok=True)

    ssh = paramiko.SSHClient()
    if os.path.isfile(KNOWN_HOSTS_PATH):
        try:
            ssh.load_host_keys(KNOWN_HOSTS_PATH)
        except Exception as exc:
            logger.warning("No se pudo cargar ssh_known_hosts (%s): %s", KNOWN_HOSTS_PATH, exc)
    ssh.set_missing_host_key_policy(_TofuHostKeyPolicy(KNOWN_HOSTS_PATH))
    try:
        try:
            ssh.connect(
                hostname=router_dto.host,
                port=router_dto.puerto_ssh,
                username=router_dto.usuario,
                password=router_dto.password,
                timeout=12,
                banner_timeout=12,
                auth_timeout=12,
                look_for_keys=False,
                allow_agent=False,
            )
        except paramiko.AuthenticationException as exc:
            raise ConnectionError(
                f"Autenticación SSH rechazada en {router_dto.host}:{router_dto.puerto_ssh}. "
                f"Verifica usuario y contraseña del router."
            ) from exc
        except Exception as exc:
            raise ConnectionError(
                f"No se pudo conectar por SSH a {router_dto.host}:{router_dto.puerto_ssh}. "
                f"Verifica que el servicio 'ssh' esté activo en /ip service del MikroTik. Detalle: {exc}"
            ) from exc

        # 1) Export script .rsc
        cmd_export = "/export show-sensitive" if incluir_sensibles else "/export"
        rsc_out, rsc_err = _exec_ros_ssh(ssh, cmd_export, timeout=60)
        if incluir_sensibles and (len(rsc_out.strip()) < 25 or _es_error_sintaxis_ros(rsc_out + rsc_err)):
            rsc_out, rsc_err = _exec_ros_ssh(ssh, "/export", timeout=60)

        rsc_limpio = (rsc_out or "").replace("\r\n", "\n").strip()
        if len(rsc_limpio) < 20 or _es_error_sintaxis_ros(rsc_limpio[:200]):
            raise RuntimeError(
                f"RouterOS no devolvió un script .rsc válido: {(rsc_err or rsc_limpio)[:250]}"
            )

        nombre_rsc = f"{prefijo_archivo}.rsc"
        ruta_rsc = os.path.join(carpeta_destino, nombre_rsc)
        rsc_bytes = (rsc_limpio + "\n").encode("utf-8")
        with open(ruta_rsc, "wb") as f:
            f.write(rsc_bytes)

        resultado = {
            "archivo_rsc": nombre_rsc,
            "ruta_rsc": ruta_rsc,
            "tamano_rsc_bytes": len(rsc_bytes),
            "sha256_rsc": hashlib.sha256(rsc_bytes).hexdigest(),
            "archivo_backup": None,
            "ruta_backup": None,
            "tamano_backup_bytes": None,
            "error_parcial": None,
        }

        # 2) Binary .backup via SFTP
        if incluir_binario:
            tmp_base = f"tsee_auto_{router_dto.id or 0}_{int(time.time())}_{uuid.uuid4().hex[:6]}"
            remote_name = f"{tmp_base}.backup"
            sftp = None
            remote_encontrado = None
            try:
                bk_out, bk_err = _exec_ros_ssh(
                    ssh,
                    f"/system/backup/save name={tmp_base} dont-encrypt=yes",
                    timeout=45,
                )
                if _es_error_sintaxis_ros(bk_out + bk_err):
                    bk_out, bk_err = _exec_ros_ssh(
                        ssh,
                        f"/system/backup/save name={tmp_base}",
                        timeout=45,
                    )

                sftp = ssh.open_sftp()
                candidatos_sftp = (remote_name, f"/{remote_name}", f"flash/{remote_name}", f"/flash/{remote_name}")
                for _ in range(10):
                    for cand in candidatos_sftp:
                        try:
                            sftp.stat(cand)
                            remote_encontrado = cand
                            break
                        except OSError:
                            continue
                    if remote_encontrado:
                        break
                    time.sleep(0.6)

                if not remote_encontrado:
                    raise RuntimeError(
                        f"El archivo {remote_name} no apareció en RouterOS por SFTP ({(bk_out or bk_err)[:180]})."
                    )

                nombre_backup = f"{prefijo_archivo}.backup"
                ruta_backup = os.path.join(carpeta_destino, nombre_backup)
                sftp.get(remote_encontrado, ruta_backup)
                resultado["archivo_backup"] = nombre_backup
                resultado["ruta_backup"] = ruta_backup
                resultado["tamano_backup_bytes"] = os.path.getsize(ruta_backup)
            except Exception as exc:
                logger.warning("Fallo parcial en .backup binario para %s: %s", router_dto.host, exc)
                resultado["error_parcial"] = f"Archivo .backup no descargado: {exc}"
            finally:
                if sftp and remote_encontrado:
                    try:
                        sftp.remove(remote_encontrado)
                    except Exception:
                        pass
                if sftp:
                    try:
                        sftp.close()
                    except Exception:
                        pass
                try:
                    _exec_ros_ssh(ssh, f'/file/remove [find name~"{tmp_base}"]', timeout=10)
                except Exception:
                    pass

        return resultado
    finally:
        try:
            ssh.close()
        except Exception:
            pass


async def aplicar_subida_drive_modelo(
    respaldo,
    rutas: list[str],
    cfg: dict,
    carpeta_default: str,
    subcarpeta: str = "",
    msg_sin_archivos: str = "No hay archivos locales para subir.",
) -> None:
    """Sube archivos a Drive y actualiza en el registro el estado, destino y fecha de subida."""
    if not cfg.get("drive_habilitado"):
        respaldo.drive_estado = "omitido"
        respaldo.drive_error = None
        return
    if not rutas:
        respaldo.drive_estado = "omitido"
        respaldo.drive_error = msg_sin_archivos
        return
    ok, destino, err = await asyncio.to_thread(
        _subir_archivos_rclone_sync,
        rutas,
        cfg.get("rclone_remote", "gdrive"),
        cfg.get("rclone_carpeta", carpeta_default),
        subcarpeta,
    )
    respaldo.drive_destino = destino
    respaldo.drive_estado = "subido" if ok else "error"
    respaldo.drive_subido_en = datetime.now(timezone.utc) if ok else respaldo.drive_subido_en
    respaldo.drive_error = None if ok else err


async def _intentar_subida_drive(respaldo: RespaldoMikrotik, cfg: dict) -> None:
    """Reúne los archivos locales del respaldo de router y los envía a Google Drive."""
    rutas: list[str] = []
    if cfg.get("drive_habilitado"):
        for tipo in ("rsc", "backup"):
            try:
                ruta, _ = resolver_archivo_respaldo(respaldo, tipo)
                rutas.append(ruta)
            except FileNotFoundError:
                continue
    await aplicar_subida_drive_modelo(
        respaldo,
        rutas,
        cfg,
        "Respaldos-MikroTik",
        respaldo.subcarpeta or _slug_seguro(respaldo.router_nombre),
    )


async def respaldar_router(
    router: Router,
    db: AsyncSession,
    *,
    origen: str = "manual",
    usuario_id: Optional[int] = None,
    cfg: Optional[dict] = None,
) -> RespaldoMikrotik:
    """Ejecuta el respaldo completo de un router, registra el resultado y lo sube a Drive."""
    cfg = cfg or obtener_configuracion_respaldos()
    router_dto = _construir_dto(router)
    subcarpeta = _slug_seguro(f"{router.id}_{router.nombre}")
    lock = _obtener_lock_router(getattr(router, "id", None))

    async with lock:
        marca = datetime.now().strftime("%Y%m%d_%H%M%S")
        sufijo = uuid.uuid4().hex[:6]
        prefijo = f"{marca}_{sufijo}_{_slug_seguro(router.nombre, max_len=40)}"

        respaldo = RespaldoMikrotik(
            router_id=router.id,
            router_nombre=router.nombre,
            router_host=str(router.host),
            origen=origen,
            subcarpeta=subcarpeta,
            creado_por_usuario_id=usuario_id,
        )

        try:
            datos_archivos = await asyncio.to_thread(
                _extraer_archivos_router_sync,
                router_dto,
                subcarpeta,
                prefijo,
                bool(cfg.get("incluir_binario", True)),
                bool(cfg.get("incluir_sensibles", True)),
            )
            respaldo.archivo_rsc = datos_archivos["archivo_rsc"]
            respaldo.tamano_rsc_bytes = datos_archivos["tamano_rsc_bytes"]
            respaldo.sha256_rsc = datos_archivos["sha256_rsc"]
            respaldo.archivo_backup = datos_archivos["archivo_backup"]
            respaldo.tamano_backup_bytes = datos_archivos["tamano_backup_bytes"]
            if datos_archivos.get("error_parcial"):
                respaldo.estado = "parcial"
                respaldo.error_detalle = datos_archivos["error_parcial"]
            else:
                respaldo.estado = "ok"

            await _intentar_subida_drive(respaldo, cfg)
        except Exception as exc:
            logger.warning("Error al respaldar router %s (%s): %s", router.nombre, router.host, exc)
            respaldo.estado = "error"
            respaldo.drive_estado = "omitido"
            respaldo.error_detalle = str(exc)[:600]

        db.add(respaldo)
        await db.flush()
        await db.refresh(respaldo)
        return respaldo


async def aplicar_retencion_local(db: AsyncSession, dias_retencion: int) -> int:
    """Elimina respaldos vencidos de routers conservando siempre el último válido de cada uno."""
    if dias_retencion <= 0:
        return 0
    limite = datetime.now(timezone.utc) - timedelta(days=dias_retencion)
    res = await db.execute(
        select(RespaldoMikrotik).order_by(RespaldoMikrotik.creado_en.desc(), RespaldoMikrotik.id.desc())
    )
    todos = res.scalars().all()

    ultimo_bueno_por_router: set[tuple] = set()
    conservados_id: set[int] = set()
    for item in todos:
        clave = ("id", item.router_id) if item.router_id is not None else ("name", item.router_nombre)
        if item.estado in ("ok", "parcial") and clave not in ultimo_bueno_por_router:
            ultimo_bueno_por_router.add(clave)
            conservados_id.add(item.id)

    eliminados = 0
    for item in todos:
        if item.id in conservados_id:
            continue
        fecha = item.creado_en
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=timezone.utc)
        if fecha >= limite:
            continue
        for tipo in ("rsc", "backup"):
            try:
                ruta, _ = resolver_archivo_respaldo(item, tipo)
                os.remove(ruta)
            except FileNotFoundError:
                pass
            except Exception as exc:
                logger.warning("No se pudo eliminar archivo antiguo de respaldo %s: %s", item.id, exc)
        await db.delete(item)
        eliminados += 1

    if eliminados:
        await db.flush()
    return eliminados


async def subir_respaldo_existente_a_drive(
    respaldo: RespaldoMikrotik,
    db: AsyncSession,
    cfg: Optional[dict] = None,
) -> RespaldoMikrotik:
    """Reintenta la subida a Google Drive de un respaldo de router ya guardado."""
    cfg = cfg or obtener_configuracion_respaldos()
    cfg_forzado = {**cfg, "drive_habilitado": True}
    await _intentar_subida_drive(respaldo, cfg_forzado)
    await db.flush()
    await db.refresh(respaldo)
    return respaldo


async def eliminar_respaldo(respaldo: RespaldoMikrotik, db: AsyncSession) -> None:
    """Borra del servidor y de la base de datos los archivos y el registro del respaldo."""
    for tipo in ("rsc", "backup"):
        try:
            ruta, _ = resolver_archivo_respaldo(respaldo, tipo)
            os.remove(ruta)
        except FileNotFoundError:
            pass
    await db.delete(respaldo)
    await db.flush()


async def ejecutar_respaldos(
    db: AsyncSession | None = None,
    *,
    router_id: Optional[int] = None,
    origen: str = "manual",
    usuario_id: Optional[int] = None,
) -> dict:
    """Respalda uno o todos los routers activos y aplica la limpieza por retención."""
    cfg = obtener_configuracion_respaldos()
    sesion_propia = db is None
    if sesion_propia:
        db = AsyncSessionLocal()

    try:
        query = select(Router).where(Router.activo == True).order_by(Router.id)
        if router_id is not None:
            query = query.where(Router.id == router_id)
        routers = (await db.execute(query)).scalars().all()

        resultados: list[RespaldoMikrotik] = []
        for router in routers:
            res = await respaldar_router(router, db, origen=origen, usuario_id=usuario_id, cfg=cfg)
            resultados.append(res)

        depurados = await aplicar_retencion_local(db, int(cfg.get("retencion_dias", 30)))
        if sesion_propia:
            await db.commit()

        return {
            "total_routers": len(routers),
            "exitosos": sum(1 for r in resultados if r.estado in ("ok", "parcial")),
            "errores": sum(1 for r in resultados if r.estado == "error"),
            "subidos_drive": sum(1 for r in resultados if r.drive_estado == "subido"),
            "depurados": depurados,
            "respaldos": resultados,
        }
    except Exception:
        if sesion_propia:
            await db.rollback()
        raise
    finally:
        if sesion_propia:
            await db.close()
