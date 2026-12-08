"""Ejecuta el barrido diario de vencimientos, promesas expiradas y suspensiones."""

import logging
from datetime import date, datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from app.database import AsyncSessionLocal
from app.models.clientes import (
    Cliente, EstadoClienteEnum, Notificacion, TipoNotifEnum,
    CanalNotifEnum, EstadoNotifEnum, Plan,
)
from app.models.promesas import PromesaPago, EstadoPromesaEnum
from app.models.usuarios import LogAuditoria, Usuario
from app.config import settings
from app.services.router_resolver import (
    reactivar_cliente_mikrotik,
    suspender_cliente_mikrotik,
    suspender_lote_mikrotik,
)
from app.services.promesa_service import revertir_promesas_vencidas
from app.services.facturacion import establecer_contexto_historial_cliente
from app.services.whatsapp_service import (
    despachar_notificaciones_pendientes,
    obtener_telefono_soporte,
    verificar_notificacion_duplicada_hoy,
)

logger = logging.getLogger(__name__)


async def _programar_aviso_unico(
    db: AsyncSession, cliente_id: int, tipo: TipoNotifEnum, mensaje: str
) -> bool:
    """Encola un aviso por WhatsApp solo si no se programó uno igual hoy para el cliente."""
    if await verificar_notificacion_duplicada_hoy(db, cliente_id, tipo):
        return False
    db.add(Notificacion(
        cliente_id=cliente_id,
        tipo=tipo,
        canal=CanalNotifEnum.whatsapp,
        mensaje=mensaje,
        estado=EstadoNotifEnum.pendiente,
        programado_en=datetime.now(timezone.utc),
    ))
    return True


async def _resolver_usuario_sistema_id(db: AsyncSession) -> int:
    """Busca el ID del usuario 'sistema' para registrar auditorías automáticas."""
    try:
        res = await db.execute(select(Usuario.id).where(Usuario.nombre_usuario == "sistema").limit(1))
        uid = res.scalar_one_or_none()
        if uid:
            return int(uid)
    except Exception:
        pass
    return 1


