"""Esquemas para antenas principales, repetidores y enlaces punto a punto."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class SectorBase(BaseModel):
    """Campos comunes de una antena, sector o repetidor de red."""

    nombre: str = Field(..., max_length=100)
    tipo_antena: Optional[str] = "repetidor"
    usuario: Optional[str] = Field(None, max_length=100)
    password: Optional[str] = Field(None, max_length=255)
    ip_antena: Optional[str] = None
    mac: Optional[str] = Field(None, max_length=50)
    ssid: Optional[str] = Field(None, max_length=100)
    canal: Optional[str] = Field(None, max_length=50)
    frecuencia: Optional[str] = Field(None, max_length=50)
    clave_precompartida: Optional[str] = Field(None, max_length=255)
    pais: Optional[str] = Field("México", max_length=100)
    router_id: Optional[int] = None
    sector_padre_id: Optional[int] = None
    ubicacion: Optional[str] = None
    latitud: Optional[float] = None
    longitud: Optional[float] = None
    descripcion: Optional[str] = None
    activo: bool = True
    umbral_caida_pct: int = 70


class SectorCreate(SectorBase):
    """Datos requeridos para registrar un nuevo sector."""

    pass


class SectorUpdate(BaseModel):
    """Campos opcionales para actualizar un sector existente."""

    nombre: Optional[str] = Field(None, max_length=100)
    tipo_antena: Optional[str] = None
    usuario: Optional[str] = None
    password: Optional[str] = None
    ip_antena: Optional[str] = None
    mac: Optional[str] = None
    ssid: Optional[str] = None
    canal: Optional[str] = None
    frecuencia: Optional[str] = None
    clave_precompartida: Optional[str] = None
    pais: Optional[str] = None
    router_id: Optional[int] = None
    sector_padre_id: Optional[int] = None
    ubicacion: Optional[str] = None
    latitud: Optional[float] = None
    longitud: Optional[float] = None
    descripcion: Optional[str] = None
    activo: Optional[bool] = None
    umbral_caida_pct: Optional[int] = None


class SectorResponse(BaseModel):
    """Vista de lectura de un sector con router asociado y conteo de clientes."""

    id: int
    nombre: str
    tipo_antena: Optional[str] = "repetidor"
    usuario: Optional[str] = None
    password: Optional[str] = None
    ip_antena: Optional[str] = None
    mac: Optional[str] = None
    ssid: Optional[str] = None
    canal: Optional[str] = None
    frecuencia: Optional[str] = None
    clave_precompartida: Optional[str] = None
    pais: Optional[str] = "México"
    router_id: Optional[int] = None
    sector_padre_id: Optional[int] = None
    router_nombre: Optional[str] = None
    ubicacion: Optional[str] = None
    latitud: Optional[float] = None
    longitud: Optional[float] = None
    descripcion: Optional[str] = None
    activo: bool = True
    umbral_caida_pct: int = 70
    total_clientes: int = 0
    creado_en: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
