import enum
from datetime import datetime, date, timezone
from decimal import Decimal
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import (
    String, Boolean, Integer, SmallInteger,
    Numeric, Text, Date, ForeignKey,
    Enum as SAEnum, func,
)
from sqlalchemy.dialects.postgresql import JSONB, INET
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
from app.core.crypto import EncryptedString

if TYPE_CHECKING:
    from app.models.usuarios import Usuario
    from app.models.ordenes import OrdenServicio, EquipoCliente
    from app.models.inventario import Venta
    from app.models.tickets import Ticket
    from app.models.routers import Router
    from app.models.promesas import PromesaPago


class TecnologiaEnum(str, enum.Enum):
    inalambrico = "inalambrico"
    fibra_optica = "fibra_optica"


class EstadoClienteEnum(str, enum.Enum):
    activo = "activo"
    suspendido = "suspendido"
    pendiente = "pendiente"
    cancelado = "cancelado"


class MetodoPagoEnum(str, enum.Enum):
    efectivo = "efectivo"
    transferencia = "transferencia"
    deposito = "deposito"
    tarjeta = "tarjeta"


class EstadoPagoEnum(str, enum.Enum):
    activo = "activo"
    cancelado = "cancelado"


class TipoNotifEnum(str, enum.Enum):
    recordatorio_7d = "recordatorio_7d"
    recordatorio_3d = "recordatorio_3d"
    recordatorio_1d = "recordatorio_1d"
    vencimiento = "vencimiento"
    suspension = "suspension"
    pago = "pago"
    reactivacion = "reactivacion"


class CanalNotifEnum(str, enum.Enum):
    whatsapp = "whatsapp"
    sms = "sms"
    email = "email"


class EstadoNotifEnum(str, enum.Enum):
    pendiente = "pendiente"
    enviada = "enviada"
    fallida = "fallida"


class TipoCliente(Base):
    __tablename__ = "tipos_cliente"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    codigo: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    descripcion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    campos_requeridos: Mapped[list] = mapped_column(JSONB, nullable=False, default=[])
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    clientes: Mapped[List["Cliente"]] = relationship("Cliente", back_populates="tipo_cliente")


class Sector(Base):
    __tablename__ = "sectores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    descripcion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ubicacion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    latitud: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 8), nullable=True)
    longitud: Mapped[Optional[Decimal]] = mapped_column(Numeric(11, 8), nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    router_id: Mapped[Optional[int]] = mapped_column(ForeignKey("routers.id", ondelete="SET NULL"), nullable=True)
    ip_antena: Mapped[Optional[str]] = mapped_column(INET, nullable=True)
    umbral_caida_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=70)

    tipo_antena: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, default="repetidor")
    usuario: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    password: Mapped[Optional[str]] = mapped_column(EncryptedString(255), nullable=True)
    ssid: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    canal: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    frecuencia: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    clave_precompartida: Mapped[Optional[str]] = mapped_column(EncryptedString(255), nullable=True)
    mac: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    pais: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, default="México")

    clientes: Mapped[List["Cliente"]] = relationship("Cliente", back_populates="sector")
    router: Mapped[Optional["Router"]] = relationship("Router", back_populates="sectores")


class Plan(Base):
    __tablename__ = "planes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    descripcion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tecnologia: Mapped[TecnologiaEnum] = mapped_column(
        SAEnum(TecnologiaEnum, name="tecnologia_enum", create_type=False), nullable=False
    )
    velocidad_bajada_mbps: Mapped[int] = mapped_column(Integer, nullable=False)
    velocidad_subida_mbps: Mapped[int] = mapped_column(Integer, nullable=False)
    limit_at_bajada_mbps: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    limit_at_subida_mbps: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    burst_limit_bajada_mbps: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    burst_limit_subida_mbps: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    burst_threshold_mbps: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    burst_time_segundos: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    prioridad: Mapped[int] = mapped_column(Integer, nullable=False, default=8)
    precio: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)

    clientes: Mapped[List["Cliente"]] = relationship("Cliente", back_populates="plan")
    pagos: Mapped[List["Pago"]] = relationship("Pago", back_populates="plan_snapshot")


