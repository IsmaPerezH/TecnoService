-- Esquema de base de datos inicial para Tecno Service Eben-Ezer (PostgreSQL 16)
-- Diseñado para inicialización limpia (sin DROP CASCADE destructivos).

BEGIN;

SET TIME ZONE 'America/Mexico_City';
SET client_encoding = 'UTF8';
SET standard_conforming_strings = ON;

CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS btree_gist;
DO $$
BEGIN
    CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
EXCEPTION WHEN OTHERS THEN
    RAISE NOTICE 'pg_stat_statements no disponible en este entorno: %', SQLERRM;
END $$;

CREATE TYPE tecnologia_enum AS ENUM ('inalambrico', 'fibra_optica');
CREATE TYPE estado_cliente_enum AS ENUM ('activo', 'suspendido', 'pendiente', 'cancelado');
CREATE TYPE metodo_pago_enum AS ENUM ('efectivo', 'transferencia', 'deposito', 'tarjeta');
CREATE TYPE estado_pago_enum AS ENUM ('activo', 'cancelado');
CREATE TYPE tipo_notif_enum AS ENUM ('recordatorio_7d', 'recordatorio_3d', 'recordatorio_1d', 'vencimiento', 'suspension', 'pago', 'reactivacion');
CREATE TYPE canal_notif_enum AS ENUM ('whatsapp', 'sms', 'email');
CREATE TYPE estado_notif_enum AS ENUM ('pendiente', 'enviada', 'fallida');
CREATE TYPE tipo_orden_enum AS ENUM ('instalacion', 'cambio_plan', 'mantenimiento', 'retiro', 'reubicacion');
CREATE TYPE estado_orden_enum AS ENUM ('pendiente', 'en_proceso', 'completada', 'cancelada');
CREATE TYPE estado_equipo_enum AS ENUM ('instalado', 'danado', 'perdido', 'en_reparacion', 'retirado');
CREATE TYPE categoria_prod_enum AS ENUM ('antena', 'router', 'switch', 'cable', 'conector', 'fuente', 'accesorio', 'papeleria', 'computo', 'otro');
CREATE TYPE unidad_med_enum AS ENUM ('pieza', 'metro', 'rollo', 'caja');
CREATE TYPE tipo_mov_enum AS ENUM ('entrada', 'salida_venta', 'salida_instalacion', 'devolucion', 'ajuste_entrada', 'ajuste_salida');
CREATE TYPE estado_venta_enum AS ENUM ('activa', 'cancelada');
CREATE TYPE tipo_ticket_enum AS ENUM ('sin_internet', 'lentitud', 'instalacion', 'equipo', 'administrativo', 'otro');
CREATE TYPE estado_ticket_enum AS ENUM ('abierto', 'en_proceso', 'esperando_cliente', 'resuelto', 'cerrado');
CREATE TYPE prioridad_enum AS ENUM ('baja', 'media', 'alta', 'critica');

