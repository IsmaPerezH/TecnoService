"""Índice por fecha en consumo_clientes para agilizar la purga periódica."""
from typing import Sequence, Union

from alembic import op

revision: str = "0022"
down_revision: Union[str, None] = "0021"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_consumo_clientes_fecha ON consumo_clientes (fecha)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_consumo_clientes_fecha")
