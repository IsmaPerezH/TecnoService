"""Tablas de routers MikroTik, sus credenciales cifradas y el historial de sus respaldos."""

from datetime import datetime
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import String, Boolean, Integer, Text, ForeignKey, DateTime, CheckConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
from app.core.crypto import EncryptedString

if TYPE_CHECKING:
    from app.models.clientes import Sector


class Router(Base):
    """Router MikroTik administrado por el sistema con su modo de control y corte."""

    __tablename__ = "routers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    descripcion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    host: Mapped[str] = mapped_column(String(255), nullable=False)
    puerto: Mapped[int] = mapped_column(Integer, nullable=False, default=8728)
    puerto_ssh: Mapped[int] = mapped_column(Integer, nullable=False, default=22)
    usuario: Mapped[str] = mapped_column(String(100), nullable=False, default="admin")
    password_enc: Mapped[str] = mapped_column(EncryptedString(255), nullable=False, default="")
    ubicacion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    modelo_hardware: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    modo_control: Mapped[str] = mapped_column(String(30), nullable=False, default="simple_queue", server_default="simple_queue")
    modo_corte: Mapped[str] = mapped_column(String(30), nullable=False, default="address_list", server_default="address_list")
    lista_morosos: Mapped[str] = mapped_column(String(60), nullable=False, default="morosos", server_default="morosos")
    queue_parent_down: Mapped[str] = mapped_column(String(80), nullable=False, default="Download", server_default="Download")
    queue_parent_up: Mapped[str] = mapped_column(String(80), nullable=False, default="Upload", server_default="Upload")
    queue_type_down: Mapped[str] = mapped_column(String(80), nullable=False, default="default-small", server_default="default-small")
    queue_type_up: Mapped[str] = mapped_column(String(80), nullable=False, default="default-small", server_default="default-small")
    interfaz_lan: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    interfaz_wan: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    prefijo_address_list: Mapped[str] = mapped_column(String(40), nullable=False, default="TSEE_PLAN_", server_default="TSEE_PLAN_")
    amarre_arp: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notas: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint("puerto BETWEEN 1 AND 65535", name="chk_routers_puerto"),
        CheckConstraint("puerto_ssh BETWEEN 1 AND 65535", name="chk_routers_puerto_ssh"),
        CheckConstraint(
            "modo_control IN ('simple_queue', 'pppoe', 'pcq_address_list', 'queue_tree_cliente', 'solo_corte')",
            name="chk_routers_modo_control",
        ),
        CheckConstraint(
            "modo_corte IN ('address_list', 'pppoe_disable', 'pppoe_address_list')",
            name="chk_routers_modo_corte",
        ),
    )

    sectores: Mapped[List["Sector"]] = relationship("Sector", back_populates="router")
    respaldos: Mapped[List["RespaldoMikrotik"]] = relationship("RespaldoMikrotik", back_populates="router")


class RespaldoMikrotik(Base):
    """Registro de cada respaldo (.rsc y .backup) descargado de un router MikroTik."""

    __tablename__ = "respaldos_mikrotik"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    router_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("routers.id", ondelete="SET NULL"), nullable=True
    )
    router_nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    router_host: Mapped[str] = mapped_column(String(255), nullable=False)
    origen: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="ok")
    subcarpeta: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    archivo_rsc: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    tamano_rsc_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    archivo_backup: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    tamano_backup_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sha256_rsc: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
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

    router: Mapped[Optional["Router"]] = relationship("Router", back_populates="respaldos")
