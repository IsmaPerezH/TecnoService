# 03. Backend, API REST e Integraciones

## 3.1 Estructura por capas

El backend en `backend/` está construido con **FastAPI** y sigue una separación en cuatro capas para aislar la entrada HTTP de la lógica de negocio y del acceso a datos:

1. **`routers/` (21 módulos):** Definen rutas REST bajo `/api/v1/...`, validan permisos por rol y delegan el trabajo a los servicios.
2. **`schemas/` (15 módulos):** Validan datos de entrada y formatean respuestas con Pydantic v2.
3. **`services/` (16 módulos):** Implementan transacciones de cobro, comunicación con routers MikroTik, cálculos de fechas, Kardex, PDF/Excel y mensajería.
4. **`models/` (9 módulos):** Definen las tablas ORM de SQLAlchemy 2.0 Async.

La documentación interactiva de todos los endpoints (Swagger UI) se genera automáticamente en `http://localhost:8000/docs`.

## 3.2 Módulos de la API REST

| Módulo (`backend/app/routers/`) | Responsabilidad principal |
|---|---|
| `auth.py`, `usuarios.py`, `logs.py` | Login JWT, cierre de sesión con revocación, gestión de usuarios/roles y consulta de bitácora. |
| `clientes.py`, `planes.py`, `sectores.py` | Alta, edición, baja y consulta de clientes (internet y compradores), planes y sectores. |
| `pagos.py`, `ventas.py`, `promesas.py` | Cobranza de internet, recibos imprimibles, venta en mostrador (POS), corte diario y promesas de pago (24h/48h). |
| `mikrotik.py`, `routers_mikrotik.py`, `monitoreo.py` | Corte/reactivación de clientes, colas, PPPoE, Address Lists, importación WinBox, multi-router y monitoreo de nodos. |
| `inventario.py` | Bodega, Kardex inmutable, vales de salida, stock por técnico y equipos asignados. |
| `ordenes.py`, `tickets.py` | Órdenes de instalación con firma digital y tickets de soporte técnico. |
| `portal.py`, `dashboard.py` | Portal de autoservicio para clientes, aviso de corte y métricas financieras/operativas. |
| `agente.py`, `cron.py`, `respaldos.py`, `respaldos_bd.py` | Bot/avisos de WhatsApp, ejecución manual de barridos y respaldos de MikroTik y PostgreSQL. |

## 3.3 Flujo crítico: cobranza y reactivación en MikroTik

El registro de un pago combina consistencia financiera en PostgreSQL con aprovisionamiento de red en tiempo real. Si el router de campo no responde en ese instante, el cobro no se pierde: queda guardado en base de datos y se registra un aviso en los logs para reintento posterior.

![Flujo de registro de pago y reactivación en MikroTik](./diagramas/03_flujo_cobranza_mikrotik.png)

> **Imagen para Word:** insertar `docs/diagramas/03_flujo_cobranza_mikrotik.png`.

### Fragmento representativo: protección contra doble cobro (`backend/app/services/pago_service.py`)

Antes de insertar el recibo, el servicio bloquea la fila del cliente con `with_for_update()` y comprueba si existe un pago idéntico en los últimos 15 segundos para evitar cargos duplicados por doble clic o reintentos de red:

```python
res_cliente = await db.execute(select(Cliente).where(Cliente.id == cliente_id).with_for_update())
cliente = res_cliente.scalar_one_or_none()

# Evita doble cobro si el cajero hace doble clic en menos de 15 segundos
res_reciente = await db.execute(
    select(Pago.id, Pago.folio)
    .where(
        Pago.cliente_id == cliente_id,
        Pago.estado == EstadoPagoEnum.activo,
        Pago.monto == monto,
        Pago.metodo_pago == metodo_pago,
        Pago.creado_en >= func.now() - text("INTERVAL '15 seconds'"),
    )
    .order_by(Pago.id.desc())
    .limit(1)
)
```

## 3.4 Integración con MikroTik y tareas programadas

- **Aislamiento de llamadas de red:** `librouteros` trabaja de forma síncrona sobre el puerto API (`8728`). Para que un router lento o caído no congele el servidor FastAPI, cada operación de red se ejecuta en un hilo separado mediante `asyncio.to_thread` y las credenciales se resuelven desde `routers_mikrotik` descifrándolas en memoria con Fernet.
- **Automatización con `APScheduler` (`backend/app/core/scheduler.py`):**
  - **Barrido nocturno de vencimientos:** Revisa contratos vencidos, aplica días de gracia o suspende en MikroTik.
  - **Despacho matutino de WhatsApp (09:00 hrs):** Envía avisos pendientes con pausa de 2 segundos entre mensajes y reintenta envíos fallidos.
  - **Monitoreo y respaldos:** Actualiza el estado de routers/sectores y programa copias de seguridad de routers MikroTik y de PostgreSQL.

```python
async def tarea_despacho_matutino_whatsapp():
    """Envía a las 09:00 los avisos de WhatsApp pendientes y reintenta los fallidos."""
    async with AsyncSessionLocal() as db:
        res = await despachar_notificaciones_pendientes(
            db,
            reintentar_fallidas=True,
            pausa_entre_envios_seg=2.0,
        )
```

## 3.5 Microservicio de WhatsApp

El contenedor `tsee_whatsapp` (`whatsapp/index.mjs`) expone una API HTTP local en el puerto `8080` protegida con `WHATSAPP_API_KEY`. Mantiene la sesión vinculada por QR en el volumen persistente `tsee_whatsapp_auth` y reenvía mensajes entrantes al backend mediante webhook (`/api/v1/agente/whatsapp/entrante`) para respuestas automáticas y consultas de clientes.
