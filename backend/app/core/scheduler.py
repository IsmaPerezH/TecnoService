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
from app.services.whatsapp_service import despachar_notificaciones_pendientes

scheduler = AsyncIOScheduler()
JOB_RESPALDOS_ID = "respaldos_mikrotik_tsee"
JOB_RESPALDOS_BD_ID = "respaldos_bd_tsee"


async def tarea_nocturna_vencimientos():
    print("\n[CRON] Iniciando barrido diario de vencimientos...")
    try:
        r = await ejecutar_barrido_nocturno_tolerancia(despachar_ahora=False)
        print(
            f"[CRON] Completado: {r['total_revisados']} revisados, "
            f"{r['en_periodo_gracia']} en gracia, {r['suspendidos_por_corte']} suspendidos.\n"
        )
    except Exception as e:
        print(f"[CRON] Error en barrido: {e}\n")


async def tarea_despacho_matutino_whatsapp():
    print("\n[SCHEDULER] Despachando cola de WhatsApp (09:00 hrs)...")
    try:
        async with AsyncSessionLocal() as db:
            res = await despachar_notificaciones_pendientes(
                db,
                reintentar_fallidas=True,
                pausa_entre_envios_seg=2.0,
            )
            print(f"[SCHEDULER] WhatsApp: {res['enviadas']} enviadas, {res['fallidas']} fallidas.\n")
    except Exception as e:
        print(f"[SCHEDULER] Error al despachar WhatsApp: {e}\n")


async def tarea_monitoreo_noc():
    try:
        async with AsyncSessionLocal() as db:
            await obtener_tablero_completo_noc(db, forzar_recarga=True)
    except Exception as e:
        print(f"[SCHEDULER] Error al actualizar monitoreo NOC: {e}\n")


async def tarea_horarios_servicio():
    print("\n[SCHEDULER] Aplicando horarios por dias de servicio...")
    try:
        r = await aplicar_horarios_servicio()
        print(f"[SCHEDULER] Horarios: {r['activados']} activados, {r['pausados']} pausados, {r['errores']} errores.\n")
    except Exception as e:
        print(f"[SCHEDULER] Error al aplicar horarios: {e}\n")


async def tarea_respaldo_automatico_mikrotik():
    print("\n[SCHEDULER] Ejecutando respaldo automático de routers MikroTik...")
    try:
        r = await ejecutar_respaldos_mikrotik(origen="automatico")
        print(
            f"[SCHEDULER] Respaldos MikroTik: {r['exitosos']}/{r['total_routers']} correctos, "
            f"{r['subidos_drive']} subidos a Drive, {r['errores']} errores.\n"
        )
    except Exception as e:
        print(f"[SCHEDULER] Error en respaldo automático MikroTik: {e}\n")


async def tarea_respaldo_automatico_bd():
    print("\n[SCHEDULER] Ejecutando respaldo automático de Base de Datos...")
    try:
        r = await ejecutar_respaldo_bd(origen="automatico")
        rsp = r["respaldo"]
        print(
            f"[SCHEDULER] Respaldo BD ({rsp.nombre_base}): estado={rsp.estado}, "
            f"drive={rsp.drive_estado}.\n"
        )
    except Exception as e:
        print(f"[SCHEDULER] Error en respaldo automático BD: {e}\n")


def _construir_trigger_respaldos(cfg: dict) -> CronTrigger:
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


def reprogramar_respaldos_mikrotik(cfg: dict | None = None) -> None:
    cfg = cfg or obtener_configuracion_respaldos()
    if not cfg.get("habilitado", True):
        if scheduler.get_job(JOB_RESPALDOS_ID):
            scheduler.remove_job(JOB_RESPALDOS_ID)
        return

    scheduler.add_job(
        tarea_respaldo_automatico_mikrotik,
        trigger=_construir_trigger_respaldos(cfg),
        id=JOB_RESPALDOS_ID,
        name="Respaldo automático de routers MikroTik",
        replace_existing=True,
    )


def obtener_proxima_ejecucion_respaldos() -> str | None:
    if not scheduler.running:
        return None
    job = scheduler.get_job(JOB_RESPALDOS_ID)
    if not job or not job.next_run_time:
        return None
    return job.next_run_time.isoformat()


def reprogramar_respaldos_bd(cfg: dict | None = None) -> None:
    cfg = cfg or obtener_configuracion_respaldos_bd()
    if not cfg.get("habilitado", True):
        if scheduler.get_job(JOB_RESPALDOS_BD_ID):
            scheduler.remove_job(JOB_RESPALDOS_BD_ID)
        return

    scheduler.add_job(
        tarea_respaldo_automatico_bd,
        trigger=_construir_trigger_respaldos(cfg),
        id=JOB_RESPALDOS_BD_ID,
        name="Respaldo automático de Base de Datos PostgreSQL",
        replace_existing=True,
    )


def obtener_proxima_ejecucion_respaldos_bd() -> str | None:
    if not scheduler.running:
        return None
    job = scheduler.get_job(JOB_RESPALDOS_BD_ID)
    if not job or not job.next_run_time:
        return None
    return job.next_run_time.isoformat()


def iniciar_scheduler():
    scheduler.add_job(
        tarea_horarios_servicio,
        trigger=CronTrigger(minute="*/15"),
        id="horarios_servicio_tsee",
        name="Activacion por dias de servicio (cada 15 min)",
        replace_existing=True,
    )
    scheduler.add_job(
        tarea_nocturna_vencimientos,
        trigger=CronTrigger(hour=0, minute=1),
        id="barrido_nocturno_tsee",
        name="Barrido diario de vencimientos",
        replace_existing=True,
    )
    scheduler.add_job(
        tarea_despacho_matutino_whatsapp,
        trigger=CronTrigger(hour=9, minute=0),
        id="despacho_whatsapp_matutino_tsee",
        name="Despacho matutino WhatsApp (09:00 hrs)",
        replace_existing=True,
    )
    scheduler.add_job(
        tarea_monitoreo_noc,
        trigger=CronTrigger(minute="*/3"),
        id="monitoreo_noc_tsee",
        name="Actualizacion en segundo plano del tablero NOC (cada 3 min)",
        replace_existing=True,
    )
    reprogramar_respaldos_mikrotik()
    reprogramar_respaldos_bd()
    scheduler.start()


def detener_scheduler():
    if scheduler.running:
        scheduler.shutdown()
        print("  [SCHEDULER] Detenido.")
