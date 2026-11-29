# Modelos registrados para SQLAlchemy y Alembic
from app.models.routers import Router, RespaldoMikrotik
from app.models.respaldos import RespaldoBaseDatos
from app.models.usuarios import Rol, Usuario, LogAuditoria
from app.models.clientes import (
    TipoCliente, Sector, Plan, TipoPrecio, Titular, InstalacionEquipoRed,
    Cliente, Pago, Notificacion, HistorialEstadoCliente,
)
from app.models.ordenes import OrdenServicio, DetalleOrdenServicio, EquipoCliente
from app.models.inventario import (
    Producto, PrecioProducto, Venta,
    DetalleVenta, MovimientoInventario,
    ValeSalidaCampo, DetalleValeSalida, StockTecnico,
)
from app.models.tickets import Ticket, ComentarioTicket
from app.models.promesas import PromesaPago
from app.models.monitoreo import SectorIncidente

__all__ = [
    "Router", "RespaldoMikrotik", "RespaldoBaseDatos",
    "Rol", "Usuario", "LogAuditoria",
    "TipoCliente", "Sector", "Plan", "TipoPrecio", "Titular", "InstalacionEquipoRed",
    "Cliente", "Pago", "Notificacion", "HistorialEstadoCliente",
    "OrdenServicio", "DetalleOrdenServicio", "EquipoCliente",
    "Producto", "PrecioProducto", "Venta", "DetalleVenta", "MovimientoInventario",
    "ValeSalidaCampo", "DetalleValeSalida", "StockTecnico",
    "Ticket", "ComentarioTicket",
    "PromesaPago",
    "SectorIncidente",
]
