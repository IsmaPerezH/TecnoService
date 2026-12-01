"""Esquemas para crear y consultar órdenes de instalación y servicio."""

from decimal import Decimal
from datetime import date, datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict
from app.models.ordenes import TipoOrdenEnum, EstadoOrdenEnum, EstadoEquipoEnum


class DetalleOrdenCreate(BaseModel):
    """Material o concepto incluido al crear una orden de servicio."""

    producto_id: Optional[int] = None
    descripcion: str = Field(..., min_length=3)
    cantidad: Decimal = Field(default=Decimal("1"), gt=0)
    precio_unitario: Decimal = Field(default=Decimal("0"), ge=0)
    numero_serie: Optional[str] = None
    mac_address: Optional[str] = None
    notas: Optional[str] = None


class DetalleOrdenRead(BaseModel):
    """Renglón de lectura de una orden de servicio."""

    id: int
    producto_id: Optional[int]
    descripcion: str
    cantidad: Decimal
    precio_unitario: Decimal
    costo_unitario_snapshot: Decimal = Decimal("0.00")
    subtotal: Decimal
    numero_serie: Optional[str]
    notas: Optional[str]

    model_config = ConfigDict(from_attributes=True)


class EquipoClienteRead(BaseModel):
    """Equipo instalado y asignado a un cliente."""

    id: int
    cliente_id: int
    producto_id: int
    numero_serie: Optional[str]
    mac_address: Optional[str]
    estado: EstadoEquipoEnum
    fecha_instalacion: date
    nombre_producto: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class OrdenServicioCreate(BaseModel):
    """Datos para registrar una orden de servicio o instalación."""

    cliente_id: int
    tipo: TipoOrdenEnum = TipoOrdenEnum.instalacion
    concepto: str = Field(..., min_length=5)
    observaciones: Optional[str] = None
    costo_mano_obra: Decimal = Field(default=Decimal("0"), ge=0)
    meses_incluidos: Optional[str] = None
    fecha_programada: Optional[date] = None
    tecnico_id: Optional[int] = None
    nombre_firma_cliente: Optional[str] = None
    origen_material: str = Field(default="auto", pattern=r"^(auto|camioneta|bodega)$")
    detalles: List[DetalleOrdenCreate] = Field(default_factory=list)


class InstalacionWizardCreate(BaseModel):
    """Datos completos del asistente guiado para instalar un servicio nuevo."""

    cliente_id: int
    tecnico_id: Optional[int] = None
    fecha_programada: Optional[date] = None
    costo_mano_obra: Decimal = Field(default=Decimal("0.00"), ge=0)
    concepto: Optional[str] = "Instalación de Servicio de Internet Nuevo"
    observaciones: Optional[str] = None
    plan_id: Optional[int] = None

    antena_producto_id: Optional[int] = None
    antena_modelo_manual: Optional[str] = Field(None, max_length=100)
    antena_serie: Optional[str] = None
    antena_mac: Optional[str] = None
    antena_ip: Optional[str] = Field(None, max_length=50)
    antena_user: Optional[str] = Field(None, max_length=50)
    antena_pass: Optional[str] = Field(None, max_length=255)

    router_producto_id: Optional[int] = None
    router_modelo_manual: Optional[str] = Field(None, max_length=100)
    router_serie: Optional[str] = None
    router_mac: Optional[str] = None
    router_user_custom: Optional[str] = Field(None, max_length=50)
    router_pass_custom: Optional[str] = Field(None, max_length=255)

    wifi_ssid: Optional[str] = Field(None, max_length=100)
    wifi_password: Optional[str] = Field(None, max_length=255)
    latitud: Optional[Decimal] = Field(None, ge=-90, le=90)
    longitud: Optional[Decimal] = Field(None, ge=-180, le=180)

    cable_producto_id: Optional[int] = None
    cable_metros: Optional[Decimal] = Field(None, ge=0)
    conectores_producto_id: Optional[int] = None
    conectores_cant: Optional[Decimal] = Field(None, ge=0)

    ip_asignada: Optional[str] = None
    sector_id: Optional[int] = None
    tipo_conexion: Optional[str] = Field(
        None,
        pattern=r"^(auto|simple_queue|pppoe|pcq_address_list|queue_tree_cliente|solo_corte)$",
    )
    pppoe_usuario: Optional[str] = None
    pppoe_password: Optional[str] = None
    origen_material: str = Field(default="auto", pattern=r"^(auto|camioneta|bodega|sin_stock)$")


class OrdenServicioRead(BaseModel):
    """Vista completa de una orden de servicio con datos del cliente y técnico."""

    id: int
    folio: str
    cliente_id: int
    tipo: TipoOrdenEnum
    concepto: str
    observaciones: Optional[str]
    costo_mano_obra: Decimal
    costo_total: Decimal
    costo_materiales_snapshot: Decimal = Decimal("0.00")
    meses_incluidos: Optional[str]
    estado: EstadoOrdenEnum
    fecha_orden: date
    fecha_programada: Optional[date]
    fecha_entrega: Optional[date]
    tecnico_id: Optional[int]
    registrado_por_usuario_id: int
    detalles: List[DetalleOrdenRead] = []
    creado_en: datetime

    nombre_cliente: Optional[str] = None
    telefono_cliente: Optional[str] = None
    direccion_cliente: Optional[str] = None
    ip_cliente: Optional[str] = None
    nombre_tecnico: Optional[str] = None
    nombre_plan: Optional[str] = None
    precio_plan: Optional[Decimal] = None
    dia_pago: Optional[int] = None
    fecha_vencimiento: Optional[date] = None
    tecnologia_plan: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
