"""Tablas de órdenes de servicio, materiales utilizados y equipos instalados a clientes."""

import enum
from datetime import datetime, date
from decimal import Decimal
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import String, Integer, Numeric, Text, Date, ForeignKey, Enum as SAEnum, func
from sqlalchemy.dialects.postgresql import MACADDR
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base

if TYPE_CHECKING:
    from app.models.clientes import Cliente
    from app.models.usuarios import Usuario
    from app.models.inventario import Producto, MovimientoInventario


class TipoOrdenEnum(str, enum.Enum):
    """Tipos de trabajo técnico que puede cubrir una orden de servicio."""

    instalacion = "instalacion"
    cambio_plan = "cambio_plan"
    mantenimiento = "mantenimiento"
    retiro = "retiro"
    reubicacion = "reubicacion"


class EstadoOrdenEnum(str, enum.Enum):
    """Estados del avance de una orden de servicio."""

    pendiente = "pendiente"
    en_proceso = "en_proceso"
    completada = "completada"
    cancelada = "cancelada"


class EstadoEquipoEnum(str, enum.Enum):
    """Situación física actual de un equipo asignado a un cliente."""

    instalado = "instalado"
    danado = "danado"
    perdido = "perdido"
    en_reparacion = "en_reparacion"
    retirado = "retirado"


class OrdenServicio(Base):
    """Orden de trabajo técnico (instalación, mantenimiento o retiro) para un cliente."""

    __tablename__ = "ordenes_servicio"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    folio: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id"), nullable=False)
    tipo: Mapped[TipoOrdenEnum] = mapped_column(
        SAEnum(TipoOrdenEnum, name="tipo_orden_enum", create_type=False), nullable=False
    )
    concepto: Mapped[str] = mapped_column(String(200), nullable=False)
    observaciones: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    costo_mano_obra: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    costo_total: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    meses_incluidos: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    estado: Mapped[EstadoOrdenEnum] = mapped_column(
        SAEnum(EstadoOrdenEnum, name="estado_orden_enum", create_type=False),
        nullable=False, default=EstadoOrdenEnum.pendiente,
    )
    fecha_programada: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    fecha_orden: Mapped[date] = mapped_column(Date, nullable=False, server_default=func.current_date())
    fecha_entrega: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    tecnico_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuarios.id"), nullable=True)
    registrado_por_usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    nombre_firma_cliente: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    nombre_firma_entrega: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)

    cliente: Mapped["Cliente"] = relationship("Cliente", back_populates="ordenes")
    tecnico: Mapped[Optional["Usuario"]] = relationship("Usuario", foreign_keys=[tecnico_id], back_populates="ordenes_tecnico")
    registrado_por: Mapped["Usuario"] = relationship("Usuario", foreign_keys=[registrado_por_usuario_id], back_populates="ordenes_registradas")
    detalles: Mapped[List["DetalleOrdenServicio"]] = relationship("DetalleOrdenServicio", back_populates="orden", cascade="all, delete-orphan")
    movimientos: Mapped[List["MovimientoInventario"]] = relationship("MovimientoInventario", back_populates="orden_servicio")


class DetalleOrdenServicio(Base):
    """Material o equipo consumido dentro de una orden de servicio."""

    __tablename__ = "detalle_orden_servicio"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    orden_servicio_id: Mapped[int] = mapped_column(ForeignKey("ordenes_servicio.id"), nullable=False)
    producto_id: Mapped[Optional[int]] = mapped_column(ForeignKey("productos.id"), nullable=True)
    descripcion: Mapped[str] = mapped_column(String(255), nullable=False)
    cantidad: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=1)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    costo_unitario_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    numero_serie: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    notas: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    orden: Mapped["OrdenServicio"] = relationship("OrdenServicio", back_populates="detalles")
    producto: Mapped[Optional["Producto"]] = relationship("Producto", back_populates="detalles_orden")
    equipo: Mapped[Optional["EquipoCliente"]] = relationship("EquipoCliente", back_populates="detalle_origen", uselist=False)
    movimientos: Mapped[List["MovimientoInventario"]] = relationship("MovimientoInventario", back_populates="detalle_orden")


class EquipoCliente(Base):
    """Equipo con serie o MAC instalado en el domicilio del cliente."""

    __tablename__ = "equipos_cliente"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id"), nullable=False)
    producto_id: Mapped[int] = mapped_column(ForeignKey("productos.id"), nullable=False)
    detalle_orden_id: Mapped[int] = mapped_column(ForeignKey("detalle_orden_servicio.id"), nullable=False, unique=True)
    numero_serie: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, unique=True)
    mac_address: Mapped[Optional[str]] = mapped_column(MACADDR, nullable=True, unique=True)
    estado: Mapped[EstadoEquipoEnum] = mapped_column(
        SAEnum(EstadoEquipoEnum, name="estado_equipo_enum", create_type=False),
        nullable=False, default=EstadoEquipoEnum.instalado,
    )
    fecha_instalacion: Mapped[date] = mapped_column(Date, nullable=False, server_default=func.current_date())
    notas: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    cliente: Mapped["Cliente"] = relationship("Cliente", back_populates="equipos")
    producto: Mapped["Producto"] = relationship("Producto", back_populates="equipos")
    detalle_origen: Mapped["DetalleOrdenServicio"] = relationship("DetalleOrdenServicio", back_populates="equipo")
