# 01. Arquitectura y Stack Tecnológico

## 1.1 Propósito del sistema

TSEE centraliza la operación diaria de **Tecno Service Eben-Ezer** en una sola aplicación web. Sustituye controles dispersos en hojas de cálculo y cortes manuales en WinBox por un flujo unificado que cubre clientes, cobranza de internet, venta en mostrador, inventario con Kardex, órdenes de instalación, tickets de soporte, portal de clientes y control automático sobre routers MikroTik.

## 1.2 Arquitectura general

El sistema sigue una arquitectura cliente-servidor desacoplada en tres niveles:

- **Presentación:** Aplicación web en React 19 consumida desde navegadores de la red local por personal interno (administrador, cajero y técnico) y por clientes a través del Portal de Clientes y el Aviso de Corte (Walled Garden).
- **Aplicación y lógica:** API REST construida con FastAPI sobre Python asíncrono, acompañada por `APScheduler` para tareas programadas (cortes nocturnos, vencimiento de promesas de pago y respaldos automáticos).
- **Datos, red e integraciones:** Base de datos relacional PostgreSQL 16 en contenedor Docker, comunicación directa por API RouterOS (`librouteros`) hacia los routers MikroTik de campo y un microservicio Node.js independiente para mensajería por WhatsApp.

![Arquitectura general del sistema TSEE](./diagramas/01_arquitectura_sistema.png)

> **Imagen para Word:** insertar `docs/diagramas/01_arquitectura_sistema.png`.

## 1.3 Stack tecnológico y justificación

| Capa | Tecnología | Por qué se eligió |
|---|---|---|
| Base de datos | PostgreSQL 16 (Docker Alpine) | Integridad transaccional estricta (`FOR UPDATE`), soporte nativo de tipos `ENUM`, índices parciales y facilidad de respaldo con `pg_dump`. |
| Backend | FastAPI + SQLAlchemy 2.0 Async (`asyncpg`) + Pydantic v2 | Validación automática de entrada/salida, documentación OpenAPI en `/docs` y manejo concurrente de peticiones sin bloquear caja mientras se consulta la red. |
| Control de red | `librouteros` + `paramiko` | Comunicación directa con routers MikroTik (RouterOS v6 y v7) para Simple Queues, PPPoE y Address Lists. Se envuelve en `asyncio.to_thread` para no frenar el servidor. |
| Programación de tareas | `APScheduler` | Ejecuta el barrido de vencimientos, corte por morosidad, vencimiento de promesas de pago y respaldos de BD sin depender de servicios externos. |
| Frontend | React 19 + Vite + Tailwind CSS v4 | Interfaz ligera con carga diferida por ruta (`React.lazy`), mapas interactivos con Leaflet y lectura de códigos de barras/QR con `html5-qrcode`. |
| Mensajería | Node.js + Baileys (`whatsapp/index.mjs`) | Contenedor aislado que envía recibos, recordatorios y avisos de corte por WhatsApp sin acoplar dependencias de Node al backend Python. |
| Seguridad | `bcrypt`, `python-jose` (JWT), `cryptography` (Fernet), `HMAC-SHA256` | Protege contraseñas, sesiones con revocación, credenciales de routers almacenadas en BD y autenticidad de recibos de pago. |

## 1.4 Organización del repositorio

```text
TECNO-SERVICE/
├── backend/
│   ├── main.py                # Arranque FastAPI, CORS, middleware y rutas /api/v1
│   ├── app/
│   │   ├── config.py          # Lectura tipada de variables de entorno (.env)
│   │   ├── database.py        # Motor asíncrono SQLAlchemy y sesiones por petición
│   │   ├── core/              # Seguridad, cifrado Fernet, RBAC, scheduler y rate limit
│   │   ├── models/            # Modelos ORM de las tablas en PostgreSQL
│   │   ├── schemas/           # Esquemas Pydantic para validar peticiones y respuestas
│   │   ├── routers/           # 21 módulos de endpoints REST
│   │   └── services/          # Lógica de negocio (pagos, MikroTik, inventario, PDF, WhatsApp)
│   └── migrations/            # Migraciones versionadas con Alembic
├── frontend/
│   └── src/
│       ├── App.jsx            # Enrutamiento, protección por rol y carga diferida
│       ├── context/           # Estado global de autenticación (AuthContext)
│       ├── services/          # Cliente Axios con interceptores JWT
│       ├── pages/             # Pantallas principales del sistema
│       ├── components/        # Componentes reutilizables, modales y gráficas
│       └── utils/             # Fechas, GPS, impresión térmica/recibos y alertas
├── whatsapp/                  # Microservicio Node.js para sesión y envío de WhatsApp
├── db.sql                     # Esquema inicial de PostgreSQL (32 tablas + alembic_version)
├── docker-compose.yml         # Contenedores de PostgreSQL 16 y WhatsApp
└── docs/                      # Esta documentación técnica, diagramas y capturas
```
