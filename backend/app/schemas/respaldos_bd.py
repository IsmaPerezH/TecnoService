"""Esquemas de configuración e historial de respaldos de la base de datos."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict


class RespaldoBDConfigSchema(BaseModel):
    """Parámetros de programación, retención y subida a la nube para respaldos."""

    habilitado: bool = True
    frecuencia: str = Field(default="diario", pattern="^(diario|cada_12h|semanal)$")
    hora_ejecucion: str = Field(default="03:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    dia_semana: int = Field(default=6, ge=0, le=6)
    comprimir: bool = True
    retencion_dias: int = Field(default=30, ge=1, le=365)
    drive_habilitado: bool = False
    rclone_remote: str = Field(default="gdrive", max_length=64)
    rclone_carpeta: str = Field(default="Respaldos-BaseDatos", max_length=200)


class RespaldoBDRead(BaseModel):
    """Registro de lectura de un respaldo ejecutado de la base de datos."""

    id: int
    nombre_base: str
    origen: str
    metodo: str
    estado: str
    archivo: Optional[str] = None
    tamano_bytes: Optional[int] = None
    sha256: Optional[str] = None
    drive_estado: str
    drive_destino: Optional[str] = None
    drive_subido_en: Optional[datetime] = None
    drive_error: Optional[str] = None
    error_detalle: Optional[str] = None
    creado_por_usuario_id: Optional[int] = None
    creado_en: datetime

    model_config = ConfigDict(from_attributes=True)
