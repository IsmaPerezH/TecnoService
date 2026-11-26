from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.core.dependencies import CurrentUser
from app.models.monitoreo import SectorIncidente
from app.schemas.monitoreo import TableroNOCRespuesta, IncidenteRead
from app.services.monitor_service import obtener_tablero_completo_noc

router = APIRouter(prefix="/monitoreo", tags=["Monitoreo de Red"])


@router.get("/noc", response_model=TableroNOCRespuesta)
async def consultar_tablero_noc(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> TableroNOCRespuesta:
    return await obtener_tablero_completo_noc(db)


@router.get("/incidentes", response_model=List[IncidenteRead])
async def listar_incidentes_torres(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> List[IncidenteRead]:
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
