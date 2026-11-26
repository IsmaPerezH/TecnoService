# Columnas y tablas incrementales de inventario, sectores, planes, clientes y vales
from typing import Sequence, Union
from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DDL_UPGRADE = [
    "ALTER TABLE productos ADD COLUMN IF NOT EXISTS codigo_barras VARCHAR(100)",
    "ALTER TABLE productos ADD COLUMN IF NOT EXISTS direccion_mac VARCHAR(50)",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS tipo_antena VARCHAR(50) DEFAULT 'repetidor'",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS usuario VARCHAR(100)",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS password VARCHAR(255)",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS ssid VARCHAR(100)",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS canal VARCHAR(50)",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS frecuencia VARCHAR(50)",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS clave_precompartida VARCHAR(255)",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS mac VARCHAR(50)",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS pais VARCHAR(100) DEFAULT 'México'",
    "ALTER TABLE planes ADD COLUMN IF NOT EXISTS descripcion TEXT",
    "ALTER TABLE planes ADD COLUMN IF NOT EXISTS limit_at_bajada_mbps INTEGER NOT NULL DEFAULT 1",
    "ALTER TABLE planes ADD COLUMN IF NOT EXISTS limit_at_subida_mbps INTEGER NOT NULL DEFAULT 1",
    "ALTER TABLE planes ADD COLUMN IF NOT EXISTS burst_limit_bajada_mbps INTEGER",
    "ALTER TABLE planes ADD COLUMN IF NOT EXISTS burst_limit_subida_mbps INTEGER",
    "ALTER TABLE planes ADD COLUMN IF NOT EXISTS burst_threshold_mbps INTEGER",
    "ALTER TABLE planes ADD COLUMN IF NOT EXISTS burst_time_segundos INTEGER",
    "ALTER TABLE planes ADD COLUMN IF NOT EXISTS prioridad INTEGER NOT NULL DEFAULT 8",
    "ALTER TABLE clientes ALTER COLUMN pppoe_password TYPE VARCHAR(255)",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS poza_tierra BOOLEAN DEFAULT FALSE",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS router_modelo VARCHAR(100)",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS router_user_default VARCHAR(50)",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS router_pass_default VARCHAR(255)",
    "ALTER TABLE clientes ALTER COLUMN router_pass_default TYPE VARCHAR(255)",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS router_user_custom VARCHAR(50)",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS router_pass_custom VARCHAR(255)",
    "ALTER TABLE clientes ALTER COLUMN router_pass_custom TYPE VARCHAR(255)",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS wifi_ssid VARCHAR(100)",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS wifi_password VARCHAR(255)",
    "ALTER TABLE clientes ALTER COLUMN wifi_password TYPE VARCHAR(255)",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS portal_password VARCHAR(255)",
    "ALTER TABLE clientes ALTER COLUMN portal_password TYPE VARCHAR(255)",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS antena_modelo VARCHAR(100)",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS antena_ip VARCHAR(50)",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS antena_mac VARCHAR(50)",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS antena_user VARCHAR(50)",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS antena_pass VARCHAR(255)",
    "ALTER TABLE clientes ALTER COLUMN antena_pass TYPE VARCHAR(255)",
    """
    CREATE TABLE IF NOT EXISTS vales_salida_campo (
        id SERIAL PRIMARY KEY,
        folio VARCHAR(50) NOT NULL UNIQUE,
        tecnico_id INTEGER NOT NULL REFERENCES usuarios(id),
        registrado_por_usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
        estado VARCHAR(20) NOT NULL DEFAULT 'pendiente',
        motivo TEXT,
        fecha_salida TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        fecha_liquidacion TIMESTAMP WITH TIME ZONE,
        notas_liquidacion TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS detalle_vales_salida (
        id SERIAL PRIMARY KEY,
        vale_id INTEGER NOT NULL REFERENCES vales_salida_campo(id) ON DELETE CASCADE,
        producto_id INTEGER NOT NULL REFERENCES productos(id),
        cantidad_entregada NUMERIC(10,2) NOT NULL,
        cantidad_utilizada NUMERIC(10,2) NOT NULL DEFAULT 0,
        cantidad_devuelta NUMERIC(10,2) NOT NULL DEFAULT 0
    )
    """,
    (
        "UPDATE sectores SET router_id = NULL WHERE router_id IN "
        "(SELECT id FROM routers WHERE nombre = 'Router Principal TSEE' AND password_enc = '')"
    ),
    "DELETE FROM routers WHERE nombre = 'Router Principal TSEE' AND password_enc = ''",
]


def upgrade() -> None:
    op.execute("ALTER TYPE metodo_pago_enum ADD VALUE IF NOT EXISTS 'tarjeta'")
    for stmt in _DDL_UPGRADE:
        op.execute(stmt)


def downgrade() -> None:
    pass
