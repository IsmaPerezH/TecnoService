"""Esquemas de validación para alta, edición y consulta de clientes."""

from decimal import Decimal
from datetime import date, datetime
from typing import List, Optional, Union
from ipaddress import IPv4Address
from pydantic import BaseModel, Field, ConfigDict, field_validator
from app.models.clientes import EstadoClienteEnum


def _limpiar_vacio(v):
    """Convierte valores vacíos o texto nulo de formulario en None."""
    if not v or str(v).strip() in ("", "null", "undefined"):
        return None
    return v


TIPOS_CONEXION_CLIENTE = (
    "auto",
    "simple_queue",
    "pppoe",
    "pcq_address_list",
    "queue_tree_cliente",
    "solo_corte",
)
_REGEX_TIPO_CONEXION = r"^(auto|simple_queue|pppoe|pcq_address_list|queue_tree_cliente|solo_corte)$"


class _ValidadoresServicioMixin(BaseModel):
    """Reglas compartidas para limpiar y validar los datos de servicio del cliente."""

    @field_validator("nombre_completo", mode="before", check_fields=False)
    @classmethod
    def normalizar_nombre_completo(cls, v):
        """Elimina espacios sobrantes del nombre completo."""
        if isinstance(v, str):
            return v.strip()
        return v

    @field_validator("telefono", "telefono_alternativo", mode="before", check_fields=False)
    @classmethod
    def normalizar_telefonos(cls, v: Optional[str]) -> Optional[str]:
        """Valida al menos 10 dígitos y deja solo números y signo '+'."""
        val = _limpiar_vacio(v)
        if val is None:
            return None
        s = str(val).strip()
        digitos = "".join(ch for ch in s if ch.isdigit())
        if len(digitos) < 10:
            raise ValueError("El teléfono debe contener al menos 10 dígitos numéricos.")
        limpio = "".join(ch for ch in s if ch.isdigit() or ch == "+")
        return limpio or digitos

    @field_validator("ip_asignada", mode="before", check_fields=False)
    @classmethod
    def normalizar_ip(cls, v):
        """Verifica que la IP sea IPv4 válida y no sea una dirección reservada."""
        val = _limpiar_vacio(v)
        if val is None:
            return None
        s = str(val).strip()
        try:
            ip_obj = IPv4Address(s)
        except ValueError as exc:
            raise ValueError(
                f"La dirección IP '{val}' no es una IPv4 válida (ej. 192.168.30.10)."
            ) from exc
        if ip_obj.is_unspecified or ip_obj.is_loopback or ip_obj.is_multicast or str(ip_obj) == "255.255.255.255":
            raise ValueError(
                f"La dirección IP '{ip_obj}' es reservada (loopback, multicast o broadcast) y no puede asignarse a un suscriptor."
            )
        return str(ip_obj)

    @field_validator("fecha_instalacion", "fecha_vencimiento", mode="before", check_fields=False)
    @classmethod
    def normalizar_fechas(cls, v):
        """Convierte fechas vacías en None antes de validar."""
        return _limpiar_vacio(v)

    @field_validator("plan_id", "sector_id", "tipo_precio_pred_id", mode="before", check_fields=False)
    @classmethod
    def normalizar_ids(cls, v):
        """Convierte identificadores vacíos o en cero a None."""
        if not v or str(v).strip() in ("", "0", "null", "undefined"):
            return None
        try:
            return int(v)
        except Exception:
            return None

    @field_validator("modalidad_cobro", check_fields=False)
    @classmethod
    def validar_modalidad(cls, v: Optional[str]) -> Optional[str]:
        """Acepta únicamente modalidad de cobro 'mensual' o 'diario'."""
        if v is not None and v not in ("mensual", "diario"):
            raise ValueError("La modalidad de cobro debe ser 'mensual' o 'diario'.")
        return v

    @field_validator("dias_semana", check_fields=False)
    @classmethod
    def validar_dias_semana(cls, v: Optional[List[int]]) -> Optional[List[int]]:
        """Valida que los días estén entre 1 (lunes) y 7 (domingo), sin duplicados."""
        if v is None:
            return None
        if any(not 1 <= int(d) <= 7 for d in v):
            raise ValueError("Los dias de servicio deben estar entre 1 (lunes) y 7 (domingo).")
        return sorted({int(d) for d in v})

    @field_validator("clasificacion_cliente", mode="before", check_fields=False)
    @classmethod
    def validar_clasificacion_cliente(cls, v) -> Optional[str]:
        """Valida que la clasificación del cliente sea 'bueno', 'regular' o 'malo'."""
        val = _limpiar_vacio(v)
        if val is None:
            return None
        norm = str(val).strip().lower()
        if norm not in ("bueno", "regular", "malo"):
            raise ValueError("La clasificación del cliente debe ser 'bueno', 'regular' o 'malo'.")
        return norm


