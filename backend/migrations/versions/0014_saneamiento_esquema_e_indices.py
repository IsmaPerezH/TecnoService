"""Saneamiento de esquema, restricciones CHECK faltantes, índices duplicados y pg_stat_statements."""
from typing import Sequence, Union
from alembic import op

revision: str = "0014"
down_revision: Union[str, None] = "0013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DDL_0014 = [
    "CREATE EXTENSION IF NOT EXISTS pg_trgm",
    """
    DO $$
    BEGIN
        CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
    EXCEPTION WHEN OTHERS THEN
        RAISE NOTICE 'pg_stat_statements no disponible en este entorno: %', SQLERRM;
    END $$;
    """,
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS poza_tierra BOOLEAN DEFAULT FALSE",
    "UPDATE clientes SET poza_tierra = FALSE WHERE poza_tierra IS NULL",
    "ALTER TABLE clientes ALTER COLUMN poza_tierra SET DEFAULT FALSE",
    "ALTER TABLE clientes ALTER COLUMN poza_tierra SET NOT NULL",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS clasificacion_cliente VARCHAR(20)",
    # Consolidación de índices duplicados o redundantes y alta del faltante
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_promesa_activa_por_cliente ON promesas_pago (cliente_id) WHERE estado = 'activa'",
    "DROP INDEX IF EXISTS uq_promesa_activa_cliente",
    "CREATE INDEX IF NOT EXISTS idx_sectores_router_id ON sectores (router_id)",
    "DROP INDEX IF EXISTS idx_sectores_router",
    "DROP INDEX IF EXISTS idx_routers_host",
    "CREATE INDEX IF NOT EXISTS idx_productos_codigo_barras ON productos (codigo_barras)",
    # Limpieza de incidentes abiertos inválidos (sin clientes) o duplicados antes del índice único parcial
    """
    UPDATE sector_incidentes
    SET estado_falla = 'falso_positivo',
        resuelto_en = COALESCE(resuelto_en, NOW()),
        duracion_minutos = COALESCE(duracion_minutos, 0),
        notas = TRIM(COALESCE(notas, '') || ' [Cerrado en saneamiento 0014: sector sin clientes activos]')
    WHERE estado_falla = 'abierto' AND total_clientes = 0
    """,
    """
    WITH abiertos_ordenados AS (
        SELECT id,
               ROW_NUMBER() OVER (PARTITION BY sector_id ORDER BY iniciado_en DESC, id DESC) AS rn
        FROM sector_incidentes
        WHERE estado_falla = 'abierto'
    )
    UPDATE sector_incidentes si
    SET estado_falla = 'resuelto',
        resuelto_en = COALESCE(si.resuelto_en, NOW()),
        duracion_minutos = COALESCE(
            si.duracion_minutos,
            GREATEST(1, EXTRACT(EPOCH FROM (NOW() - si.iniciado_en))::int / 60)
        ),
        notas = TRIM(COALESCE(si.notas, '') || ' [Cerrado por deduplicación de incidente abierto]')
    FROM abiertos_ordenados ao
    WHERE si.id = ao.id AND ao.rn > 1
    """,
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_sector_incidente_abierto ON sector_incidentes (sector_id) WHERE estado_falla = 'abierto'",
    # Restricciones CHECK faltantes en bases migradas incrementalmente
    """
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_clientes_dia_ancla') THEN
            ALTER TABLE clientes ADD CONSTRAINT chk_clientes_dia_ancla
                CHECK (dia_ancla IS NULL OR (dia_ancla BETWEEN 1 AND 31));
        END IF;

        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_clientes_modalidad') THEN
            ALTER TABLE clientes ADD CONSTRAINT chk_clientes_modalidad
                CHECK (modalidad_cobro IN ('mensual', 'diario'));
        END IF;

        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_clientes_clasificacion') THEN
            ALTER TABLE clientes ADD CONSTRAINT chk_clientes_clasificacion
                CHECK (clasificacion_cliente IS NULL OR clasificacion_cliente IN ('bueno', 'regular', 'malo'));
        END IF;

        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_planes_valores') THEN
            ALTER TABLE planes ADD CONSTRAINT chk_planes_valores
                CHECK (
                    velocidad_bajada_mbps > 0 AND velocidad_subida_mbps > 0 AND
                    limit_at_bajada_mbps <= velocidad_bajada_mbps AND
                    limit_at_subida_mbps <= velocidad_subida_mbps AND
                    precio >= 0
                );
        END IF;

        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_planes_prioridad') THEN
            ALTER TABLE planes ADD CONSTRAINT chk_planes_prioridad
                CHECK (prioridad BETWEEN 1 AND 8);
        END IF;

        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_routers_puerto_ssh') THEN
            ALTER TABLE routers ADD CONSTRAINT chk_routers_puerto_ssh
                CHECK (puerto_ssh BETWEEN 1 AND 65535);
        END IF;

        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_vales_estado') THEN
            ALTER TABLE vales_salida_campo ADD CONSTRAINT chk_vales_estado
                CHECK (estado IN ('pendiente', 'liquidado', 'cancelado'));
        END IF;

        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_det_vales_cantidades') THEN
            ALTER TABLE detalle_vales_salida ADD CONSTRAINT chk_det_vales_cantidades
                CHECK (
                    cantidad_entregada > 0 AND
                    cantidad_utilizada >= 0 AND
                    cantidad_devuelta >= 0 AND
                    (cantidad_utilizada + cantidad_devuelta) <= cantidad_entregada
                );
        END IF;
    END $$;
    """,
    # Trigger updated_at faltante en stock_tecnicos
    """
    DO $$
    BEGIN
        IF EXISTS (SELECT 1 FROM pg_proc WHERE proname = 'tsee_set_updated_at')
           AND NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_stock_tecnicos_updated_at') THEN
            CREATE TRIGGER trg_stock_tecnicos_updated_at
                BEFORE UPDATE ON stock_tecnicos
                FOR EACH ROW EXECUTE FUNCTION tsee_set_updated_at();
        END IF;
    END $$;
    """,
]


def upgrade() -> None:
    for stmt in _DDL_0014:
        op.execute(stmt)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_stock_tecnicos_updated_at ON stock_tecnicos")
    op.execute("ALTER TABLE detalle_vales_salida DROP CONSTRAINT IF EXISTS chk_det_vales_cantidades")
    op.execute("ALTER TABLE vales_salida_campo DROP CONSTRAINT IF EXISTS chk_vales_estado")
    op.execute("DROP INDEX IF EXISTS uq_sector_incidente_abierto")