async def ejecutar_barrido_nocturno_tolerancia(
    db: AsyncSession | None = None,
    despachar_ahora: bool | None = None,
) -> dict:
    """Revisa vencimientos, genera avisos preventivos y suspende clientes fuera de gracia."""
    hoy = date.today()
    sesion_propia = db is None
    if sesion_propia:
        db = AsyncSessionLocal()

    resumen = {
        "fecha_ejecucion": hoy.isoformat(),
        "total_revisados": 0,
        "al_corriente": 0,
        "en_periodo_gracia": 0,
        "suspendidos_por_corte": 0,
        "errores_mikrotik": 0,
        "notificaciones_creadas": 0,
        "detalle_acciones": [],
    }

    try:
        locked = (await db.execute(text("SELECT pg_try_advisory_xact_lock(202698)"))).scalar()
        if not locked:
            return {**resumen, "omitido": True, "motivo": "barrido_en_curso"}

        try:
            res_prom = await revertir_promesas_vencidas(db)
            resumen["promesas_revisadas"] = res_prom["revisadas"]
            resumen["promesas_suspendidas"] = res_prom["suspendidas"]
        except Exception as e:
            logger.error("Error al revertir promesas en cron nocturno: %s", e)

        ahora_utc = datetime.now(timezone.utc)
        res_prom_activas = await db.execute(
            select(PromesaPago.cliente_id).where(
                PromesaPago.estado == EstadoPromesaEnum.activa.value,
                PromesaPago.fecha_limite >= ahora_utc,
            )
        )
        con_promesa = set(res_prom_activas.scalars().all())

        res = await db.execute(
            select(Cliente).where(
                Cliente.estado == EstadoClienteEnum.activo,
                Cliente.tipo_cliente_id != 3,
                Cliente.plan_id.isnot(None),
                Cliente.fecha_vencimiento.isnot(None),
            )
        )
        clientes = res.scalars().all()
        resumen["total_revisados"] = len(clientes)
        soporte = obtener_telefono_soporte()
        pendientes_suspension: list[tuple[Cliente, str]] = []

        for cliente in clientes:
            venc = cliente.fecha_vencimiento
            clasif = (getattr(cliente, "clasificacion_cliente", None) or "").lower()
            es_cliente_bueno = clasif == "bueno"

            if cliente.id in con_promesa:
                resumen["en_periodo_gracia"] += 1
                resumen["detalle_acciones"].append({
                    "cliente_id": cliente.id,
                    "nombre": cliente.nombre_completo,
                    "accion": "promesa_vigente",
                })
                continue

            if hoy <= venc:
                resumen["al_corriente"] += 1
                dias_rest = (venc - hoy).days
                f_str = venc.strftime("%d/%m/%Y")
                if dias_rest == 7:
                    tipo_prev = TipoNotifEnum.recordatorio_7d
                    msg = (
                        f"Aviso preventivo Tecno Service Eben-Ezer: Estimado(a) {cliente.nombre_completo}, "
                        f"le recordamos que su mensualidad de internet vence en 7 días ({f_str}). "
                        f"Soporte: {soporte}."
                    )
                elif dias_rest == 3:
                    tipo_prev = TipoNotifEnum.recordatorio_3d
                    msg = (
                        f"Aviso preventivo Tecno Service Eben-Ezer: Estimado(a) {cliente.nombre_completo}, "
                        f"su servicio de internet vence en 3 días ({f_str}). "
                        f"Evite contratiempos realizando su pago oportuno. Soporte: {soporte}."
                    )
                elif dias_rest == 0:
                    tipo_prev = TipoNotifEnum.vencimiento
                    modalidad_cli = cliente.modalidad_cobro or "mensual"
                    if es_cliente_bueno:
                        msg = (
                            f"Aviso de vencimiento Tecno Service Eben-Ezer: Estimado(a) {cliente.nombre_completo}, "
                            f"hoy ({f_str}) es su fecha de vencimiento mensual. Cuando le sea posible puede "
                            f"realizar su pago en oficina o transferencia. Soporte: {soporte}."
                        )
                    elif modalidad_cli == "diario":
                        msg = (
                            f"Aviso de vencimiento Tecno Service Eben-Ezer: Estimado(a) {cliente.nombre_completo}, "
                            f"hoy ({f_str}) concluyen sus días pagados de internet. Realice su renovación "
                            f"para continuar con el servicio mañana. Soporte: {soporte}."
                        )
                    else:
                        msg = (
                            f"Aviso de vencimiento Tecno Service Eben-Ezer: Estimado(a) {cliente.nombre_completo}, "
                            f"hoy ({f_str}) es su fecha de corte. A partir de mañana inicia su "
                            f"periodo de {settings.DIAS_GRACIA} días de tolerancia de gracia. Soporte: {soporte}."
                        )
                else:
                    continue

                if await _programar_aviso_unico(db, cliente.id, tipo_prev, msg):
                    resumen["notificaciones_creadas"] += 1
                continue

            dias_vencido = (hoy - venc).days
            modalidad = cliente.modalidad_cobro or "mensual"

            if es_cliente_bueno:
                resumen["en_periodo_gracia"] += 1
                if dias_vencido in (1, 4):
                    tipo_gracia = TipoNotifEnum.vencimiento if dias_vencido == 1 else TipoNotifEnum.recordatorio_1d
                    mensaje = (
                        f"Recordatorio de pago Tecno Service Eben-Ezer: Estimado(a) {cliente.nombre_completo}, "
                        f"su mensualidad venció el {venc.strftime('%d/%m/%Y')}. Le notificamos su saldo "
                        f"pendiente para cuando guste liquidarlo. Soporte: {soporte}."
                    )
                    if await _programar_aviso_unico(db, cliente.id, tipo_gracia, mensaje):
                        resumen["notificaciones_creadas"] += 1

                resumen["detalle_acciones"].append({
                    "cliente_id": cliente.id,
                    "nombre": cliente.nombre_completo,
                    "accion": "exento_corte_bueno",
                    "dias_vencido": dias_vencido,
                })
                continue

            if modalidad == "mensual" and dias_vencido <= settings.DIAS_GRACIA:
                dias_gracia_rest = settings.DIAS_GRACIA - dias_vencido
                resumen["en_periodo_gracia"] += 1

                if dias_vencido in (1, 4):
                    tipo_gracia = TipoNotifEnum.vencimiento if dias_vencido == 1 else TipoNotifEnum.recordatorio_1d
                    mensaje = (
                        f"Estimado(a) {cliente.nombre_completo}, su mensualidad de internet venció el "
                        f"{venc.strftime('%d/%m/%Y')}. Cuenta con {dias_gracia_rest} días de tolerancia "
                        f"de gracia antes de la suspensión del servicio. TSEE Soporte: {soporte}."
                    )
                    if await _programar_aviso_unico(db, cliente.id, tipo_gracia, mensaje):
                        resumen["notificaciones_creadas"] += 1

                resumen["detalle_acciones"].append({
                    "cliente_id": cliente.id,
                    "nombre": cliente.nombre_completo,
                    "accion": "en_gracia",
                    "dias_vencido": dias_vencido,
                    "dias_restantes_gracia": dias_gracia_rest,
                })
            else:
                await establecer_contexto_historial_cliente(
                    db,
                    origen="cron_nocturno",
                    motivo=f"Suspensión automática por {dias_vencido} día(s) vencido ({modalidad})",
                )
                cliente.estado = EstadoClienteEnum.suspendido
                await db.flush()
                resumen["suspendidos_por_corte"] += 1

                if modalidad == "diario":
                    mensaje = (
                        f"Estimado(a) {cliente.nombre_completo}, sus días pagados de internet terminaron el "
                        f"{venc.strftime('%d/%m/%Y')}. El servicio quedó suspendido este día. "
                        f"Para reactivarlo de inmediato, realice su pago en oficina TSEE. WhatsApp: {soporte}."
                    )
                else:
                    mensaje = (
                        f"Estimado(a) {cliente.nombre_completo}, su servicio de internet ha sido SUSPENDIDO "
                        f"por exceder los {settings.DIAS_GRACIA} días de tolerancia de pago. Para reactivar su servicio de inmediato, "
                        f"favor de realizar su pago en oficina TSEE. WhatsApp: {soporte}."
                    )
                if await _programar_aviso_unico(db, cliente.id, TipoNotifEnum.suspension, mensaje):
                    resumen["notificaciones_creadas"] += 1

                pendientes_suspension.append(
                    (
                        cliente,
                        f"Corte {'diario' if modalidad == 'diario' else 'tolerancia'}: {cliente.nombre_completo}",
                    )
                )

                resumen["detalle_acciones"].append({
                    "cliente_id": cliente.id,
                    "nombre": cliente.nombre_completo,
                    "accion": "suspendido",
                    "dias_vencido": dias_vencido,
                    "ip_a_cortar": str(cliente.ip_asignada) if cliente.ip_asignada else None,
                })

        if pendientes_suspension:
            usuario_sistema_id = await _resolver_usuario_sistema_id(db)
            for cli_s, _ in pendientes_suspension:
                dias_v_log = (hoy - cli_s.fecha_vencimiento).days if cli_s.fecha_vencimiento else 0
                db.add(LogAuditoria(
                    usuario_id=usuario_sistema_id,
                    accion="SUSPENDER_AUTOMATICO",
                    modulo="CRON_NOCTURNO",
                    referencia_tabla="clientes",
                    referencia_id=cli_s.id,
                    datos_anteriores={"estado": "activo"},
                    datos_nuevos={"estado": "suspendido", "dias_vencido": dias_v_log},
                ))

        await db.commit()

        if len(pendientes_suspension) == 1:
            cli_s, com_s = pendientes_suspension[0]
            try:
                ok_mk = await suspender_cliente_mikrotik(cli_s, db, comentario=com_s)
                if ok_mk is False:
                    resumen["errores_mikrotik"] += 1
                    logger.warning("Corte nocturno: MikroTik no confirmó suspensión de cliente %s.", cli_s.id)
            except Exception as exc:
                resumen["errores_mikrotik"] += 1
                logger.error("Corte nocturno: error suspendiendo cliente %s en MikroTik: %s", cli_s.id, exc)
        elif len(pendientes_suspension) > 1:
            try:
                res_lote = await suspender_lote_mikrotik(pendientes_suspension, db)
                if isinstance(res_lote, dict):
                    resumen["errores_mikrotik"] += int(res_lote.get("errores", 0) or 0)
            except Exception as exc:
                resumen["errores_mikrotik"] += len(pendientes_suspension)
                logger.error("Corte nocturno: error en lote de suspensión MikroTik: %s", exc)

        hora_actual = datetime.now().hour
        debe_despachar = despachar_ahora if despachar_ahora is not None else (8 <= hora_actual <= 20)
        if debe_despachar:
            try:
                despacho = await despachar_notificaciones_pendientes(db)
                resumen["notificaciones_enviadas"] = despacho["enviadas"]
                resumen["notificaciones_fallidas"] = despacho["fallidas"]
            except Exception as e:
                logger.error("Error al despachar notificaciones en cron: %s", e)
        else:
            resumen["notificaciones_enviadas"] = 0
            resumen["notificaciones_fallidas"] = 0
            resumen["nota_horario"] = "Notificaciones encoladas para despacho diurno (09:00 hrs)."

        return resumen

    except Exception:
        await db.rollback()
        raise
    finally:
        if sesion_propia:
            await db.close()


