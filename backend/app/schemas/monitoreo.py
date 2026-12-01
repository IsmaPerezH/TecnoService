"""Esquemas para estado de sectores, conectividad e incidentes de red."""

from datetime import datetime
from typing import Optional, List
from decimal import Decimal
from pydantic import BaseModel, ConfigDict


class SectorSaludItem(BaseModel):
    """Resumen de conectividad y estado operativo de un sector."""

    sector_id: int
    sector_nombre: str
    ubicacion: Optional[str] = None
    ip_antena: Optional[str] = None
    antena_en_linea: Optional[bool] = None
    total_clientes: int
    clientes_online: int
    clientes_offline: int
    porcentaje_online: float
    estado_noc: str
    latencia_ms_promedio: Optional[float] = None
    incidente_activo: Optional[dict] = None


class TableroNOCRespuesta(BaseModel):
    """Resumen general de salud de todos los sectores monitoreados."""

    total_sectores: int
    sectores_operativos: int
    sectores_degradados: int
    sectores_caidos: int
    disponibilidad_global: float
    fecha_escaneo: datetime
    sectores: List[SectorSaludItem]


class IncidenteRead(BaseModel):
    """Detalle de un incidente de falla registrado en un sector."""

    id: int
    sector_id: int
    sector_nombre: Optional[str] = None
    estado_falla: str
    tipo_falla: str
    total_clientes: int
    clientes_afectados: int
    porcentaje_afectacion: Decimal
    iniciado_en: datetime
    resuelto_en: Optional[datetime] = None
    duracion_minutos: Optional[int] = None
    notas: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
