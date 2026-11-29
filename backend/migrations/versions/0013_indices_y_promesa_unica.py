"""Índices críticos de rendimiento y restricción de promesa activa única."""
from typing import Sequence, Union
from alembic import op

revision: str = "0013"
down_revision: Union[str, None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_INDICES_0013 = [
    "CREATE INDEX IF NOT EXISTS idx_notificaciones_cliente_tipo_fecha ON notificaciones (cliente_id, tipo, programado_en DESC)",
    "CREATE INDEX IF NOT EXISTS idx_ventas_fecha_estado ON ventas (fecha_venta DESC, estado)",
    "CREATE INDEX IF NOT EXISTS idx_vales_tecnico_estado ON vales_salida_campo (tecnico_id, estado)",
    "CREATE INDEX IF NOT EXISTS idx_detalle_venta_venta ON detalle_venta (venta_id)",
    "CREATE INDEX IF NOT EXISTS idx_detalle_orden_orden ON detalle_orden_servicio (orden_servicio_id)",
    "CREATE INDEX IF NOT EXISTS idx_detalle_vales_vale ON detalle_vales_salida (vale_id)",
    "CREATE INDEX IF NOT EXISTS idx_logs_auditoria_fecha ON logs_auditoria (fecha DESC, id DESC)",
    "CREATE INDEX IF NOT EXISTS idx_sectores_router_id ON sectores (router_id)",
    "CREATE INDEX IF NOT EXISTS idx_clientes_telefono_alt ON clientes (telefono_alternativo) WHERE telefono_alternativo IS NOT NULL",
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_promesa_activa_cliente ON promesas_pago (cliente_id) WHERE estado = 'activa'",
]


def upgrade() -> None:
    for stmt in _INDICES_0013:
        op.execute(stmt)


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_promesa_activa_cliente")
    op.execute("DROP INDEX IF EXISTS idx_clientes_telefono_alt")
    op.execute("DROP INDEX IF EXISTS idx_sectores_router_id")
    op.execute("DROP INDEX IF EXISTS idx_logs_auditoria_fecha")
    op.execute("DROP INDEX IF EXISTS idx_detalle_vales_vale")
    op.execute("DROP INDEX IF EXISTS idx_detalle_orden_orden")
    op.execute("DROP INDEX IF EXISTS idx_detalle_venta_venta")
    op.execute("DROP INDEX IF EXISTS idx_vales_tecnico_estado")
    op.execute("DROP INDEX IF EXISTS idx_ventas_fecha_estado")
    op.execute("DROP INDEX IF EXISTS idx_notificaciones_cliente_tipo_fecha")
