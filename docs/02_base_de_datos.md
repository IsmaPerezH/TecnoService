# 02. Base de Datos

## 2.1 Motor y estrategia de esquema

La persistencia del sistema reside en **PostgreSQL 16** corriendo dentro del contenedor `tsee_postgres` con zona horaria fija en `America/Mexico_City`. El esquema actual en `db.sql` contiene **33 tablas en total** (**32 tablas del sistema** mapeadas en `backend/app/models/` más la tabla técnica `alembic_version` para control de migraciones), junto con tipos `ENUM`, llaves foráneas e índices parciales.

## 2.2 Modelo Entidad-Relación principal

La entidad central del sistema es `clientes`, alrededor de la cual giran la facturación (`planes`, `pagos`, `promesas_pago`), el aprovisionamiento de red (`routers`, `sectores`, `instalacion_equipos_red`), la operación de campo (`ordenes_servicio`, `tickets`), el almacén (`productos`, `movimientos_inventario`, `vales_salida_campo`) y la auditoría de accesos (`usuarios`).

![Entidades principales de la base de datos TSEE](./diagramas/02_modelo_datos_erd.png)

> **Imagen para Word:** insertar `docs/diagramas/02_modelo_datos_erd.png`.

## 2.3 Catálogo completo de las 32 tablas (+ `alembic_version`)

| Dominio | Archivo ORM (`backend/app/models/`) | Tablas reales en `db.sql` | Cantidad |
|---|---|---|---|
| Clientes, planes y cobranza | `clientes.py` | `tipos_cliente`, `sectores`, `planes`, `tipos_precio`, `titulares`, `clientes`, `instalacion_equipos_red`, `historial_estado_cliente`, `pagos`, `notificaciones` | 10 |
| Inventario, POS y técnicos | `inventario.py` | `productos`, `precios_producto`, `ventas`, `detalle_venta`, `movimientos_inventario`, `vales_salida_campo`, `detalle_vales_salida`, `stock_tecnicos` | 8 |
| Órdenes y equipos en campo | `ordenes.py` | `ordenes_servicio`, `detalle_orden_servicio`, `equipos_cliente` | 3 |
| Usuarios y auditoría | `usuarios.py` | `roles`, `usuarios`, `logs_auditoria` | 3 |
| Routers y respaldos MikroTik | `routers.py` | `routers`, `respaldos_mikrotik` | 2 |
| Soporte técnico | `tickets.py` | `tickets`, `comentarios_ticket` | 2 |
| Promesas de pago | `promesas.py` | `promesas_pago` | 1 |
| Monitoreo de red | `monitoreo.py` | `sector_incidentes`, `consumo_clientes` | 2 |
| Respaldos de base de datos | `respaldos.py` | `respaldos_bd` | 1 |
| Control de migraciones | *(Alembic)* | `alembic_version` | 1 |
| **Total en `db.sql`** | | | **33** |

## 2.4 Reglas clave de integridad

1. **Bloqueo transaccional en cobranza (`FOR UPDATE`):** Al registrar o cancelar un pago, el backend bloquea temporalmente el registro del cliente en PostgreSQL para evitar doble cobro o estados inconsistentes si dos cajeros o dos clics simultáneos actúan sobre el mismo contrato.
2. **Kardex de solo suma (*append-only*):** Los movimientos de inventario no se borran ni se editan sobre el registro histórico; cada corrección genera un nuevo movimiento con fecha, usuario y motivo para preservar la trazabilidad completa de bodega y vales de técnicos.
3. **Credenciales cifradas en repositorio:** Las contraseñas de usuarios y del portal se almacenan como hashes `bcrypt`, mientras que las contraseñas de los routers MikroTik se cifran con `Fernet` (AES-128-CBC) antes de escribirse en base de datos.
4. **Catálogos y estados tipados (`ENUM`):** Estados como `activo`, `en_gracia`, `suspendido`, `cancelado` o métodos de pago se restringen desde el motor de base de datos para impedir valores inválidos.