class TipoPrecio(Base):
    __tablename__ = "tipos_precio"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    descripcion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    orden: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    clientes: Mapped[List["Cliente"]] = relationship("Cliente", back_populates="tipo_precio_pred")
    ventas: Mapped[List["Venta"]] = relationship("Venta", back_populates="tipo_precio")


class Cliente(Base):
    __tablename__ = "clientes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tipo_cliente_id: Mapped[int] = mapped_column(ForeignKey("tipos_cliente.id"), nullable=False)
    nombre_completo: Mapped[str] = mapped_column(String(200), nullable=False)
    telefono: Mapped[str] = mapped_column(String(20), nullable=False)
    telefono_alternativo: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    correo: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    direccion: Mapped[str] = mapped_column(Text, nullable=False)
    latitud: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 8), nullable=True)
    longitud: Mapped[Optional[Decimal]] = mapped_column(Numeric(11, 8), nullable=True)
    ip_asignada: Mapped[Optional[str]] = mapped_column(INET, nullable=True)
    tipo_conexion: Mapped[str] = mapped_column(String(30), nullable=False, default="auto")
    pppoe_usuario: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, unique=True)
    pppoe_password: Mapped[Optional[str]] = mapped_column(EncryptedString(255), nullable=True)
    plan_id: Mapped[Optional[int]] = mapped_column(ForeignKey("planes.id"), nullable=True)
    precio_contratado: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    sector_id: Mapped[Optional[int]] = mapped_column(ForeignKey("sectores.id"), nullable=True)
    tipo_precio_pred_id: Mapped[Optional[int]] = mapped_column(ForeignKey("tipos_precio.id"), nullable=True)
    usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuarios.id"), nullable=True, unique=True)
    estado: Mapped[EstadoClienteEnum] = mapped_column(
        SAEnum(EstadoClienteEnum, name="estado_cliente_enum", create_type=False),
        nullable=False, default=EstadoClienteEnum.pendiente,
    )
    fecha_registro: Mapped[date] = mapped_column(Date, nullable=False, server_default=func.current_date())
    fecha_vencimiento: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    dia_pago: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    modalidad_cobro: Mapped[str] = mapped_column(String(20), nullable=False, default="mensual", server_default="mensual")
    fecha_instalacion: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    dia_ancla: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    dias_semana: Mapped[Optional[list]] = mapped_column(JSONB, nullable=True)
    mes_gratis: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    periodo_gratis_fin: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    fuera_de_horario: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    clasificacion_cliente: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    ultimo_pago_fecha: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Credenciales de equipos y portal (cifradas con Fernet)
    router_modelo: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    router_user_default: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    router_pass_default: Mapped[Optional[str]] = mapped_column(EncryptedString(255), nullable=True)
    router_user_custom: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    router_pass_custom: Mapped[Optional[str]] = mapped_column(EncryptedString(255), nullable=True)
    wifi_ssid: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    wifi_password: Mapped[Optional[str]] = mapped_column(EncryptedString(255), nullable=True)
    portal_password: Mapped[Optional[str]] = mapped_column(EncryptedString(255), nullable=True)
    antena_modelo: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    antena_ip: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    antena_mac: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    antena_user: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    antena_pass: Mapped[Optional[str]] = mapped_column(EncryptedString(255), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now(), nullable=False)

    tipo_cliente: Mapped["TipoCliente"] = relationship("TipoCliente", back_populates="clientes")
    plan: Mapped[Optional["Plan"]] = relationship("Plan", back_populates="clientes")
    sector: Mapped[Optional["Sector"]] = relationship("Sector", back_populates="clientes")
    tipo_precio_pred: Mapped[Optional["TipoPrecio"]] = relationship("TipoPrecio", back_populates="clientes")
    usuario_portal: Mapped[Optional["Usuario"]] = relationship("Usuario", back_populates="cliente_portal")
    pagos: Mapped[List["Pago"]] = relationship("Pago", back_populates="cliente")
    notificaciones: Mapped[List["Notificacion"]] = relationship("Notificacion", back_populates="cliente")
    ordenes: Mapped[List["OrdenServicio"]] = relationship("OrdenServicio", back_populates="cliente")
    equipos: Mapped[List["EquipoCliente"]] = relationship("EquipoCliente", back_populates="cliente")
    ventas: Mapped[List["Venta"]] = relationship("Venta", back_populates="cliente")
    tickets: Mapped[List["Ticket"]] = relationship("Ticket", back_populates="cliente")
    promesas: Mapped[List["PromesaPago"]] = relationship("PromesaPago", back_populates="cliente")

    @property
    def semaforo(self) -> str:
        from app.config import settings
        hoy = date.today()
        if self.estado in (EstadoClienteEnum.cancelado, EstadoClienteEnum.pendiente):
            return "sin_servicio"
        if self.estado == EstadoClienteEnum.suspendido:
            return "rojo"
        if self.fecha_vencimiento is None:
            return "sin_servicio"
        if hoy <= self.fecha_vencimiento:
            return "verde"
        if getattr(self, "_tiene_promesa_activa", False):
            return "ambar"
        promesas_cargadas = self.__dict__.get("promesas")
        if promesas_cargadas:
            ahora_utc = datetime.now(timezone.utc)
            for prom in promesas_cargadas:
                if getattr(prom, "estado", None) == "activa":
                    lim = getattr(prom, "fecha_limite", None)
                    if lim is not None:
                        if lim.tzinfo is None:
                            lim = lim.replace(tzinfo=timezone.utc)
                        if lim >= ahora_utc:
                            return "ambar"
        if (self.modalidad_cobro or "mensual") == "diario":
            if (self.clasificacion_cliente or "").lower() == "bueno":
                return "ambar"
            return "rojo"
        if (self.clasificacion_cliente or "").lower() == "bueno":
            return "ambar"
        if (hoy - self.fecha_vencimiento).days <= settings.DIAS_GRACIA:
            return "ambar"
        return "rojo"


