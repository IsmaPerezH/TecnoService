"""Puente de consolidación de esquema incremental (0004 -> 0012)."""
from typing import Sequence, Union
from alembic import op

revision: str = "0012"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DDL_0012 = [
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS clasificacion_cliente VARCHAR(20)",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS puerto_ssh INTEGER NOT NULL DEFAULT 22",
    """
    CREATE TABLE IF NOT EXISTS respaldos_mikrotik (
        id SERIAL PRIMARY KEY,
        router_id INTEGER REFERENCES routers(id) ON DELETE SET NULL,
        router_nombre VARCHAR(100) NOT NULL,
        router_host VARCHAR(255) NOT NULL,
        origen VARCHAR(20) NOT NULL DEFAULT 'manual',
        estado VARCHAR(20) NOT NULL DEFAULT 'ok',
        subcarpeta VARCHAR(150),
        archivo_rsc VARCHAR(255),
        tamano_rsc_bytes INTEGER,
        archivo_backup VARCHAR(255),
        tamano_backup_bytes INTEGER,
        sha256_rsc VARCHAR(64),
        drive_estado VARCHAR(20) NOT NULL DEFAULT 'omitido',
        drive_destino TEXT,
        drive_subido_en TIMESTAMP WITH TIME ZONE,
        drive_error TEXT,
        error_detalle TEXT,
        creado_por_usuario_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
        creado_en TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_respaldos_mikrotik_router_fecha ON respaldos_mikrotik (router_id, creado_en DESC)",
    "ALTER TABLE routers ALTER COLUMN host TYPE VARCHAR(255) USING split_part(host::text, '/', 1)",
    "ALTER TABLE respaldos_mikrotik ALTER COLUMN router_host TYPE VARCHAR(255)",
    """
    CREATE TABLE IF NOT EXISTS stock_tecnicos (
        id SERIAL PRIMARY KEY,
        tecnico_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
        producto_id INTEGER NOT NULL REFERENCES productos(id) ON DELETE RESTRICT,
        cantidad NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (cantidad >= 0),
        actualizado_en TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        CONSTRAINT uq_stock_tecnico_producto UNIQUE (tecnico_id, producto_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_stock_tecnicos_tecnico ON stock_tecnicos (tecnico_id)",
    """
    CREATE TABLE IF NOT EXISTS respaldos_bd (
        id SERIAL PRIMARY KEY,
        nombre_base VARCHAR(100) NOT NULL,
        origen VARCHAR(20) NOT NULL DEFAULT 'manual',
        metodo VARCHAR(30) NOT NULL DEFAULT 'pg_dump',
        estado VARCHAR(20) NOT NULL DEFAULT 'ok',
        archivo VARCHAR(255),
        tamano_bytes BIGINT,
        sha256 VARCHAR(64),
        drive_estado VARCHAR(20) NOT NULL DEFAULT 'omitido',
        drive_destino TEXT,
        drive_subido_en TIMESTAMP WITH TIME ZONE,
        drive_error TEXT,
        error_detalle TEXT,
        creado_por_usuario_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
        creado_en TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_respaldos_bd_fecha ON respaldos_bd (creado_en DESC)",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS modo_control VARCHAR(30) NOT NULL DEFAULT 'simple_queue'",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS modo_corte VARCHAR(30) NOT NULL DEFAULT 'address_list'",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS lista_morosos VARCHAR(60) NOT NULL DEFAULT 'morosos'",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS queue_parent_down VARCHAR(80) NOT NULL DEFAULT 'Download'",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS queue_parent_up VARCHAR(80) NOT NULL DEFAULT 'Upload'",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS queue_type_down VARCHAR(80) NOT NULL DEFAULT 'default-small'",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS queue_type_up VARCHAR(80) NOT NULL DEFAULT 'default-small'",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS interfaz_lan VARCHAR(80)",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS interfaz_wan VARCHAR(80)",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS prefijo_address_list VARCHAR(40) NOT NULL DEFAULT 'TSEE_PLAN_'",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS amarre_arp BOOLEAN NOT NULL DEFAULT FALSE",
    "CREATE INDEX IF NOT EXISTS idx_clientes_estado_tipo_venc ON clientes (estado, tipo_cliente_id, fecha_vencimiento) WHERE estado <> 'cancelado'",
    "CREATE INDEX IF NOT EXISTS idx_clientes_sector_activo ON clientes (sector_id, estado) WHERE estado <> 'cancelado'",
    "CREATE INDEX IF NOT EXISTS idx_clientes_gps_activos ON clientes (id) WHERE latitud IS NOT NULL AND longitud IS NOT NULL AND estado <> 'cancelado'",
]


def upgrade() -> None:
    for stmt in _DDL_0012:
        op.execute(stmt)


def downgrade() -> None:
    pass
