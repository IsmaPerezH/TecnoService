"""Normalización 3FN de clientes: extraer hardware/credenciales a instalacion_equipos_red y consolidar identidad en titulares."""
from typing import Sequence, Union
from alembic import op

revision: str = "0017"
down_revision: Union[str, None] = "0016"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DDL_0017 = [
    # 1. Mover portal_password y clasificacion_cliente a titulares
    "ALTER TABLE titulares ADD COLUMN IF NOT EXISTS portal_password VARCHAR(255) NULL",
    "ALTER TABLE titulares ADD COLUMN IF NOT EXISTS clasificacion_cliente VARCHAR(20) NULL",
    """
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_titulares_clasificacion') THEN
            ALTER TABLE titulares ADD CONSTRAINT chk_titulares_clasificacion
                CHECK (clasificacion_cliente IS NULL OR clasificacion_cliente IN ('bueno', 'regular', 'malo'));
        END IF;
    END $$;
    """,
    """
    UPDATE titulares t
    SET portal_password = COALESCE(t.portal_password, sub.portal_password),
        clasificacion_cliente = COALESCE(t.clasificacion_cliente, sub.clasificacion_cliente)
    FROM (
        SELECT DISTINCT ON (c.titular_id)
               c.titular_id,
               NULLIF(c.portal_password, '') AS portal_password,
               NULLIF(c.clasificacion_cliente, '') AS clasificacion_cliente
        FROM clientes c
        WHERE c.titular_id IS NOT NULL
        ORDER BY c.titular_id,
                 (c.portal_password IS NOT NULL AND c.portal_password <> '') DESC,
                 (c.clasificacion_cliente IS NOT NULL) DESC,
                 c.id ASC
    ) sub
    WHERE t.id = sub.titular_id
    """,
    # 2. Crear tabla normalizada 1:1 instalacion_equipos_red para CPE, WiFi y poza_tierra
    """
    CREATE TABLE IF NOT EXISTS instalacion_equipos_red (
        id SERIAL PRIMARY KEY,
        cliente_id INTEGER NOT NULL UNIQUE REFERENCES clientes(id) ON DELETE CASCADE,
        poza_tierra BOOLEAN NOT NULL DEFAULT FALSE,
        router_modelo VARCHAR(100) NULL,
        router_user_default VARCHAR(50) NULL,
        router_pass_default VARCHAR(255) NULL,
        router_user_custom VARCHAR(50) NULL,
        router_pass_custom VARCHAR(255) NULL,
        wifi_ssid VARCHAR(100) NULL,
        wifi_password VARCHAR(255) NULL,
        antena_modelo VARCHAR(100) NULL,
        antena_ip VARCHAR(50) NULL,
        antena_mac VARCHAR(50) NULL,
        antena_user VARCHAR(50) NULL,
        antena_pass VARCHAR(255) NULL,
        creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    DO $$
    BEGIN
        IF EXISTS (SELECT 1 FROM pg_proc WHERE proname = 'tsee_set_updated_at')
           AND NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_inst_eq_red_updated_at') THEN
            CREATE TRIGGER trg_inst_eq_red_updated_at
                BEFORE UPDATE ON instalacion_equipos_red
                FOR EACH ROW EXECUTE FUNCTION tsee_set_updated_at();
        END IF;
    END $$;
    """,
    """
    INSERT INTO instalacion_equipos_red (
        cliente_id, poza_tierra,
        router_modelo, router_user_default, router_pass_default,
        router_user_custom, router_pass_custom, wifi_ssid, wifi_password,
        antena_modelo, antena_ip, antena_mac, antena_user, antena_pass
    )
    SELECT c.id,
           COALESCE(c.poza_tierra, FALSE),
           c.router_modelo, c.router_user_default, c.router_pass_default,
           c.router_user_custom, c.router_pass_custom, c.wifi_ssid, c.wifi_password,
           c.antena_modelo, c.antena_ip, c.antena_mac, c.antena_user, c.antena_pass
    FROM clientes c
    WHERE (
        COALESCE(c.poza_tierra, FALSE) = TRUE
        OR c.router_modelo IS NOT NULL OR c.router_user_default IS NOT NULL OR c.router_pass_default IS NOT NULL
        OR c.router_user_custom IS NOT NULL OR c.router_pass_custom IS NOT NULL
        OR c.wifi_ssid IS NOT NULL OR c.wifi_password IS NOT NULL
        OR c.antena_modelo IS NOT NULL OR c.antena_ip IS NOT NULL OR c.antena_mac IS NOT NULL
        OR c.antena_user IS NOT NULL OR c.antena_pass IS NOT NULL
    )
    ON CONFLICT (cliente_id) DO NOTHING
    """,
    # 3. Retirar trigger e índices obsoletos de columnas eliminadas en clientes
    "DROP TRIGGER IF EXISTS trg_clientes_asegurar_titular ON clientes",
    "DROP FUNCTION IF EXISTS tsee_asegurar_titular_cliente() CASCADE",
    "DROP INDEX IF EXISTS idx_clientes_nombre_trgm",
    "DROP INDEX IF EXISTS idx_clientes_telefono_trgm",
    "DROP INDEX IF EXISTS idx_clientes_telefono",
    "DROP INDEX IF EXISTS idx_clientes_telefono_alt",
    "CREATE INDEX IF NOT EXISTS idx_titulares_telefono_trgm ON titulares USING gin (telefono gin_trgm_ops)",
    "ALTER TABLE clientes DROP CONSTRAINT IF EXISTS chk_clientes_clasificacion",
    # 4. Eliminar de clientes las 19 columnas redundantes ya normalizadas en titulares e instalacion_equipos_red
    "ALTER TABLE clientes DROP COLUMN IF EXISTS nombre_completo",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS telefono",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS telefono_alternativo",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS correo",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS portal_password",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS clasificacion_cliente",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS poza_tierra",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS router_modelo",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS router_user_default",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS router_pass_default",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS router_user_custom",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS router_pass_custom",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS wifi_ssid",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS wifi_password",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS antena_modelo",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS antena_ip",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS antena_mac",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS antena_user",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS antena_pass",
]


def upgrade() -> None:
    for stmt in _DDL_0017:
        op.execute(stmt)


def downgrade() -> None:
    # No se recomienda revertir destructivamente; requiere recrear columnas en clientes
    pass
