# 05. Seguridad, Despliegue y Operación

## 5.1 Controles de seguridad implementados

El sistema aplica medidas concretas para proteger accesos, cobros y credenciales de red (`backend/app/core/security.py`, `crypto.py`, `dependencies.py` y `ratelimit.py`):

- **Contraseñas con `bcrypt`:** Se almacenan únicamente hashes con salt aleatorio. Si una contraseña supera 72 bytes, se pre-hashea con SHA-256 para evitar truncamiento. En inicios de sesión fallidos se ejecuta una comprobación señuelo (`DUMMY_PASSWORD_HASH`) para igualar tiempos de respuesta.
- **Sesiones JWT con revocación y control de versión:** Cada token incluye un identificador único (`jti`) para invalidarlo al cerrar sesión y una huella corta de la contraseña actual (`firma_version_password`) que cierra sesiones viejas si el usuario cambia su clave.
- **Control de acceso por roles (RBAC):** Los endpoints distinguen entre Administrador (`rol_id = 1`), Cajero y Técnico, bloqueando rutas sensibles (usuarios, logs, respaldos, configuración) a cuentas sin privilegios.
- **Aislamiento del Portal de Clientes:** Los tokens del portal usan una clave derivada distinta (`_clave_portal`) y expiran en 120 minutos, impidiendo que un token de cliente sea aceptado en el panel administrativo.
- **Firmas `HMAC-SHA256` en recibos:** Cada enlace de recibo se valida con una firma corta (`generar_firma_recibo`) para evitar la alteración de folios por URL.
- **Cifrado de credenciales MikroTik (`crypto.py`):** Las contraseñas de routers se cifran con **Fernet** (AES-128-CBC) usando `ENCRYPTION_KEY` antes de guardarse en PostgreSQL.

```python
def encrypt_secret(plaintext: str) -> str:
    """Cifra un texto para guardarlo protegido en la base de datos."""
    if not plaintext:
        return plaintext
    return _fernet().encrypt(plaintext.encode()).decode()
```

## 5.2 Infraestructura y despliegue local

TSEE opera sobre un equipo servidor con **Windows** y **Docker Desktop**. Los servicios de base de datos y WhatsApp corren aislados en contenedores ligados únicamente a `127.0.0.1`, mientras que FastAPI y la interfaz web atienden a la red local de la oficina y se comunican con los routers MikroTik de campo.

![Topología de despliegue y puertos de TSEE](./diagramas/04_despliegue_infraestructura.png)

> **Imagen para Word:** insertar `docs/diagramas/04_despliegue_infraestructura.png`.

### Puertos y servicios

| Servicio | Puerto | Ubicación |
|---|---|---|
| Frontend React (Vite / producción) | `5173` | Host Windows (`iniciar_produccion.bat` / `iniciar_sistema.bat`) |
| Backend FastAPI (Uvicorn) | `8000` | Host Windows (`backend/venv`) |
| PostgreSQL 16 (`tsee_postgres`) | `127.0.0.1:5432` | Contenedor Docker (`docker-compose.yml`) |
| Servicio WhatsApp (`tsee_whatsapp`) | `127.0.0.1:8080` | Contenedor Docker (`docker-compose.yml`) |
| Routers MikroTik (RouterOS API) | `8728` (o personalizado) | Red WISP de campo |

### Puesta en marcha resumida

1. Copiar `.env.example` a `.env` (raíz) y `backend/.env.example` a `backend/.env`, configurando `POSTGRES_PASSWORD`, `SECRET_KEY` y `ENCRYPTION_KEY`.
2. Levantar los contenedores base: `docker compose up -d`.
3. Iniciar el sistema completo con `iniciar_sistema.bat` (desarrollo) o `iniciar_produccion.bat` (operación diaria).

## 5.3 Respaldos y recuperación

- **Base de datos PostgreSQL:** El servicio `respaldo_bd_service.py` genera respaldos `.sql` / `.dump` en la carpeta `backups/` tanto bajo demanda desde el panel como de forma programada mediante `APScheduler`.
- **Routers MikroTik:** El servicio `respaldo_service.py` extrae copias de configuración de los routers registrados para recuperación rápida ante fallos de hardware en torre.

## 5.4 Pruebas automatizadas

El backend cuenta con pruebas unitarias y de integración en `backend/tests/` ejecutables con:

```powershell
cd backend
.\venv\Scripts\pytest -v
```

Para verificar compilación del frontend antes de publicar cambios:

```powershell
cd frontend
npm run build
```

## 5.5 Solución de incidencias frecuentes

| Síntoma | Causa habitual | Acción correctiva |
|---|---|---|
| Error al iniciar sesión en un router MikroTik | Puerto API (`8728`) cerrado o contraseña cambiada en WinBox | Verificar `/ip service` en el router y actualizar la credencial en el módulo **Routers**. |
| `ValueError` al descifrar credenciales de routers | Se modificó `ENCRYPTION_KEY` en `backend/.env` | Restaurar la clave original con la que se cifraron los registros o volver a guardar las contraseñas. |
| Los avisos de WhatsApp quedan en cola | Sesión de WhatsApp desconectada o contenedor detenido | Revisar `docker ps` (`tsee_whatsapp`) y volver a escanear el QR desde **Configuración → WhatsApp y Avisos**. |
| El backend no conecta a PostgreSQL | Docker Desktop apagado o `POSTGRES_PASSWORD` distinto | Iniciar Docker Desktop, ejecutar `docker compose up -d` y verificar que `.env` y `backend/.env` coincidan. |
