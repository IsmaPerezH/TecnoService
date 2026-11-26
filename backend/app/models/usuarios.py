import enum
from datetime import datetime
from typing import Optional, List, TYPE_CHECKING
from sqlalchemy import String, Boolean, Integer, ForeignKey, Enum as SAEnum, func
from sqlalchemy.dialects.postgresql import JSONB, INET
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base

if TYPE_CHECKING:
    from app.models.clientes import Cliente, Pago
    from app.models.tickets import Ticket, ComentarioTicket
    from app.models.ordenes import OrdenServicio
    from app.models.inventario import Venta, MovimientoInventario


class TipoCuentaEnum(str, enum.Enum):
    personal = "personal"
    cliente_portal = "cliente_portal"


class Rol(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    permisos_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default={})
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)

    usuarios: Mapped[List["Usuario"]] = relationship("Usuario", back_populates="rol")

    def __repr__(self) -> str:
        return f"<Rol id={self.id} nombre={self.nombre!r}>"


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre_usuario: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    apellido: Mapped[str] = mapped_column(String(100), nullable=False)
    correo: Mapped[str] = mapped_column(String(150), nullable=False, unique=True)
    contrasena_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    rol_id: Mapped[Optional[int]] = mapped_column(ForeignKey("roles.id"), nullable=True)
    tipo_cuenta: Mapped[TipoCuentaEnum] = mapped_column(
        SAEnum(TipoCuentaEnum, name="tipo_cuenta_enum", create_type=False),
        nullable=False,
        default=TipoCuentaEnum.personal,
    )
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ultimo_acceso_en: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    creado_en: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now(), nullable=False
    )

    rol: Mapped[Optional["Rol"]] = relationship("Rol", back_populates="usuarios")
    logs: Mapped[List["LogAuditoria"]] = relationship("LogAuditoria", back_populates="usuario")
    cliente_portal: Mapped[Optional["Cliente"]] = relationship("Cliente", back_populates="usuario_portal", uselist=False)
    pagos_registrados: Mapped[List["Pago"]] = relationship("Pago", foreign_keys="[Pago.registrado_por_usuario_id]", back_populates="registrado_por")
    tickets_creados: Mapped[List["Ticket"]] = relationship("Ticket", foreign_keys="[Ticket.creado_por_usuario_id]", back_populates="creado_por")
    tickets_asignados: Mapped[List["Ticket"]] = relationship("Ticket", foreign_keys="[Ticket.asignado_a_usuario_id]", back_populates="asignado_a")
    comentarios: Mapped[List["ComentarioTicket"]] = relationship("ComentarioTicket", back_populates="usuario")
    ordenes_registradas: Mapped[List["OrdenServicio"]] = relationship("OrdenServicio", foreign_keys="[OrdenServicio.registrado_por_usuario_id]", back_populates="registrado_por")
    ordenes_tecnico: Mapped[List["OrdenServicio"]] = relationship("OrdenServicio", foreign_keys="[OrdenServicio.tecnico_id]", back_populates="tecnico")
    ventas_registradas: Mapped[List["Venta"]] = relationship("Venta", back_populates="registrado_por")
    movimientos: Mapped[List["MovimientoInventario"]] = relationship("MovimientoInventario", back_populates="usuario")

    def __repr__(self) -> str:
        return f"<Usuario id={self.id} nombre_usuario={self.nombre_usuario!r}>"


class LogAuditoria(Base):
    __tablename__ = "logs_auditoria"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), nullable=False)
    accion: Mapped[str] = mapped_column(String(50), nullable=False)
    modulo: Mapped[str] = mapped_column(String(50), nullable=False)
    referencia_tabla: Mapped[str] = mapped_column(String(60), nullable=False)
    referencia_id: Mapped[int] = mapped_column(Integer, nullable=False)
    datos_anteriores: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    datos_nuevos: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    ip_origen: Mapped[Optional[str]] = mapped_column(INET, nullable=True)
    fecha: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)

    usuario: Mapped["Usuario"] = relationship("Usuario", back_populates="logs")

    def __repr__(self) -> str:
        return f"<LogAuditoria id={self.id} accion={self.accion!r} modulo={self.modulo!r}>"
