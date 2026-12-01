"""Esquemas para otorgar y listar promesas de pago temporales."""

from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field, ConfigDict


class PromesaPagoCreate(BaseModel):
    """Datos para registrar una prórroga temporal de pago."""

    cliente_id: int
    horas_prorroga: Literal[24, 48, 72] = 24
    notas: Optional[str] = Field(None, max_length=500)


class PromesaPagoRead(BaseModel):
    """Detalle de lectura de una promesa de pago registrada."""

    id: int
    cliente_id: int
    horas_prorroga: int
    fecha_solicitud: datetime
    fecha_limite: datetime
    estado: str
    otorgado_por_usuario_id: Optional[int] = None
    notas: Optional[str] = None
    creado_en: datetime

    model_config = ConfigDict(from_attributes=True)


class PromesaPagoRespuesta(BaseModel):
    """Respuesta al otorgar una promesa de pago, indicando si se reactivó el servicio."""

    mensaje: str
    promesa: PromesaPagoRead
    servicio_reactivado: bool
    cliente_nombre: str
    fecha_limite_txt: str
