"""Limpieza fina: eliminar tipo_cuenta/usuario_id, mover tipo_precio_pred_id a titulares y unificar dia_pago con dia_ancla."""
from typing import Sequence, Union
from alembic import op

revision: str = "0020"
down_revision: Union[str, None] = "0019"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DDL_0020 = [
    # 1. Separar usuarios exclusivamente para personal de la empresa
    "ALTER TABLE usuarios DROP CONSTRAINT IF EXISTS chk_usuarios_tipo_cuenta",
    "UPDATE usuarios SET rol_id = 1 WHERE rol_id IS NULL",
    "ALTER TABLE usuarios ALTER COLUMN rol_id SET NOT NULL",
    "ALTER TABLE usuarios DROP COLUMN IF EXISTS tipo_cuenta",
    "DROP TYPE IF EXISTS tipo_cuenta_enum",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS usuario_id",
    # 2. Mover tipo_precio_pred_id de clientes a titulares
    "ALTER TABLE titulares ADD COLUMN IF NOT EXISTS tipo_precio_pred_id INTEGER NULL REFERENCES tipos_precio(id) ON DELETE RESTRICT",
    """
    UPDATE titulares t
    SET tipo_precio_pred_id = sub.tipo_precio_pred_id
    FROM (
        SELECT DISTINCT ON (c.titular_id)
               c.titular_id, c.tipo_precio_pred_id
        FROM clientes c
        WHERE c.tipo_precio_pred_id IS NOT NULL
        ORDER BY c.titular_id, c.id ASC
    ) sub
    WHERE t.id = sub.titular_id AND t.tipo_precio_pred_id IS NULL
    """,
    "ALTER TABLE clientes DROP COLUMN IF EXISTS tipo_precio_pred_id",
    # 3. Unificar dia_pago con dia_ancla (dia_pago se deriva como LEAST(dia_ancla, 28) en modalidad mensual)
    """
    UPDATE clientes
    SET dia_ancla = dia_pago
    WHERE dia_ancla IS NULL AND dia_pago IS NOT NULL AND modalidad_cobro = 'mensual'
    """,
    "ALTER TABLE clientes DROP CONSTRAINT IF EXISTS chk_clientes_dia_pago",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS dia_pago",
]


def upgrade() -> None:
    for stmt in _DDL_0020:
        op.execute(stmt)


def downgrade() -> None:
    # No se recomienda revertir; requiere recrear columnas y enum eliminados
    pass
