"""Tablas para el historial de fallas y caídas detectadas en sectores de red."""

from datetime import datetime
from typing import Optional, TYPE_CHECKING
from decimal import Decimal
from sqlalchemy import String, Integer, BigInteger, Numeric, Text, ForeignKey, DateTime, Index, func, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base

if TYPE_CHECKING:
    from app.models.clientes import Sector


class SectorIncidente(Base):
    """Registro de una caída o afectación masiva detectada en un sector."""

    __tablename__ = "sector_incidentes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sector_id: Mapped[int] = mapped_column(ForeignKey("sectores.id", ondelete="CASCADE"), nullable=False)
    estado_falla: Mapped[str] = mapped_column(String(30), nullable=False, default="abierto")
    tipo_falla: Mapped[str] = mapped_column(String(50), nullable=False, default="caida_masiva")
    total_clientes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    clientes_afectados: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    porcentaje_afectacion: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    iniciado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    resuelto_en: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    duracion_minutos: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    notas: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    __table_args__ = (
        CheckConstraint("estado_falla IN ('abierto', 'resuelto', 'falso_positivo')", name="chk_incidente_estado"),
    )

    sector: Mapped["Sector"] = relationship("Sector")


class ConsumoCliente(Base):
    """Muestra periódica del consumo de internet (velocidad y bytes) de un cliente."""

    __tablename__ = "consumo_clientes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    bajada_mbps: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=0)
    subida_mbps: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False, default=0)
    bytes_bajada: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    bytes_subida: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    contador_bajada: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    contador_subida: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)

    __table_args__ = (
        Index("idx_consumo_clientes_cliente_fecha", "cliente_id", "fecha"),
    )
