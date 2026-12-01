"""Esquemas de validación para planes de internet y tarifas."""

from decimal import Decimal
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict
from app.models.clientes import TecnologiaEnum


class PlanBase(BaseModel):
    """Campos comunes de un plan de internet con sus velocidades y precio."""

    nombre: str = Field(..., min_length=2, max_length=100)
    descripcion: Optional[str] = None
    tecnologia: TecnologiaEnum
    velocidad_bajada_mbps: int = Field(..., gt=0)
    velocidad_subida_mbps: int = Field(..., gt=0)
    limit_at_bajada_mbps: int = Field(default=1, gt=0)
    limit_at_subida_mbps: int = Field(default=1, gt=0)
    burst_limit_bajada_mbps: Optional[int] = Field(default=None, ge=0)
    burst_limit_subida_mbps: Optional[int] = Field(default=None, ge=0)
    burst_threshold_mbps: Optional[int] = Field(default=None, ge=0)
    burst_time_segundos: Optional[int] = Field(default=None, ge=0)
    prioridad: int = Field(default=8, ge=1, le=8)
    precio: Decimal = Field(..., ge=0)
    activo: bool = True


class PlanCreate(PlanBase):
    """Datos requeridos para crear un plan de internet."""

    pass


class PlanUpdate(BaseModel):
    """Campos opcionales para actualizar un plan existente."""

    nombre: Optional[str] = Field(default=None, min_length=2, max_length=100)
    descripcion: Optional[str] = None
    tecnologia: Optional[TecnologiaEnum] = None
    velocidad_bajada_mbps: Optional[int] = Field(default=None, gt=0)
    velocidad_subida_mbps: Optional[int] = Field(default=None, gt=0)
    limit_at_bajada_mbps: Optional[int] = Field(default=None, gt=0)
    limit_at_subida_mbps: Optional[int] = Field(default=None, gt=0)
    burst_limit_bajada_mbps: Optional[int] = Field(default=None, ge=0)
    burst_limit_subida_mbps: Optional[int] = Field(default=None, ge=0)
    burst_threshold_mbps: Optional[int] = Field(default=None, ge=0)
    burst_time_segundos: Optional[int] = Field(default=None, ge=0)
    prioridad: Optional[int] = Field(default=None, ge=1, le=8)
    precio: Optional[Decimal] = Field(default=None, ge=0)
    activo: Optional[bool] = None


class PlanRead(PlanBase):
    """Representación de lectura de un plan de internet."""

    id: int
    creado_en: datetime

    model_config = ConfigDict(from_attributes=True)
