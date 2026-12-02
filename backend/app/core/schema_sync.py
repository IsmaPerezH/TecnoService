"""Asegura columnas e índices faltantes en la base de datos al iniciar."""

import logging
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.crypto import encrypt_secret

logger = logging.getLogger(__name__)

REVISION_ESQUEMA_ACTUAL = "0021"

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
    "CREATE INDEX IF NOT EXISTS idx_notificaciones_cliente_tipo_fecha ON notificaciones (cliente_id, tipo, programado_en DESC);",
    "CREATE INDEX IF NOT EXISTS idx_ventas_fecha_estado ON ventas (fecha_venta DESC, estado);",
    "CREATE INDEX IF NOT EXISTS idx_vales_tecnico_estado ON vales_salida_campo (tecnico_id, estado);",
    "CREATE INDEX IF NOT EXISTS idx_detalle_venta_venta ON detalle_venta (venta_id);",
    "CREATE INDEX IF NOT EXISTS idx_detalle_orden_orden ON detalle_orden_servicio (orden_servicio_id);",
    "CREATE INDEX IF NOT EXISTS idx_detalle_vales_vale ON detalle_vales_salida (vale_id);",
    "CREATE INDEX IF NOT EXISTS idx_logs_auditoria_fecha ON logs_auditoria (fecha DESC, id DESC);",
    "CREATE INDEX IF NOT EXISTS idx_sectores_router_id ON sectores (router_id);",
    "DROP INDEX IF EXISTS idx_sectores_router;",
    "DROP INDEX IF EXISTS idx_routers_host;",
    "CREATE INDEX IF NOT EXISTS idx_productos_codigo_barras ON productos (codigo_barras);",
    "CREATE INDEX IF NOT EXISTS idx_clientes_telefono_alt ON clientes (telefono_alternativo) WHERE telefono_alternativo IS NOT NULL;",
    (
        "UPDATE sector_incidentes "
        "SET estado_falla = 'falso_positivo', "
        "resuelto_en = COALESCE(resuelto_en, NOW()), "
        "duracion_minutos = COALESCE(duracion_minutos, 0), "
        "notas = TRIM(COALESCE(notas, '') || ' [Cerrado en saneamiento 0014: sector sin clientes activos]') "
        "WHERE estado_falla = 'abierto' AND total_clientes = 0;"
    ),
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
    WHERE si.id = ao.id AND ao.rn > 1;
    """,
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
                    limit_at_subida_mbps <= velocidad_subida_mbps AND precio >= 0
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
                    cantidad_entregada > 0 AND cantidad_utilizada >= 0 AND cantidad_devuelta >= 0
                    AND (cantidad_utilizada + cantidad_devuelta) <= cantidad_entregada
                );
        END IF;
        IF EXISTS (SELECT 1 FROM pg_proc WHERE proname = 'tsee_set_updated_at')
           AND NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_stock_tecnicos_updated_at') THEN
            CREATE TRIGGER trg_stock_tecnicos_updated_at
                BEFORE UPDATE ON stock_tecnicos
                FOR EACH ROW EXECUTE FUNCTION tsee_set_updated_at();
        END IF;
    END $$;
    """,
    "ALTER TABLE detalle_venta ADD COLUMN IF NOT EXISTS costo_unitario_snapshot NUMERIC(10,2) NOT NULL DEFAULT 0.00;",
    "ALTER TABLE detalle_orden_servicio ADD COLUMN IF NOT EXISTS costo_unitario_snapshot NUMERIC(10,2) NOT NULL DEFAULT 0.00;",
    (
        "UPDATE detalle_venta dv SET costo_unitario_snapshot = p.precio_costo "
        "FROM productos p WHERE p.id = dv.producto_id AND dv.costo_unitario_snapshot = 0 AND p.precio_costo > 0;"
    ),
    (
        "UPDATE detalle_orden_servicio dos SET costo_unitario_snapshot = p.precio_costo "
        "FROM productos p WHERE p.id = dos.producto_id AND dos.costo_unitario_snapshot = 0 AND p.precio_costo > 0;"
    ),
    "ALTER TABLE movimientos_inventario ADD COLUMN IF NOT EXISTS ubicacion VARCHAR(20) NOT NULL DEFAULT 'bodega';",
    "ALTER TABLE movimientos_inventario ADD COLUMN IF NOT EXISTS tecnico_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL;",
    "ALTER TABLE movimientos_inventario ADD COLUMN IF NOT EXISTS stock_antes NUMERIC(10,2);",
    "ALTER TABLE movimientos_inventario ADD COLUMN IF NOT EXISTS stock_despues NUMERIC(10,2);",
    "ALTER TABLE movimientos_inventario ADD COLUMN IF NOT EXISTS costo_unitario NUMERIC(10,2);",
    "CREATE INDEX IF NOT EXISTS idx_movimientos_prod_ubic_fecha ON movimientos_inventario (producto_id, ubicacion, id DESC);",
    (
        "UPDATE movimientos_inventario m "
        "SET ubicacion = 'vale_campo', tecnico_id = COALESCE(m.tecnico_id, o.tecnico_id) "
        "FROM ordenes_servicio o "
        "WHERE m.orden_servicio_id = o.id AND m.ubicacion = 'bodega' AND m.motivo LIKE '%[Kit VAL-%';"
    ),
    "UPDATE movimientos_inventario SET tipo = 'ajuste_salida' WHERE tipo = 'salida_venta' AND venta_id IS NULL;",
    "ALTER TABLE movimientos_inventario DROP CONSTRAINT IF EXISTS chk_mov_exclusividad;",
    """
    ALTER TABLE movimientos_inventario ADD CONSTRAINT chk_mov_exclusividad CHECK (
        (tipo = 'salida_venta'
            AND venta_id IS NOT NULL
            AND orden_servicio_id IS NULL AND detalle_orden_id IS NULL)
        OR
        (tipo = 'salida_instalacion'
            AND orden_servicio_id IS NOT NULL
            AND venta_id IS NULL AND detalle_venta_id IS NULL)
        OR
        (tipo IN ('entrada', 'devolucion', 'ajuste_entrada', 'ajuste_salida')
            AND venta_id IS NULL AND orden_servicio_id IS NULL
            AND detalle_venta_id IS NULL AND detalle_orden_id IS NULL)
    );
    """,
    """
    INSERT INTO movimientos_inventario (
        producto_id, tipo, ubicacion, tecnico_id, cantidad,
        stock_antes, stock_despues, costo_unitario, motivo, usuario_id, fecha
    )
    SELECT st.producto_id, 'entrada'::tipo_mov_enum, 'camioneta', st.tecnico_id, st.cantidad,
           0.00, st.cantidad, p.precio_costo,
           'Apertura trazabilidad de bodega móvil (camioneta técnico #' || st.tecnico_id || ')',
           1, st.actualizado_en
    FROM stock_tecnicos st
    JOIN productos p ON p.id = st.producto_id
    WHERE st.cantidad > 0
      AND NOT EXISTS (
          SELECT 1 FROM movimientos_inventario m
          WHERE m.producto_id = st.producto_id AND m.ubicacion = 'camioneta' AND m.tecnico_id = st.tecnico_id
      );
    """,
    (
        "UPDATE movimientos_inventario m SET costo_unitario = p.precio_costo "
        "FROM productos p WHERE p.id = m.producto_id AND m.costo_unitario IS NULL;"
    ),
    """
    WITH saldos AS (
        SELECT m.id,
               SUM(CASE WHEN m.tipo IN ('entrada', 'devolucion', 'ajuste_entrada') THEN m.cantidad ELSE -m.cantidad END)
                   OVER (PARTITION BY m.producto_id, m.ubicacion, COALESCE(m.tecnico_id, 0) ORDER BY m.fecha ASC, m.id ASC) AS saldo_despues,
               CASE WHEN m.tipo IN ('entrada', 'devolucion', 'ajuste_entrada') THEN m.cantidad ELSE -m.cantidad END AS delta
        FROM movimientos_inventario m
        WHERE m.ubicacion IN ('bodega', 'camioneta')
    )
    UPDATE movimientos_inventario m
    SET stock_despues = s.saldo_despues, stock_antes = s.saldo_despues - s.delta
    FROM saldos s
    WHERE m.id = s.id AND (m.stock_antes IS NULL OR m.stock_despues IS NULL);
    """,
    """
    CREATE TABLE IF NOT EXISTS historial_estado_cliente (
        id BIGSERIAL PRIMARY KEY,
        cliente_id INTEGER NOT NULL REFERENCES clientes(id) ON DELETE CASCADE,
        estado_anterior estado_cliente_enum NULL,
        estado_nuevo estado_cliente_enum NOT NULL,
        plan_anterior_id INTEGER NULL REFERENCES planes(id) ON DELETE SET NULL,
        plan_nuevo_id INTEGER NULL REFERENCES planes(id) ON DELETE SET NULL,
        precio_anterior NUMERIC(10,2) NULL,
        precio_nuevo NUMERIC(10,2) NULL,
        sector_id INTEGER NULL REFERENCES sectores(id) ON DELETE SET NULL,
        tipo_evento VARCHAR(30) NOT NULL,
        origen VARCHAR(50) NOT NULL DEFAULT 'sistema',
        usuario_id INTEGER NULL REFERENCES usuarios(id) ON DELETE SET NULL,
        motivo TEXT NULL,
        fecha TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        CONSTRAINT chk_hist_cli_evento CHECK (
            tipo_evento IN ('alta', 'activacion', 'suspension', 'reactivacion', 'cancelacion', 'cambio_plan', 'cambio_tarifa', 'actualizacion')
        )
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_hist_estado_cliente_fecha ON historial_estado_cliente (cliente_id, fecha DESC, id DESC);",
    "CREATE INDEX IF NOT EXISTS idx_hist_estado_evento_fecha ON historial_estado_cliente (tipo_evento, fecha DESC);",
    """
    CREATE OR REPLACE FUNCTION tsee_registrar_historial_cliente()
    RETURNS TRIGGER AS $$
    DECLARE
        v_evento VARCHAR(30);
        v_origen VARCHAR(50);
        v_usuario_txt TEXT;
        v_usuario_id INTEGER;
        v_motivo TEXT;
    BEGIN
        v_origen := COALESCE(NULLIF(current_setting('tsee.origen_cambio', true), ''), 'sistema');
        v_usuario_txt := NULLIF(current_setting('tsee.usuario_id', true), '');
        v_motivo := NULLIF(current_setting('tsee.motivo_cambio', true), '');
        IF v_usuario_txt IS NOT NULL AND v_usuario_txt ~ '^[0-9]+$' THEN
            v_usuario_id := v_usuario_txt::integer;
        ELSE
            v_usuario_id := NULL;
        END IF;
        IF TG_OP = 'INSERT' THEN
            INSERT INTO historial_estado_cliente (
                cliente_id, estado_anterior, estado_nuevo, plan_anterior_id, plan_nuevo_id,
                precio_anterior, precio_nuevo, sector_id, tipo_evento, origen, usuario_id, motivo, fecha
            ) VALUES (
                NEW.id, NULL, NEW.estado, NULL, NEW.plan_id,
                NULL, NEW.precio_contratado, NEW.sector_id, 'alta', v_origen, v_usuario_id,
                COALESCE(v_motivo, 'Alta inicial de cliente'), COALESCE(NEW.creado_en, NOW())
            );
            RETURN NEW;
        ELSIF TG_OP = 'UPDATE' THEN
            IF OLD.estado IS DISTINCT FROM NEW.estado
               OR OLD.plan_id IS DISTINCT FROM NEW.plan_id
               OR OLD.precio_contratado IS DISTINCT FROM NEW.precio_contratado THEN
                IF OLD.estado IS DISTINCT FROM NEW.estado THEN
                    IF NEW.estado = 'cancelado' THEN v_evento := 'cancelacion';
                    ELSIF NEW.estado = 'suspendido' THEN v_evento := 'suspension';
                    ELSIF NEW.estado = 'activo' AND OLD.estado = 'suspendido' THEN v_evento := 'reactivacion';
                    ELSIF NEW.estado = 'activo' AND OLD.estado = 'pendiente' THEN v_evento := 'activacion';
                    ELSE v_evento := 'actualizacion';
                    END IF;
                ELSIF OLD.plan_id IS DISTINCT FROM NEW.plan_id THEN
                    v_evento := 'cambio_plan';
                ELSE
                    v_evento := 'cambio_tarifa';
                END IF;
                INSERT INTO historial_estado_cliente (
                    cliente_id, estado_anterior, estado_nuevo, plan_anterior_id, plan_nuevo_id,
                    precio_anterior, precio_nuevo, sector_id, tipo_evento, origen, usuario_id, motivo
                ) VALUES (
                    NEW.id, OLD.estado, NEW.estado, OLD.plan_id, NEW.plan_id,
                    OLD.precio_contratado, NEW.precio_contratado, NEW.sector_id, v_evento, v_origen, v_usuario_id, v_motivo
                );
            END IF;
            RETURN NEW;
        END IF;
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql;
    """,
    """
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_det_venta_costo_snap') THEN
            ALTER TABLE detalle_venta ADD CONSTRAINT chk_det_venta_costo_snap CHECK (costo_unitario_snapshot >= 0);
        END IF;
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_det_orden_costo_snap') THEN
            ALTER TABLE detalle_orden_servicio ADD CONSTRAINT chk_det_orden_costo_snap CHECK (costo_unitario_snapshot >= 0);
        END IF;
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_mov_ubicacion') THEN
            ALTER TABLE movimientos_inventario ADD CONSTRAINT chk_mov_ubicacion CHECK (ubicacion IN ('bodega', 'camioneta', 'vale_campo'));
        END IF;
        IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_clientes_historial_estado') THEN
            CREATE TRIGGER trg_clientes_historial_estado
                AFTER INSERT OR UPDATE ON clientes
                FOR EACH ROW EXECUTE FUNCTION tsee_registrar_historial_cliente();
        END IF;
    END $$;
    """,
    """
    INSERT INTO historial_estado_cliente (
        cliente_id, estado_anterior, estado_nuevo, plan_anterior_id, plan_nuevo_id,
        precio_anterior, precio_nuevo, sector_id, tipo_evento, origen, usuario_id, motivo, fecha
    )
    SELECT c.id, NULL, 'activo'::estado_cliente_enum, NULL, c.plan_id,
           NULL, c.precio_contratado, c.sector_id, 'alta', 'migracion_0015', NULL,
           'Registro base inicial reconstruido', c.creado_en
    FROM clientes c
    WHERE NOT EXISTS (SELECT 1 FROM historial_estado_cliente h WHERE h.cliente_id = c.id);
    """,
    """
    INSERT INTO historial_estado_cliente (
        cliente_id, estado_anterior, estado_nuevo, plan_anterior_id, plan_nuevo_id,
        precio_anterior, precio_nuevo, sector_id, tipo_evento, origen, usuario_id, motivo, fecha
    )
    SELECT l.referencia_id,
           (l.datos_anteriores->>'estado')::estado_cliente_enum,
           (l.datos_nuevos->>'estado')::estado_cliente_enum,
           c.plan_id, c.plan_id, c.precio_contratado, c.precio_contratado, c.sector_id,
           CASE
               WHEN (l.datos_nuevos->>'estado') = 'suspendido' THEN 'suspension'
               WHEN (l.datos_nuevos->>'estado') = 'activo' THEN 'reactivacion'
               WHEN (l.datos_nuevos->>'estado') = 'cancelado' THEN 'cancelacion'
               ELSE 'actualizacion'
           END,
           LOWER(l.modulo), l.usuario_id,
           'Reconstruido desde auditoría: ' || l.accion, l.fecha
    FROM logs_auditoria l
    JOIN clientes c ON c.id = l.referencia_id
    WHERE l.referencia_tabla = 'clientes'
      AND (l.datos_anteriores->>'estado') IN ('activo', 'suspendido', 'pendiente', 'cancelado')
      AND (l.datos_nuevos->>'estado') IN ('activo', 'suspendido', 'pendiente', 'cancelado')
      AND (l.datos_anteriores->>'estado') IS DISTINCT FROM (l.datos_nuevos->>'estado')
      AND NOT EXISTS (
          SELECT 1 FROM historial_estado_cliente h
          WHERE h.cliente_id = l.referencia_id AND h.fecha = l.fecha
      )
    ORDER BY l.fecha ASC, l.id ASC;
    """,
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
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_titulares_telefono ON titulares (telefono);",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS titular_id INTEGER REFERENCES titulares(id) ON DELETE RESTRICT;",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS etiqueta_servicio VARCHAR(80) NOT NULL DEFAULT 'Domicilio principal';",
    "CREATE INDEX IF NOT EXISTS idx_clientes_titular_id ON clientes (titular_id);",
    """
    INSERT INTO titulares (nombre_completo, telefono, telefono_alternativo, correo, direccion_fiscal, creado_en)
    SELECT DISTINCT ON (LOWER(TRIM(c.nombre_completo)), regexp_replace(c.telefono, '[^0-9]', '', 'g'))
           TRIM(c.nombre_completo), c.telefono, c.telefono_alternativo, c.correo, c.direccion, c.creado_en
    FROM clientes c
    WHERE c.titular_id IS NULL
      AND NOT EXISTS (
          SELECT 1 FROM titulares t
          WHERE LOWER(TRIM(t.nombre_completo)) = LOWER(TRIM(c.nombre_completo))
            AND regexp_replace(t.telefono, '[^0-9]', '', 'g') = regexp_replace(c.telefono, '[^0-9]', '', 'g')
      )
    ORDER BY LOWER(TRIM(c.nombre_completo)), regexp_replace(c.telefono, '[^0-9]', '', 'g'), c.id ASC;
    """,
    """
    UPDATE clientes c
    SET titular_id = t.id
    FROM titulares t
    WHERE c.titular_id IS NULL
      AND LOWER(TRIM(t.nombre_completo)) = LOWER(TRIM(c.nombre_completo))
      AND regexp_replace(t.telefono, '[^0-9]', '', 'g') = regexp_replace(c.telefono, '[^0-9]', '', 'g');
    """,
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
        IF EXISTS (SELECT 1 FROM pg_proc WHERE proname = 'tsee_set_updated_at')
           AND NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_titulares_updated_at') THEN
            CREATE TRIGGER trg_titulares_updated_at
                BEFORE UPDATE ON titulares
                FOR EACH ROW EXECUTE FUNCTION tsee_set_updated_at();
        END IF;
        IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_clientes_asegurar_titular') THEN
            CREATE TRIGGER trg_clientes_asegurar_titular
                BEFORE INSERT ON clientes
                FOR EACH ROW EXECUTE FUNCTION tsee_asegurar_titular_cliente();
        END IF;
    END $$;
    """,
    "ALTER TABLE clientes ALTER COLUMN titular_id SET NOT NULL;",
    "ALTER TABLE titulares ADD COLUMN IF NOT EXISTS portal_password VARCHAR(255) NULL;",
    "ALTER TABLE titulares ADD COLUMN IF NOT EXISTS clasificacion_cliente VARCHAR(20) NULL;",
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
    );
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
    "DROP TRIGGER IF EXISTS trg_clientes_asegurar_titular ON clientes;",
    "DROP FUNCTION IF EXISTS tsee_asegurar_titular_cliente() CASCADE;",
    "DROP INDEX IF EXISTS idx_clientes_nombre_trgm;",
    "DROP INDEX IF EXISTS idx_clientes_telefono_trgm;",
    "DROP INDEX IF EXISTS idx_clientes_telefono;",
    "DROP INDEX IF EXISTS idx_clientes_telefono_alt;",
    "CREATE INDEX IF NOT EXISTS idx_titulares_telefono_trgm ON titulares USING gin (telefono gin_trgm_ops);",
    "ALTER TABLE instalacion_equipos_red DROP COLUMN IF EXISTS poza_tierra;",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS poza_tierra;",
    "ALTER TABLE movimientos_inventario ADD COLUMN IF NOT EXISTS vale_id INTEGER NULL REFERENCES vales_salida_campo(id) ON DELETE SET NULL;",
    "CREATE INDEX IF NOT EXISTS idx_movimientos_vale_id ON movimientos_inventario (vale_id) WHERE vale_id IS NOT NULL;",
    "ALTER TABLE sectores ADD COLUMN IF NOT EXISTS sector_padre_id INTEGER NULL REFERENCES sectores(id) ON DELETE SET NULL;",
    "CREATE INDEX IF NOT EXISTS idx_sectores_padre_id ON sectores (sector_padre_id) WHERE sector_padre_id IS NOT NULL;",
    "ALTER TABLE usuarios DROP CONSTRAINT IF EXISTS chk_usuarios_tipo_cuenta;",
    "UPDATE usuarios SET rol_id = 1 WHERE rol_id IS NULL;",
    "ALTER TABLE usuarios ALTER COLUMN rol_id SET NOT NULL;",
    "ALTER TABLE usuarios DROP COLUMN IF EXISTS tipo_cuenta;",
    "DROP TYPE IF EXISTS tipo_cuenta_enum;",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS usuario_id;",
    "ALTER TABLE titulares ADD COLUMN IF NOT EXISTS tipo_precio_pred_id INTEGER NULL REFERENCES tipos_precio(id) ON DELETE RESTRICT;",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS tipo_precio_pred_id;",
    "UPDATE clientes SET dia_ancla = dia_pago WHERE dia_ancla IS NULL AND dia_pago IS NOT NULL AND modalidad_cobro = 'mensual';",
    "ALTER TABLE clientes DROP CONSTRAINT IF EXISTS chk_clientes_dia_pago;",
    "ALTER TABLE clientes DROP COLUMN IF EXISTS dia_pago;",
    """
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_sectores_no_autopadre') THEN
            ALTER TABLE sectores ADD CONSTRAINT chk_sectores_no_autopadre
                CHECK (sector_padre_id IS NULL OR sector_padre_id <> id);
        END IF;
    END $$;
    """,
    """
    CREATE TABLE IF NOT EXISTS consumo_clientes (
        id SERIAL PRIMARY KEY,
        cliente_id INTEGER NOT NULL REFERENCES clientes(id) ON DELETE CASCADE,
        fecha TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
        bajada_mbps NUMERIC(8,2) NOT NULL DEFAULT 0,
        subida_mbps NUMERIC(8,2) NOT NULL DEFAULT 0,
        bytes_bajada BIGINT NOT NULL DEFAULT 0,
        bytes_subida BIGINT NOT NULL DEFAULT 0,
        contador_bajada BIGINT NOT NULL DEFAULT 0,
        contador_subida BIGINT NOT NULL DEFAULT 0
    );
    """,
    "CREATE INDEX IF NOT EXISTS idx_consumo_clientes_cliente_fecha ON consumo_clientes (cliente_id, fecha DESC);",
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
    """Aplica cambios pendientes de tablas, índices y reglas si la base está en una revisión anterior."""
    await session.execute(text("SELECT 1"))
    # Bloqueo temporal para evitar que dos arranques modifiquen el esquema al mismo tiempo
    await session.execute(text("SELECT pg_advisory_xact_lock(202601)"))
    await session.execute(
        text("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)")
    )
    rev_actual = (await session.execute(text("SELECT version_num FROM alembic_version LIMIT 1"))).scalar()

    if rev_actual != REVISION_ESQUEMA_ACTUAL:
        try:
            async with session.begin_nested():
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
                await session.execute(text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_promesa_activa_por_cliente "
                    "ON promesas_pago (cliente_id) "
                    "WHERE estado = 'activa';"
                ))
                await session.execute(text("DROP INDEX IF EXISTS uq_promesa_activa_cliente;"))
        except Exception as exc:
            logger.warning("No se pudo consolidar uq_promesa_activa_por_cliente: %s", exc)

        try:
            async with session.begin_nested():
                await session.execute(text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_sector_incidente_abierto "
                    "ON sector_incidentes (sector_id) "
                    "WHERE estado_falla = 'abierto';"
                ))
        except Exception as exc:
            logger.warning("No se pudo crear uq_sector_incidente_abierto: %s", exc)

        try:
            async with session.begin_nested():
                await session.execute(text("CREATE EXTENSION IF NOT EXISTS pg_stat_statements;"))
        except Exception as exc:
            logger.debug("pg_stat_statements no habilitable en este entorno: %s", exc)

        try:
            async with session.begin_nested():
                await session.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist;"))
                await session.execute(text(
                    "DO $$ BEGIN "
                    "IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'excl_pagos_periodo_activo') THEN "
                    "ALTER TABLE pagos ADD CONSTRAINT excl_pagos_periodo_activo "
                    "EXCLUDE USING gist (cliente_id WITH =, daterange(periodo_inicio, periodo_fin, '[]') WITH &&) "
                    "WHERE (estado = 'activo'); "
                    "END IF; END $$;"
                ))
        except Exception as exc:
            logger.warning("No se pudo crear excl_pagos_periodo_activo: %s", exc)

        try:
            async with session.begin_nested():
                await session.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm;"))
                await session.execute(text(
                    "CREATE INDEX IF NOT EXISTS idx_titulares_nombre_trgm "
                    "ON titulares USING gin (nombre_completo gin_trgm_ops);"
                ))
        except Exception as exc:
            logger.warning("No se pudieron habilitar índices pg_trgm en clientes: %s", exc)

        await recifrar_portal_passwords(session)

        await session.execute(text("DELETE FROM alembic_version"))
        await session.execute(
            text("INSERT INTO alembic_version (version_num) VALUES (:rev)"),
            {"rev": REVISION_ESQUEMA_ACTUAL},
        )
        logger.info("Esquema sincronizado a revision %s", REVISION_ESQUEMA_ACTUAL)

    await session.commit()


async def recifrar_portal_passwords(session: AsyncSession) -> int:
    """Cifra las contraseñas de clientes, sectores y routers que aún estén guardadas en texto normal."""
    total = 0
    objetivos = [
        ("clientes", "pppoe_password"),
        ("titulares", "portal_password"),
        ("instalacion_equipos_red", "router_pass_default"),
        ("instalacion_equipos_red", "router_pass_custom"),
        ("instalacion_equipos_red", "wifi_password"),
        ("instalacion_equipos_red", "antena_pass"),
        ("sectores", "password"),
        ("sectores", "clave_precompartida"),
        ("routers", "password_enc"),
    ]
    for tabla, col in objetivos:
        filas = (await session.execute(text(
            f"SELECT id, {col} FROM {tabla} "
            f"WHERE {col} IS NOT NULL AND {col} <> '' "
            f"AND {col} NOT LIKE 'gAAAAA%'"
        ))).all()
        for reg_id, valor in filas:
            await session.execute(
                text(f"UPDATE {tabla} SET {col} = :v WHERE id = :id"),
                {"v": encrypt_secret(valor.strip()), "id": reg_id},
            )
            total += 1
    if total:
        logger.info("Secretos cifrados en reposo (clientes/sectores/routers): %d", total)
    return total
