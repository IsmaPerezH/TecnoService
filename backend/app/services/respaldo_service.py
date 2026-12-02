"""Extrae respaldos (.rsc y .backup) de routers MikroTik por SSH/SFTP."""

import asyncio
import hashlib
import logging
import os
import time
import uuid
from datetime import datetime
from typing import Optional

import paramiko
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.routers import RespaldoMikrotik, Router
from app.schemas.routers import RouterConexionDTO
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
from app.services.router_resolver import _construir_dto

logger = logging.getLogger(__name__)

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


def _ids_ultimo_valido_por_router(todos) -> set[int]:
    """Conserva el respaldo más reciente con estado válido de cada router."""
    ultimo_bueno_por_router: set[tuple] = set()
    conservados_id: set[int] = set()
    for item in todos:
        clave = ("id", item.router_id) if item.router_id is not None else ("name", item.router_nombre)
        if item.estado in ("ok", "parcial") and clave not in ultimo_bueno_por_router:
            ultimo_bueno_por_router.add(clave)
            conservados_id.add(item.id)
    return conservados_id


async def aplicar_retencion_local(db: AsyncSession, dias_retencion: int) -> int:
    """Elimina respaldos vencidos de routers conservando siempre el último válido de cada uno."""
    return await aplicar_retencion(
        db,
        RespaldoMikrotik,
        dias_retencion,
        conservar_fn=_ids_ultimo_valido_por_router,
        resolver_fn=resolver_archivo_respaldo,
        tipos=("rsc", "backup"),
        etiqueta="respaldo",
    )


async def subir_respaldo_existente_a_drive(
    respaldo: RespaldoMikrotik,
    db: AsyncSession,
    cfg: Optional[dict] = None,
) -> RespaldoMikrotik:
    """Reintenta la subida a Google Drive de un respaldo de router ya guardado."""
    cfg = cfg or obtener_configuracion_respaldos()
    return await subir_respaldo_existente(
        respaldo,
        db,
        cfg=cfg,
        intentar_fn=_intentar_subida_drive,
    )


async def eliminar_respaldo(respaldo: RespaldoMikrotik, db: AsyncSession) -> None:
    """Borra del servidor y de la base de datos los archivos y el registro del respaldo."""
    await eliminar_respaldo_con_archivos(
        respaldo,
        db,
        resolver_fn=resolver_archivo_respaldo,
        tipos=("rsc", "backup"),
    )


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
