"""Configuración, ejecución y descarga de respaldos de routers MikroTik."""

import asyncio
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import AdminActual
from app.core.scheduler import (
    obtener_proxima_ejecucion_respaldos,
    reprogramar_respaldos_mikrotik,
)
from app.database import get_db
from app.models.routers import RespaldoMikrotik, Router
from app.models.usuarios import LogAuditoria
from app.routers.respaldos_comun import (
    eliminar_respaldo_auditado,
    estado_respaldos,
    guardar_configuracion_auditada,
    listar_historial,
    obtener_respaldo_o_404,
    subir_a_drive_o_502,
)
from app.schemas.routers import RespaldoMikrotikConfigSchema, RespaldoMikrotikRead
from app.services import respaldo_service

router = APIRouter(prefix="/respaldos-mikrotik", tags=["Respaldos MikroTik"])


class EjecutarRespaldoRequest(BaseModel):
    """Parámetro opcional para respaldar un solo router en lugar de todos."""

    router_id: Optional[int] = None


async def _estado_payload_async(cfg: dict) -> dict:
    """Arma el resumen de configuración, estado de rclone y próxima ejecución."""
    return await estado_respaldos(
        cfg,
        directorio_fn=respaldo_service.obtener_directorio_respaldos,
        proxima_fn=obtener_proxima_ejecucion_respaldos,
    )


@router.get("/config")
async def obtener_configuracion(current_admin: AdminActual):
    """Devuelve la configuración actual y estado del servicio de respaldos MikroTik."""
    cfg = await asyncio.to_thread(respaldo_service.obtener_configuracion_respaldos)
    return await _estado_payload_async(cfg)


@router.put("/config")
async def actualizar_configuracion(
    payload: RespaldoMikrotikConfigSchema,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Guarda la configuración de respaldos MikroTik y reprograma el horario automático."""
    actualizado = await guardar_configuracion_auditada(
        db,
        current_admin,
        payload,
        obtener_fn=respaldo_service.obtener_configuracion_respaldos,
        guardar_fn=respaldo_service.guardar_configuracion_respaldos,
        reprogramar_fn=reprogramar_respaldos_mikrotik,
        accion="actualizar_config_respaldos",
        modulo="respaldos_mikrotik",
        referencia_tabla="routers",
    )
    return await _estado_payload_async(actualizado)


@router.get("/rclone-estado")
async def consultar_rclone_estado(
    current_admin: AdminActual,
    remote: Optional[str] = Query(None, max_length=64),
):
    """Verifica si rclone está instalado y conectado al destino configurado en Drive."""
    cfg = await asyncio.to_thread(respaldo_service.obtener_configuracion_respaldos)
    return await asyncio.to_thread(respaldo_service.obtener_estado_rclone, remote or cfg.get("rclone_remote"))


@router.get("")
async def listar_respaldos(
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
    router_id: Optional[int] = Query(None),
    limite: int = Query(default=50, ge=1, le=200),
):
    """Lista los respaldos de routers registrados, con filtro opcional por router."""
    filtro = RespaldoMikrotik.router_id == router_id if router_id is not None else None
    return await listar_historial(
        db, RespaldoMikrotik, RespaldoMikrotikRead, limite, filtro
    )


@router.post("/ejecutar")
async def ejecutar_respaldo_ahora(
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
    payload: Optional[EjecutarRespaldoRequest] = None,
    router_id: Optional[int] = Query(None),
):
    """Ejecuta un respaldo inmediato de uno o todos los routers activos."""
    objetivo_id = payload.router_id if (payload and payload.router_id is not None) else router_id
    if objetivo_id is not None:
        router_obj = await db.get(Router, objetivo_id)
        if not router_obj:
            raise HTTPException(status_code=404, detail=f"Router con ID {objetivo_id} no encontrado.")

    res = await respaldo_service.ejecutar_respaldos(
        db=db,
        router_id=objetivo_id,
        origen="manual",
        usuario_id=current_admin.id,
    )

    db.add(LogAuditoria(
        usuario_id=current_admin.id,
        accion="ejecutar_respaldo_mikrotik",
        modulo="respaldos_mikrotik",
        referencia_tabla="respaldos_mikrotik",
        referencia_id=objetivo_id or 0,
        datos_nuevos={
            "total_routers": res["total_routers"],
            "exitosos": res["exitosos"],
            "errores": res["errores"],
            "subidos_drive": res["subidos_drive"],
        },
    ))
    await db.flush()

    return {
        "total_routers": res["total_routers"],
        "exitosos": res["exitosos"],
        "errores": res["errores"],
        "subidos_drive": res["subidos_drive"],
        "depurados": res["depurados"],
        "items": [RespaldoMikrotikRead.model_validate(item) for item in res["respaldos"]],
    }


@router.post("/{respaldo_id}/subir-drive", response_model=RespaldoMikrotikRead)
async def reintentar_subida_drive(
    respaldo_id: int,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Reintenta subir a Google Drive un respaldo local ya generado."""
    respaldo = await obtener_respaldo_o_404(
        db, RespaldoMikrotik, respaldo_id, "Respaldo no encontrado."
    )
    return await subir_a_drive_o_502(
        db,
        respaldo,
        subir_fn=respaldo_service.subir_respaldo_existente_a_drive,
        schema=RespaldoMikrotikRead,
    )


@router.get("/{respaldo_id}/descargar/{tipo}")
async def descargar_archivo_respaldo(
    respaldo_id: int,
    tipo: str,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Descarga el archivo .rsc o .backup de un respaldo de router."""
    respaldo = await db.get(RespaldoMikrotik, respaldo_id)
    if not respaldo:
        raise HTTPException(status_code=404, detail="Respaldo no encontrado.")

    try:
        ruta, nombre = respaldo_service.resolver_archivo_respaldo(respaldo, tipo)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    media_type = "text/plain; charset=utf-8" if tipo == "rsc" else "application/octet-stream"
    return FileResponse(path=ruta, filename=nombre, media_type=media_type)


@router.delete("/{respaldo_id}")
async def borrar_respaldo(
    respaldo_id: int,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Elimina un respaldo de router de disco y de base de datos."""
    respaldo = await obtener_respaldo_o_404(
        db, RespaldoMikrotik, respaldo_id, "Respaldo no encontrado."
    )
    return await eliminar_respaldo_auditado(
        db,
        respaldo,
        eliminar_fn=respaldo_service.eliminar_respaldo,
        current_admin=current_admin,
        accion="eliminar_respaldo_mikrotik",
        modulo="respaldos_mikrotik",
        referencia_tabla="respaldos_mikrotik",
        datos_anteriores={"router_nombre": respaldo.router_nombre},
    )
