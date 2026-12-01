"""Esquemas para registro, consulta y cancelación de pagos de internet."""

from decimal import Decimal
from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict
from app.models.clientes import MetodoPagoEnum, EstadoPagoEnum


class PagoBase(BaseModel):
    """Campos base de un pago de servicio."""

    cliente_id: int
    monto: Decimal = Field(..., gt=0)
    metodo_pago: MetodoPagoEnum = MetodoPagoEnum.efectivo
    referencia_bancaria: Optional[str] = Field(None, max_length=100)
    notas: Optional[str] = None


class PagoCreate(PagoBase):
    """Datos para registrar un nuevo pago y los meses que cubre."""

    meses: Optional[int] = Field(default=1, ge=1, le=24)


class PagoCancelarRequest(BaseModel):
    """Motivo opcional al cancelar un pago existente."""

    motivo: Optional[str] = Field(default=None, max_length=300)


class PagoRead(PagoBase):
    """Detalle completo de un pago registrado."""

    id: int
    folio: str
    precio_aplicado: Decimal
    plan_id_snapshot: int
    fecha_pago: date
    periodo_inicio: date
    periodo_fin: date
    dias_cubiertos: Optional[int] = None
    estado: EstadoPagoEnum
    registrado_por_usuario_id: int
    recibo_pdf_ruta: Optional[str] = None
    creado_en: datetime
    cliente_nombre: Optional[str] = None
    cliente_telefono: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
