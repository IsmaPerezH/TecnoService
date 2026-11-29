"""Blindaje de traslape de pagos (EXCLUDE btree_gist), FK vale_id en Kardex y jerarquía sector_padre_id."""
from typing import Sequence, Union
from alembic import op

revision: str = "0019"
down_revision: Union[str, None] = "0018"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DDL_0019 = [
    # 1. Evitar traslapes parciales de períodos activos por cliente en pagos
    "CREATE EXTENSION IF NOT EXISTS btree_gist",
    """
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'excl_pagos_periodo_activo') THEN
            ALTER TABLE pagos ADD CONSTRAINT excl_pagos_periodo_activo
                EXCLUDE USING gist (
                    cliente_id WITH =,
                    daterange(periodo_inicio, periodo_fin, '[]') WITH &&
                )
                WHERE (estado = 'activo');
        END IF;
    END $$;
    """,
    # 2. Vínculo formal vale_id en movimientos_inventario + backfill desde folio en motivo
    "ALTER TABLE movimientos_inventario ADD COLUMN IF NOT EXISTS vale_id INTEGER NULL REFERENCES vales_salida_campo(id) ON DELETE SET NULL",
    "CREATE INDEX IF NOT EXISTS idx_movimientos_vale_id ON movimientos_inventario (vale_id) WHERE vale_id IS NOT NULL",
    """
    UPDATE movimientos_inventario m
    SET vale_id = v.id
    FROM vales_salida_campo v
    WHERE m.vale_id IS NULL
      AND m.motivo LIKE '%' || v.folio || '%'
    """,
    # 3. Jerarquía de torres/repetidores en sectores
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS sector_padre_id INTEGER NULL REFERENCES sectores(id) ON DELETE SET NULL",
    "CREATE INDEX IF NOT EXISTS idx_sectores_padre_id ON sectores (sector_padre_id) WHERE sector_padre_id IS NOT NULL",
    """
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_sectores_no_autopadre') THEN
            ALTER TABLE sectores ADD CONSTRAINT chk_sectores_no_autopadre
                CHECK (sector_padre_id IS NULL OR sector_padre_id <> id);
        END IF;
    END $$;
    """,
]


def upgrade() -> None:
    for stmt in _DDL_0019:
        op.execute(stmt)


def downgrade() -> None:
    op.execute("ALTER TABLE sectores DROP CONSTRAINT IF EXISTS chk_sectores_no_autopadre")
    op.execute("DROP INDEX IF EXISTS idx_sectores_padre_id")
    op.execute("ALTER TABLE sectores DROP COLUMN IF EXISTS sector_padre_id")
    op.execute("DROP INDEX IF EXISTS idx_movimientos_vale_id")
    op.execute("ALTER TABLE movimientos_inventario DROP COLUMN IF EXISTS vale_id")
    op.execute("ALTER TABLE pagos DROP CONSTRAINT IF EXISTS excl_pagos_periodo_activo")
