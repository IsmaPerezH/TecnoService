"""Historial de consumo de internet por cliente (muestreo periódico)."""
from typing import Sequence, Union

from alembic import op

revision: str = "0021"
down_revision: Union[str, None] = "0020"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DDL_0021 = [
    "ALTER TYPE metodo_pago_enum ADD VALUE IF NOT EXISTS 'tarjeta'",
    """
    CREATE TABLE IF NOT EXISTS consumo_clientes (
        id SERIAL PRIMARY KEY,
        cliente_id INTEGER NOT NULL REFERENCES clientes(id) ON DELETE CASCADE,
        fecha TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        bajada_mbps NUMERIC(8,2) NOT NULL DEFAULT 0,
        subida_mbps NUMERIC(8,2) NOT NULL DEFAULT 0,
        bytes_bajada BIGINT NOT NULL DEFAULT 0,
        bytes_subida BIGINT NOT NULL DEFAULT 0,
        contador_bajada BIGINT NOT NULL DEFAULT 0,
        contador_subida BIGINT NOT NULL DEFAULT 0
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_consumo_clientes_cliente_fecha ON consumo_clientes (cliente_id, fecha DESC)",
]


def upgrade() -> None:
    for stmt in _DDL_0021:
        op.execute(stmt)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS consumo_clientes")
