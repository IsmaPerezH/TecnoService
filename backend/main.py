"""Punto de entrada de la API de TSEE: configura rutas, seguridad y tareas al iniciar."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from app.config import settings
from app.database import engine, AsyncSessionLocal
from app.routers import (
    auth, planes, clientes, pagos, inventario, ordenes, tickets, cron,
    mikrotik, portal, usuarios, routers_mikrotik, respaldos, respaldos_bd, promesas, monitoreo,
    ventas, sectores, dashboard, agente, logs,
)
from app.core.scheduler import iniciar_scheduler, detener_scheduler, tarea_horarios_servicio
from app.core.migrations import aplicar_migraciones
from app.core.bootstrap import advertir_credenciales_por_defecto

logger = logging.getLogger(__name__)


class _FiltroRutasRuidosas(logging.Filter):
    """Oculta peticiones repetitivas de escaneo para mantener limpios los registros."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Devuelve False si el mensaje corresponde a la ruta ignorada."""
        return "/v1/models" not in record.getMessage()


logging.getLogger("uvicorn.access").addFilter(_FiltroRutasRuidosas())


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Prepara la base de datos y tareas programadas al arrancar, y libera recursos al apagar."""
    try:
        await aplicar_migraciones()
    except Exception:
        logger.exception("No se pudieron aplicar las migraciones; se cancela el arranque")
        raise

    try:
        async with AsyncSessionLocal() as session:
            await advertir_credenciales_por_defecto(session)
    except Exception as e:
        logger.warning("No se pudieron revisar las credenciales por defecto: %s", e)

    iniciar_scheduler()
    try:
        await tarea_horarios_servicio()
    except Exception as e:
        logger.warning("No se pudo sincronizar horarios al arranque: %s", e)
    logger.info("Sistema TSEE iniciado")

    yield

    detener_scheduler()
    from app.services.whatsapp_service import cerrar_http_client
    await cerrar_http_client()
    await engine.dispose()
    logger.info("Sistema TSEE apagado")


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Sistema de Gestión Integral para Tecno Service Eben-Ezer (TSEE)",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.is_development else None,
    redoc_url="/redoc" if settings.is_development else None,
    openapi_url="/openapi.json" if settings.is_development else None,
)

_origins_regex = (
    r"^https?://("
    r"localhost|127\.0\.0\.1"
    r"|192\.168\.\d{1,3}\.\d{1,3}"
    r"|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"|172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3}"
    r"|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}"
    r"|[a-zA-Z0-9-]+\.local"
    r")(:\d+)?$"
    if settings.is_development
    else None
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=_origins_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Portal-Token", "X-Cron-Key", "X-Requested-With", "Accept"],
)


@app.middleware("http")
async def cabeceras_seguridad(request: Request, call_next):
    """Agrega cabeceras de seguridad a cada respuesta y evita que el navegador guarde datos de la API."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), payment=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com data:; "
        "img-src 'self' data:; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'none'"
    )
    if not settings.is_development:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if request.url.path.startswith("/api/") and "Cache-Control" not in response.headers:
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(Exception)
async def manejador_excepciones_global(request: Request, exc: Exception):
    """Captura errores inesperados, los registra y responde con un mensaje genérico."""
    logger.exception("Error interno en %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Error interno del servidor. Contacte al administrador."},
    )


prefix = settings.api_prefix
for mod in (
    auth, planes, clientes, pagos, inventario, ventas, ordenes, tickets, cron,
    mikrotik, portal, routers_mikrotik, respaldos, respaldos_bd, promesas, monitoreo, sectores, dashboard,
    usuarios, agente, logs,
):
    app.include_router(mod.router, prefix=prefix)


@app.get("/", include_in_schema=False)
async def root(request: Request):
    """Redirige navegadores al aviso de corte del portal o responde con un mensaje de estado."""
    accept = (request.headers.get("accept") or "").lower()
    if "text/html" in accept:
        from fastapi.responses import RedirectResponse
        base_portal = next((o for o in settings.cors_origins if ":5174" in o), None) or (
            settings.cors_origins[0] if settings.cors_origins else "http://localhost:5174"
        )
        return RedirectResponse(url=f"{base_portal.rstrip('/')}/aviso-corte", status_code=302)
    return {"mensaje": "TSEE API corriendo."}


@app.get("/health", tags=["Sistema"], summary="Estado del sistema")
async def health_check():
    """Comprueba si la API y la base de datos responden correctamente."""
    db_ok = True
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT version()"))
        db_status = "conectada"
    except Exception as e:
        db_ok = False
        logger.error("Error de salud en base de datos: %s", e)
        db_status = f"error: {str(e)}" if settings.is_development else "error"

    payload = {
        "status": "ok" if db_ok else "degraded",
        "proyecto": settings.PROJECT_NAME,
        "version": "0.1.0",
        "entorno": settings.ENVIRONMENT,
        "base_de_datos": db_status,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if not db_ok:
        return JSONResponse(status_code=503, content=payload)
    return payload
