"""Tablas de tickets de soporte técnico y sus comentarios de seguimiento."""

import enum
from datetime import datetime
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import String, Integer, BigInteger, Text, ForeignKey, Enum as SAEnum, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base

if TYPE_CHECKING:
    from app.models.clientes import Cliente
    from app.models.usuarios import Usuario


class TipoTicketEnum(str, enum.Enum):
    """Motivo principal del reporte levantado por el cliente."""

    sin_internet = "sin_internet"
    lentitud = "lentitud"
    instalacion = "instalacion"
    equipo = "equipo"
    administrativo = "administrativo"
    otro = "otro"


class EstadoTicketEnum(str, enum.Enum):
    """Etapas de atención de un ticket de soporte."""

    abierto = "abierto"
    en_proceso = "en_proceso"
    esperando_cliente = "esperando_cliente"
    resuelto = "resuelto"
    cerrado = "cerrado"


class PrioridadEnum(str, enum.Enum):
    """Nivel de urgencia asignado a un ticket."""

    baja = "baja"
    media = "media"
    alta = "alta"
    critica = "critica"


class Ticket(Base):
    """Reporte de falla o solicitud de soporte técnico asociada a un cliente."""

    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id"), nullable=False)
    creado_por_usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    asignado_a_usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    tipo: Mapped[TipoTicketEnum] = mapped_column(
        SAEnum(TipoTicketEnum, name="tipo_ticket_enum", create_type=False),
        nullable=False, default=TipoTicketEnum.sin_internet,
    )
    asunto: Mapped[str] = mapped_column(String(200), nullable=False)
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    estado: Mapped[EstadoTicketEnum] = mapped_column(
        SAEnum(EstadoTicketEnum, name="estado_ticket_enum", create_type=False),
        nullable=False, default=EstadoTicketEnum.abierto,
    )
    prioridad: Mapped[PrioridadEnum] = mapped_column(
        SAEnum(PrioridadEnum, name="prioridad_enum", create_type=False),
        nullable=False, default=PrioridadEnum.media,
    )
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now(), nullable=False)
    resuelto_en: Mapped[Optional[datetime]] = mapped_column(nullable=True)

    cliente: Mapped["Cliente"] = relationship("Cliente", back_populates="tickets")
    creado_por: Mapped["Usuario"] = relationship("Usuario", foreign_keys=[creado_por_usuario_id], back_populates="tickets_creados")
    asignado_a: Mapped[Optional["Usuario"]] = relationship("Usuario", foreign_keys=[asignado_a_usuario_id], back_populates="tickets_asignados")
    comentarios: Mapped[List["ComentarioTicket"]] = relationship("ComentarioTicket", back_populates="ticket", cascade="all, delete-orphan")


class ComentarioTicket(Base):
    """Nota o respuesta registrada dentro del seguimiento de un ticket."""

    __tablename__ = "comentarios_ticket"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), nullable=False)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    contenido: Mapped[str] = mapped_column(Text, nullable=False)
    es_interno: Mapped[bool] = mapped_column(nullable=False, default=False)
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)

    ticket: Mapped["Ticket"] = relationship("Ticket", back_populates="comentarios")
    usuario: Mapped["Usuario"] = relationship("Usuario", back_populates="comentarios")
