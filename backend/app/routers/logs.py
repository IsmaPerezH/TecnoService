"""Consulta filtrada de la bitácora de eventos y auditoría del sistema."""

from datetime import date, datetime, time
from typing import Optional

from fastapi import APIRouter, Query
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import selectinload

from app.core.dependencies import AdminActual, DBSession
from app.models.usuarios import LogAuditoria, Usuario
from app.schemas.logs import LogAuditoriaRead, LogsPaginadosResponse

router = APIRouter(prefix="/logs", tags=["Logs"])


@router.get("", response_model=LogsPaginadosResponse)
async def listar_logs_auditoria(
    _admin: AdminActual,
    db: DBSession,
    buscar: Optional[str] = Query(None, max_length=120),
    modulo: Optional[str] = Query(None, max_length=50),
    accion: Optional[str] = Query(None, max_length=50),
    fecha_desde: Optional[date] = Query(None),
    fecha_hasta: Optional[date] = Query(None),
    limite: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> LogsPaginadosResponse:
    """Lista los registros de logs_auditoria paginados y filtrables (solo administradores)."""
    condiciones = []

    if modulo and modulo.strip():
        condiciones.append(LogAuditoria.modulo == modulo.strip())

    if accion and accion.strip():
        condiciones.append(LogAuditoria.accion == accion.strip())

    fecha_local_expr = func.timezone("America/Mexico_City", LogAuditoria.fecha)

    if fecha_desde:
        condiciones.append(fecha_local_expr >= datetime.combine(fecha_desde, time.min))

    if fecha_hasta:
        condiciones.append(fecha_local_expr <= datetime.combine(fecha_hasta, time.max))

    termino = (buscar or "").strip()
    if termino:
        patron = f"%{termino}%"
        condiciones.append(
            or_(
                LogAuditoria.accion.ilike(patron),
                LogAuditoria.modulo.ilike(patron),
                LogAuditoria.referencia_tabla.ilike(patron),
                cast(LogAuditoria.referencia_id, String).ilike(patron),
                cast(LogAuditoria.ip_origen, String).ilike(patron),
                Usuario.nombre_usuario.ilike(patron),
                Usuario.nombre.ilike(patron),
                Usuario.apellido.ilike(patron),
            )
        )

    base_count = select(func.count(LogAuditoria.id)).outerjoin(Usuario, LogAuditoria.usuario_id == Usuario.id)
    base_items = (
        select(LogAuditoria)
        .outerjoin(Usuario, LogAuditoria.usuario_id == Usuario.id)
        .options(selectinload(LogAuditoria.usuario))
    )

    if condiciones:
        base_count = base_count.where(*condiciones)
        base_items = base_items.where(*condiciones)

    total = int((await db.execute(base_count)).scalar() or 0)

    res_items = await db.execute(
        base_items.order_by(LogAuditoria.fecha.desc(), LogAuditoria.id.desc())
        .limit(limite)
        .offset(offset)
    )
    items = [LogAuditoriaRead.desde_modelo(r) for r in res_items.scalars().all()]

    res_modulos = await db.execute(
        select(LogAuditoria.modulo).distinct().order_by(LogAuditoria.modulo.asc())
    )
    res_acciones = await db.execute(
        select(LogAuditoria.accion).distinct().order_by(LogAuditoria.accion.asc())
    )

    return LogsPaginadosResponse(
        items=items,
        total=total,
        limite=limite,
        offset=offset,
        modulos=[m for m in res_modulos.scalars().all() if m],
        acciones=[a for a in res_acciones.scalars().all() if a],
    )
