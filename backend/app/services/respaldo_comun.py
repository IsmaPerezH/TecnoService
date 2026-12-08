"""Infraestructura compartida por los respaldos de base de datos y de routers MikroTik."""

import asyncio
import glob
import json
import logging
import os
import re
import shutil
import subprocess
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings

logger = logging.getLogger(__name__)

_BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_REPO_ROOT = os.path.abspath(os.path.join(_BACKEND_DIR, ".."))

_REMOTE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")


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
    objetivo = (remote_esperado or "gdrive").strip().rstrip(":")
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
                "--retries",
                "2",
                "--low-level-retries",
                "3",
                "--contimeout",
                "15s",
                "--",
                archivo,
                ruta_remota,
            ],
            capture_output=True,
            text=True,
            timeout=180,
        )
        if res.returncode != 0:
            detalle = (res.stderr or res.stdout or f"rclone terminó con código {res.returncode}").strip()
            return False, ruta_remota, detalle[:500]

    return True, ruta_remota, None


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


async def subir_respaldo_existente(
    respaldo,
    db: AsyncSession,
    *,
    cfg: dict,
    intentar_fn,
):
    """Fuerza la subida a Drive de un respaldo ya guardado y refresca su registro."""
    cfg_forzado = {**cfg, "drive_habilitado": True}
    await intentar_fn(respaldo, cfg_forzado)
    await db.flush()
    await db.refresh(respaldo)
    return respaldo


async def aplicar_retencion(
    db: AsyncSession,
    modelo,
    dias_retencion: int,
    *,
    conservar_fn,
    resolver_fn,
    tipos: tuple[str, ...],
    etiqueta: str = "respaldo",
) -> int:
    """Elimina registros y archivos vencidos conservando los ids que indique ``conservar_fn``."""
    if dias_retencion <= 0:
        return 0
    limite = datetime.now(timezone.utc) - timedelta(days=dias_retencion)
    res = await db.execute(
        select(modelo).order_by(modelo.creado_en.desc(), modelo.id.desc())
    )
    todos = res.scalars().all()
    conservar_ids = conservar_fn(todos)

    eliminados = 0
    for item in todos:
        if item.id in conservar_ids:
            continue
        fecha = item.creado_en
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=timezone.utc)
        if fecha >= limite:
            continue
        for tipo in tipos:
            try:
                ruta, _ = resolver_fn(item, tipo)
                os.remove(ruta)
            except FileNotFoundError:
                pass
            except Exception as exc:
                logger.warning("No se pudo eliminar archivo antiguo de %s %s: %s", etiqueta, item.id, exc)
        await db.delete(item)
        eliminados += 1

    if eliminados:
        await db.flush()
    return eliminados


async def eliminar_respaldo_con_archivos(
    respaldo,
    db: AsyncSession,
    *,
    resolver_fn,
    tipos: tuple[str, ...],
) -> None:
    """Borra del disco los archivos indicados y elimina el registro del respaldo."""
    for tipo in tipos:
        try:
            ruta, _ = resolver_fn(respaldo, tipo)
            os.remove(ruta)
        except FileNotFoundError:
            pass
    await db.delete(respaldo)
    await db.flush()
