# Ampliar portal_password para almacenarla cifrada con Fernet
from typing import Sequence, Union
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE clientes ADD COLUMN IF NOT EXISTS portal_password VARCHAR(255)")
    op.execute("ALTER TABLE clientes ALTER COLUMN portal_password TYPE VARCHAR(255)")


def downgrade() -> None:
    pass
