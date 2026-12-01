"""Estado de conectividad y semáforo en vivo de clientes y sectores."""

from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.core.dependencies import UsuarioActual
from app.models.monitoreo import SectorIncidente
from app.schemas.monitoreo import TableroNOCRespuesta, IncidenteRead
from app.services.monitor_service import obtener_tablero_completo_noc

router = APIRouter(prefix="/monitoreo", tags=["Monitoreo de Red"])


@router.get("/noc", response_model=TableroNOCRespuesta)
async def consultar_tablero_noc(
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
) -> TableroNOCRespuesta:
    """Devuelve el estado en vivo de sectores y clientes para el tablero de monitoreo."""
    return await obtener_tablero_completo_noc(db)


@router.get("/incidentes", response_model=List[IncidenteRead])
async def listar_incidentes_torres(
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
) -> List[IncidenteRead]:
    """Lista los últimos 50 incidentes de caída registrados en los sectores."""
    query = (
        select(SectorIncidente)
        .options(selectinload(SectorIncidente.sector))
        .order_by(desc(SectorIncidente.iniciado_en))
        .limit(50)
    )
    res = await db.execute(query)
    items = []
    for inc in res.scalars().all():
        data = IncidenteRead.model_validate(inc)
        data.sector_nombre = inc.sector.nombre if inc.sector else f"Sector #{inc.sector_id}"
        items.append(data)
    return items
