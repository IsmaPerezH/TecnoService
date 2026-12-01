"""Tablas de titulares, clientes, planes, sectores, pagos y avisos de internet."""

import enum
from datetime import datetime, date, timezone
from decimal import Decimal
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import (
    String, Boolean, Integer, BigInteger, SmallInteger,
    Numeric, Text, Date, ForeignKey, CheckConstraint, UniqueConstraint,
    Enum as SAEnum, FetchedValue, func,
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
    """Tipo de enlace de internet ofrecido por un plan."""

    inalambrico = "inalambrico"
    fibra_optica = "fibra_optica"


class EstadoClienteEnum(str, enum.Enum):
    """Estados posibles del servicio de internet de un cliente."""

    activo = "activo"
    suspendido = "suspendido"
    pendiente = "pendiente"
    cancelado = "cancelado"


class MetodoPagoEnum(str, enum.Enum):
    """Formas de pago aceptadas en cobranza y mostrador."""

    efectivo = "efectivo"
    transferencia = "transferencia"
    deposito = "deposito"
    tarjeta = "tarjeta"


class EstadoPagoEnum(str, enum.Enum):
    """Indica si un pago sigue vigente o fue cancelado."""

    activo = "activo"
    cancelado = "cancelado"


class TipoNotifEnum(str, enum.Enum):
    """Tipos de avisos automáticos enviados al cliente."""

    recordatorio_7d = "recordatorio_7d"
    recordatorio_3d = "recordatorio_3d"
    recordatorio_1d = "recordatorio_1d"
    vencimiento = "vencimiento"
    suspension = "suspension"
    pago = "pago"
    reactivacion = "reactivacion"


class CanalNotifEnum(str, enum.Enum):
    """Medios por los que se puede enviar un aviso."""

    whatsapp = "whatsapp"
    sms = "sms"
    email = "email"


class EstadoNotifEnum(str, enum.Enum):
    """Estado de envío de una notificación."""

    pendiente = "pendiente"
    enviada = "enviada"
    fallida = "fallida"


class TipoCliente(Base):
    """Categoría de cliente (residencial, negocio, etc.) y sus campos obligatorios."""

    __tablename__ = "tipos_cliente"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    codigo: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    descripcion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    campos_requeridos: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    clientes: Mapped[List["Cliente"]] = relationship("Cliente", back_populates="tipo_cliente")


class Sector(Base):
    """Antena, torre o zona de cobertura a la que se conectan los clientes."""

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
    sector_padre_id: Mapped[Optional[int]] = mapped_column(ForeignKey("sectores.id", ondelete="SET NULL"), nullable=True)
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
    sector_padre: Mapped[Optional["Sector"]] = relationship("Sector", remote_side=[id])


class Plan(Base):
    """Plan de internet con velocidades, ráfagas, prioridad y precio mensual."""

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

    __table_args__ = (
        UniqueConstraint("nombre", "tecnologia", name="uq_planes_nombre_tecnologia"),
        CheckConstraint("prioridad BETWEEN 1 AND 8", name="chk_planes_prioridad"),
        CheckConstraint(
            "velocidad_bajada_mbps > 0 AND velocidad_subida_mbps > 0 AND "
            "limit_at_bajada_mbps <= velocidad_bajada_mbps AND "
            "limit_at_subida_mbps <= velocidad_subida_mbps AND precio >= 0",
            name="chk_planes_valores",
        ),
    )

    clientes: Mapped[List["Cliente"]] = relationship("Cliente", back_populates="plan")
    pagos: Mapped[List["Pago"]] = relationship("Pago", back_populates="plan_snapshot")


class TipoPrecio(Base):
    """Lista de precios disponible para ventas en mostrador (público, mayoreo, etc.)."""

    __tablename__ = "tipos_precio"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    descripcion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    orden: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    ventas: Mapped[List["Venta"]] = relationship("Venta", back_populates="tipo_precio")
    titulares: Mapped[List["Titular"]] = relationship("Titular", back_populates="tipo_precio_pred")


class Titular(Base):
    """Persona física o moral titular de uno o varios contratos/ubicaciones de servicio."""
    __tablename__ = "titulares"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre_completo: Mapped[str] = mapped_column(String(200), nullable=False)
    telefono: Mapped[str] = mapped_column(String(20), nullable=False)
    telefono_alternativo: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    correo: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    portal_password: Mapped[Optional[str]] = mapped_column(EncryptedString(255), nullable=True)
    clasificacion_cliente: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    tipo_precio_pred_id: Mapped[Optional[int]] = mapped_column(ForeignKey("tipos_precio.id"), nullable=True)
    rfc: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    direccion_fiscal: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notas: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now(), nullable=False
    )

    servicios: Mapped[List["Cliente"]] = relationship("Cliente", back_populates="titular")
    tipo_precio_pred: Mapped[Optional["TipoPrecio"]] = relationship("TipoPrecio", back_populates="titulares")


