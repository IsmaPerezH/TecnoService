"""Tablas de productos, movimientos de bodega, vales de salida, stock móvil y ventas."""

import enum
from datetime import datetime, date
from decimal import Decimal
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import (
    String, Integer, BigInteger, Numeric, Text, Date, DateTime, Boolean, ForeignKey,
    Enum as SAEnum, UniqueConstraint, CheckConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
from app.models.clientes import MetodoPagoEnum

if TYPE_CHECKING:
    from app.models.clientes import Cliente, TipoPrecio
    from app.models.usuarios import Usuario
    from app.models.ordenes import OrdenServicio, DetalleOrdenServicio, EquipoCliente


class CategoriaProdEnum(str, enum.Enum):
    """Categorías disponibles para clasificar los productos del inventario."""

    antena = "antena"
    router = "router"
    switch = "switch"
    cable = "cable"
    conector = "conector"
    fuente = "fuente"
    accesorio = "accesorio"
    papeleria = "papeleria"
    computo = "computo"
    otro = "otro"


class UnidadMedEnum(str, enum.Enum):
    """Unidad en la que se cuenta o descuenta un producto."""

    pieza = "pieza"
    metro = "metro"
    rollo = "rollo"
    caja = "caja"


class TipoMovEnum(str, enum.Enum):
    """Tipos de movimiento que aumentan o descuentan existencias."""

    entrada = "entrada"
    salida_venta = "salida_venta"
    salida_instalacion = "salida_instalacion"
    devolucion = "devolucion"
    ajuste_entrada = "ajuste_entrada"
    ajuste_salida = "ajuste_salida"


class EstadoVentaEnum(str, enum.Enum):
    """Indica si una venta sigue activa o fue cancelada."""

    activa = "activa"
    cancelada = "cancelada"


class EstadoValeEnum(str, enum.Enum):
    """Estados posibles de un vale de salida de material a campo."""

    pendiente = "pendiente"
    liquidado = "liquidado"
    cancelado = "cancelado"


class Producto(Base):
    """Artículo o equipo del catálogo de inventario y mostrador."""

    __tablename__ = "productos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    codigo_barras: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    direccion_mac: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    marca: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    modelo: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    descripcion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    categoria: Mapped[CategoriaProdEnum] = mapped_column(
        SAEnum(CategoriaProdEnum, name="categoria_prod_enum", create_type=False), nullable=False
    )
    unidad_medida: Mapped[UnidadMedEnum] = mapped_column(
        SAEnum(UnidadMedEnum, name="unidad_med_enum", create_type=False),
        nullable=False, default=UnidadMedEnum.pieza,
    )
    es_serializable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    stock_actual: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    stock_minimo: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    precio_costo: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)

    precios: Mapped[List["PrecioProducto"]] = relationship("PrecioProducto", back_populates="producto", cascade="all, delete-orphan")
    detalles_venta: Mapped[List["DetalleVenta"]] = relationship("DetalleVenta", back_populates="producto")
    detalles_orden: Mapped[List["DetalleOrdenServicio"]] = relationship("DetalleOrdenServicio", back_populates="producto")
    equipos: Mapped[List["EquipoCliente"]] = relationship("EquipoCliente", back_populates="producto")
    movimientos: Mapped[List["MovimientoInventario"]] = relationship("MovimientoInventario", back_populates="producto")


class PrecioProducto(Base):
    """Precio asignado a un producto para cada lista de precios."""

    __tablename__ = "precios_producto"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    producto_id: Mapped[int] = mapped_column(ForeignKey("productos.id"), nullable=False)
    tipo_precio_id: Mapped[int] = mapped_column(ForeignKey("tipos_precio.id"), nullable=False)
    precio: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)

    producto: Mapped["Producto"] = relationship("Producto", back_populates="precios")
    tipo_precio: Mapped["TipoPrecio"] = relationship("TipoPrecio")


class Venta(Base):
    """Venta de productos realizada en mostrador o asignada a un cliente."""

    __tablename__ = "ventas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cliente_id: Mapped[Optional[int]] = mapped_column(ForeignKey("clientes.id"), nullable=True)
    nombre_comprador_snapshot: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    tipo_precio_id: Mapped[int] = mapped_column(ForeignKey("tipos_precio.id"), nullable=False)
    descuento: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    metodo_pago: Mapped[MetodoPagoEnum] = mapped_column(
        SAEnum(MetodoPagoEnum, name="metodo_pago_enum", create_type=False),
        nullable=False, default=MetodoPagoEnum.efectivo,
    )
    estado: Mapped[EstadoVentaEnum] = mapped_column(
        SAEnum(EstadoVentaEnum, name="estado_venta_enum", create_type=False),
        nullable=False, default=EstadoVentaEnum.activa,
    )
    fecha_venta: Mapped[date] = mapped_column(Date, nullable=False, server_default=func.current_date())
    registrado_por_usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    notas: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)

    cliente: Mapped[Optional["Cliente"]] = relationship("Cliente", back_populates="ventas")
    tipo_precio: Mapped["TipoPrecio"] = relationship("TipoPrecio", back_populates="ventas")
    registrado_por: Mapped["Usuario"] = relationship("Usuario", back_populates="ventas_registradas")
    detalles: Mapped[List["DetalleVenta"]] = relationship("DetalleVenta", back_populates="venta", cascade="all, delete-orphan")
    movimientos: Mapped[List["MovimientoInventario"]] = relationship("MovimientoInventario", back_populates="venta")