class Pago(Base):
    __tablename__ = "pagos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id"), nullable=False)
    folio: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    monto: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    precio_aplicado: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    plan_id_snapshot: Mapped[int] = mapped_column(ForeignKey("planes.id"), nullable=False)
    metodo_pago: Mapped[MetodoPagoEnum] = mapped_column(
        SAEnum(MetodoPagoEnum, name="metodo_pago_enum", create_type=False),
        nullable=False, default=MetodoPagoEnum.efectivo,
    )
    referencia_bancaria: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    fecha_pago: Mapped[date] = mapped_column(Date, nullable=False, server_default=func.current_date())
    periodo_inicio: Mapped[date] = mapped_column(Date, nullable=False)
    periodo_fin: Mapped[date] = mapped_column(Date, nullable=False)
    dias_cubiertos: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    estado: Mapped[EstadoPagoEnum] = mapped_column(
        SAEnum(EstadoPagoEnum, name="estado_pago_enum", create_type=False),
        nullable=False, default=EstadoPagoEnum.activo,
    )
    recibo_pdf_ruta: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    registrado_por_usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    notas: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)

    cliente: Mapped["Cliente"] = relationship("Cliente", back_populates="pagos")
    plan_snapshot: Mapped["Plan"] = relationship("Plan", back_populates="pagos")
    registrado_por: Mapped["Usuario"] = relationship("Usuario", foreign_keys=[registrado_por_usuario_id], back_populates="pagos_registrados")


class Notificacion(Base):
    __tablename__ = "notificaciones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id"), nullable=False)
    tipo: Mapped[TipoNotifEnum] = mapped_column(SAEnum(TipoNotifEnum, name="tipo_notif_enum", create_type=False), nullable=False)
    canal: Mapped[CanalNotifEnum] = mapped_column(SAEnum(CanalNotifEnum, name="canal_notif_enum", create_type=False), nullable=False, default=CanalNotifEnum.whatsapp)
    mensaje: Mapped[str] = mapped_column(Text, nullable=False)
    estado: Mapped[EstadoNotifEnum] = mapped_column(SAEnum(EstadoNotifEnum, name="estado_notif_enum", create_type=False), nullable=False, default=EstadoNotifEnum.pendiente)
    intentos: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    error_mensaje: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    programado_en: Mapped[datetime] = mapped_column(nullable=False)
    enviado_en: Mapped[Optional[datetime]] = mapped_column(nullable=True)

    cliente: Mapped["Cliente"] = relationship("Cliente", back_populates="notificaciones")
