"""Concede prórrogas temporales de pago y reactiva el servicio mientras vencen."""

import logging
from datetime import date, datetime, timedelta, timezone
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi import HTTPException, status

from app.config import settings
from app.models.clientes import Cliente, EstadoClienteEnum
from app.models.promesas import PromesaPago, EstadoPromesaEnum
from app.models.usuarios import Usuario, LogAuditoria
from app.services.router_resolver import reactivar_cliente_mikrotik, suspender_cliente_mikrotik
from app.services.facturacion import establecer_contexto_historial_cliente

logger = logging.getLogger(__name__)


async def otorgar_promesa_pago(
    db: AsyncSession,
    cliente_id: int,
    horas_prorroga: int = 24,
    otorgado_por_usuario: Usuario | None = None,
    notas: str | None = None,
) -> PromesaPago:
    """Registra una prórroga de 24, 48 o 72 horas y reactiva el servicio en MikroTik."""
    if horas_prorroga not in (24, 48, 72):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Las horas de prórroga permitidas son exclusivamente 24, 48 o 72 horas.",
        )

    res_cliente = await db.execute(select(Cliente).where(Cliente.id == cliente_id).with_for_update())
    cliente = res_cliente.scalar_one_or_none()
    if not cliente:
        raise HTTPException(status_code=404, detail=f"Cliente con ID {cliente_id} no encontrado.")

    if (
        cliente.estado not in (EstadoClienteEnum.activo, EstadoClienteEnum.suspendido)
        or cliente.plan_id is None
        or cliente.tipo_cliente_id == 3
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Solo se pueden otorgar promesas de pago a clientes con servicio de internet activo o suspendido.",
        )

    if (getattr(cliente, "clasificacion_cliente", None) or "").lower() == "malo":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Este cliente está clasificado como 'Malo' y no es elegible para prórroga. "
                "Debe liquidar su adeudo para reactivar el servicio."
            ),
        )

    res_activa = await db.execute(
        select(PromesaPago).where(
            PromesaPago.cliente_id == cliente_id,
            PromesaPago.estado == EstadoPromesaEnum.activa.value,
        )
    )
    existente = res_activa.scalar_one_or_none()
    if existente:
        limite_str = existente.fecha_limite.strftime("%d/%m/%Y %H:%M")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"El cliente ya cuenta con una promesa de pago activa con vencimiento "
                f"el {limite_str}. Debe liquidar su saldo para renovar el servicio."
            ),
        )

    res_vencida = await db.execute(
        select(PromesaPago)
        .where(
            PromesaPago.cliente_id == cliente_id,
            PromesaPago.estado == EstadoPromesaEnum.vencida.value,
        )
        .order_by(PromesaPago.id.desc())
        .limit(1)
    )
    ultima_vencida = res_vencida.scalar_one_or_none()
    if ultima_vencida and (
        cliente.ultimo_pago_fecha is None
        or ultima_vencida.fecha_solicitud.date() >= cliente.ultimo_pago_fecha
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "El cliente ya incumplió una promesa de pago previa sin liquidar su adeudo. "
                "Debe registrar un pago antes de otorgar otra prórroga."
            ),
        )

    ahora = datetime.now(timezone.utc)
    fecha_limite = ahora + timedelta(hours=horas_prorroga)

    nueva = PromesaPago(
        cliente_id=cliente_id,
        horas_prorroga=horas_prorroga,
        fecha_solicitud=ahora,
        fecha_limite=fecha_limite,
        estado=EstadoPromesaEnum.activa.value,
        otorgado_por_usuario_id=otorgado_por_usuario.id if otorgado_por_usuario else None,
        notas=notas or f"Prórroga de {horas_prorroga}h otorgada.",
    )
    db.add(nueva)
    await establecer_contexto_historial_cliente(
        db,
        origen="promesa_pago",
        usuario_id=otorgado_por_usuario.id if otorgado_por_usuario else None,
        motivo=f"Reactivación temporal por prórroga de {horas_prorroga}h",
    )
    cliente.estado = EstadoClienteEnum.activo

    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El cliente ya cuenta con una promesa de pago activa. Debe liquidar su saldo para renovar el servicio.",
        )

    reactivado = False
    try:
        reactivado = bool(await reactivar_cliente_mikrotik(cliente, db))
    except Exception as exc:
        logger.warning("No se pudo reactivar cliente %s en MikroTik al otorgar promesa: %s", cliente_id, exc)

    db.add(LogAuditoria(
        usuario_id=otorgado_por_usuario.id if otorgado_por_usuario else 1,
        accion="OTORGAR_PROMESA_PAGO",
        modulo="PROMESAS_PAGO",
        referencia_tabla="promesas_pago",
        referencia_id=nueva.id or cliente_id,
        datos_anteriores=None,
        datos_nuevos={
            "cliente_id": cliente_id,
            "horas_prorroga": horas_prorroga,
            "fecha_limite": fecha_limite.isoformat(),
            "servicio_reactivado": reactivado,
        },
    ))
    await db.flush()
    await db.refresh(nueva)
    setattr(nueva, "_servicio_reactivado", reactivado)
    return nueva


