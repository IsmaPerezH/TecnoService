import logging
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.crypto import encrypt_secret

logger = logging.getLogger(__name__)

REVISION_ESQUEMA_ACTUAL = "0012"

_DDL_IDEMPOTENTE = [
    "ALTER TABLE productos ADD COLUMN IF NOT EXISTS codigo_barras VARCHAR(100);",
    "ALTER TABLE productos ADD COLUMN IF NOT EXISTS direccion_mac VARCHAR(50);",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS tipo_antena VARCHAR(50) DEFAULT 'repetidor';",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS usuario VARCHAR(100);",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS password VARCHAR(255);",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS ssid VARCHAR(100);",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS canal VARCHAR(50);",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS frecuencia VARCHAR(50);",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS clave_precompartida VARCHAR(255);",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS mac VARCHAR(50);",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS pais VARCHAR(100) DEFAULT 'México';",
    "ALTER TABLE planes ADD COLUMN IF NOT EXISTS descripcion TEXT;",
    "ALTER TABLE planes ADD COLUMN IF NOT EXISTS limit_at_bajada_mbps INTEGER NOT NULL DEFAULT 1;",
    "ALTER TABLE planes ADD COLUMN IF NOT EXISTS limit_at_subida_mbps INTEGER NOT NULL DEFAULT 1;",
    "ALTER TABLE planes ADD COLUMN IF NOT EXISTS burst_limit_bajada_mbps INTEGER;",
    "ALTER TABLE planes ADD COLUMN IF NOT EXISTS burst_limit_subida_mbps INTEGER;",
    "ALTER TABLE planes ADD COLUMN IF NOT EXISTS burst_threshold_mbps INTEGER;",
    "ALTER TABLE planes ADD COLUMN IF NOT EXISTS burst_time_segundos INTEGER;",
    "ALTER TABLE planes ADD COLUMN IF NOT EXISTS prioridad INTEGER NOT NULL DEFAULT 8;",
    "ALTER TABLE clientes ALTER COLUMN pppoe_password TYPE VARCHAR(255);",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS modalidad_cobro VARCHAR(20) NOT NULL DEFAULT 'mensual';",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS fecha_instalacion DATE;",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS dia_ancla SMALLINT;",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS dias_semana JSONB;",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS mes_gratis BOOLEAN NOT NULL DEFAULT FALSE;",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS periodo_gratis_fin DATE;",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS fuera_de_horario BOOLEAN NOT NULL DEFAULT FALSE;",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS clasificacion_cliente VARCHAR(20);",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS poza_tierra BOOLEAN DEFAULT FALSE;",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS router_modelo VARCHAR(100);",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS router_user_default VARCHAR(50);",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS router_pass_default VARCHAR(255);",
    "ALTER TABLE clientes ALTER COLUMN router_pass_default TYPE VARCHAR(255);",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS router_user_custom VARCHAR(50);",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS router_pass_custom VARCHAR(255);",
    "ALTER TABLE clientes ALTER COLUMN router_pass_custom TYPE VARCHAR(255);",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS wifi_ssid VARCHAR(100);",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS wifi_password VARCHAR(255);",
    "ALTER TABLE clientes ALTER COLUMN wifi_password TYPE VARCHAR(255);",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS portal_password VARCHAR(255);",
    "ALTER TABLE clientes ALTER COLUMN portal_password TYPE VARCHAR(255);",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS antena_modelo VARCHAR(100);",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS antena_ip VARCHAR(50);",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS antena_mac VARCHAR(50);",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS antena_user VARCHAR(50);",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS antena_pass VARCHAR(255);",
    "ALTER TABLE clientes ALTER COLUMN antena_pass TYPE VARCHAR(255);",
    "ALTER TABLE pagos ADD COLUMN IF NOT EXISTS dias_cubiertos INTEGER;",
    "UPDATE clientes SET fecha_instalacion = fecha_registro WHERE fecha_instalacion IS NULL;",
    "UPDATE clientes SET dia_ancla = COALESCE(EXTRACT(DAY FROM fecha_vencimiento)::int, dia_pago, EXTRACT(DAY FROM fecha_registro)::int) WHERE dia_ancla IS NULL AND plan_id IS NOT NULL;",
    """
    CREATE TABLE IF NOT EXISTS vales_salida_campo (
        id SERIAL PRIMARY KEY,
        folio VARCHAR(50) NOT NULL UNIQUE,
        tecnico_id INTEGER NOT NULL REFERENCES usuarios(id),
        registrado_por_usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
        estado VARCHAR(20) NOT NULL DEFAULT 'pendiente',
        motivo TEXT,
        fecha_salida TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        fecha_liquidacion TIMESTAMP WITH TIME ZONE,
        notas_liquidacion TEXT
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS detalle_vales_salida (
        id SERIAL PRIMARY KEY,
        vale_id INTEGER NOT NULL REFERENCES vales_salida_campo(id) ON DELETE CASCADE,
        producto_id INTEGER NOT NULL REFERENCES productos(id),
        cantidad_entregada NUMERIC(10,2) NOT NULL,
        cantidad_utilizada NUMERIC(10,2) NOT NULL DEFAULT 0,
        cantidad_devuelta NUMERIC(10,2) NOT NULL DEFAULT 0
    );
    """,
    (
        "UPDATE sectores SET router_id = NULL WHERE router_id IN "
        "(SELECT id FROM routers WHERE nombre = 'Router Principal TSEE' AND password_enc = '');"
    ),
    "DELETE FROM routers WHERE nombre = 'Router Principal TSEE' AND password_enc = '';",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS puerto_ssh INTEGER NOT NULL DEFAULT 22;",
    """
    CREATE TABLE IF NOT EXISTS respaldos_mikrotik (
        id SERIAL PRIMARY KEY,
        router_id INTEGER REFERENCES routers(id) ON DELETE SET NULL,
        router_nombre VARCHAR(100) NOT NULL,
        router_host VARCHAR(255) NOT NULL,
        origen VARCHAR(20) NOT NULL DEFAULT 'manual',
        estado VARCHAR(20) NOT NULL DEFAULT 'ok',
        subcarpeta VARCHAR(150),
        archivo_rsc VARCHAR(255),
        tamano_rsc_bytes INTEGER,
        archivo_backup VARCHAR(255),
        tamano_backup_bytes INTEGER,
        sha256_rsc VARCHAR(64),
        drive_estado VARCHAR(20) NOT NULL DEFAULT 'omitido',
        drive_destino TEXT,
        drive_subido_en TIMESTAMP WITH TIME ZONE,
        drive_error TEXT,
        error_detalle TEXT,
        creado_por_usuario_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
        creado_en TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
    );
    """,
    "CREATE INDEX IF NOT EXISTS ix_respaldos_mikrotik_router_fecha ON respaldos_mikrotik (router_id, creado_en DESC);",
    "ALTER TABLE routers ALTER COLUMN host TYPE VARCHAR(255) USING split_part(host::text, '/', 1);",
    "ALTER TABLE respaldos_mikrotik ALTER COLUMN router_host TYPE VARCHAR(255);",
    """
    CREATE TABLE IF NOT EXISTS stock_tecnicos (
        id SERIAL PRIMARY KEY,
        tecnico_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
        producto_id INTEGER NOT NULL REFERENCES productos(id) ON DELETE RESTRICT,
        cantidad NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (cantidad >= 0),
        actualizado_en TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        CONSTRAINT uq_stock_tecnico_producto UNIQUE (tecnico_id, producto_id)
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_stock_tecnicos_tecnico ON stock_tecnicos (tecnico_id);",
    """
    CREATE TABLE IF NOT EXISTS respaldos_bd (
        id SERIAL PRIMARY KEY,
        nombre_base VARCHAR(100) NOT NULL,
        origen VARCHAR(20) NOT NULL DEFAULT 'manual',
        metodo VARCHAR(30) NOT NULL DEFAULT 'pg_dump',
        estado VARCHAR(20) NOT NULL DEFAULT 'ok',
        archivo VARCHAR(255),
        tamano_bytes BIGINT,
        sha256 VARCHAR(64),
        drive_estado VARCHAR(20) NOT NULL DEFAULT 'omitido',
        drive_destino TEXT,
        drive_subido_en TIMESTAMP WITH TIME ZONE,
        drive_error TEXT,
        error_detalle TEXT,
        creado_por_usuario_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
        creado_en TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
    );
    """,
    "CREATE INDEX IF NOT EXISTS ix_respaldos_bd_fecha ON respaldos_bd (creado_en DESC);",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS modo_control VARCHAR(30) NOT NULL DEFAULT 'simple_queue';",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS modo_corte VARCHAR(30) NOT NULL DEFAULT 'address_list';",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS lista_morosos VARCHAR(60) NOT NULL DEFAULT 'morosos';",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS queue_parent_down VARCHAR(80) NOT NULL DEFAULT 'Download';",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS queue_parent_up VARCHAR(80) NOT NULL DEFAULT 'Upload';",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS queue_type_down VARCHAR(80) NOT NULL DEFAULT 'default-small';",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS queue_type_up VARCHAR(80) NOT NULL DEFAULT 'default-small';",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS interfaz_lan VARCHAR(80);",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS interfaz_wan VARCHAR(80);",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS prefijo_address_list VARCHAR(40) NOT NULL DEFAULT 'TSEE_PLAN_';",
    "ALTER TABLE routers ADD COLUMN IF NOT EXISTS amarre_arp BOOLEAN NOT NULL DEFAULT FALSE;",
    "ALTER TABLE routers DROP CONSTRAINT IF EXISTS chk_routers_modo_control;",
    "ALTER TABLE routers ADD CONSTRAINT chk_routers_modo_control CHECK (modo_control IN ('simple_queue', 'pppoe', 'pcq_address_list', 'queue_tree_cliente', 'solo_corte'));",
    "ALTER TABLE routers DROP CONSTRAINT IF EXISTS chk_routers_modo_corte;",
    "ALTER TABLE routers ADD CONSTRAINT chk_routers_modo_corte CHECK (modo_corte IN ('address_list', 'pppoe_disable', 'pppoe_address_list'));",
    "ALTER TABLE clientes ALTER COLUMN tipo_conexion TYPE VARCHAR(30);",
    "ALTER TABLE clientes ALTER COLUMN tipo_conexion SET DEFAULT 'auto';",
    "ALTER TABLE clientes DROP CONSTRAINT IF EXISTS chk_clientes_tipo_conexion;",
    "ALTER TABLE clientes ADD CONSTRAINT chk_clientes_tipo_conexion CHECK (tipo_conexion IN ('auto', 'simple_queue', 'pppoe', 'pcq_address_list', 'queue_tree_cliente', 'solo_corte'));",
    "UPDATE clientes SET tipo_conexion = 'auto' WHERE tipo_conexion = 'simple_queue';",
    "CREATE INDEX IF NOT EXISTS idx_clientes_estado_tipo_venc ON clientes (estado, tipo_cliente_id, fecha_vencimiento) WHERE estado <> 'cancelado';",
    "CREATE INDEX IF NOT EXISTS idx_clientes_sector_activo ON clientes (sector_id, estado) WHERE estado <> 'cancelado';",
    "CREATE INDEX IF NOT EXISTS idx_clientes_gps_activos ON clientes (id) WHERE latitud IS NOT NULL AND longitud IS NOT NULL AND estado <> 'cancelado';",
]

_COLUMNAS_SECRETOS_CLIENTE = (
    "portal_password",
    "pppoe_password",
    "router_pass_default",
    "router_pass_custom",
    "wifi_password",
    "antena_pass",
)


async def verificar_y_sincronizar_esquema(session: AsyncSession) -> None:
    await session.execute(text("SELECT 1"))
    await session.execute(
        text("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)")
    )
    rev_actual = (await session.execute(text("SELECT version_num FROM alembic_version LIMIT 1"))).scalar()

    if rev_actual != REVISION_ESQUEMA_ACTUAL:
        try:
            await session.execute(text("ALTER TYPE metodo_pago_enum ADD VALUE IF NOT EXISTS 'tarjeta';"))
        except Exception as exc:
            logger.debug("Valor 'tarjeta' ya presente en metodo_pago_enum: %s", exc)

        for sentencia in _DDL_IDEMPOTENTE:
            await session.execute(text(sentencia))

        try:
            async with session.begin_nested():
                await session.execute(text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_clientes_ip_asignada_activa "
                    "ON clientes (ip_asignada) "
                    "WHERE ip_asignada IS NOT NULL AND estado <> 'cancelado';"
                ))
        except Exception as exc:
            logger.warning("No se pudo crear uq_clientes_ip_asignada_activa (posibles duplicados previos): %s", exc)

        try:
            async with session.begin_nested():
                await session.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm;"))
                await session.execute(text(
                    "CREATE INDEX IF NOT EXISTS idx_clientes_nombre_trgm "
                    "ON clientes USING gin (nombre_completo gin_trgm_ops);"
                ))
                await session.execute(text(
                    "CREATE INDEX IF NOT EXISTS idx_clientes_telefono_trgm "
                    "ON clientes USING gin (telefono gin_trgm_ops);"
                ))
        except Exception as exc:
            logger.warning("No se pudieron habilitar índices pg_trgm en clientes: %s", exc)

        await session.execute(text("DELETE FROM alembic_version"))
        await session.execute(
            text("INSERT INTO alembic_version (version_num) VALUES (:rev)"),
            {"rev": REVISION_ESQUEMA_ACTUAL},
        )
        logger.info("Esquema sincronizado a revision %s", REVISION_ESQUEMA_ACTUAL)

    await recifrar_portal_passwords(session)
    await session.commit()


async def recifrar_portal_passwords(session: AsyncSession) -> int:
    for col in _COLUMNAS_SECRETOS_CLIENTE:
        await session.execute(text(f"ALTER TABLE clientes ALTER COLUMN {col} TYPE VARCHAR(255)"))

    total = 0
    for col in _COLUMNAS_SECRETOS_CLIENTE:
        filas = (await session.execute(text(
            f"SELECT id, {col} FROM clientes "
            f"WHERE {col} IS NOT NULL AND {col} <> '' "
            f"AND {col} NOT LIKE 'gAAAAA%'"
        ))).all()
        for cliente_id, valor in filas:
            await session.execute(
                text(f"UPDATE clientes SET {col} = :v WHERE id = :id"),
                {"v": encrypt_secret(valor.strip()), "id": cliente_id},
            )
            total += 1
    if total:
        logger.info("Secretos de clientes cifrados en reposo: %d", total)
    return total
