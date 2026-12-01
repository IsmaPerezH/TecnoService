"""Esquemas para productos, movimientos de inventario, vales y ventas."""

from decimal import Decimal
from datetime import datetime, date
from typing import Optional, List, Union
from pydantic import BaseModel, Field, ConfigDict
from app.models.inventario import CategoriaProdEnum, UnidadMedEnum, TipoMovEnum


class PrecioProductoItem(BaseModel):
    """Precio asignado a un producto según el tipo de cliente."""

    tipo_precio_id: int
    precio: Decimal

    model_config = ConfigDict(from_attributes=True)


class ProductoBase(BaseModel):
    """Campos comunes de un producto del catálogo."""

    nombre: str = Field(..., min_length=2, max_length=150)
    codigo_barras: Optional[str] = Field(None, max_length=100)
    marca: Optional[str] = Field(None, max_length=100)
    modelo: Optional[str] = Field(None, max_length=100)
    descripcion: Optional[str] = None
    categoria: CategoriaProdEnum
    unidad_medida: UnidadMedEnum = UnidadMedEnum.pieza
    es_serializable: bool = False
    stock_minimo: Decimal = Field(default=Decimal("1"), ge=0)
    precio_costo: Decimal = Field(default=Decimal("0"), ge=0)


class ProductoCreate(ProductoBase):
    """Datos para dar de alta un producto con existencia inicial y precios."""

    stock_inicial: Decimal = Field(default=Decimal("0"), ge=0)
    precios: Optional[List[PrecioProductoItem]] = Field(default_factory=list)


class ProductoUpdate(BaseModel):
    """Campos opcionales para editar un producto existente."""

    nombre: Optional[str] = Field(None, min_length=2, max_length=150)
    codigo_barras: Optional[str] = None
    marca: Optional[str] = None
    modelo: Optional[str] = None
    descripcion: Optional[str] = None
    categoria: Optional[CategoriaProdEnum] = None
    unidad_medida: Optional[UnidadMedEnum] = None
    es_serializable: Optional[bool] = None
    stock_minimo: Optional[Decimal] = Field(None, ge=0)
    precio_costo: Optional[Decimal] = Field(None, ge=0)
    activo: Optional[bool] = None
    precios: Optional[List[PrecioProductoItem]] = None


class ProductoRead(ProductoBase):
    """Información de lectura de un producto con existencia actual y alerta de stock."""

    id: int
    stock_actual: Decimal
    activo: bool
    bajo_stock: bool = False
    creado_en: datetime
    precios: List[PrecioProductoItem] = []

    model_config = ConfigDict(from_attributes=True)


class MovimientoCreate(BaseModel):
    """Datos para registrar una entrada, salida o ajuste manual de inventario."""

    producto_id: int
    tipo: TipoMovEnum
    cantidad: Decimal = Field(..., gt=0)
    motivo: Optional[str] = Field(None, min_length=3)


class MovimientoRead(BaseModel):
    """Detalle de un movimiento registrado en el historial de inventario."""

    id: int
    producto_id: int
    tipo: TipoMovEnum
    ubicacion: str = "bodega"
    tecnico_id: Optional[int] = None
    cantidad: Decimal
    stock_antes: Optional[Decimal] = None
    stock_despues: Optional[Decimal] = None
    costo_unitario: Optional[Decimal] = None
    motivo: Optional[str]
    usuario_id: int
    nombre_usuario: Optional[str] = None
    fecha: datetime

    model_config = ConfigDict(from_attributes=True)


class DetalleVentaCreate(BaseModel):
    """Renglón individual de producto dentro de una venta en mostrador."""

    producto_id: int
    cantidad: Decimal = Field(..., gt=0)
    precio_unitario: Decimal = Field(..., ge=0)


class VentaCreate(BaseModel):
    """Datos para registrar una venta en mostrador."""

    cliente_id: Optional[int] = None
    nombre_comprador_snapshot: Optional[str] = Field(None, max_length=150)
    tipo_precio_id: int = 1
    metodo_pago: str = Field(default="efectivo", pattern=r"^(efectivo|transferencia|deposito|tarjeta)$")
    descuento: Decimal = Field(default=Decimal("0"), ge=0)
    notas: Optional[str] = Field(None, max_length=500)
    detalles: List[DetalleVentaCreate] = Field(..., min_length=1)


class VentaCancelarRequest(BaseModel):
    """Motivo opcional al cancelar una venta."""

    motivo: Optional[str] = Field(default=None, max_length=300)


class DetalleVentaRead(BaseModel):
    """Renglón de lectura de una venta registrada."""

    id: int
    venta_id: int
    producto_id: int
    nombre_producto: Optional[str] = None
    cantidad: Decimal
    precio_unitario: Decimal
    costo_unitario_snapshot: Decimal = Decimal("0.00")
    subtotal: Decimal

    model_config = ConfigDict(from_attributes=True)


