"""Tabla del historial de respaldos de la base de datos PostgreSQL."""

from datetime import datetime
from typing import Optional
from sqlalchemy import String, Integer, BigInteger, Text, ForeignKey, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class RespaldoBaseDatos(Base):
    """Registro de cada respaldo local y en la nube generado para la base de datos."""

    __tablename__ = "respaldos_bd"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre_base: Mapped[str] = mapped_column(String(100), nullable=False)
    origen: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")
    metodo: Mapped[str] = mapped_column(String(30), nullable=False, default="pg_dump")
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="ok")
    archivo: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    tamano_bytes: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    drive_estado: Mapped[str] = mapped_column(String(20), nullable=False, default="omitido")
    drive_destino: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    drive_subido_en: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    drive_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_detalle: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    creado_por_usuario_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