async def revertir_promesas_vencidas(db: AsyncSession) -> dict:
    """Revisa promesas vencidas sin pago y vuelve a suspender el servicio del cliente."""
    ahora = datetime.now(timezone.utc)
    hoy = date.today()
    resumen = {"revisadas": 0, "suspendidas": 0, "errores_mikrotik": 0, "detalles": []}

    res_ids = await db.execute(
        select(PromesaPago.id, PromesaPago.cliente_id)
        .where(
            PromesaPago.estado == EstadoPromesaEnum.activa.value,
            PromesaPago.fecha_limite < ahora,
        )
        .order_by(PromesaPago.cliente_id.asc(), PromesaPago.id.asc())
    )
    candidatas = res_ids.all()
    resumen["revisadas"] = len(candidatas)

    for promesa_id, cliente_id in candidatas:
        # Bloquear Cliente primero y PromesaPago después (mismo orden que pago_service para evitar deadlocks)
        res_cli = await db.execute(
            select(Cliente).where(Cliente.id == cliente_id).with_for_update()
        )
        cliente = res_cli.scalar_one_or_none()

        res_prom = await db.execute(
            select(PromesaPago)
            .where(
                PromesaPago.id == promesa_id,
                PromesaPago.estado == EstadoPromesaEnum.activa.value,
                PromesaPago.fecha_limite < ahora,
            )
            .with_for_update(skip_locked=True)
        )
        promesa = res_prom.scalar_one_or_none()
        if not promesa:
            continue

        if not cliente or cliente.estado == EstadoClienteEnum.cancelado:
            promesa.estado = EstadoPromesaEnum.vencida.value
            continue

        if cliente.fecha_vencimiento is not None and cliente.fecha_vencimiento >= hoy:
            promesa.estado = EstadoPromesaEnum.cumplida.value
            continue

        promesa.estado = EstadoPromesaEnum.vencida.value
        es_bueno = (getattr(cliente, "clasificacion_cliente", None) or "").lower() == "bueno"
        modalidad = cliente.modalidad_cobro or "mensual"
        en_gracia = (
            modalidad == "mensual"
            and cliente.fecha_vencimiento is not None
            and (hoy - cliente.fecha_vencimiento).days <= settings.DIAS_GRACIA
        )
        if es_bueno or en_gracia:
            continue

        await establecer_contexto_historial_cliente(
            db,
            origen="promesa_vencida",
            motivo=f"Promesa #{promesa.id} vencida sin pago registrado",
        )
        cliente.estado = EstadoClienteEnum.suspendido
        await db.flush()
        resumen["suspendidas"] += 1

        try:
            ok_mk = await suspender_cliente_mikrotik(
                cliente,
                db,
                comentario=f"Promesa #{promesa.id} vencida sin pago: {cliente.nombre_completo}",
            )
            if not ok_mk:
                resumen["errores_mikrotik"] += 1
                logger.warning(
                    "Promesa #%s vencida: cliente %s marcado suspendido pero MikroTik no confirmó corte.",
                    promesa.id,
                    cliente.id,
                )
        except Exception as exc:
            resumen["errores_mikrotik"] += 1
            logger.error("Error al suspender cliente %s en MikroTik tras promesa #%s: %s", cliente.id, promesa.id, exc)

        resumen["detalles"].append({
            "promesa_id": promesa.id,
            "cliente_id": cliente.id,
            "nombre": cliente.nombre_completo,
            "fecha_limite": promesa.fecha_limite.isoformat(),
        })

    await db.flush()
    return resumen