class ClienteBase(BaseModel):
    """Datos básicos de contacto y ubicación de un cliente."""

    nombre_completo: str = Field(..., min_length=3, max_length=200)
    telefono: str = Field(..., min_length=10, max_length=20)
    telefono_alternativo: Optional[str] = Field(None, max_length=20)
    correo: Optional[str] = Field(None, max_length=150)
    direccion: str = Field(default="Domicilio conocido", min_length=3)
    latitud: Optional[Decimal] = Field(None, ge=-90, le=90)
    longitud: Optional[Decimal] = Field(None, ge=-180, le=180)
    tipo_cliente_id: int
    clasificacion_cliente: Optional[str] = Field(None, max_length=20)

    @field_validator("direccion", mode="before")
    @classmethod
    def normalizar_direccion(cls, v: Optional[str]) -> str:
        """Asigna 'Domicilio conocido' cuando la dirección llega vacía o muy corta."""
        s = str(v or "").strip()
        if not s:
            return "Domicilio conocido"
        if len(s) < 3:
            return f"{s}, Domicilio conocido"
        return s

    @field_validator("correo", mode="before")
    @classmethod
    def normalizar_correo(cls, v: Optional[str]) -> Optional[str]:
        """Limpia espacios y valores vacíos en el correo electrónico."""
        val = _limpiar_vacio(v)
        return str(val).strip() if val is not None else None

    @field_validator("latitud", "longitud", mode="before")
    @classmethod
    def normalizar_coordenadas(cls, v) -> Optional[Decimal]:
        """Convierte coordenadas a Decimal y descarta valores inválidos o vacíos."""
        if v is None:
            return None
        s = str(v).strip()
        if s in ("", "null", "undefined", "NaN"):
            return None
        if "," in s:
            s = s.split(",")[0].strip()
        try:
            return Decimal(s)
        except Exception:
            return None


class ClienteCreate(ClienteBase, _ValidadoresServicioMixin):
    """Datos requeridos y opcionales para registrar un nuevo cliente."""

    titular_id: Optional[int] = None
    etiqueta_servicio: str = Field(default="Domicilio principal", min_length=2, max_length=80)
    ip_asignada: Optional[Union[IPv4Address, str]] = None
    tipo_conexion: str = Field(default="auto", pattern=_REGEX_TIPO_CONEXION)
    pppoe_usuario: Optional[str] = Field(None, max_length=50)
    pppoe_password: Optional[str] = Field(None, max_length=50)
    plan_id: Optional[int] = None
    sector_id: Optional[int] = None
    tipo_precio_pred_id: Optional[int] = None
    dia_pago: Optional[int] = Field(None, ge=1, le=28)
    precio_contratado: Optional[Decimal] = Field(None, ge=0)
    modalidad_cobro: str = "mensual"
    fecha_instalacion: Optional[date] = None
    fecha_vencimiento: Optional[date] = None
    dia_ancla: Optional[int] = Field(None, ge=1, le=31)
    dias_semana: Optional[List[int]] = None
    mes_gratis: Optional[bool] = True
    estado: Optional[EstadoClienteEnum] = None
    router_modelo: Optional[str] = Field(None, max_length=100)
    router_user_default: Optional[str] = Field(None, max_length=50)
    router_pass_default: Optional[str] = Field(None, max_length=100)
    router_user_custom: Optional[str] = Field(None, max_length=50)
    router_pass_custom: Optional[str] = Field(None, max_length=100)
    wifi_ssid: Optional[str] = Field(None, max_length=100)
    wifi_password: Optional[str] = Field(None, max_length=100)
    portal_password: Optional[str] = Field(None, max_length=100)
    antena_modelo: Optional[str] = Field(None, max_length=100)
    antena_ip: Optional[str] = Field(None, max_length=50)
    antena_mac: Optional[str] = Field(None, max_length=50)
    antena_user: Optional[str] = Field(None, max_length=50)
    antena_pass: Optional[str] = Field(None, max_length=100)

    @field_validator("dia_pago")
    @classmethod
    def validar_dia_pago(cls, v: Optional[int]) -> Optional[int]:
        """Restringe el día de pago entre 1 y 28 para evitar desfaces en febrero."""
        if v is not None and not (1 <= v <= 28):
            raise ValueError("El dia de pago debe estar estrictamente entre el 1 y el 28.")
        return v