class DetalleVenta(Base):
    """Renglón con cada producto, cantidad y precio incluido en una venta."""

    __tablename__ = "detalle_venta"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    venta_id: Mapped[int] = mapped_column(ForeignKey("ventas.id"), nullable=False)
    producto_id: Mapped[int] = mapped_column(ForeignKey("productos.id"), nullable=False)
    cantidad: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    costo_unitario_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, default=Decimal("0.00"), server_default="0.00"
    )
    descuento: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)

    venta: Mapped["Venta"] = relationship("Venta", back_populates="detalles")
    producto: Mapped["Producto"] = relationship("Producto", back_populates="detalles_venta")
    movimientos: Mapped[List["MovimientoInventario"]] = relationship("MovimientoInventario", back_populates="detalle_venta")


class MovimientoInventario(Base):
    """Registro de cada entrada, salida o ajuste de inventario en bodega o camioneta."""

    __tablename__ = "movimientos_inventario"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    producto_id: Mapped[int] = mapped_column(ForeignKey("productos.id"), nullable=False)
    tipo: Mapped[TipoMovEnum] = mapped_column(SAEnum(TipoMovEnum, name="tipo_mov_enum", create_type=False), nullable=False)
    ubicacion: Mapped[str] = mapped_column(String(20), nullable=False, default="bodega", server_default="bodega")
    tecnico_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)
    cantidad: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    stock_antes: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    stock_despues: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    costo_unitario: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    motivo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    venta_id: Mapped[Optional[int]] = mapped_column(ForeignKey("ventas.id"), nullable=True)
    detalle_venta_id: Mapped[Optional[int]] = mapped_column(ForeignKey("detalle_venta.id"), nullable=True)
    orden_servicio_id: Mapped[Optional[int]] = mapped_column(ForeignKey("ordenes_servicio.id"), nullable=True)
    detalle_orden_id: Mapped[Optional[int]] = mapped_column(ForeignKey("detalle_orden_servicio.id"), nullable=True)
    vale_id: Mapped[Optional[int]] = mapped_column(ForeignKey("vales_salida_campo.id", ondelete="SET NULL"), nullable=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    fecha: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)

    __table_args__ = (
        CheckConstraint("ubicacion IN ('bodega', 'camioneta', 'vale_campo')", name="chk_mov_ubicacion"),
    )

    producto: Mapped["Producto"] = relationship("Producto", back_populates="movimientos")
    venta: Mapped[Optional["Venta"]] = relationship("Venta", back_populates="movimientos")
    detalle_venta: Mapped[Optional["DetalleVenta"]] = relationship("DetalleVenta", back_populates="movimientos")
    orden_servicio: Mapped[Optional["OrdenServicio"]] = relationship("OrdenServicio", back_populates="movimientos")
    detalle_orden: Mapped[Optional["DetalleOrdenServicio"]] = relationship("DetalleOrdenServicio", back_populates="movimientos")
    usuario: Mapped["Usuario"] = relationship("Usuario", foreign_keys=[usuario_id], back_populates="movimientos")
    tecnico: Mapped[Optional["Usuario"]] = relationship("Usuario", foreign_keys=[tecnico_id])


class ValeSalidaCampo(Base):
    """Vale de entrega temporal de materiales a un técnico para trabajos en campo."""

    __tablename__ = "vales_salida_campo"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    folio: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    tecnico_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    registrado_por_usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    estado: Mapped[EstadoValeEnum] = mapped_column(String(50), nullable=False, default=EstadoValeEnum.pendiente)
    motivo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    fecha_salida: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    fecha_liquidacion: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    notas_liquidacion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint("estado IN ('pendiente', 'liquidado', 'cancelado')", name="chk_vales_estado"),
    )

    tecnico: Mapped["Usuario"] = relationship("Usuario", foreign_keys=[tecnico_id])
    registrado_por: Mapped["Usuario"] = relationship("Usuario", foreign_keys=[registrado_por_usuario_id])
    detalles: Mapped[List["DetalleValeSalida"]] = relationship("DetalleValeSalida", back_populates="vale", cascade="all, delete-orphan")


class DetalleValeSalida(Base):
    """Detalle de cantidades entregadas, usadas y devueltas de cada producto en un vale."""

    __tablename__ = "detalle_vales_salida"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    vale_id: Mapped[int] = mapped_column(ForeignKey("vales_salida_campo.id"), nullable=False)
    producto_id: Mapped[int] = mapped_column(ForeignKey("productos.id"), nullable=False)
    cantidad_entregada: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    cantidad_utilizada: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    cantidad_devuelta: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)

    __table_args__ = (
        CheckConstraint(
            "cantidad_entregada > 0 AND cantidad_utilizada >= 0 AND cantidad_devuelta >= 0 "
            "AND (cantidad_utilizada + cantidad_devuelta) <= cantidad_entregada",
            name="chk_det_vales_cantidades",
        ),
    )

    vale: Mapped["ValeSalidaCampo"] = relationship("ValeSalidaCampo", back_populates="detalles")
    producto: Mapped["Producto"] = relationship("Producto")


class StockTecnico(Base):
    """Existencias permanentes asignadas a la camioneta/unidad de un técnico (Bodega Móvil)."""
    __tablename__ = "stock_tecnicos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tecnico_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    producto_id: Mapped[int] = mapped_column(ForeignKey("productos.id"), nullable=False)
    cantidad: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=Decimal("0"))
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("tecnico_id", "producto_id", name="uq_stock_tecnico_producto"),
        CheckConstraint("cantidad >= 0", name="chk_stock_tecnico_no_negativo"),
    )

    tecnico: Mapped["Usuario"] = relationship("Usuario", foreign_keys=[tecnico_id])
    producto: Mapped["Producto"] = relationship("Producto")
