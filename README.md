# Tecno Service Eben-Ezer (TSEE)

Sistema web de administración y control de red para el proveedor de internet **Tecno Service Eben-Ezer** (Villa Tejúpam de la Unión, Oaxaca), desarrollado como proyecto de Residencia Profesional en el ITSSMG.

Incluye clientes, planes, cobranza de internet, caja mostrador, tickets, instalaciones, control MikroTik, topología de red, inventario, respaldos automáticos y avisos por WhatsApp.

## Estructura del proyecto

```text
TECNO-SERVICE/
├── backend/                  # API REST (FastAPI + SQLAlchemy 2.0 Async)
│   ├── app/
│   │   ├── core/             # Sesión JWT, cifrado Fernet, tareas programadas y permisos
│   │   ├── models/           # Tablas y relaciones en SQLAlchemy
│   │   ├── routers/          # Endpoints por módulo
│   │   ├── schemas/          # Validación de entradas y salidas (Pydantic v2)
│   │   ├── services/         # Lógica de pagos, MikroTik, inventario, PDF, Excel y WhatsApp
│   │   └── templates/        # Formatos HTML imprimibles (recibo de pago y vale de salida)
│   ├── scripts/              # Utilidades de mantenimiento
│   ├── main.py               # Punto de entrada FastAPI
│   └── .env.example          # Plantilla de variables del backend
├── frontend/                 # Interfaz web (React 19 + Vite + Tailwind CSS v4)
│   └── src/
│       ├── components/       # Componentes reutilizables (Sidebar, UI, modales y tablas)
│       ├── context/          # Contexto de sesión (AuthContext)
│       ├── pages/            # Pantallas principales del sistema
│       ├── services/         # Cliente HTTP Axios con manejo de JWT
│       └── utils/            # Alertas, fechas, GPS e impresión directa
├── docker-compose.yml        # PostgreSQL 16 + Evolution API (WhatsApp)
├── db.sql                    # Esquema inicial de la base de datos (31 tablas + alembic_version)
├── iniciar_sistema.bat       # Arranque en modo desarrollo
├── iniciar_produccion.bat    # Arranque en modo producción (build estático + backend)
└── .env.example              # Plantilla global de variables de entorno
```

## Tecnologías principales

| Capa | Tecnología |
|---|---|
| Base de datos | PostgreSQL 16 (Docker) |
| Backend | FastAPI, SQLAlchemy 2.0 Async, asyncpg, Pydantic v2, openpyxl |
| Frontend | React 19, Vite 8, Tailwind CSS v4, SweetAlert2 |
| Seguridad | JWT (`python-jose`), bcrypt, Fernet (AES-128-CBC), HMAC-SHA256 |
| Red | MikroTik RouterOS API (`librouteros`) y SSH/SFTP (`paramiko`) |
| Automatización | APScheduler (vencimientos, promesas de pago y respaldos) |

## Módulos disponibles

- **Operación:** Dashboard, Clientes, Planes, Cobranza (recibo horizontal, WhatsApp y corte de caja en impresión/Excel), Caja Mostrador, Tickets e Instalaciones (órdenes 2 por hoja Carta).
- **Red e Inventario:** MikroTik (colas simples, árbol de colas, address lists e importación WinBox), Topología en vivo, Routers y Antenas, e Inventario (bodega, vales de salida y stock de técnicos).
- **Sistema (Admin):** WhatsApp y Avisos, Usuarios, Respaldos (Base de Datos y MikroTik con Google Drive vía `rclone`) y Logs.
- **Público:** Portal de Clientes (`/portal`) y Aviso de Corte (`/aviso-corte`).

## Instalación y arranque

### Requisitos
- Docker Desktop activo
- Python 3.11+
- Node.js 20+

### 1. Configurar variables de entorno

```powershell
Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
```

Generar las claves para `backend/.env`:

```powershell
python -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))"
python -c "from cryptography.fernet import Fernet; print('ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
```

### 2. Levantar PostgreSQL

```powershell
docker compose up -d
```

### 3. Iniciar el backend

```powershell
cd backend
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Documentación interactiva (Swagger): `http://localhost:8000/docs`

### 4. Iniciar el frontend

Desarrollo:
```powershell
cd frontend
npm install
npm run dev
```

Producción local / Tailscale HTTPS (más rápido en celular):
```powershell
.\iniciar_produccion.bat
```

## Autor

**Ismael Hernández Pérez** — No. Control: 22105008  
Instituto Tecnológico Superior de la Sierra Mixteca de Guerrero (ITSSMG)  
Residencia Profesional — Tecno Service Eben-Ezer, Villa Tejúpam de la Unión, Oaxaca
