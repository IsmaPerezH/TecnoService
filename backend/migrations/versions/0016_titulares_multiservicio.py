"""Fase 3: Entidad maestra titulares y soporte multi-servicio (N contratos por titular)."""
from typing import Sequence, Union
from alembic import op

revision: str = "0016"
down_revision: Union[str, None] = "0015"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DDL_0016 = [
    """
    CREATE TABLE IF NOT EXISTS titulares (
        id SERIAL PRIMARY KEY,
        nombre_completo VARCHAR(200) NOT NULL,
        telefono VARCHAR(20) NOT NULL,
        telefono_alternativo VARCHAR(20) NULL,
        correo VARCHAR(150) NULL,
        rfc VARCHAR(20) NULL,
        direccion_fiscal TEXT NULL,
        notas TEXT NULL,
        activo BOOLEAN NOT NULL DEFAULT TRUE,
        creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_titulares_telefono ON titulares (telefono)",
    "CREATE INDEX IF NOT EXISTS idx_titulares_nombre_trgm ON titulares USING gin (nombre_completo gin_trgm_ops)",
    """
    DO $$
    BEGIN
        IF EXISTS (SELECT 1 FROM pg_proc WHERE proname = 'tsee_set_updated_at')
           AND NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_titulares_updated_at') THEN
            CREATE TRIGGER trg_titulares_updated_at
                BEFORE UPDATE ON titulares
                FOR EACH ROW EXECUTE FUNCTION tsee_set_updated_at();
        END IF;
    END $$;
    """,
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS titular_id INTEGER REFERENCES titulares(id) ON DELETE RESTRICT",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS etiqueta_servicio VARCHAR(80) NOT NULL DEFAULT 'Domicilio principal'",
    "CREATE INDEX IF NOT EXISTS idx_clientes_titular_id ON clientes (titular_id)",
    # Backfill: agrupar clientes existentes con mismo nombre normalizado + teléfono bajo un mismo Titular
    """
    INSERT INTO titulares (nombre_completo, telefono, telefono_alternativo, correo, direccion_fiscal, creado_en)
    SELECT DISTINCT ON (LOWER(TRIM(c.nombre_completo)), regexp_replace(c.telefono, '[^0-9]', '', 'g'))
           TRIM(c.nombre_completo),
           c.telefono,
           c.telefono_alternativo,
           c.correo,
           c.direccion,
           c.creado_en
    FROM clientes c
    WHERE c.titular_id IS NULL
      AND NOT EXISTS (
          SELECT 1 FROM titulares t
          WHERE LOWER(TRIM(t.nombre_completo)) = LOWER(TRIM(c.nombre_completo))
            AND regexp_replace(t.telefono, '[^0-9]', '', 'g') = regexp_replace(c.telefono, '[^0-9]', '', 'g')
      )
    ORDER BY LOWER(TRIM(c.nombre_completo)), regexp_replace(c.telefono, '[^0-9]', '', 'g'), c.id ASC
    """,
    """
    UPDATE clientes c
    SET titular_id = t.id
    FROM titulares t
    WHERE c.titular_id IS NULL
      AND LOWER(TRIM(t.nombre_completo)) = LOWER(TRIM(c.nombre_completo))
      AND regexp_replace(t.telefono, '[^0-9]', '', 'g') = regexp_replace(c.telefono, '[^0-9]', '', 'g')
    """,
    # Garantizar por trigger BEFORE INSERT en clientes que siempre se asigne o cree automáticamente su titular_id
    """
    CREATE OR REPLACE FUNCTION tsee_asegurar_titular_cliente()
    RETURNS TRIGGER AS $$
    DECLARE
        v_titular_id INTEGER;
        v_tel_norm TEXT;
    BEGIN
        IF NEW.etiqueta_servicio IS NULL OR TRIM(NEW.etiqueta_servicio) = '' THEN
            NEW.etiqueta_servicio := 'Domicilio principal';
        END IF;

        IF NEW.titular_id IS NOT NULL THEN
            RETURN NEW;
        END IF;

        v_tel_norm := regexp_replace(COALESCE(NEW.telefono, ''), '[^0-9]', '', 'g');
        SELECT t.id INTO v_titular_id
        FROM titulares t
        WHERE LOWER(TRIM(t.nombre_completo)) = LOWER(TRIM(NEW.nombre_completo))
          AND regexp_replace(t.telefono, '[^0-9]', '', 'g') = v_tel_norm
        ORDER BY t.id ASC
        LIMIT 1;

        IF v_titular_id IS NULL THEN
            INSERT INTO titulares (nombre_completo, telefono, telefono_alternativo, correo, direccion_fiscal)
            VALUES (TRIM(NEW.nombre_completo), NEW.telefono, NEW.telefono_alternativo, NEW.correo, NEW.direccion)
            RETURNING id INTO v_titular_id;
        END IF;

        NEW.titular_id := v_titular_id;
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql;
    """,
    """
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_clientes_asegurar_titular') THEN
            CREATE TRIGGER trg_clientes_asegurar_titular
                BEFORE INSERT ON clientes
                FOR EACH ROW EXECUTE FUNCTION tsee_asegurar_titular_cliente();
        END IF;
    END $$;
    """,
    "ALTER TABLE clientes ALTER COLUMN titular_id SET NOT NULL",
]


def upgrade() -> None:
    for stmt in _DDL_0016:
        op.execute(stmt)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_clientes_asegurar_titular ON clientes")
    op.execute("DROP FUNCTION IF EXISTS tsee_asegurar_titular_cliente() CASCADE")
    op.execute("DROP INDEX IF EXISTS idx_clientes_titular_id")
    op.execute("ALTER TABLE clientes DROP COLUMN IF EXISTS etiqueta_servicio")
    op.execute("ALTER TABLE clientes DROP COLUMN IF EXISTS titular_id")
    op.execute("DROP TRIGGER IF EXISTS trg_titulares_updated_at ON titulares")
    op.execute("DROP TABLE IF EXISTS titulares CASCADE")
