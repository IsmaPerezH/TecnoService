"""Utilidades compartidas por los routers de respaldos de BD y MikroTik."""

import asyncio
from typing import Callable, Optional

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.usuarios import LogAuditoria
from app.services.respaldo_comun import obtener_estado_rclone


async def listar_historial(
    db: AsyncSession,
    modelo,
    schema,
    limite: int,
    filtro=None,
) -> dict:
    """Devuelve el historial paginado de un modelo de respaldos, con filtro opcional."""
    consulta = select(modelo).order_by(modelo.creado_en.desc(), modelo.id.desc())
    count_q = select(func.count(modelo.id))
    if filtro is not None:
        consulta = consulta.where(filtro)
        count_q = count_q.where(filtro)

    items = (await db.execute(consulta.limit(limite))).scalars().all()
    total = int((await db.execute(count_q)).scalar() or 0)
    return {
        "total": total,
        "items": [schema.model_validate(item) for item in items],
    }


async def obtener_respaldo_o_404(db: AsyncSession, modelo, respaldo_id: int, mensaje: str):
    """Carga un respaldo por id o lanza 404 con el mensaje indicado."""
    respaldo = await db.get(modelo, respaldo_id)
    if not respaldo:
        raise HTTPException(status_code=404, detail=mensaje)
    return respaldo


async def guardar_configuracion_auditada(
    db: AsyncSession,
    current_admin,
    payload,
    *,
    obtener_fn: Callable[[], dict],
    guardar_fn: Callable[[dict], dict],
    reprogramar_fn: Callable[[dict], None],
    accion: str,
    modulo: str,
    referencia_tabla: str,
) -> dict:
    """Guarda la configuración, reprograma el job y registra la auditoría."""
    anteriores = await asyncio.to_thread(obtener_fn)
    try:
        actualizado = await asyncio.to_thread(guardar_fn, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    reprogramar_fn(actualizado)

    db.add(LogAuditoria(
        usuario_id=current_admin.id,
        accion=accion,
        modulo=modulo,
        referencia_tabla=referencia_tabla,
        referencia_id=0,
        datos_anteriores=anteriores,
        datos_nuevos=actualizado,
    ))
    await db.flush()
    return actualizado


async def subir_a_drive_o_502(
    db: AsyncSession,
    respaldo,
    *,
    subir_fn: Callable,
    schema,
):
    """Reintenta la subida a Drive y traduce un fallo del servicio a HTTP 502."""
    actualizado = await subir_fn(respaldo, db)
    if actualizado.drive_estado == "error":
        raise HTTPException(
            status_code=502,
            detail=actualizado.drive_error or "No se pudo subir el respaldo a Google Drive vía rclone.",
        )
    return schema.model_validate(actualizado)


async def eliminar_respaldo_auditado(
    db: AsyncSession,
    respaldo,
    *,
    eliminar_fn: Callable,
    current_admin,
    accion: str,
    modulo: str,
    referencia_tabla: str,
    datos_anteriores: dict,
) -> dict:
    """Elimina el respaldo, registra la auditoría y devuelve el mensaje de confirmación."""
    respaldo_id = respaldo.id
    await eliminar_fn(respaldo, db)
    db.add(LogAuditoria(
        usuario_id=current_admin.id,
        accion=accion,
        modulo=modulo,
        referencia_tabla=referencia_tabla,
        referencia_id=respaldo_id,
        datos_anteriores=datos_anteriores,
    ))
    await db.flush()
    return {"mensaje": "Respaldo eliminado correctamente."}


async def estado_respaldos(
    cfg: dict,
    *,
    directorio_fn: Callable[[], str],
    proxima_fn: Callable[[], Optional[str]],
    herramienta_fn: Optional[Callable[[], dict]] = None,
) -> dict:
    """Arma el resumen de configuración, herramienta, rclone y próximo horario."""
    def _calcular():
        herramienta = herramienta_fn() if herramienta_fn else None
        return herramienta, obtener_estado_rclone(cfg.get("rclone_remote")), directorio_fn()

    herramienta, rclone_estado, dir_local = await asyncio.to_thread(_calcular)
    payload = {
        "config": cfg,
        "rclone": rclone_estado,
        "proxima_ejecucion": proxima_fn(),
        "directorio_local": dir_local,
    }
    if herramienta_fn:
        payload["herramienta"] = herramienta
    return payload
