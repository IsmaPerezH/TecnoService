"""Configura y arranca las tareas programadas (cortes, avisos y respaldos)."""

import logging
from zoneinfo import ZoneInfo
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from app.database import AsyncSessionLocal
from app.services.cron_service import (
    ejecutar_barrido_nocturno_tolerancia,
    aplicar_horarios_servicio,
)
from app.services.respaldo_service import (
    ejecutar_respaldos as ejecutar_respaldos_mikrotik,
    obtener_configuracion_respaldos,
)
from app.services.respaldo_bd_service import (
    ejecutar_respaldo_bd,
    obtener_configuracion_respaldos_bd,
)
from app.services.monitor_service import obtener_tablero_completo_noc
from app.services.consumo_service import recolectar_consumo_clientes
from app.services.whatsapp_service import despachar_notificaciones_pendientes

logger = logging.getLogger(__name__)
scheduler = AsyncIOScheduler(timezone=ZoneInfo("America/Mexico_City"))
JOB_RESPALDOS_ID = "respaldos_mikrotik_tsee"
JOB_RESPALDOS_BD_ID = "respaldos_bd_tsee"


async def tarea_nocturna_vencimientos():
    """Revisa vencimientos de clientes al inicio del día y aplica gracia o corte."""
    logger.info("[CRON] Iniciando barrido diario de vencimientos...")
    try:
        r = await ejecutar_barrido_nocturno_tolerancia(despachar_ahora=False)
        logger.info(
            "[CRON] Completado: %s revisados, %s en gracia, %s suspendidos, %s errores MikroTik.",
            r["total_revisados"],
            r["en_periodo_gracia"],
            r["suspendidos_por_corte"],
            r.get("errores_mikrotik", 0),
        )
    except Exception:
        logger.exception("[CRON] Error en barrido nocturno")


async def tarea_despacho_matutino_whatsapp():
    """Envía a las 09:00 los avisos de WhatsApp pendientes y reintenta los fallidos."""
    logger.info("[SCHEDULER] Despachando cola de WhatsApp (09:00 hrs)...")
    try:
        async with AsyncSessionLocal() as db:
            res = await despachar_notificaciones_pendientes(
                db,
                reintentar_fallidas=True,
                pausa_entre_envios_seg=2.0,
            )
            logger.info("[SCHEDULER] WhatsApp: %s enviadas, %s fallidas.", res["enviadas"], res["fallidas"])
    except Exception:
        logger.exception("[SCHEDULER] Error al despachar WhatsApp")


async def tarea_monitoreo_noc():
    """Actualiza en segundo plano el estado de routers y sectores para el tablero de monitoreo."""
    try:
        async with AsyncSessionLocal() as db:
            await obtener_tablero_completo_noc(db, forzar_recarga=True)
    except Exception:
        logger.exception("[SCHEDULER] Error al actualizar monitoreo NOC")


async def tarea_recolectar_consumo():
    """Registra muestras de velocidad y bytes consumidos de clientes activos cada 5 minutos."""
    try:
        res = await recolectar_consumo_clientes()
        if res.get("muestras"):
            logger.debug("[SCHEDULER] Consumo guardado: %s muestras (%s routers).", res["muestras"], res["routers"])
    except Exception:
        logger.exception("[SCHEDULER] Error al recolectar consumo de clientes")


async def tarea_horarios_servicio():
    """Activa o pausa clientes con cobro por días según su horario configurado."""
    logger.info("[SCHEDULER] Aplicando horarios por dias de servicio...")
    try:
        r = await aplicar_horarios_servicio()
        logger.info(
            "[SCHEDULER] Horarios: %s activados, %s pausados, %s errores.",
            r["activados"],
            r["pausados"],
            r["errores"],
        )
    except Exception:
        logger.exception("[SCHEDULER] Error al aplicar horarios")


async def tarea_respaldo_automatico_mikrotik():
    """Genera el respaldo programado de todos los routers MikroTik activos."""
    logger.info("[SCHEDULER] Ejecutando respaldo automático de routers MikroTik...")
    try:
        r = await ejecutar_respaldos_mikrotik(origen="automatico")
        logger.info(
            "[SCHEDULER] Respaldos MikroTik: %s/%s correctos, %s subidos a Drive, %s errores.",
            r["exitosos"],
            r["total_routers"],
            r["subidos_drive"],
            r["errores"],
        )
    except Exception:
        logger.exception("[SCHEDULER] Error en respaldo automático MikroTik")


async def tarea_respaldo_automatico_bd():
    """Genera el respaldo programado de la base de datos PostgreSQL."""
    logger.info("[SCHEDULER] Ejecutando respaldo automático de Base de Datos...")
    try:
        r = await ejecutar_respaldo_bd(origen="automatico")
        rsp = r["respaldo"]
        logger.info(
            "[SCHEDULER] Respaldo BD (%s): estado=%s, drive=%s.",
            rsp.nombre_base,
            rsp.estado,
            rsp.drive_estado,
        )
    except Exception:
        logger.exception("[SCHEDULER] Error en respaldo automático BD")


