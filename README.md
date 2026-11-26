# TSEE — Sistema de Gestión Integral

Sistema administrativo y de control de red para el proveedor de servicios de internet (WISP/FTTH) **Tecno Service Eben-Ezer**, desarrollado como proyecto de Residencia Profesional en el ITSSMG. Cubre la gestión de clientes, cobranza transaccional, aprovisionamiento y corte en routers MikroTik RouterOS, inventario con Kardex inmutable, órdenes de instalación y soporte técnico.

---

## Estructura del proyecto

```
TECNO-SERVICE/
├── backend/                  # API REST — FastAPI + SQLAlchemy 2.0 Async
│   ├── app/
│   │   ├── core/             # Seguridad (JWT, Fernet, HMAC), scheduler, RBAC
│   │   ├── models/           # Modelos ORM (SQLAlchemy 2.0)
│   │   ├── routers/          # Endpoints REST por módulo
│   │   ├── schemas/          # Esquemas de validación Pydantic v2
│   │   └── services/         # Lógica transaccional y cliente RouterOS
│   ├── tests/                # Suite de pruebas automatizadas (pytest)
│   ├── main.py               # Punto de entrada FastAPI
│   └── .env.example          # Plantilla de variables de entorno del backend
├── frontend/                 # Interfaz web — React 19 + Vite + Tailwind CSS v4
│   └── src/
│       ├── components/       # Componentes reutilizables (Sidebar, UI, Modales)
│       ├── context/          # Contexto de autenticación y sesión
│       ├── pages/            # Vistas operativas por módulo
│       └── services/         # Cliente HTTP Axios con interceptores JWT
├── docker-compose.yml        # Contenedor PostgreSQL 16 Alpine + WhatsApp
├── db.sql                    # Esquema DDL unificado (23 tablas + catálogos IFT)
└── .env.example              # Plantilla global de variables de entorno
```

---

## Stack tecnológico

| Capa | Tecnología |
|---|---|
| Base de datos | PostgreSQL 16 (Docker Alpine) |
| Backend | FastAPI + SQLAlchemy 2.0 Async + asyncpg + Pydantic v2 |
| Frontend | React 19 + Vite + Tailwind CSS v4 |
| Seguridad | JWT (`python-jose` + `bcrypt`) + Cifrado `Fernet` (AES-128-CBC) + Firmas `HMAC-SHA256` |
| Control de red | MikroTik RouterOS API (`librouteros` sobre `asyncio.to_thread`) |
| Tareas programadas | APScheduler (barrido nocturno de vencimientos y promesas de pago) |

---

## Módulos del sistema

| Clave | Módulo | Estado |
|---|---|---|
| MOD-01 | Clientes (Internet y Compradores) | Operativo |
| MOD-02 | Caja y Cobranza + Recibos imprimibles + Venta en Mostrador (POS) | Operativo |
| MOD-03 | MikroTik (Corte / Reactivación / Simple Queues / PPPoE) | Operativo |
| MOD-04 | Dashboard Financiero y Estado Operativo de Red | Operativo |
| MOD-05 | Inventario, Equipos y Kardex append-only + Vales de Técnico | Operativo |
| MOD-07 | Tickets de Soporte e Instalaciones con firma digital | Operativo |
| MOD-08 | Portal de Clientes y Aviso de Corte (Walled Garden) | Operativo |
| M1–M5 | Multi-Router en BD, Promesas de Pago (24h/48h), FTTH PPPoE y Monitoreo | Operativo |

---

## Instalación y puesta en marcha

### Requisitos previos
- Docker Desktop activo
- Python 3.11+
- Node.js 20+

### 1. Configurar variables de entorno

Copiar las plantillas `.env.example` en la raíz y en `backend/`:

```powershell
Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
```

Generar las claves criptográficas para `backend/.env`:

```powershell
python -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))"
python -c "from cryptography.fernet import Fernet; print('ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```

### 2. Levantar la base de datos PostgreSQL 16

```powershell
docker compose up -d
```

> Al iniciar por primera vez, el contenedor ejecuta automáticamente [`db.sql`](./db.sql) para crear las tablas, tipos `ENUM`, índices parciales y catálogos iniciales. Si necesitas reinicializar manualmente el esquema:
> ```powershell
> docker cp db.sql tsee_postgres:/tmp/db.sql
> docker exec tsee_postgres psql -U tsee_user -d tecno_service -f /tmp/db.sql
> ```

### 3. Iniciar el backend FastAPI

```powershell
cd backend
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Documentación OpenAPI (Swagger UI): `http://localhost:8000/docs`

### 4. Iniciar el frontend React

```powershell
cd frontend
npm install
npm run dev
```

Aplicación disponible en: `http://localhost:5173`

---

## Pruebas automatizadas

Para ejecutar la suite de pruebas en el backend:

```powershell
cd backend
.\venv\Scripts\pytest -v
```

---

## Autor

**Ismael Hernández Pérez** — No. Control: 22105008  
Instituto Tecnológico Superior de la Sierra Mixteca de Guerrero (ITSSMG)  
Residencia Profesional — Tecno Service Eben-Ezer, Villa Tejupam de la Unión, Oaxaca
