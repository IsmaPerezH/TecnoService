"""Tabla de prórrogas temporales de pago otorgadas a clientes."""

from datetime import datetime
from typing import Optional, TYPE_CHECKING
import enum
from sqlalchemy import String, Integer, Text, ForeignKey, DateTime, CheckConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base

if TYPE_CHECKING:
    from app.models.clientes import Cliente
    from app.models.usuarios import Usuario


class EstadoPromesaEnum(str, enum.Enum):
    """Estados posibles de una promesa de pago."""

    activa = "activa"
    cumplida = "cumplida"
    vencida = "vencida"
    cancelada = "cancelada"


class PromesaPago(Base):
    """Prórroga temporal que mantiene activo el servicio mientras el cliente realiza su pago."""

    __tablename__ = "promesas_pago"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False)
    horas_prorroga: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    fecha_solicitud: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    fecha_limite: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default=EstadoPromesaEnum.activa.value)
    otorgado_por_usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)
    notas: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint("horas_prorroga IN (24, 48, 72)", name="chk_promesas_horas"),
        CheckConstraint("estado IN ('activa', 'cumplida', 'vencida', 'cancelada')", name="chk_promesas_estado"),
    )

    cliente: Mapped["Cliente"] = relationship("Cliente", back_populates="promesas")
    otorgado_por: Mapped[Optional["Usuario"]] = relationship("Usuario")
