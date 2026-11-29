"""Elimina la columna sin uso poza_tierra de instalacion_equipos_red (y clientes si existiera)."""
from typing import Sequence, Union
from alembic import op

revision: str = "0018"
down_revision: Union[str, None] = "0017"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE instalacion_equipos_red DROP COLUMN IF EXISTS poza_tierra")
    op.execute("ALTER TABLE clientes DROP COLUMN IF EXISTS poza_tierra")


def downgrade() -> None:
    op.execute(
        "ALTER TABLE instalacion_equipos_red ADD COLUMN IF NOT EXISTS poza_tierra BOOLEAN NOT NULL DEFAULT FALSE"
    )