CREATE OR REPLACE FUNCTION tsee_set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.actualizado_en = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TABLE roles (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(50) NOT NULL UNIQUE,
    permisos_json JSONB NOT NULL DEFAULT '{}',
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE usuarios (
    id SERIAL PRIMARY KEY,
    nombre_usuario VARCHAR(50) NOT NULL UNIQUE,
    nombre VARCHAR(100) NOT NULL,
    apellido VARCHAR(100) NOT NULL,
    correo VARCHAR(150) NOT NULL UNIQUE,
    contrasena_hash VARCHAR(255) NOT NULL,
    rol_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE RESTRICT,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    ultimo_acceso_en TIMESTAMPTZ NULL,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_usuarios_updated_at
    BEFORE UPDATE ON usuarios
    FOR EACH ROW EXECUTE FUNCTION tsee_set_updated_at();

CREATE TABLE logs_auditoria (
    id BIGSERIAL PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    accion VARCHAR(50) NOT NULL,
    modulo VARCHAR(50) NOT NULL,
    referencia_tabla VARCHAR(60) NOT NULL,
    referencia_id INTEGER NOT NULL,
    datos_anteriores JSONB NULL,
    datos_nuevos JSONB NULL,
    ip_origen INET NULL,
    fecha TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_logs_usuario_fecha ON logs_auditoria(usuario_id, fecha DESC);
CREATE INDEX idx_logs_modulo ON logs_auditoria(modulo, referencia_tabla);
CREATE INDEX idx_logs_auditoria_fecha ON logs_auditoria(fecha DESC, id DESC);

CREATE TABLE tipos_cliente (
    id SERIAL PRIMARY KEY,
    codigo VARCHAR(20) NOT NULL UNIQUE,
    nombre VARCHAR(100) NOT NULL,
    descripcion TEXT NULL,
    campos_requeridos JSONB NOT NULL DEFAULT '[]',
    activo BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE routers (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL,
    descripcion TEXT NULL,
    host VARCHAR(255) NOT NULL,
    puerto INTEGER NOT NULL DEFAULT 8728,
    puerto_ssh INTEGER NOT NULL DEFAULT 22,
    usuario VARCHAR(100) NOT NULL DEFAULT 'admin',
    password_enc VARCHAR(255) NOT NULL DEFAULT '',
    ubicacion TEXT NULL,
    modelo_hardware VARCHAR(100) NULL,
    modo_control VARCHAR(30) NOT NULL DEFAULT 'simple_queue',
    modo_corte VARCHAR(30) NOT NULL DEFAULT 'address_list',
    lista_morosos VARCHAR(60) NOT NULL DEFAULT 'morosos',
    queue_parent_down VARCHAR(80) NOT NULL DEFAULT 'Download',
    queue_parent_up VARCHAR(80) NOT NULL DEFAULT 'Upload',
    queue_type_down VARCHAR(80) NOT NULL DEFAULT 'default-small',
    queue_type_up VARCHAR(80) NOT NULL DEFAULT 'default-small',
    interfaz_lan VARCHAR(80) NULL,
    interfaz_wan VARCHAR(80) NULL,
    prefijo_address_list VARCHAR(40) NOT NULL DEFAULT 'TSEE_PLAN_',
    amarre_arp BOOLEAN NOT NULL DEFAULT FALSE,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    notas TEXT NULL,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_routers_host_puerto UNIQUE (host, puerto),
    CONSTRAINT chk_routers_puerto CHECK (puerto BETWEEN 1 AND 65535),
    CONSTRAINT chk_routers_puerto_ssh CHECK (puerto_ssh BETWEEN 1 AND 65535),
    CONSTRAINT chk_routers_modo_control CHECK (modo_control IN ('simple_queue', 'pppoe', 'pcq_address_list', 'queue_tree_cliente', 'solo_corte')),
    CONSTRAINT chk_routers_modo_corte CHECK (modo_corte IN ('address_list', 'pppoe_disable', 'pppoe_address_list'))
);
CREATE INDEX idx_routers_activo ON routers(activo) WHERE activo = TRUE;

CREATE TRIGGER trg_routers_updated_at
    BEFORE UPDATE ON routers
    FOR EACH ROW EXECUTE FUNCTION tsee_set_updated_at();

CREATE TABLE sectores (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL UNIQUE,
    descripcion TEXT NULL,
    ubicacion TEXT NULL,
    latitud DECIMAL(10,8) NULL,
    longitud DECIMAL(11,8) NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    router_id INTEGER NULL REFERENCES routers(id) ON DELETE SET NULL,
    sector_padre_id INTEGER NULL REFERENCES sectores(id) ON DELETE SET NULL,
    ip_antena INET NULL,
    umbral_caida_pct INTEGER NOT NULL DEFAULT 70,
    tipo_antena VARCHAR(50) NULL DEFAULT 'repetidor',
    usuario VARCHAR(100) NULL,
    password VARCHAR(255) NULL,
    ssid VARCHAR(100) NULL,
    canal VARCHAR(50) NULL,
    frecuencia VARCHAR(50) NULL,
    clave_precompartida VARCHAR(255) NULL,
    mac VARCHAR(50) NULL,
    pais VARCHAR(100) NULL DEFAULT 'México',
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_sectores_no_autopadre CHECK (sector_padre_id IS NULL OR sector_padre_id <> id),
    CONSTRAINT chk_sectores_coordenadas CHECK (
        (latitud IS NULL AND longitud IS NULL) OR
        (latitud IS NOT NULL AND longitud IS NOT NULL AND
         latitud BETWEEN -90 AND 90 AND longitud BETWEEN -180 AND 180)
    )
);
CREATE INDEX idx_sectores_router_id ON sectores(router_id);
CREATE INDEX idx_sectores_padre_id ON sectores(sector_padre_id) WHERE sector_padre_id IS NOT NULL;

CREATE TABLE planes (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL,
    descripcion TEXT NULL,
    tecnologia tecnologia_enum NOT NULL,
    velocidad_bajada_mbps INTEGER NOT NULL,
    velocidad_subida_mbps INTEGER NOT NULL,
    limit_at_bajada_mbps INTEGER NOT NULL DEFAULT 1,
    limit_at_subida_mbps INTEGER NOT NULL DEFAULT 1,
    burst_limit_bajada_mbps INTEGER NULL,
    burst_limit_subida_mbps INTEGER NULL,
    burst_threshold_mbps INTEGER NULL,
    burst_time_segundos INTEGER NULL,
    prioridad INTEGER NOT NULL DEFAULT 8 CHECK (prioridad BETWEEN 1 AND 8),
    precio DECIMAL(10,2) NOT NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_planes_nombre_tecnologia UNIQUE (nombre, tecnologia),
    CONSTRAINT chk_planes_valores CHECK (
        velocidad_bajada_mbps > 0 AND velocidad_subida_mbps > 0 AND
        limit_at_bajada_mbps <= velocidad_bajada_mbps AND
        limit_at_subida_mbps <= velocidad_subida_mbps AND
        precio >= 0
    )
);

CREATE TABLE tipos_precio (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(50) NOT NULL UNIQUE,
    descripcion TEXT NULL,
    orden INTEGER NOT NULL DEFAULT 1,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT chk_tipos_precio_orden CHECK (orden > 0)
);

CREATE TABLE titulares (
    id SERIAL PRIMARY KEY,
    nombre_completo VARCHAR(200) NOT NULL,
    telefono VARCHAR(20) NOT NULL,
    telefono_alternativo VARCHAR(20) NULL,
    correo VARCHAR(150) NULL,
    portal_password VARCHAR(255) NULL,
    clasificacion_cliente VARCHAR(20) NULL,
    tipo_precio_pred_id INTEGER NULL REFERENCES tipos_precio(id) ON DELETE RESTRICT,
    rfc VARCHAR(20) NULL,
    direccion_fiscal TEXT NULL,
    notas TEXT NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_titulares_clasificacion CHECK (clasificacion_cliente IS NULL OR clasificacion_cliente IN ('bueno', 'regular', 'malo'))
);
CREATE INDEX idx_titulares_telefono ON titulares(telefono);
CREATE INDEX idx_titulares_nombre_trgm ON titulares USING GIN (nombre_completo gin_trgm_ops);
CREATE INDEX idx_titulares_telefono_trgm ON titulares USING GIN (telefono gin_trgm_ops);

CREATE TRIGGER trg_titulares_updated_at
    BEFORE UPDATE ON titulares
    FOR EACH ROW EXECUTE FUNCTION tsee_set_updated_at();

CREATE TABLE clientes (
    id SERIAL PRIMARY KEY,
    titular_id INTEGER NOT NULL REFERENCES titulares(id) ON DELETE RESTRICT,
    etiqueta_servicio VARCHAR(80) NOT NULL DEFAULT 'Domicilio principal',
    tipo_cliente_id INTEGER NOT NULL REFERENCES tipos_cliente(id) ON DELETE RESTRICT,
    direccion TEXT NOT NULL,
    latitud DECIMAL(10,8) NULL,
    longitud DECIMAL(11,8) NULL,
    ip_asignada INET NULL,
    plan_id INTEGER NULL REFERENCES planes(id) ON DELETE RESTRICT,
    precio_contratado DECIMAL(10,2) NULL,
    sector_id INTEGER NULL REFERENCES sectores(id) ON DELETE RESTRICT,
    estado estado_cliente_enum NOT NULL DEFAULT 'pendiente',
    fecha_registro DATE NOT NULL DEFAULT CURRENT_DATE,
    fecha_vencimiento DATE NULL,
    modalidad_cobro VARCHAR(20) NOT NULL DEFAULT 'mensual',
    fecha_instalacion DATE NULL,
    dia_ancla SMALLINT NULL,
    dias_semana JSONB NULL,
    mes_gratis BOOLEAN NOT NULL DEFAULT FALSE,
    periodo_gratis_fin DATE NULL,
    fuera_de_horario BOOLEAN NOT NULL DEFAULT FALSE,
    ultimo_pago_fecha DATE NULL,
    tipo_conexion VARCHAR(30) NOT NULL DEFAULT 'auto',
    pppoe_usuario VARCHAR(50) NULL,
    pppoe_password VARCHAR(255) NULL,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_clientes_dia_ancla CHECK (dia_ancla IS NULL OR (dia_ancla BETWEEN 1 AND 31)),
    CONSTRAINT chk_clientes_modalidad CHECK (modalidad_cobro IN ('mensual', 'diario')),
    CONSTRAINT chk_clientes_precio CHECK (precio_contratado IS NULL OR precio_contratado >= 0),
    CONSTRAINT chk_clientes_coords CHECK (
        (latitud IS NULL AND longitud IS NULL) OR
        (latitud IS NOT NULL AND longitud IS NOT NULL AND
         latitud BETWEEN -90 AND 90 AND longitud BETWEEN -180 AND 180)
    ),
    CONSTRAINT chk_clientes_tipo_conexion CHECK (tipo_conexion IN ('auto', 'simple_queue', 'pppoe', 'pcq_address_list', 'queue_tree_cliente', 'solo_corte'))
);

CREATE INDEX idx_clientes_titular_id ON clientes(titular_id);
CREATE INDEX idx_clientes_estado_venc ON clientes(estado, fecha_vencimiento);
CREATE INDEX idx_clientes_estado_tipo_venc ON clientes(estado, tipo_cliente_id, fecha_vencimiento) WHERE estado <> 'cancelado';
CREATE INDEX idx_clientes_sector_activo ON clientes(sector_id, estado) WHERE estado <> 'cancelado';
CREATE INDEX idx_clientes_gps_activos ON clientes(id) WHERE latitud IS NOT NULL AND longitud IS NOT NULL AND estado <> 'cancelado';
CREATE INDEX idx_clientes_ip ON clientes USING GIST (ip_asignada inet_ops);
CREATE UNIQUE INDEX uq_clientes_pppoe_usuario
    ON clientes (pppoe_usuario)
    WHERE pppoe_usuario IS NOT NULL;
CREATE UNIQUE INDEX uq_clientes_ip_asignada_activa
    ON clientes (ip_asignada)
    WHERE ip_asignada IS NOT NULL AND estado <> 'cancelado';

CREATE TABLE instalacion_equipos_red (
    id SERIAL PRIMARY KEY,
    cliente_id INTEGER NOT NULL UNIQUE REFERENCES clientes(id) ON DELETE CASCADE,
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

CREATE TRIGGER trg_inst_eq_red_updated_at
    BEFORE UPDATE ON instalacion_equipos_red
    FOR EACH ROW EXECUTE FUNCTION tsee_set_updated_at();

CREATE TRIGGER trg_clientes_updated_at
    BEFORE UPDATE ON clientes
    FOR EACH ROW EXECUTE FUNCTION tsee_set_updated_at();

CREATE TABLE historial_estado_cliente (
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
CREATE INDEX idx_hist_estado_cliente_fecha ON historial_estado_cliente(cliente_id, fecha DESC, id DESC);
CREATE INDEX idx_hist_estado_evento_fecha ON historial_estado_cliente(tipo_evento, fecha DESC);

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

CREATE TRIGGER trg_clientes_historial_estado
    AFTER INSERT OR UPDATE ON clientes
    FOR EACH ROW EXECUTE FUNCTION tsee_registrar_historial_cliente();

CREATE TABLE pagos (
    id SERIAL PRIMARY KEY,
    cliente_id INTEGER NOT NULL REFERENCES clientes(id) ON DELETE RESTRICT,
    folio VARCHAR(50) NOT NULL UNIQUE,
    monto DECIMAL(10,2) NOT NULL,
    precio_aplicado DECIMAL(10,2) NOT NULL,
    plan_id_snapshot INTEGER NOT NULL REFERENCES planes(id) ON DELETE RESTRICT,
    metodo_pago metodo_pago_enum NOT NULL DEFAULT 'efectivo',
    referencia_bancaria VARCHAR(100) NULL,
    fecha_pago DATE NOT NULL DEFAULT CURRENT_DATE,
    periodo_inicio DATE NOT NULL,
    periodo_fin DATE NOT NULL,
    dias_cubiertos INTEGER NULL,
    estado estado_pago_enum NOT NULL DEFAULT 'activo',
    recibo_pdf_ruta VARCHAR(255) NULL,
    registrado_por_usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    notas TEXT NULL,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_pagos_montos CHECK (monto > 0 AND precio_aplicado >= 0),
    CONSTRAINT chk_pagos_fechas CHECK (periodo_fin >= periodo_inicio),
    CONSTRAINT excl_pagos_periodo_activo EXCLUDE USING gist (
        cliente_id WITH =,
        daterange(periodo_inicio, periodo_fin, '[]') WITH &&
    ) WHERE (estado = 'activo')
);

CREATE UNIQUE INDEX uq_pagos_periodo_activo
    ON pagos(cliente_id, periodo_inicio, periodo_fin)
    WHERE estado = 'activo';
CREATE INDEX idx_pagos_fecha_cobro ON pagos(fecha_pago);
CREATE INDEX idx_pagos_cliente_fecha ON pagos(cliente_id, fecha_pago DESC);
CREATE INDEX idx_pagos_cliente_periodo ON pagos(cliente_id, periodo_inicio, periodo_fin);

CREATE TABLE promesas_pago (
    id SERIAL PRIMARY KEY,
    cliente_id INTEGER NOT NULL REFERENCES clientes(id) ON DELETE CASCADE,
    horas_prorroga INTEGER NOT NULL DEFAULT 24,
    fecha_solicitud TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    fecha_limite TIMESTAMPTZ NOT NULL,
    estado VARCHAR(20) NOT NULL DEFAULT 'activa',
    otorgado_por_usuario_id INTEGER NULL REFERENCES usuarios(id) ON DELETE SET NULL,
    notas TEXT NULL,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_promesas_horas CHECK (horas_prorroga IN (24, 48, 72)),
    CONSTRAINT chk_promesas_estado CHECK (estado IN ('activa', 'cumplida', 'vencida', 'cancelada'))
);

CREATE UNIQUE INDEX uq_promesa_activa_por_cliente
    ON promesas_pago (cliente_id)
    WHERE estado = 'activa';
CREATE INDEX idx_promesas_vencimiento
    ON promesas_pago (fecha_limite)
    WHERE estado = 'activa';
CREATE INDEX idx_promesas_cliente_historial
    ON promesas_pago (cliente_id, creado_en DESC);

CREATE TRIGGER trg_promesas_updated_at
    BEFORE UPDATE ON promesas_pago
    FOR EACH ROW EXECUTE FUNCTION tsee_set_updated_at();

CREATE TABLE notificaciones (
    id BIGSERIAL PRIMARY KEY,
    cliente_id INTEGER NOT NULL REFERENCES clientes(id) ON DELETE CASCADE,
    tipo tipo_notif_enum NOT NULL,
    canal canal_notif_enum NOT NULL DEFAULT 'whatsapp',
    mensaje TEXT NOT NULL,
    estado estado_notif_enum NOT NULL DEFAULT 'pendiente',
    intentos SMALLINT NOT NULL DEFAULT 0,
    error_mensaje TEXT NULL,
    programado_en TIMESTAMPTZ NOT NULL,
    enviado_en TIMESTAMPTZ NULL,
    CONSTRAINT chk_notif_intentos CHECK (intentos >= 0)
);
CREATE INDEX idx_notificaciones_pendientes ON notificaciones(estado, programado_en)
    WHERE estado = 'pendiente';
CREATE INDEX idx_notificaciones_cliente_tipo_fecha ON notificaciones(cliente_id, tipo, programado_en DESC);

CREATE TABLE sector_incidentes (
    id SERIAL PRIMARY KEY,
    sector_id INTEGER NOT NULL REFERENCES sectores(id) ON DELETE CASCADE,
    estado_falla VARCHAR(30) NOT NULL DEFAULT 'abierto',
    tipo_falla VARCHAR(50) NOT NULL DEFAULT 'caida_masiva',
    total_clientes INTEGER NOT NULL DEFAULT 0,
    clientes_afectados INTEGER NOT NULL DEFAULT 0,
    porcentaje_afectacion NUMERIC(5,2) NOT NULL DEFAULT 0,
    iniciado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resuelto_en TIMESTAMPTZ NULL,
    duracion_minutos INTEGER NULL,
    notas TEXT NULL,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_incidente_estado CHECK (estado_falla IN ('abierto', 'resuelto', 'falso_positivo'))
);

CREATE INDEX idx_sector_incidentes_abiertos
    ON sector_incidentes (sector_id, iniciado_en DESC)
    WHERE estado_falla = 'abierto';
CREATE UNIQUE INDEX uq_sector_incidente_abierto
    ON sector_incidentes (sector_id)
    WHERE estado_falla = 'abierto';

CREATE TABLE ordenes_servicio (
    id SERIAL PRIMARY KEY,
    folio VARCHAR(50) NOT NULL UNIQUE,
    cliente_id INTEGER NOT NULL REFERENCES clientes(id) ON DELETE RESTRICT,
    tipo tipo_orden_enum NOT NULL,
    concepto VARCHAR(200) NOT NULL,
    observaciones TEXT NULL,
    costo_mano_obra DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    costo_total DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    meses_incluidos VARCHAR(100) NULL,
    estado estado_orden_enum NOT NULL DEFAULT 'pendiente',
    fecha_programada DATE NULL,
    fecha_orden DATE NOT NULL DEFAULT CURRENT_DATE,
    fecha_entrega DATE NULL,
    tecnico_id INTEGER NULL REFERENCES usuarios(id) ON DELETE SET NULL,
    registrado_por_usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    nombre_firma_cliente VARCHAR(150) NULL,
    nombre_firma_entrega VARCHAR(150) NULL,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_ordenes_costos CHECK (costo_mano_obra >= 0 AND costo_total >= 0)
);
CREATE INDEX idx_ordenes_cliente_estado ON ordenes_servicio(cliente_id, estado);

CREATE TABLE productos (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(150) NOT NULL,
    codigo_barras VARCHAR(100) NULL,
    direccion_mac VARCHAR(50) NULL,
    marca VARCHAR(100) NULL,
    modelo VARCHAR(100) NULL,
    descripcion TEXT NULL,
    categoria categoria_prod_enum NOT NULL,
    unidad_medida unidad_med_enum NOT NULL DEFAULT 'pieza',
    es_serializable BOOLEAN NOT NULL DEFAULT FALSE,
    stock_actual DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    stock_minimo DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    precio_costo DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_productos_valores CHECK (
        stock_actual >= 0 AND stock_minimo >= 0 AND precio_costo >= 0
    )
);
CREATE INDEX idx_productos_codigo_barras ON productos(codigo_barras);

CREATE TABLE detalle_orden_servicio (
    id SERIAL PRIMARY KEY,
    orden_servicio_id INTEGER NOT NULL REFERENCES ordenes_servicio(id) ON DELETE CASCADE,
    producto_id INTEGER NULL REFERENCES productos(id) ON DELETE RESTRICT,
    descripcion VARCHAR(255) NOT NULL,
    cantidad DECIMAL(10,2) NOT NULL DEFAULT 1.00,
    precio_unitario DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    costo_unitario_snapshot DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    subtotal DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    numero_serie VARCHAR(100) NULL,
    notas TEXT NULL,
    CONSTRAINT chk_det_orden_valores CHECK (
        cantidad > 0 AND precio_unitario >= 0 AND subtotal >= 0
    ),
    CONSTRAINT chk_det_orden_costo_snap CHECK (costo_unitario_snapshot >= 0)
);
CREATE INDEX idx_detalle_orden_orden ON detalle_orden_servicio(orden_servicio_id);

CREATE TABLE equipos_cliente (
    id SERIAL PRIMARY KEY,
    cliente_id INTEGER NOT NULL REFERENCES clientes(id) ON DELETE RESTRICT,
    producto_id INTEGER NOT NULL REFERENCES productos(id) ON DELETE RESTRICT,
    detalle_orden_id INTEGER NOT NULL UNIQUE REFERENCES detalle_orden_servicio(id) ON DELETE RESTRICT,
    numero_serie VARCHAR(100) NULL UNIQUE,
    mac_address MACADDR NULL UNIQUE,
    estado estado_equipo_enum NOT NULL DEFAULT 'instalado',
    fecha_instalacion DATE NOT NULL DEFAULT CURRENT_DATE,
    notas TEXT NULL
);
CREATE INDEX idx_equipos_cliente_estado ON equipos_cliente(cliente_id, estado);

CREATE TABLE precios_producto (
    id SERIAL PRIMARY KEY,
    producto_id INTEGER NOT NULL REFERENCES productos(id) ON DELETE CASCADE,
    tipo_precio_id INTEGER NOT NULL REFERENCES tipos_precio(id) ON DELETE RESTRICT,
    precio DECIMAL(10,2) NOT NULL,
    CONSTRAINT uq_precios_producto_tipo UNIQUE (producto_id, tipo_precio_id),
    CONSTRAINT chk_precios_prod_val CHECK (precio >= 0)
);

CREATE TABLE ventas (
    id SERIAL PRIMARY KEY,
    cliente_id INTEGER NULL REFERENCES clientes(id) ON DELETE RESTRICT,
    nombre_comprador_snapshot VARCHAR(150) NULL,
    tipo_precio_id INTEGER NOT NULL REFERENCES tipos_precio(id) ON DELETE RESTRICT,
    descuento DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    total DECIMAL(10,2) NOT NULL,
    metodo_pago metodo_pago_enum NOT NULL DEFAULT 'efectivo',
    estado estado_venta_enum NOT NULL DEFAULT 'activa',
    fecha_venta DATE NOT NULL DEFAULT CURRENT_DATE,
    registrado_por_usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    notas TEXT NULL,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_ventas_montos CHECK (descuento >= 0 AND total >= 0)
);
CREATE INDEX idx_ventas_cliente_fecha ON ventas(cliente_id, fecha_venta DESC);
CREATE INDEX idx_ventas_fecha_estado ON ventas(fecha_venta DESC, estado);

CREATE TABLE detalle_venta (
    id SERIAL PRIMARY KEY,
    venta_id INTEGER NOT NULL REFERENCES ventas(id) ON DELETE CASCADE,
    producto_id INTEGER NOT NULL REFERENCES productos(id) ON DELETE RESTRICT,
    cantidad DECIMAL(10,2) NOT NULL,
    precio_unitario DECIMAL(10,2) NOT NULL,
    costo_unitario_snapshot DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    descuento DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    subtotal DECIMAL(10,2) NOT NULL,
    CONSTRAINT chk_det_venta_valores CHECK (
        cantidad > 0 AND precio_unitario >= 0 AND descuento >= 0 AND subtotal >= 0
    ),
    CONSTRAINT chk_det_venta_costo_snap CHECK (costo_unitario_snapshot >= 0)
);
CREATE INDEX idx_detalle_venta_venta ON detalle_venta(venta_id);

CREATE TABLE movimientos_inventario (
    id BIGSERIAL PRIMARY KEY,
    producto_id INTEGER NOT NULL REFERENCES productos(id) ON DELETE RESTRICT,
    tipo tipo_mov_enum NOT NULL,
    ubicacion VARCHAR(20) NOT NULL DEFAULT 'bodega',
    tecnico_id INTEGER NULL REFERENCES usuarios(id) ON DELETE SET NULL,
    cantidad DECIMAL(10,2) NOT NULL,
    stock_antes NUMERIC(10,2) NULL,
    stock_despues NUMERIC(10,2) NULL,
    costo_unitario NUMERIC(10,2) NULL,
    motivo TEXT NULL,
    venta_id INTEGER NULL REFERENCES ventas(id) ON DELETE RESTRICT,
    detalle_venta_id INTEGER NULL REFERENCES detalle_venta(id) ON DELETE SET NULL,
    orden_servicio_id INTEGER NULL REFERENCES ordenes_servicio(id) ON DELETE RESTRICT,
    detalle_orden_id INTEGER NULL REFERENCES detalle_orden_servicio(id) ON DELETE SET NULL,
    vale_id INTEGER NULL,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    fecha TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_mov_cantidad_positiva CHECK (cantidad > 0),
    CONSTRAINT chk_mov_ubicacion CHECK (ubicacion IN ('bodega', 'camioneta', 'vale_campo')),
    CONSTRAINT chk_mov_exclusividad CHECK (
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
    )
);
CREATE INDEX idx_movimientos_producto_fecha ON movimientos_inventario(producto_id, fecha DESC);
CREATE INDEX idx_movimientos_prod_ubic_fecha ON movimientos_inventario(producto_id, ubicacion, id DESC);

CREATE TABLE vales_salida_campo (
    id SERIAL PRIMARY KEY,
    folio VARCHAR(50) NOT NULL UNIQUE,
    tecnico_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    registrado_por_usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    estado VARCHAR(20) NOT NULL DEFAULT 'pendiente',
    motivo TEXT NULL,
    fecha_salida TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    fecha_liquidacion TIMESTAMPTZ NULL,
    notas_liquidacion TEXT NULL,
    CONSTRAINT chk_vales_estado CHECK (estado IN ('pendiente', 'liquidado', 'cancelado'))
);
CREATE INDEX idx_vales_tecnico_estado ON vales_salida_campo(tecnico_id, estado);

CREATE TABLE detalle_vales_salida (
    id SERIAL PRIMARY KEY,
    vale_id INTEGER NOT NULL REFERENCES vales_salida_campo(id) ON DELETE CASCADE,
    producto_id INTEGER NOT NULL REFERENCES productos(id) ON DELETE RESTRICT,
    cantidad_entregada NUMERIC(10,2) NOT NULL,
    cantidad_utilizada NUMERIC(10,2) NOT NULL DEFAULT 0,
    cantidad_devuelta NUMERIC(10,2) NOT NULL DEFAULT 0,
    CONSTRAINT chk_det_vales_cantidades CHECK (
        cantidad_entregada > 0 AND cantidad_utilizada >= 0 AND cantidad_devuelta >= 0
        AND (cantidad_utilizada + cantidad_devuelta) <= cantidad_entregada
    )
);
CREATE INDEX idx_detalle_vales_vale ON detalle_vales_salida(vale_id);

ALTER TABLE movimientos_inventario
    ADD CONSTRAINT fk_movimientos_vale_id FOREIGN KEY (vale_id) REFERENCES vales_salida_campo(id) ON DELETE SET NULL;
CREATE INDEX idx_movimientos_vale_id ON movimientos_inventario(vale_id) WHERE vale_id IS NOT NULL;

CREATE TABLE stock_tecnicos (
    id SERIAL PRIMARY KEY,
    tecnico_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    producto_id INTEGER NOT NULL REFERENCES productos(id) ON DELETE RESTRICT,
    cantidad NUMERIC(10, 2) NOT NULL DEFAULT 0,
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_stock_tecnico_producto UNIQUE (tecnico_id, producto_id),
    CONSTRAINT chk_stock_tecnico_no_negativo CHECK (cantidad >= 0)
);
CREATE INDEX idx_stock_tecnicos_tecnico ON stock_tecnicos(tecnico_id);

CREATE TRIGGER trg_stock_tecnicos_updated_at
    BEFORE UPDATE ON stock_tecnicos
    FOR EACH ROW EXECUTE FUNCTION tsee_set_updated_at();

CREATE TABLE respaldos_mikrotik (
    id SERIAL PRIMARY KEY,
    router_id INTEGER REFERENCES routers(id) ON DELETE SET NULL,
    router_nombre VARCHAR(100) NOT NULL,
    router_host VARCHAR(255) NOT NULL,
    origen VARCHAR(20) NOT NULL DEFAULT 'manual',
    estado VARCHAR(20) NOT NULL DEFAULT 'ok',
    subcarpeta VARCHAR(150) NULL,
    archivo_rsc VARCHAR(255) NULL,
    tamano_rsc_bytes INTEGER NULL,
    archivo_backup VARCHAR(255) NULL,
    tamano_backup_bytes INTEGER NULL,
    sha256_rsc VARCHAR(64) NULL,
    drive_estado VARCHAR(20) NOT NULL DEFAULT 'omitido',
    drive_destino TEXT NULL,
    drive_subido_en TIMESTAMPTZ NULL,
    drive_error TEXT NULL,
    error_detalle TEXT NULL,
    creado_por_usuario_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX ix_respaldos_mikrotik_router_fecha ON respaldos_mikrotik(router_id, creado_en DESC);

CREATE TABLE respaldos_bd (
    id SERIAL PRIMARY KEY,
    nombre_base VARCHAR(100) NOT NULL,
    origen VARCHAR(20) NOT NULL DEFAULT 'manual',
    metodo VARCHAR(30) NOT NULL DEFAULT 'pg_dump',
    estado VARCHAR(20) NOT NULL DEFAULT 'ok',
    archivo VARCHAR(255) NULL,
    tamano_bytes BIGINT NULL,
    sha256 VARCHAR(64) NULL,
    drive_estado VARCHAR(20) NOT NULL DEFAULT 'omitido',
    drive_destino TEXT NULL,
    drive_subido_en TIMESTAMPTZ NULL,
    drive_error TEXT NULL,
    error_detalle TEXT NULL,
    creado_por_usuario_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX ix_respaldos_bd_fecha ON respaldos_bd(creado_en DESC);

CREATE TABLE tickets (
    id SERIAL PRIMARY KEY,
    cliente_id INTEGER NOT NULL REFERENCES clientes(id) ON DELETE RESTRICT,
    creado_por_usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    asignado_a_usuario_id INTEGER NULL REFERENCES usuarios(id) ON DELETE SET NULL,
    tipo tipo_ticket_enum NOT NULL DEFAULT 'sin_internet',
    asunto VARCHAR(200) NOT NULL,
    descripcion TEXT NOT NULL,
    estado estado_ticket_enum NOT NULL DEFAULT 'abierto',
    prioridad prioridad_enum NOT NULL DEFAULT 'media',
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resuelto_en TIMESTAMPTZ NULL,
    CONSTRAINT chk_tickets_resuelto CHECK (
        estado NOT IN ('resuelto', 'cerrado') OR resuelto_en IS NOT NULL
    )
);
CREATE INDEX idx_tickets_estado_prioridad ON tickets(estado, prioridad);
CREATE INDEX idx_tickets_cliente ON tickets(cliente_id);

CREATE TRIGGER trg_tickets_updated_at
    BEFORE UPDATE ON tickets
    FOR EACH ROW EXECUTE FUNCTION tsee_set_updated_at();

CREATE TABLE comentarios_ticket (
    id BIGSERIAL PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    contenido TEXT NOT NULL,
    es_interno BOOLEAN NOT NULL DEFAULT FALSE,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_comentarios_ticket_id ON comentarios_ticket(ticket_id, creado_en DESC);

-- Catálogos iniciales
INSERT INTO roles (id, nombre, permisos_json, activo) VALUES
(1, 'Administrador',
    '{"clientes":{"ver":true,"crear":true,"editar":true,"eliminar":true},"ventas":{"ver":true,"crear":true,"editar":true,"eliminar":true},"pagos":{"ver":true,"crear":true,"editar":true,"eliminar":true},"inventario":{"ver":true,"crear":true,"editar":true,"eliminar":true},"tickets":{"ver":true,"crear":true,"editar":true,"eliminar":true},"configuracion":{"ver":true,"crear":true,"editar":true,"eliminar":true},"mikrotik":{"ver":true,"ejecutar":true}}',
    TRUE),
(2, 'Tecnico',
    '{"clientes":{"ver":true,"crear":false,"editar":true,"eliminar":false},"ventas":{"ver":false,"crear":false,"editar":false,"eliminar":false},"pagos":{"ver":false,"crear":false,"editar":false,"eliminar":false},"inventario":{"ver":true,"crear":false,"editar":false,"eliminar":false},"tickets":{"ver":true,"crear":true,"editar":true,"eliminar":false},"configuracion":{"ver":false,"crear":false,"editar":false,"eliminar":false},"mikrotik":{"ver":false,"ejecutar":false}}',
    TRUE),
(3, 'Cobranza_Ventas',
    '{"clientes":{"ver":true,"crear":true,"editar":true,"eliminar":false},"ventas":{"ver":true,"crear":true,"editar":false,"eliminar":false},"pagos":{"ver":true,"crear":true,"editar":false,"eliminar":false},"inventario":{"ver":true,"crear":false,"editar":false,"eliminar":false},"tickets":{"ver":true,"crear":true,"editar":false,"eliminar":false},"configuracion":{"ver":false,"crear":false,"editar":false,"eliminar":false},"mikrotik":{"ver":false,"ejecutar":false}}',
    TRUE);
SELECT setval('roles_id_seq', (SELECT MAX(id) FROM roles));

INSERT INTO usuarios (id, nombre_usuario, nombre, apellido, correo, contrasena_hash, rol_id, activo) VALUES
(1, 'admin', 'Administrador', 'Sistema', 'admin@tsee.local', '$2b$12$NvjUj/p/UpNliHtDYSNnDu51oLbhmdslje70WNFUSdY0rAKho11Ne', 1, TRUE),
(2, 'sistema', 'Sistema', 'Automático', 'sistema@tsee.local', '$2b$12$5daao6Df8ralPESTRoJ35.NLXjm6uKWl7ZLTwIaegMBWdFJA7pW2.', 1, TRUE);
SELECT setval('usuarios_id_seq', (SELECT MAX(id) FROM usuarios));

INSERT INTO tipos_cliente (id, codigo, nombre, descripcion, campos_requeridos, activo) VALUES
(1, 'inter01', 'Internet Mensual', 'Clientes con contrato de pago mensual regular (WISP o Fibra)',
    '["nombre_completo","telefono","direccion","latitud","longitud","ip_asignada","plan_id","sector_id","dia_pago"]', TRUE),
(2, 'inter02', 'Internet Temporal / Por Dias', 'Clientes en prepago o activacion por periodos especificos',
    '["nombre_completo","telefono","direccion","ip_asignada","plan_id","sector_id"]', TRUE),
(3, 'inter_compra', 'Solo Compra de Productos', 'Clientes de papeleria, computo y mostrador sin servicio de internet',
    '["nombre_completo","telefono","direccion"]', TRUE);
SELECT setval('tipos_cliente_id_seq', (SELECT MAX(id) FROM tipos_cliente));

INSERT INTO tipos_precio (id, nombre, descripcion, orden, activo) VALUES
(1, 'General', 'Precio regular de venta al publico en general', 1, TRUE),
(2, 'Nuevo', 'Precio especial de promocion para clientes nuevos', 2, TRUE),
(3, 'Frecuente', 'Precio preferencial para clientes recurrentes y distribuidores', 3, TRUE);
SELECT setval('tipos_precio_id_seq', (SELECT MAX(id) FROM tipos_precio));

INSERT INTO planes (id, nombre, descripcion, tecnologia, velocidad_bajada_mbps, velocidad_subida_mbps, limit_at_bajada_mbps, limit_at_subida_mbps, precio, prioridad, activo) VALUES
(1, 'Basico', 'Internet inalambrico 7M/3M', 'inalambrico', 7, 3, 3, 1, 350.00, 8, TRUE),
(2, 'Intermedio', 'Internet inalambrico 10M/5M', 'inalambrico', 10, 5, 5, 2, 450.00, 8, TRUE),
(3, 'Plus', 'Internet inalambrico 15M/7M', 'inalambrico', 15, 7, 7, 3, 600.00, 8, TRUE),
(4, 'Ultra', 'Internet inalambrico 25M/10M', 'inalambrico', 25, 10, 12, 5, 1000.00, 8, TRUE),
(5, 'Fibra 30M', 'Internet fibra optica 30M simetrico', 'fibra_optica', 30, 30, 15, 15, 300.00, 8, TRUE),
(6, 'Fibra 50M', 'Internet fibra optica 50M simetrico', 'fibra_optica', 50, 50, 25, 25, 400.00, 8, TRUE),
(7, 'Fibra 100M', 'Internet fibra optica 100M simetrico', 'fibra_optica', 100, 100, 50, 50, 500.00, 8, TRUE);
SELECT setval('planes_id_seq', (SELECT MAX(id) FROM planes));

INSERT INTO sectores (id, nombre, descripcion, ubicacion, latitud, longitud, router_id, activo) VALUES
(1, 'AP-Matriz-Tejupam',
    'Antena emisora principal en torre de oficinas TSEE',
    'Av. Insurgentes s/n, Secc. 1a, Santo Domingo Tejupam, Oaxaca',
    17.69750000, -97.47110000, NULL, TRUE);
SELECT setval('sectores_id_seq', (SELECT MAX(id) FROM sectores));

CREATE TABLE consumo_clientes (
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
CREATE INDEX idx_consumo_clientes_cliente_fecha ON consumo_clientes (cliente_id, fecha DESC);
CREATE INDEX idx_consumo_clientes_fecha ON consumo_clientes (fecha);

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL PRIMARY KEY
);
INSERT INTO alembic_version (version_num) VALUES ('0022');

COMMIT;
