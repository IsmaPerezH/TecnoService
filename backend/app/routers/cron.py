"""Endpoints para ejecutar o consultar manualmente las tareas programadas."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.core.dependencies import AdminActual
from app.services.cron_service import ejecutar_barrido_nocturno_tolerancia

router = APIRouter(prefix="/cron", tags=["Tareas Programadas"])


@router.post("/ejecutar-barrido")
async def ejecutar_barrido_manual(
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Ejecuta manualmente el barrido de vencimientos, suspensiones y recordatorios."""
    resumen = await ejecutar_barrido_nocturno_tolerancia(db=db)
    return {
        "mensaje": "Barrido de tolerancia ejecutado exitosamente.",
        "resumen": resumen,
    }