class VentaRead(BaseModel):
    """Resumen completo de una venta con sus totales, utilidad y renglones."""

    id: int
    cliente_id: Optional[int]
    nombre_cliente: Optional[str] = None
    nombre_comprador_snapshot: Optional[str]
    tipo_precio_id: int
    nombre_tipo_precio: Optional[str] = None
    descuento: Decimal
    total: Decimal
    costo_total_snapshot: Decimal = Decimal("0.00")
    utilidad_bruta: Decimal = Decimal("0.00")
    metodo_pago: str
    estado: str
    fecha_venta: Union[datetime, date]
    creado_en: datetime
    registrado_por_usuario_id: int
    nombre_usuario: Optional[str] = None
    notas: Optional[str]
    detalles: List[DetalleVentaRead] = []

    model_config = ConfigDict(from_attributes=True)


class DetalleValeItemCreate(BaseModel):
    """Producto y cantidad solicitada en un vale de salida."""

    producto_id: int
    cantidad: Decimal = Field(..., gt=0)


class ValeSalidaCreate(BaseModel):
    """Datos para crear un vale de salida de material a un técnico."""

    tecnico_id: int
    motivo: Optional[str] = None
    detalles: List[DetalleValeItemCreate] = Field(..., min_length=1)


class DetalleValeLiquidarItem(BaseModel):
    """Cantidades usadas y devueltas por renglón al cerrar un vale."""

    detalle_id: int
    cantidad_utilizada: Decimal = Field(default=Decimal("0"), ge=0)
    cantidad_devuelta: Decimal = Field(default=Decimal("0"), ge=0)


class ValeLiquidarRequest(BaseModel):
    """Datos para liquidar un vale de salida."""

    notas_liquidacion: Optional[str] = None
    detalles: List[DetalleValeLiquidarItem] = Field(..., min_length=1)


class DetalleValeRead(BaseModel):
    """Renglón de lectura de un vale de salida."""

    id: int
    vale_id: int
    producto_id: int
    nombre_producto: Optional[str] = None
    modelo_producto: Optional[str] = None
    unidad_medida: Optional[str] = None
    cantidad_entregada: Decimal
    cantidad_utilizada: Decimal
    cantidad_devuelta: Decimal

    model_config = ConfigDict(from_attributes=True)


class ValeSalidaRead(BaseModel):
    """Vista completa de un vale de salida y su estado de liquidación."""

    id: int
    folio: str
    tecnico_id: int
    nombre_tecnico: Optional[str] = None
    registrado_por_usuario_id: int
    nombre_registrador: Optional[str] = None
    estado: str
    motivo: Optional[str]
    fecha_salida: datetime
    fecha_liquidacion: Optional[datetime] = None
    notas_liquidacion: Optional[str] = None
    detalles: List[DetalleValeRead] = []

    model_config = ConfigDict(from_attributes=True)


class StockTecnicoItemRead(BaseModel):
    """Existencia de un producto asignado en la camioneta de un técnico."""

    id: int
    tecnico_id: int
    nombre_tecnico: str
    producto_id: int
    nombre_producto: str
    modelo_producto: Optional[str] = None
    categoria: str
    unidad_medida: str
    cantidad: Decimal
    precio_costo: Decimal = Decimal("0")
    valor_estimado: Decimal = Decimal("0")
    actualizado_en: datetime

    model_config = ConfigDict(from_attributes=True)


class TraspasoTecnicoDetalle(BaseModel):
    """Producto y cantidad a traspasar entre bodega y técnico."""

    producto_id: int
    cantidad: Decimal = Field(..., gt=0)


class TraspasoTecnicoRequest(BaseModel):
    """Solicitud para asignar material de bodega a un técnico."""

    tecnico_id: int
    motivo: Optional[str] = Field(None, max_length=300)
    detalles: List[TraspasoTecnicoDetalle] = Field(..., min_length=1)


class DevolucionTecnicoRequest(BaseModel):
    """Solicitud para regresar material del técnico hacia la bodega."""

    tecnico_id: int
    motivo: Optional[str] = Field(None, max_length=300)
    detalles: List[TraspasoTecnicoDetalle] = Field(..., min_length=1)


class AnalizarFotoProductoRequest(BaseModel):
    """Imagen enviada para identificar los datos de un producto automáticamente."""

    imagen_base64: str = Field(..., min_length=50, max_length=6_000_000)
    mime_type: str = Field(default="image/jpeg", pattern=r"^image/(jpeg|jpg|png|webp)$")


class AnalizarFotoProductoResponse(BaseModel):
    """Campos sugeridos de un producto tras analizar su fotografía."""

    nombre: Optional[str] = None
    marca: Optional[str] = None
    modelo: Optional[str] = None
    codigo_barras: Optional[str] = None
    categoria: Optional[CategoriaProdEnum] = None
    unidad_medida: Optional[UnidadMedEnum] = None
    es_serializable: Optional[bool] = None
    descripcion: Optional[str] = None
