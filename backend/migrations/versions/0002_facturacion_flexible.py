# Facturación flexible: modalidad, mes gratis, días de servicio y corte diario
from typing import Sequence, Union
from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE clientes ADD COLUMN IF NOT EXISTS modalidad_cobro VARCHAR(20) NOT NULL DEFAULT 'mensual'")
    op.execute("ALTER TABLE clientes ADD COLUMN IF NOT EXISTS fecha_instalacion DATE")
    op.execute("ALTER TABLE clientes ADD COLUMN IF NOT EXISTS dia_ancla SMALLINT")
    op.execute("ALTER TABLE clientes ADD COLUMN IF NOT EXISTS dias_semana JSONB")
    op.execute("ALTER TABLE clientes ADD COLUMN IF NOT EXISTS mes_gratis BOOLEAN NOT NULL DEFAULT FALSE")
    op.execute("ALTER TABLE clientes ADD COLUMN IF NOT EXISTS periodo_gratis_fin DATE")
    op.execute("ALTER TABLE clientes ADD COLUMN IF NOT EXISTS fuera_de_horario BOOLEAN NOT NULL DEFAULT FALSE")
    op.execute("ALTER TABLE pagos ADD COLUMN IF NOT EXISTS dias_cubiertos INTEGER")

    op.execute(
        "UPDATE clientes SET fecha_instalacion = fecha_registro "
        "WHERE fecha_instalacion IS NULL"
    )
    op.execute(
        "UPDATE clientes SET dia_ancla = COALESCE("
        "EXTRACT(DAY FROM fecha_vencimiento)::int, dia_pago, "
        "EXTRACT(DAY FROM fecha_registro)::int) "
        "WHERE dia_ancla IS NULL AND plan_id IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE pagos DROP COLUMN IF EXISTS dias_cubiertos")
    op.execute("ALTER TABLE clientes DROP COLUMN IF EXISTS fuera_de_horario")
    op.execute("ALTER TABLE clientes DROP COLUMN IF EXISTS periodo_gratis_fin")
    op.execute("ALTER TABLE clientes DROP COLUMN IF EXISTS mes_gratis")
    op.execute("ALTER TABLE clientes DROP COLUMN IF EXISTS dias_semana")
    op.execute("ALTER TABLE clientes DROP COLUMN IF EXISTS dia_ancla")
    op.execute("ALTER TABLE clientes DROP COLUMN IF EXISTS fecha_instalacion")
    op.execute("ALTER TABLE clientes DROP COLUMN IF EXISTS modalidad_cobro")