class InstalacionEquipoRed(Base):
    """Credenciales y hardware CPE/Wi-Fi instalados en el domicilio de un servicio."""
    __tablename__ = "instalacion_equipos_red"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cliente_id: Mapped[int] = mapped_column(
        ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    router_modelo: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    router_user_default: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    router_pass_default: Mapped[Optional[str]] = mapped_column(EncryptedString(255), nullable=True)
    router_user_custom: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    router_pass_custom: Mapped[Optional[str]] = mapped_column(EncryptedString(255), nullable=True)
    wifi_ssid: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    wifi_password: Mapped[Optional[str]] = mapped_column(EncryptedString(255), nullable=True)
    antena_modelo: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    antena_ip: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    antena_mac: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    antena_user: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    antena_pass: Mapped[Optional[str]] = mapped_column(EncryptedString(255), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now(), nullable=False
    )

    cliente: Mapped["Cliente"] = relationship("Cliente", back_populates="equipo_red")


class Cliente(Base):
    """Servicio de internet contratado en un domicilio específico de un titular."""

    __tablename__ = "clientes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    titular_id: Mapped[int] = mapped_column(
        ForeignKey("titulares.id", ondelete="RESTRICT"),
        nullable=False,
    )
    etiqueta_servicio: Mapped[str] = mapped_column(
        String(80), nullable=False, default="Domicilio principal", server_default="Domicilio principal"
    )
    tipo_cliente_id: Mapped[int] = mapped_column(ForeignKey("tipos_cliente.id"), nullable=False)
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
    estado: Mapped[EstadoClienteEnum] = mapped_column(
        SAEnum(EstadoClienteEnum, name="estado_cliente_enum", create_type=False),
        nullable=False, default=EstadoClienteEnum.pendiente,
    )
    fecha_registro: Mapped[date] = mapped_column(Date, nullable=False, server_default=func.current_date())
    fecha_vencimiento: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    modalidad_cobro: Mapped[str] = mapped_column(String(20), nullable=False, default="mensual", server_default="mensual")
    fecha_instalacion: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    dia_ancla: Mapped[Optional[int]] = mapped_column(SmallInteger, nullable=True)
    dias_semana: Mapped[Optional[list]] = mapped_column(JSONB, nullable=True)
    mes_gratis: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    periodo_gratis_fin: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    fuera_de_horario: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    ultimo_pago_fecha: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now(), nullable=False)

    titular: Mapped["Titular"] = relationship("Titular", back_populates="servicios", lazy="selectin")
    equipo_red: Mapped[Optional["InstalacionEquipoRed"]] = relationship(
        "InstalacionEquipoRed", back_populates="cliente", uselist=False, cascade="all, delete-orphan", lazy="selectin"
    )
    tipo_cliente: Mapped["TipoCliente"] = relationship("TipoCliente", back_populates="clientes")
    plan: Mapped[Optional["Plan"]] = relationship("Plan", back_populates="clientes")
    sector: Mapped[Optional["Sector"]] = relationship("Sector", back_populates="clientes")
    pagos: Mapped[List["Pago"]] = relationship("Pago", back_populates="cliente")
    notificaciones: Mapped[List["Notificacion"]] = relationship("Notificacion", back_populates="cliente")
    ordenes: Mapped[List["OrdenServicio"]] = relationship("OrdenServicio", back_populates="cliente")
    equipos: Mapped[List["EquipoCliente"]] = relationship("EquipoCliente", back_populates="cliente")
    ventas: Mapped[List["Venta"]] = relationship("Venta", back_populates="cliente")
    tickets: Mapped[List["Ticket"]] = relationship("Ticket", back_populates="cliente")
    promesas: Mapped[List["PromesaPago"]] = relationship("PromesaPago", back_populates="cliente")
    historial_estados: Mapped[List["HistorialEstadoCliente"]] = relationship(
        "HistorialEstadoCliente", back_populates="cliente", cascade="all, delete-orphan"
    )

    def _asegurar_equipo_red(self) -> "InstalacionEquipoRed":
        """Crea el registro de equipo de red si el cliente aún no tiene uno asociado."""
        eq = self.equipo_red
        if eq is None:
            eq = InstalacionEquipoRed()
            self.equipo_red = eq
        return eq

    # Atajos para leer y editar datos del titular directamente desde Cliente
    @property
    def nombre_completo(self) -> str:
        return self.titular.nombre_completo if self.titular else ""

    @nombre_completo.setter
    def nombre_completo(self, val: str) -> None:
        if self.titular:
            self.titular.nombre_completo = val

    @property
    def telefono(self) -> str:
        return self.titular.telefono if self.titular else ""

    @telefono.setter
    def telefono(self, val: str) -> None:
        if self.titular:
            self.titular.telefono = val

    @property
    def telefono_alternativo(self) -> Optional[str]:
        return self.titular.telefono_alternativo if self.titular else None

    @telefono_alternativo.setter
    def telefono_alternativo(self, val: Optional[str]) -> None:
        if self.titular:
            self.titular.telefono_alternativo = val

    @property
    def correo(self) -> Optional[str]:
        return self.titular.correo if self.titular else None

    @correo.setter
    def correo(self, val: Optional[str]) -> None:
        if self.titular:
            self.titular.correo = val

    @property
    def portal_password(self) -> Optional[str]:
        return self.titular.portal_password if self.titular else None

    @portal_password.setter
    def portal_password(self, val: Optional[str]) -> None:
        if self.titular:
            self.titular.portal_password = val

    @property
    def clasificacion_cliente(self) -> Optional[str]:
        return self.titular.clasificacion_cliente if self.titular else None

    @clasificacion_cliente.setter
    def clasificacion_cliente(self, val: Optional[str]) -> None:
        if self.titular:
            self.titular.clasificacion_cliente = val

    @property
    def tipo_precio_pred_id(self) -> Optional[int]:
        return self.titular.tipo_precio_pred_id if self.titular else None

    @tipo_precio_pred_id.setter
    def tipo_precio_pred_id(self, val: Optional[int]) -> None:
        if self.titular:
            self.titular.tipo_precio_pred_id = val

    @property
    def dia_pago(self) -> Optional[int]:
        """Devuelve el día de pago mensual limitado a 28, o None si el cobro es diario."""
        if (self.modalidad_cobro or "mensual") != "mensual" or self.dia_ancla is None:
            return None
        return min(int(self.dia_ancla), 28)

    @dia_pago.setter
    def dia_pago(self, val: Optional[int]) -> None:
        if val is not None and self.dia_ancla is None:
            self.dia_ancla = int(val)

    # Atajos para leer y editar datos del equipo de red desde Cliente
    @property
    def router_modelo(self) -> Optional[str]:
        return self.equipo_red.router_modelo if self.equipo_red else None

    @router_modelo.setter
    def router_modelo(self, val: Optional[str]) -> None:
        self._asegurar_equipo_red().router_modelo = val

    @property
    def router_user_default(self) -> Optional[str]:
        return self.equipo_red.router_user_default if self.equipo_red else None

    @router_user_default.setter
    def router_user_default(self, val: Optional[str]) -> None:
        self._asegurar_equipo_red().router_user_default = val

    @property
    def router_pass_default(self) -> Optional[str]:
        return self.equipo_red.router_pass_default if self.equipo_red else None

    @router_pass_default.setter
    def router_pass_default(self, val: Optional[str]) -> None:
        self._asegurar_equipo_red().router_pass_default = val

    @property
    def router_user_custom(self) -> Optional[str]:
        return self.equipo_red.router_user_custom if self.equipo_red else None

    @router_user_custom.setter
    def router_user_custom(self, val: Optional[str]) -> None:
        self._asegurar_equipo_red().router_user_custom = val

    @property
    def router_pass_custom(self) -> Optional[str]:
        return self.equipo_red.router_pass_custom if self.equipo_red else None

    @router_pass_custom.setter
    def router_pass_custom(self, val: Optional[str]) -> None:
        self._asegurar_equipo_red().router_pass_custom = val

    @property
    def wifi_ssid(self) -> Optional[str]:
        return self.equipo_red.wifi_ssid if self.equipo_red else None

    @wifi_ssid.setter
    def wifi_ssid(self, val: Optional[str]) -> None:
        self._asegurar_equipo_red().wifi_ssid = val

    @property
    def wifi_password(self) -> Optional[str]:
        return self.equipo_red.wifi_password if self.equipo_red else None

    @wifi_password.setter
    def wifi_password(self, val: Optional[str]) -> None:
        self._asegurar_equipo_red().wifi_password = val

    @property
    def antena_modelo(self) -> Optional[str]:
        return self.equipo_red.antena_modelo if self.equipo_red else None

    @antena_modelo.setter
    def antena_modelo(self, val: Optional[str]) -> None:
        self._asegurar_equipo_red().antena_modelo = val

    @property
    def antena_ip(self) -> Optional[str]:
        return self.equipo_red.antena_ip if self.equipo_red else None

    @antena_ip.setter
    def antena_ip(self, val: Optional[str]) -> None:
        self._asegurar_equipo_red().antena_ip = val

    @property
    def antena_mac(self) -> Optional[str]:
        return self.equipo_red.antena_mac if self.equipo_red else None

    @antena_mac.setter
    def antena_mac(self, val: Optional[str]) -> None:
        self._asegurar_equipo_red().antena_mac = val

    @property
    def antena_user(self) -> Optional[str]:
        return self.equipo_red.antena_user if self.equipo_red else None

    @antena_user.setter
    def antena_user(self, val: Optional[str]) -> None:
        self._asegurar_equipo_red().antena_user = val

    @property
    def antena_pass(self) -> Optional[str]:
        return self.equipo_red.antena_pass if self.equipo_red else None

    @antena_pass.setter
    def antena_pass(self, val: Optional[str]) -> None:
        self._asegurar_equipo_red().antena_pass = val

    @property
    def semaforo(self) -> str:
        """Calcula el estado visual de pago (verde, ambar, rojo o sin_servicio) según vencimiento y promesas."""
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
    """Pago de servicio de internet registrado para un cliente y periodo cubierto."""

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
    """Aviso programado o enviado a un cliente por WhatsApp, SMS o correo."""

    __tablename__ = "notificaciones"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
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


