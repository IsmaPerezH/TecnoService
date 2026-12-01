"""Esquemas públicos para el portal de clientes y el aviso de corte."""

from decimal import Decimal
from datetime import date, datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict, field_validator
from app.models.tickets import TipoTicketEnum
from app.schemas.tickets import _normalizar_tipo_ticket
from app.config import settings


class PortalConsultaRequest(BaseModel):
    """Datos que envía el cliente para consultar su cuenta en el portal."""

    identificador: str = Field(..., min_length=1, max_length=50)
    password: Optional[str] = Field(None, max_length=100)


class PortalCambiarPasswordRequest(BaseModel):
    """Solicitud para asignar o cambiar la contraseña del portal de clientes."""

    cliente_id: int
    password_actual: Optional[str] = Field(None, max_length=100)
    nueva_password: str = Field(..., min_length=4, max_length=100)


class PortalPagoItem(BaseModel):
    """Pago resumido que se muestra en el historial del cliente."""

    id: int
    folio: str
    monto: Decimal
    fecha_pago: date
    periodo_inicio: date
    periodo_fin: date
    metodo_pago: str
    recibo_url: str

    model_config = ConfigDict(from_attributes=True)


class PortalTicketItem(BaseModel):
    """Ticket de soporte resumido visible para el cliente."""

    id: int
    asunto: str
    tipo: str
    estado: str
    prioridad: str
    creado_en: datetime
    resuelto_en: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class PortalTicketCreate(BaseModel):
    """Datos para que el cliente levante un reporte desde el portal."""

    cliente_id: int
    telefono: Optional[str] = Field(None, max_length=20)
    tipo: TipoTicketEnum = TipoTicketEnum.sin_internet
    asunto: str = Field(..., min_length=4, max_length=150)
    descripcion: str = Field(..., min_length=5, max_length=1000)

    @field_validator("tipo", mode="before")
    @classmethod
    def validar_tipo(cls, v):
        """Convierte alias del tipo de reporte al valor oficial."""
        return _normalizar_tipo_ticket(v)


class PortalDatosBancarios(BaseModel):
    """Datos bancarios de referencia para pagos por transferencia."""

    banco: str = Field(default_factory=lambda: settings.BANCO_NOMBRE)
    titular: str = Field(default_factory=lambda: settings.BANCO_TITULAR)
    clabe: str = Field(default_factory=lambda: settings.BANCO_CLABE)
    cuenta: str = Field(default_factory=lambda: settings.BANCO_CUENTA)
    sucursal: str = Field(default_factory=lambda: settings.BANCO_SUCURSAL)
    instrucciones: str = "Al realizar la transferencia, colocar en el concepto su ID de cliente o nombre completo."


class PortalClienteResumen(BaseModel):
    """Resumen completo de cuenta, pagos y soporte mostrado al cliente."""

    id: int
    nombre_completo: str
    telefono: str
    telefono_alternativo: Optional[str] = None
    direccion: str
    ip_asignada: Optional[str] = None
    sector_nombre: Optional[str] = None
    plan_nombre: Optional[str] = None
    folio_ift: Optional[str] = None
    velocidad_bajada_mbps: Optional[int] = None
    velocidad_subida_mbps: Optional[int] = None
    precio_mensual: Decimal
    fecha_vencimiento: Optional[date] = None
    dia_pago: Optional[int] = None
    modalidad_cobro: str = "mensual"
    dia_ancla: Optional[int] = None
    estado: str
    semaforo: str
    dias_vencido: int = 0
    dias_restantes_gracia: int = 0
    ultimos_pagos: List[PortalPagoItem] = []
    tickets_recientes: List[PortalTicketItem] = []
    datos_bancarios: PortalDatosBancarios = Field(default_factory=PortalDatosBancarios)
    whatsapp_soporte: str = Field(default_factory=lambda: settings.WHATSAPP_SOPORTE)
    tiene_password: bool = False
    portal_token: Optional[str] = None


class PortalAvisoCorteResumen(BaseModel):
    """Información mostrada en la página de aviso de corte por falta de pago."""

    identificado_por_ip: bool
    cliente_id: Optional[int] = None
    nombre_completo: Optional[str] = None
    telefono: Optional[str] = None
    ip_detectada: str
    plan_nombre: Optional[str] = None
    velocidad_bajada_mbps: Optional[int] = None
    precio_mensual: Optional[Decimal] = None
    monto_a_pagar: Optional[Decimal] = None
    fecha_vencimiento: Optional[date] = None
    dias_vencido: int = 0
    esta_suspendido: bool = False
    datos_bancarios: PortalDatosBancarios = Field(default_factory=PortalDatosBancarios)
    whatsapp_soporte: str = Field(default_factory=lambda: settings.WHATSAPP_SOPORTE)
    mensaje_whatsapp: Optional[str] = None