class ClienteUpdate(_ValidadoresServicioMixin):
    """Campos editables para actualizar los datos de un cliente existente."""

    etiqueta_servicio: Optional[str] = Field(None, min_length=2, max_length=80)
    nombre_completo: Optional[str] = Field(None, min_length=3, max_length=200)
    telefono: Optional[str] = Field(None, min_length=10, max_length=20)
    telefono_alternativo: Optional[str] = Field(None, max_length=20)
    correo: Optional[str] = Field(None, max_length=150)
    direccion: Optional[str] = Field(None, max_length=500)
    latitud: Optional[Decimal] = Field(None, ge=-90, le=90)
    longitud: Optional[Decimal] = Field(None, ge=-180, le=180)
    tipo_cliente_id: Optional[int] = None
    ip_asignada: Optional[Union[IPv4Address, str]] = None
    tipo_conexion: Optional[str] = Field(None, pattern=_REGEX_TIPO_CONEXION)
    pppoe_usuario: Optional[str] = Field(None, max_length=50)
    pppoe_password: Optional[str] = Field(None, max_length=100)
    plan_id: Optional[int] = None
    sector_id: Optional[int] = None
    tipo_precio_pred_id: Optional[int] = None
    dia_pago: Optional[int] = Field(None, ge=1, le=28)
    precio_contratado: Optional[Decimal] = Field(None, ge=0, le=Decimal("99999999.99"))
    estado: Optional[EstadoClienteEnum] = None
    clasificacion_cliente: Optional[str] = Field(None, max_length=20)
    modalidad_cobro: Optional[str] = Field(None, max_length=20)
    fecha_instalacion: Optional[date] = None
    fecha_vencimiento: Optional[date] = None
    dia_ancla: Optional[int] = Field(None, ge=1, le=31)
    dias_semana: Optional[List[int]] = Field(None, max_length=7)
    mes_gratis: Optional[bool] = None
    router_modelo: Optional[str] = Field(None, max_length=100)
    router_user_default: Optional[str] = Field(None, max_length=50)
    router_pass_default: Optional[str] = Field(None, max_length=100)
    router_user_custom: Optional[str] = Field(None, max_length=50)
    router_pass_custom: Optional[str] = Field(None, max_length=100)
    wifi_ssid: Optional[str] = Field(None, max_length=100)
    wifi_password: Optional[str] = Field(None, max_length=100)
    portal_password: Optional[str] = Field(None, max_length=100)
    antena_modelo: Optional[str] = Field(None, max_length=100)
    antena_ip: Optional[str] = Field(None, max_length=50)
    antena_mac: Optional[str] = Field(None, max_length=50)
    antena_user: Optional[str] = Field(None, max_length=50)
    antena_pass: Optional[str] = Field(None, max_length=100)


class ClienteRead(ClienteBase):
    """Vista completa de un cliente con su estado, equipos y semáforo."""

    id: int
    titular_id: Optional[int] = None
    etiqueta_servicio: str = "Domicilio principal"
    ip_asignada: Optional[Union[IPv4Address, str]] = None
    tipo_conexion: str = "auto"
    pppoe_usuario: Optional[str] = None
    plan_id: Optional[int] = None
    sector_id: Optional[int] = None
    tipo_precio_pred_id: Optional[int] = None
    dia_pago: Optional[int] = None
    precio_contratado: Optional[Decimal] = None
    modalidad_cobro: str = "mensual"
    fecha_instalacion: Optional[date] = None
    dia_ancla: Optional[int] = None
    dias_semana: Optional[List[int]] = None
    mes_gratis: bool = False
    periodo_gratis_fin: Optional[date] = None
    fuera_de_horario: bool = False
    estado: EstadoClienteEnum
    fecha_registro: date
    fecha_vencimiento: Optional[date] = None
    ultimo_pago_fecha: Optional[date] = None
    router_modelo: Optional[str] = None
    router_user_default: Optional[str] = None
    router_pass_default: Optional[str] = None
    router_user_custom: Optional[str] = None
    router_pass_custom: Optional[str] = None
    wifi_ssid: Optional[str] = None
    wifi_password: Optional[str] = None
    portal_password: Optional[str] = None
    tiene_portal_password: bool = False
    antena_modelo: Optional[str] = None
    antena_ip: Optional[str] = None
    antena_mac: Optional[str] = None
    antena_user: Optional[str] = None
    antena_pass: Optional[str] = None
    semaforo: str
    creado_en: datetime

    model_config = ConfigDict(from_attributes=True)


