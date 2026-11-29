"""Trazabilidad analítica: costo_unitario_snapshot, Kardex multi-ubicación cuadrado e historial_estado_cliente."""
from typing import Sequence, Union
from alembic import op

revision: str = "0015"
down_revision: Union[str, None] = "0014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_DDL_0015 = [
    # 1. Costos unitarios snapshot en ventas y órdenes de servicio + backfill histórico
    "ALTER TABLE detalle_venta ADD COLUMN IF NOT EXISTS costo_unitario_snapshot NUMERIC(10,2) NOT NULL DEFAULT 0.00",
    "ALTER TABLE detalle_orden_servicio ADD COLUMN IF NOT EXISTS costo_unitario_snapshot NUMERIC(10,2) NOT NULL DEFAULT 0.00",
    """
    UPDATE detalle_venta dv
    SET costo_unitario_snapshot = p.precio_costo
    FROM productos p
    WHERE p.id = dv.producto_id AND dv.costo_unitario_snapshot = 0 AND p.precio_costo > 0
    """,
    """
    UPDATE detalle_orden_servicio dos
    SET costo_unitario_snapshot = p.precio_costo
    FROM productos p
    WHERE p.id = dos.producto_id AND dos.costo_unitario_snapshot = 0 AND p.precio_costo > 0
    """,
    """
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_det_venta_costo_snap') THEN
            ALTER TABLE detalle_venta ADD CONSTRAINT chk_det_venta_costo_snap
                CHECK (costo_unitario_snapshot >= 0);
        END IF;
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_det_orden_costo_snap') THEN
            ALTER TABLE detalle_orden_servicio ADD CONSTRAINT chk_det_orden_costo_snap
                CHECK (costo_unitario_snapshot >= 0);
        END IF;
    END $$;
    """,
    # 2. Kardex multi-ubicación (bodega, camioneta, vale_campo) y reconciliación histórica exacta
    "ALTER TABLE movimientos_inventario ADD COLUMN IF NOT EXISTS ubicacion VARCHAR(20) NOT NULL DEFAULT 'bodega'",
    "ALTER TABLE movimientos_inventario ADD COLUMN IF NOT EXISTS tecnico_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL",
    "ALTER TABLE movimientos_inventario ADD COLUMN IF NOT EXISTS stock_antes NUMERIC(10,2)",
    "ALTER TABLE movimientos_inventario ADD COLUMN IF NOT EXISTS stock_despues NUMERIC(10,2)",
    "ALTER TABLE movimientos_inventario ADD COLUMN IF NOT EXISTS costo_unitario NUMERIC(10,2)",
    """
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_mov_ubicacion') THEN
            ALTER TABLE movimientos_inventario ADD CONSTRAINT chk_mov_ubicacion
                CHECK (ubicacion IN ('bodega', 'camioneta', 'vale_campo'));
        END IF;
    END $$;
    """,
    "CREATE INDEX IF NOT EXISTS idx_movimientos_prod_ubic_fecha ON movimientos_inventario (producto_id, ubicacion, id DESC)",
    # Reclasificar consumos históricos que salieron de un Vale de Campo (no directo de bodega)
    """
    UPDATE movimientos_inventario m
    SET ubicacion = 'vale_campo',
        tecnico_id = COALESCE(m.tecnico_id, o.tecnico_id)
    FROM ordenes_servicio o
    WHERE m.orden_servicio_id = o.id
      AND m.ubicacion = 'bodega'
      AND m.motivo LIKE '%[Kit VAL-%'
    """,
    # Normalizar salidas QA manuales antiguas sin venta_id para cumplir chk_mov_exclusividad estricto
    """
    UPDATE movimientos_inventario
    SET tipo = 'ajuste_salida'
    WHERE tipo = 'salida_venta' AND venta_id IS NULL
    """,
    "ALTER TABLE movimientos_inventario DROP CONSTRAINT IF EXISTS chk_mov_exclusividad",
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
    )
    """,
    # Sembrar entradas espejo en Kardex de 'camioneta' para existencias previas de stock_tecnicos sin trazabilidad móvil
    """
    INSERT INTO movimientos_inventario (
        producto_id, tipo, ubicacion, tecnico_id, cantidad,
        stock_antes, stock_despues, costo_unitario, motivo, usuario_id, fecha
    )
    SELECT st.producto_id,
           'entrada'::tipo_mov_enum,
           'camioneta',
           st.tecnico_id,
           st.cantidad,
           0.00,
           st.cantidad,
           p.precio_costo,
           'Apertura trazabilidad de bodega móvil (camioneta técnico #' || st.tecnico_id || ')',
           1,
           st.actualizado_en
    FROM stock_tecnicos st
    JOIN productos p ON p.id = st.producto_id
    WHERE st.cantidad > 0
      AND NOT EXISTS (
          SELECT 1 FROM movimientos_inventario m
          WHERE m.producto_id = st.producto_id
            AND m.ubicacion = 'camioneta'
            AND m.tecnico_id = st.tecnico_id
      )
    """,
    # Backfill de costo_unitario, stock_antes y stock_despues en todos los movimientos de bodega y camioneta
    """
    UPDATE movimientos_inventario m
    SET costo_unitario = p.precio_costo
    FROM productos p
    WHERE p.id = m.producto_id AND m.costo_unitario IS NULL
    """,
    """
    WITH saldos AS (
        SELECT m.id,
               SUM(
                   CASE
                       WHEN m.tipo IN ('entrada', 'devolucion', 'ajuste_entrada') THEN m.cantidad
                       ELSE -m.cantidad
                   END
               ) OVER (
                   PARTITION BY m.producto_id, m.ubicacion, COALESCE(m.tecnico_id, 0)
                   ORDER BY m.fecha ASC, m.id ASC
               ) AS saldo_despues,
               CASE
                   WHEN m.tipo IN ('entrada', 'devolucion', 'ajuste_entrada') THEN m.cantidad
                   ELSE -m.cantidad
               END AS delta
        FROM movimientos_inventario m
        WHERE m.ubicacion IN ('bodega', 'camioneta')
    )
    UPDATE movimientos_inventario m
    SET stock_despues = s.saldo_despues,
        stock_antes = s.saldo_despues - s.delta
    FROM saldos s
    WHERE m.id = s.id AND (m.stock_antes IS NULL OR m.stock_despues IS NULL)
    """,
    # 3. Tabla historial_estado_cliente + Trigger automático en PostgreSQL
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
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_hist_estado_cliente_fecha ON historial_estado_cliente (cliente_id, fecha DESC, id DESC)",
    "CREATE INDEX IF NOT EXISTS idx_hist_estado_evento_fecha ON historial_estado_cliente (tipo_evento, fecha DESC)",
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
                cliente_id, estado_anterior, estado_nuevo,
                plan_anterior_id, plan_nuevo_id,
                precio_anterior, precio_nuevo, sector_id,
                tipo_evento, origen, usuario_id, motivo, fecha
            ) VALUES (
                NEW.id, NULL, NEW.estado,
                NULL, NEW.plan_id,
                NULL, NEW.precio_contratado, NEW.sector_id,
                'alta', v_origen, v_usuario_id, COALESCE(v_motivo, 'Alta inicial de cliente'), COALESCE(NEW.creado_en, NOW())
            );
            RETURN NEW;
        ELSIF TG_OP = 'UPDATE' THEN
            IF OLD.estado IS DISTINCT FROM NEW.estado
               OR OLD.plan_id IS DISTINCT FROM NEW.plan_id
               OR OLD.precio_contratado IS DISTINCT FROM NEW.precio_contratado THEN

                IF OLD.estado IS DISTINCT FROM NEW.estado THEN
                    IF NEW.estado = 'cancelado' THEN
                        v_evento := 'cancelacion';
                    ELSIF NEW.estado = 'suspendido' THEN
                        v_evento := 'suspension';
                    ELSIF NEW.estado = 'activo' AND OLD.estado = 'suspendido' THEN
                        v_evento := 'reactivacion';
                    ELSIF NEW.estado = 'activo' AND OLD.estado = 'pendiente' THEN
                        v_evento := 'activacion';
                    ELSE
                        v_evento := 'actualizacion';
                    END IF;
                ELSIF OLD.plan_id IS DISTINCT FROM NEW.plan_id THEN
                    v_evento := 'cambio_plan';
                ELSE
                    v_evento := 'cambio_tarifa';
                END IF;

                INSERT INTO historial_estado_cliente (
                    cliente_id, estado_anterior, estado_nuevo,
                    plan_anterior_id, plan_nuevo_id,
                    precio_anterior, precio_nuevo, sector_id,
                    tipo_evento, origen, usuario_id, motivo
                ) VALUES (
                    NEW.id, OLD.estado, NEW.estado,
                    OLD.plan_id, NEW.plan_id,
                    OLD.precio_contratado, NEW.precio_contratado, NEW.sector_id,
                    v_evento, v_origen, v_usuario_id, v_motivo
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
        IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_clientes_historial_estado') THEN
            CREATE TRIGGER trg_clientes_historial_estado
                AFTER INSERT OR UPDATE ON clientes
                FOR EACH ROW EXECUTE FUNCTION tsee_registrar_historial_cliente();
        END IF;
    END $$;
    """,
    # Sembrar altas base para clientes existentes y reconstruir transiciones previas desde logs_auditoria
    """
    INSERT INTO historial_estado_cliente (
        cliente_id, estado_anterior, estado_nuevo,
        plan_anterior_id, plan_nuevo_id,
        precio_anterior, precio_nuevo, sector_id,
        tipo_evento, origen, usuario_id, motivo, fecha
    )
    SELECT c.id, NULL, 'activo'::estado_cliente_enum,
           NULL, c.plan_id,
           NULL, c.precio_contratado, c.sector_id,
           'alta', 'migracion_0015', NULL,
           'Registro base inicial reconstruido',
           c.creado_en
    FROM clientes c
    WHERE NOT EXISTS (
        SELECT 1 FROM historial_estado_cliente h WHERE h.cliente_id = c.id
    )
    """,
    """
    INSERT INTO historial_estado_cliente (
        cliente_id, estado_anterior, estado_nuevo,
        plan_anterior_id, plan_nuevo_id,
        precio_anterior, precio_nuevo, sector_id,
        tipo_evento, origen, usuario_id, motivo, fecha
    )
    SELECT l.referencia_id,
           (l.datos_anteriores->>'estado')::estado_cliente_enum,
           (l.datos_nuevos->>'estado')::estado_cliente_enum,
           c.plan_id, c.plan_id,
           c.precio_contratado, c.precio_contratado, c.sector_id,
           CASE
               WHEN (l.datos_nuevos->>'estado') = 'suspendido' THEN 'suspension'
               WHEN (l.datos_nuevos->>'estado') = 'activo' THEN 'reactivacion'
               WHEN (l.datos_nuevos->>'estado') = 'cancelado' THEN 'cancelacion'
               ELSE 'actualizacion'
           END,
           LOWER(l.modulo),
           l.usuario_id,
           'Reconstruido desde auditoría: ' || l.accion,
           l.fecha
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
    ORDER BY l.fecha ASC, l.id ASC
    """,
]


def upgrade() -> None:
    for stmt in _DDL_0015:
        op.execute(stmt)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_clientes_historial_estado ON clientes")
    op.execute("DROP FUNCTION IF EXISTS tsee_registrar_historial_cliente() CASCADE")
    op.execute("DROP TABLE IF EXISTS historial_estado_cliente CASCADE")
    op.execute("DROP INDEX IF EXISTS idx_movimientos_prod_ubic_fecha")
    op.execute("ALTER TABLE detalle_orden_servicio DROP CONSTRAINT IF EXISTS chk_det_orden_costo_snap")
    op.execute("ALTER TABLE detalle_venta DROP CONSTRAINT IF EXISTS chk_det_venta_costo_snap")
    op.execute("ALTER TABLE detalle_orden_servicio DROP COLUMN IF EXISTS costo_unitario_snapshot")
    op.execute("ALTER TABLE detalle_venta DROP COLUMN IF EXISTS costo_unitario_snapshot")
