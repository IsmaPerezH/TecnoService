"""Estado de conectividad y semáforo en vivo de clientes y sectores."""

from typing import List
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.core.dependencies import UsuarioActual, AdminActual
from app.models.monitoreo import SectorIncidente
from app.schemas.monitoreo import TableroNOCRespuesta, IncidenteRead
from app.services.monitor_service import (
    auditar_ips_sistema,
    info_entorno_monitoreo,
    limpiar_ips_invalidas,
    obtener_tablero_completo_noc,
    ping_ip_async,
    validar_ip_monitoreable,
)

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


@router.get("/auditoria-ips")
async def obtener_auditoria_ips(
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Detecta IPs inválidas (.0, .255, 0.0.0.0, loopback) y duplicadas en clientes, sectores y routers."""
    return await auditar_ips_sistema(db)


@router.post("/limpiar-ips-invalidas")
async def ejecutar_limpieza_ips_invalidas(
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Limpia automáticamente (pone en null) IPs inválidas en clientes y sectores y deja auditoría."""
    resultado = await limpiar_ips_invalidas(db, current_admin.id)
    await db.commit()
    return resultado


@router.get("/diagnostico-rapido")
async def diagnostico_rapido_host(
    usuario_actual: UsuarioActual,
    host: str = Query(..., min_length=3, max_length=120),
):
    """Valida una IP o dominio y ejecuta un ping rápido desde el servidor."""
    host_limpio = host.strip()
    valida, motivo = validar_ip_monitoreable(host_limpio)
    if not valida and motivo == "Formato de dirección IP inválido":
        # Puede ser un dominio válido (ej. google.com)
        res_ping = await ping_ip_async(host_limpio, timeout=1.5)
        return {
            "host": host_limpio,
            "valida": True,
            "motivo_invalida": None,
            "en_linea": res_ping["en_linea"],
            "latencia_ms": res_ping["latencia_ms"],
            "entorno": info_entorno_monitoreo(),
        }
    if not valida:
        return {
            "host": host_limpio,
            "valida": False,
            "motivo_invalida": motivo,
            "en_linea": False,
            "latencia_ms": None,
            "entorno": info_entorno_monitoreo(),
        }
    res_ping = await ping_ip_async(host_limpio, timeout=1.5)
    return {
        "host": host_limpio,
        "valida": True,
        "motivo_invalida": None,
        "en_linea": res_ping["en_linea"],
        "latencia_ms": res_ping["latencia_ms"],
        "entorno": info_entorno_monitoreo(),
    }
