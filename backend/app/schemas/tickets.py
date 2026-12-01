from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict, field_validator
from app.models.tickets import TipoTicketEnum, EstadoTicketEnum, PrioridadEnum

_TIPO_TICKET_ALIASES = {
    "intermitencia": "lentitud",
    "falla_equipo": "equipo",
    "visita_tecnica": "instalacion",
    "cambio_domicilio": "instalacion",
    "consulta_cobro": "administrativo",
    "facturacion": "administrativo",
}


def _normalizar_tipo_ticket(v):
    if isinstance(v, str):
        low = v.strip().lower()
        return _TIPO_TICKET_ALIASES.get(low, low)
    return v


class ComentarioCreate(BaseModel):
    contenido: str = Field(..., min_length=2, max_length=2000)
    es_interno: bool = False


class ComentarioRead(BaseModel):
    id: int
    ticket_id: int
    usuario_id: int
    nombre_usuario: Optional[str] = None
    contenido: str
    es_interno: bool
    creado_en: datetime

    model_config = ConfigDict(from_attributes=True)


class TicketBase(BaseModel):
    cliente_id: int
    tipo: TipoTicketEnum = TipoTicketEnum.sin_internet
    asunto: str = Field(..., min_length=4, max_length=200)
    descripcion: str = Field(..., min_length=5, max_length=4000)
    prioridad: PrioridadEnum = PrioridadEnum.media
    asignado_a_usuario_id: Optional[int] = None

    @field_validator("tipo", mode="before")
    @classmethod
    def validar_tipo(cls, v):
        return _normalizar_tipo_ticket(v)


class TicketCreate(TicketBase):
    pass


class TicketUpdate(BaseModel):
    tipo: Optional[TipoTicketEnum] = None
    asunto: Optional[str] = Field(None, min_length=4, max_length=200)
    descripcion: Optional[str] = Field(None, max_length=4000)
    prioridad: Optional[PrioridadEnum] = None
    estado: Optional[EstadoTicketEnum] = None
    asignado_a_usuario_id: Optional[int] = None

    @field_validator("tipo", mode="before")
    @classmethod
    def validar_tipo(cls, v):
        return _normalizar_tipo_ticket(v)


class TicketRead(TicketBase):
    id: int
    creado_por_usuario_id: int
    estado: EstadoTicketEnum
    creado_en: datetime
    actualizado_en: datetime
    resuelto_en: Optional[datetime] = None
    nombre_cliente: Optional[str] = None
    comentarios: List[ComentarioRead] = []

    model_config = ConfigDict(from_attributes=True)