async def aplicar_horarios_servicio(db: AsyncSession | None = None) -> dict:
    """Activa o pausa clientes con días de servicio restringidos y revierte promesas vencidas."""
    hoy = date.today()
    sesion_propia = db is None
    if sesion_propia:
        db = AsyncSessionLocal()

    resumen = {
        "fecha_ejecucion": hoy.isoformat(),
        "activados": 0,
        "pausados": 0,
        "errores": 0,
        "promesas_vencidas": 0,
    }

    try:
        locked = (await db.execute(text("SELECT pg_try_advisory_xact_lock(202699)"))).scalar()
        if not locked:
            return {**resumen, "omitido": True}

        try:
            res_prom = await revertir_promesas_vencidas(db)
            resumen["promesas_vencidas"] = res_prom.get("suspendidas", 0)
        except Exception as e:
            logger.error("Error al revertir promesas vencidas en ciclo 15m: %s", e)

        res = await db.execute(
            select(Cliente).where(
                Cliente.estado == EstadoClienteEnum.activo,
                Cliente.plan_id.isnot(None),
                Cliente.dias_semana.isnot(None),
            )
        )
        clientes = res.scalars().all()

        for cliente in clientes:
            dias = [int(d) for d in (cliente.dias_semana or [])]
            if not dias:
                continue

            debe_estar_activo = hoy.isoweekday() in dias
            if debe_estar_activo == (not cliente.fuera_de_horario):
                continue

            if debe_estar_activo:
                plan = await db.get(Plan, cliente.plan_id)
                if not plan:
                    continue
                if await reactivar_cliente_mikrotik(cliente, db, plan=plan):
                    resumen["activados"] += 1
                    cliente.fuera_de_horario = False
                else:
                    resumen["errores"] += 1
            else:
                if await suspender_cliente_mikrotik(
                    cliente, db, comentario=f"Fuera de horario: {cliente.nombre_completo}"
                ):
                    resumen["pausados"] += 1
                    cliente.fuera_de_horario = True
                else:
                    resumen["errores"] += 1

        await db.commit()
        return resumen

    except Exception:
        await db.rollback()
        raise
    finally:
        if sesion_propia:
            await db.close()