class HistorialEstadoCliente(Base):
    """Registro histórico de altas, suspensiones, reactivaciones y cambios de plan o tarifa."""

    __tablename__ = "historial_estado_cliente"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False)
    estado_anterior: Mapped[Optional[EstadoClienteEnum]] = mapped_column(
        SAEnum(EstadoClienteEnum, name="estado_cliente_enum", create_type=False), nullable=True
    )
    estado_nuevo: Mapped[EstadoClienteEnum] = mapped_column(
        SAEnum(EstadoClienteEnum, name="estado_cliente_enum", create_type=False), nullable=False
    )
    plan_anterior_id: Mapped[Optional[int]] = mapped_column(ForeignKey("planes.id", ondelete="SET NULL"), nullable=True)
    plan_nuevo_id: Mapped[Optional[int]] = mapped_column(ForeignKey("planes.id", ondelete="SET NULL"), nullable=True)
    precio_anterior: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    precio_nuevo: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    sector_id: Mapped[Optional[int]] = mapped_column(ForeignKey("sectores.id", ondelete="SET NULL"), nullable=True)
    tipo_evento: Mapped[str] = mapped_column(String(30), nullable=False)
    origen: Mapped[str] = mapped_column(String(50), nullable=False, default="sistema", server_default="sistema")
    usuario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("usuarios.id", ondelete="SET NULL"), nullable=True)
    motivo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    fecha: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)

    __table_args__ = (
        CheckConstraint(
            "tipo_evento IN ('alta', 'activacion', 'suspension', 'reactivacion', 'cancelacion', 'cambio_plan', 'cambio_tarifa', 'actualizacion')",
            name="chk_hist_cli_evento",
        ),
    )

    cliente: Mapped["Cliente"] = relationship("Cliente", back_populates="historial_estados")
    plan_anterior: Mapped[Optional["Plan"]] = relationship("Plan", foreign_keys=[plan_anterior_id])
    plan_nuevo: Mapped[Optional["Plan"]] = relationship("Plan", foreign_keys=[plan_nuevo_id])
    usuario: Mapped[Optional["Usuario"]] = relationship("Usuario")
