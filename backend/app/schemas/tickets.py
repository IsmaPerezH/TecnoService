from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict
from app.models.tickets import TipoTicketEnum, EstadoTicketEnum, PrioridadEnum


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


class TicketCreate(TicketBase):
    pass


class TicketUpdate(BaseModel):
    tipo: Optional[TipoTicketEnum] = None
    asunto: Optional[str] = Field(None, min_length=4, max_length=200)
    descripcion: Optional[str] = Field(None, max_length=4000)
    prioridad: Optional[PrioridadEnum] = None
    estado: Optional[EstadoTicketEnum] = None
    asignado_a_usuario_id: Optional[int] = None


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