class ClientePaginadoRead(BaseModel):
    """Respuesta paginada del listado de clientes."""

    items: List[ClienteRead]
    total: int
    pagina: int
    por_pagina: int
    total_paginas: int


class ClienteMapaItem(BaseModel):
    """Datos mínimos de un cliente para ubicarlo en el mapa."""

    id: int
    nombre_completo: str
    telefono: Optional[str] = None
    ip_asignada: Optional[Union[IPv4Address, str]] = None
    latitud: Decimal
    longitud: Decimal
    estado: EstadoClienteEnum
    semaforo: str
    tipo_cliente_id: int
    sector_id: Optional[int] = None


class HistorialEstadoClienteRead(BaseModel):
    """Registro histórico de cambios de estado, plan o precio de un cliente."""

    id: int
    cliente_id: int
    estado_anterior: Optional[EstadoClienteEnum] = None
    estado_nuevo: EstadoClienteEnum
    plan_anterior_id: Optional[int] = None
    plan_nuevo_id: Optional[int] = None
    nombre_plan_anterior: Optional[str] = None
    nombre_plan_nuevo: Optional[str] = None
    precio_anterior: Optional[Decimal] = None
    precio_nuevo: Optional[Decimal] = None
    sector_id: Optional[int] = None
    tipo_evento: str
    origen: str
    usuario_id: Optional[int] = None
    nombre_usuario: Optional[str] = None
    motivo: Optional[str] = None
    fecha: datetime

    model_config = ConfigDict(from_attributes=True)


class NuevoServicioTitularCreate(_ValidadoresServicioMixin):
    """Datos para agregar un servicio adicional al mismo titular."""

    etiqueta_servicio: str = Field(..., min_length=2, max_length=80)
    direccion: str = Field(..., min_length=3, max_length=500)
    latitud: Optional[Decimal] = Field(None, ge=-90, le=90)
    longitud: Optional[Decimal] = Field(None, ge=-180, le=180)
    tipo_cliente_id: int = 1
    plan_id: int
    sector_id: Optional[int] = None
    precio_contratado: Optional[Decimal] = Field(None, ge=0)
    ip_asignada: Optional[Union[IPv4Address, str]] = None
    tipo_conexion: str = Field(default="auto", pattern=_REGEX_TIPO_CONEXION)
    pppoe_usuario: Optional[str] = Field(None, max_length=50)
    pppoe_password: Optional[str] = Field(None, max_length=100)
    modalidad_cobro: str = "mensual"
    fecha_instalacion: Optional[date] = None
    mes_gratis: bool = True


class ServicioVinculadoItem(BaseModel):
    """Resumen de un servicio asociado a un titular."""

    id: int
    etiqueta_servicio: str
    direccion: str
    ip_asignada: Optional[str] = None
    pppoe_usuario: Optional[str] = None
    plan_id: Optional[int] = None
    plan_nombre: Optional[str] = None
    sector_id: Optional[int] = None
    sector_nombre: Optional[str] = None
    precio_efectivo: Decimal = Decimal("0.00")
    fecha_vencimiento: Optional[date] = None
    estado: EstadoClienteEnum
    semaforo: str
    es_actual: bool = False


class TitularServiciosResumenRead(BaseModel):
    """Resumen consolidado del titular y todos sus servicios vinculados."""

    titular_id: int
    nombre_completo: str
    telefono: str
    correo: Optional[str] = None
    rfc: Optional[str] = None
    total_servicios: int
    servicios_activos: int
    mensualidad_acumulada: Decimal = Decimal("0.00")
    servicios: List[ServicioVinculadoItem] = []
