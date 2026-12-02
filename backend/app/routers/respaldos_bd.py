"""Configuración, ejecución y descarga de respaldos de la base de datos PostgreSQL."""

import asyncio
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import AdminActual
from app.core.scheduler import (
    obtener_proxima_ejecucion_respaldos_bd,
    reprogramar_respaldos_bd,
)
from app.database import get_db
from app.models.respaldos import RespaldoBaseDatos
from app.models.usuarios import LogAuditoria
from app.routers.respaldos_comun import (
    eliminar_respaldo_auditado,
    estado_respaldos,
    guardar_configuracion_auditada,
    listar_historial,
    obtener_respaldo_o_404,
    subir_a_drive_o_502,
)
from app.schemas.respaldos_bd import RespaldoBDConfigSchema, RespaldoBDRead
from app.services import respaldo_bd_service

router = APIRouter(prefix="/respaldos-bd", tags=["Respaldos Base de Datos"])


async def _estado_payload_async(cfg: dict) -> dict:
    """Arma el resumen de configuración, herramienta de respaldo, rclone y próximo horario."""
    return await estado_respaldos(
        cfg,
        herramienta_fn=respaldo_bd_service.obtener_estado_herramienta_bd,
        directorio_fn=respaldo_bd_service.obtener_directorio_respaldos_bd,
        proxima_fn=obtener_proxima_ejecucion_respaldos_bd,
    )


@router.get("/config")
async def obtener_configuracion(current_admin: AdminActual):
    """Devuelve la configuración actual y estado de los respaldos de base de datos."""
    cfg = await asyncio.to_thread(respaldo_bd_service.obtener_configuracion_respaldos_bd)
    return await _estado_payload_async(cfg)


@router.put("/config")
async def actualizar_configuracion(
    payload: RespaldoBDConfigSchema,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Guarda la configuración de respaldos de base de datos y reprograma el horario."""
    actualizado = await guardar_configuracion_auditada(
        db,
        current_admin,
        payload,
        obtener_fn=respaldo_bd_service.obtener_configuracion_respaldos_bd,
        guardar_fn=respaldo_bd_service.guardar_configuracion_respaldos_bd,
        reprogramar_fn=reprogramar_respaldos_bd,
        accion="actualizar_config_respaldos_bd",
        modulo="RESPALDOS_BD",
        referencia_tabla="respaldos_bd",
    )
    return await _estado_payload_async(actualizado)


@router.get("/rclone-estado")
async def consultar_rclone_estado(
    current_admin: AdminActual,
    remote: Optional[str] = Query(None, max_length=64),
):
    """Verifica el estado de conexión de rclone para subir respaldos de base de datos."""
    cfg = await asyncio.to_thread(respaldo_bd_service.obtener_configuracion_respaldos_bd)
    return await asyncio.to_thread(respaldo_bd_service.obtener_estado_rclone, remote or cfg.get("rclone_remote"))


@router.get("")
async def listar_respaldos_bd(
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
    limite: int = Query(default=50, ge=1, le=200),
):
    """Lista los respaldos de base de datos ordenados del más reciente al más antiguo."""
    return await listar_historial(db, RespaldoBaseDatos, RespaldoBDRead, limite)


@router.post("/ejecutar")
async def ejecutar_respaldo_ahora(
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Genera un respaldo manual de la base de datos y deja registro en auditoría."""
    res = await respaldo_bd_service.ejecutar_respaldo_bd(
        db=db,
        origen="manual",
        usuario_id=current_admin.id,
    )
    rsp = res["respaldo"]

    db.add(LogAuditoria(
        usuario_id=current_admin.id,
        accion="ejecutar_respaldo_bd",
        modulo="RESPALDOS_BD",
        referencia_tabla="respaldos_bd",
        referencia_id=rsp.id,
        datos_nuevos={
            "estado": rsp.estado,
            "metodo": rsp.metodo,
            "archivo": rsp.archivo,
            "tamano_bytes": rsp.tamano_bytes,
            "drive_estado": rsp.drive_estado,
        },
    ))
    await db.flush()

    return {
        "depurados": res["depurados"],
        "respaldo": RespaldoBDRead.model_validate(rsp),
    }


@router.post("/{respaldo_id}/subir-drive", response_model=RespaldoBDRead)
async def reintentar_subida_drive(
    respaldo_id: int,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Reintenta subir a Google Drive un respaldo de base de datos existente."""
    respaldo = await obtener_respaldo_o_404(
        db, RespaldoBaseDatos, respaldo_id, "Respaldo de base de datos no encontrado."
    )
    return await subir_a_drive_o_502(
        db,
        respaldo,
        subir_fn=respaldo_bd_service.subir_respaldo_bd_existente_a_drive,
        schema=RespaldoBDRead,
    )


@router.get("/{respaldo_id}/descargar")
async def descargar_archivo_respaldo_bd(
    respaldo_id: int,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Descarga el archivo .sql o .sql.gz de un respaldo de base de datos."""
    respaldo = await db.get(RespaldoBaseDatos, respaldo_id)
    if not respaldo:
        raise HTTPException(status_code=404, detail="Respaldo de base de datos no encontrado.")

    try:
        ruta, nombre = respaldo_bd_service.resolver_archivo_respaldo_bd(respaldo)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    media_type = "application/gzip" if nombre.endswith(".gz") else "application/sql"
    return FileResponse(path=ruta, filename=nombre, media_type=media_type)


@router.delete("/{respaldo_id}")
async def borrar_respaldo_bd(
    respaldo_id: int,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Elimina un respaldo de base de datos del disco y del historial."""
    respaldo = await obtener_respaldo_o_404(
        db, RespaldoBaseDatos, respaldo_id, "Respaldo de base de datos no encontrado."
    )
    return await eliminar_respaldo_auditado(
        db,
        respaldo,
        eliminar_fn=respaldo_bd_service.eliminar_respaldo_bd,
        current_admin=current_admin,
        accion="eliminar_respaldo_bd",
        modulo="RESPALDOS_BD",
        referencia_tabla="respaldos_bd",
        datos_anteriores={"archivo": respaldo.archivo},
    )