def _construir_trigger_respaldos(cfg: dict) -> CronTrigger:
    """Construye el horario de ejecución para respaldos según la frecuencia elegida."""
    hora_raw = str(cfg.get("hora_ejecucion") or "02:30")
    try:
        hh_str, mm_str = hora_raw.split(":", 1)
        hh = max(0, min(23, int(hh_str)))
        mm = max(0, min(59, int(mm_str)))
    except Exception:
        hh, mm = 2, 30

    frecuencia = cfg.get("frecuencia") or "diario"
    if frecuencia == "cada_12h":
        horas = ",".join(str(h) for h in sorted({hh, (hh + 12) % 24}))
        return CronTrigger(hour=horas, minute=mm)
    if frecuencia == "semanal":
        dia = max(0, min(6, int(cfg.get("dia_semana", 6))))
        return CronTrigger(day_of_week=dia, hour=hh, minute=mm)
    return CronTrigger(hour=hh, minute=mm)


def _reprogramar_job_respaldo(job_id: str, nombre: str, tarea, cfg: dict) -> None:
    """Actualiza o quita una tarea de respaldo programada según su configuración."""
    if not cfg.get("habilitado", True):
        if scheduler.get_job(job_id):
            scheduler.remove_job(job_id)
        return
    scheduler.add_job(
        tarea,
        trigger=_construir_trigger_respaldos(cfg),
        id=job_id,
        name=nombre,
        replace_existing=True,
    )


def _proxima_ejecucion_job(job_id: str) -> str | None:
    """Devuelve la fecha y hora de la próxima ejecución de una tarea programada."""
    if not scheduler.running:
        return None
    job = scheduler.get_job(job_id)
    return job.next_run_time.isoformat() if job and job.next_run_time else None


def reprogramar_respaldos_mikrotik(cfg: dict | None = None) -> None:
    """Aplica el horario vigente para los respaldos automáticos de routers MikroTik."""
    _reprogramar_job_respaldo(
        JOB_RESPALDOS_ID,
        "Respaldo automático de routers MikroTik",
        tarea_respaldo_automatico_mikrotik,
        cfg or obtener_configuracion_respaldos(),
    )


def obtener_proxima_ejecucion_respaldos() -> str | None:
    """Devuelve cuándo correrá el siguiente respaldo automático de routers MikroTik."""
    return _proxima_ejecucion_job(JOB_RESPALDOS_ID)


def reprogramar_respaldos_bd(cfg: dict | None = None) -> None:
    """Aplica el horario vigente para los respaldos automáticos de la base de datos."""
    _reprogramar_job_respaldo(
        JOB_RESPALDOS_BD_ID,
        "Respaldo automático de Base de Datos PostgreSQL",
        tarea_respaldo_automatico_bd,
        cfg or obtener_configuracion_respaldos_bd(),
    )


def obtener_proxima_ejecucion_respaldos_bd() -> str | None:
    """Devuelve cuándo correrá el siguiente respaldo automático de la base de datos."""
    return _proxima_ejecucion_job(JOB_RESPALDOS_BD_ID)


def iniciar_scheduler():
    """Registra todas las tareas periódicas del sistema y arranca el programador."""
    tareas_base = (
        (tarea_horarios_servicio, CronTrigger(minute="*/15"), "horarios_servicio_tsee", "Activacion por dias de servicio (cada 15 min)"),
        (tarea_nocturna_vencimientos, CronTrigger(hour=0, minute=1), "barrido_nocturno_tsee", "Barrido diario de vencimientos"),
        (tarea_despacho_matutino_whatsapp, CronTrigger(hour=9, minute=0), "despacho_whatsapp_matutino_tsee", "Despacho matutino WhatsApp (09:00 hrs)"),
        (tarea_monitoreo_noc, CronTrigger(minute="*/3"), "monitoreo_noc_tsee", "Actualizacion en segundo plano del tablero NOC (cada 3 min)"),
        (tarea_recolectar_consumo, CronTrigger(minute="*/5"), "consumo_clientes_tsee", "Muestreo de consumo de clientes MikroTik (cada 5 min)"),
    )
    for fn, trigger, job_id, nombre in tareas_base:
        scheduler.add_job(fn, trigger=trigger, id=job_id, name=nombre, replace_existing=True, coalesce=True, max_instances=1)
    reprogramar_respaldos_mikrotik()
    reprogramar_respaldos_bd()
    scheduler.start()


def detener_scheduler():
    """Detiene el programador de tareas si está en ejecución."""
    if scheduler.running:
        scheduler.shutdown()
        logger.info("[SCHEDULER] Detenido.")
