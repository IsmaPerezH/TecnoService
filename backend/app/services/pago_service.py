"""Registra y cancela pagos de internet actualizando vencimiento y estado en MikroTik."""

import logging
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, text
from fastapi import HTTPException, status
from app.models.clientes import (
    Cliente, Pago, Plan, EstadoClienteEnum,
    EstadoPagoEnum, MetodoPagoEnum, TipoNotifEnum,
)
from app.models.usuarios import Usuario, LogAuditoria
from app.models.promesas import PromesaPago, EstadoPromesaEnum
from app.config import settings
from app.core.dependencies import RolIdEnum
from app.services.whatsapp_service import encolar_notificacion, obtener_telefono_soporte
from app.services.router_resolver import reactivar_cliente_mikrotik, suspender_cliente_mikrotik
from app.services.facturacion import (
    calcular_dias_pagados,
    contar_dias_activos,
    establecer_contexto_historial_cliente,
    fin_ciclo,
    generar_folio_secuencial,
    normalizar_dias_semana,
    sumar_dias_activos,
    tarifa_diaria,
)

logger = logging.getLogger(__name__)


async def generar_folio_pago(db: AsyncSession) -> str:
    """Genera el siguiente folio consecutivo para recibos de pago."""
    return await generar_folio_secuencial(db, Pago, "REC", 202602)


async def registrar_pago_transaccional(
    db: AsyncSession,
    cliente_id: int,
    monto: Decimal,
    metodo_pago: MetodoPagoEnum,
    referencia_bancaria: str | None,
    notas: str | None,
    registrado_por_usuario: Usuario,
    meses: int = 1,
    ejecutar_mikrotik: bool = True,
) -> Pago:
    """Registra un pago de internet, calcula el nuevo vencimiento, actualiza el router y encola aviso."""
    hoy = date.today()

    res_cliente = await db.execute(select(Cliente).where(Cliente.id == cliente_id).with_for_update())
    cliente = res_cliente.scalar_one_or_none()

    if not cliente:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Cliente con ID {cliente_id} no encontrado.")
    if cliente.estado == EstadoClienteEnum.cancelado:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No se pueden registrar pagos a un cliente en estado cancelado.")
    if not cliente.plan_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El cliente no tiene un plan de internet asignado.")

    plan = await db.get(Plan, cliente.plan_id)
    if not plan:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El plan asignado al cliente no existe.")

    # Evitar doble cobro por doble clic / reintento simultáneo idéntico en ventana corta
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
    reciente = res_reciente.first()
    if reciente:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Ya se registró un pago idéntico ({reciente.folio}) hace unos segundos para este cliente. "
                "Verifique el historial o use el selector de meses si desea adelantar varios períodos."
            ),
        )

    modalidad = cliente.modalidad_cobro or "mensual"
    dias_semana = normalizar_dias_semana(cliente.dias_semana)
    precio_base = cliente.precio_contratado or plan.precio

    if modalidad == "diario":
        tarifa = tarifa_diaria(precio_base)
        if tarifa <= 0:
            raise HTTPException(status_code=400, detail="El plan no tiene una tarifa válida para calcular los días de servicio.")
        dias_pagados = calcular_dias_pagados(monto, precio_base)
        if dias_pagados < 1:
            raise HTTPException(status_code=400, detail=f"El monto no cubre ni un día de servicio. Tarifa diaria: ${tarifa}.")
        periodo_inicio = max(hoy, cliente.fecha_vencimiento + timedelta(days=1)) if cliente.fecha_vencimiento else hoy
        periodo_fin = sumar_dias_activos(periodo_inicio, dias_pagados, dias_semana)
        dias_cubiertos = dias_pagados
    else:
        cant_meses = max(1, int(meses or 1))
        monto_dec = Decimal(str(monto)).quantize(Decimal("0.01"))
        monto_esperado = (Decimal(str(precio_base)) * cant_meses).quantize(Decimal("0.01"))
        es_admin = getattr(registrado_por_usuario, "rol_id", None) == RolIdEnum.ADMINISTRADOR
        if not es_admin and monto_dec != monto_esperado:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"El monto (${monto_dec:.2f}) no coincide con la tarifa esperada "
                    f"(${monto_esperado:.2f} por {cant_meses} mes(es)). "
                    "Solo Administración puede registrar un monto distinto."
                ),
            )

        ancla = cliente.dia_ancla or cliente.dia_pago or (
            cliente.fecha_instalacion.day if cliente.fecha_instalacion else hoy.day
        )
        if cliente.fecha_vencimiento is None:
            periodo_inicio = hoy
        else:
            es_bueno_activo = (
                (getattr(cliente, "clasificacion_cliente", None) or "").lower() == "bueno"
                and cliente.estado == EstadoClienteEnum.activo
            )
            en_ventana = (hoy - cliente.fecha_vencimiento).days <= settings.DIAS_GRACIA or es_bueno_activo
            if en_ventana:
                periodo_inicio = cliente.fecha_vencimiento + timedelta(days=1)
            else:
                periodo_inicio = hoy
                ancla = hoy.day
                cliente.dia_ancla = hoy.day

        cur = periodo_inicio
        periodo_fin = cur
        for _ in range(cant_meses):
            periodo_fin = fin_ciclo(cur, ancla)
            cur = periodo_fin + timedelta(days=1)
        dias_cubiertos = contar_dias_activos(periodo_inicio, periodo_fin, dias_semana)

    duplicado = await db.execute(
        select(Pago).where(
            Pago.cliente_id == cliente_id,
            Pago.periodo_inicio == periodo_inicio,
            Pago.periodo_fin == periodo_fin,
            Pago.estado == EstadoPagoEnum.activo,
        )
    )
    if duplicado.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un pago activo registrado para el período {periodo_inicio} al {periodo_fin}.",
        )

    folio = await generar_folio_pago(db)

    nuevo_pago = Pago(
        cliente_id=cliente.id,
        folio=folio,
        monto=monto,
        precio_aplicado=precio_base,
        plan_id_snapshot=plan.id,
        metodo_pago=metodo_pago,
        referencia_bancaria=referencia_bancaria,
        fecha_pago=hoy,
        periodo_inicio=periodo_inicio,
        periodo_fin=periodo_fin,
        dias_cubiertos=dias_cubiertos,
        estado=EstadoPagoEnum.activo,
        registrado_por_usuario_id=registrado_por_usuario.id,
        notas=notas,
    )
    db.add(nuevo_pago)

    await establecer_contexto_historial_cliente(
        db,
        origen="cobranza",
        usuario_id=registrado_por_usuario.id,
        motivo=f"Pago {folio} ({periodo_inicio} al {periodo_fin})",
    )
    cliente.estado = EstadoClienteEnum.activo
    cliente.fecha_vencimiento = periodo_fin
    cliente.ultimo_pago_fecha = hoy

    debe_horario = not dias_semana or hoy.isoweekday() in dias_semana
    accion_mikrotik = {
        "cliente_id": cliente.id,
        "plan_id": plan.id,
        "debe_horario": debe_horario,
        "comentario": f"Fuera de horario: {cliente.nombre_completo}",
    }
    if ejecutar_mikrotik:
        if debe_horario:
            await reactivar_cliente_mikrotik(cliente, db, plan=plan)
        else:
            await suspender_cliente_mikrotik(cliente, db, comentario=accion_mikrotik["comentario"])
    cliente.fuera_de_horario = not debe_horario

    try:
        res_prom = await db.execute(
            select(PromesaPago).where(
                PromesaPago.cliente_id == cliente.id,
                PromesaPago.estado == EstadoPromesaEnum.activa.value,
            )
        )
        prom = res_prom.scalar_one_or_none()
        if prom:
            prom.estado = EstadoPromesaEnum.cumplida.value
            prom.notas = f"Cumplida con pago {nuevo_pago.folio} el {hoy.strftime('%d/%m/%Y')}."
    except Exception as e:
        logger.warning("Aviso al actualizar promesa para cliente %s: %s", cliente.id, e)

    notif_id = None
    try:
        if cliente.telefono:
            soporte = obtener_telefono_soporte()
            msg_pago = (
                f"Tecno Service Eben-Ezer confirma su pago {nuevo_pago.folio} por ${float(monto):.2f} MXN "
                f"({plan.nombre}). Vigencia: {periodo_inicio.strftime('%d/%m/%Y')} al {periodo_fin.strftime('%d/%m/%Y')}. "
                f"Atención: {soporte}."
            )
            notif_obj = await encolar_notificacion(db, cliente.id, TipoNotifEnum.pago, msg_pago)
            notif_id = notif_obj.id
    except Exception as e:
        logger.warning("Aviso al encolar notificación WhatsApp de pago %s: %s", nuevo_pago.folio, e)

    await db.flush()
    await db.refresh(nuevo_pago)
    setattr(nuevo_pago, "_notif_id_pendiente", notif_id)
    setattr(nuevo_pago, "_accion_mikrotik_pendiente", accion_mikrotik)
    return nuevo_pago


async def cancelar_pago_transaccional(
    db: AsyncSession,
    pago_id: int,
    usuario: Usuario,
    motivo: str | None = None,
) -> Pago:
    """Cancela un pago, recalcula el vencimiento del cliente y suspende el servicio si queda vencido."""
    res_pago = await db.execute(select(Pago).where(Pago.id == pago_id).with_for_update())
    pago = res_pago.scalar_one_or_none()
    if not pago:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Pago con ID {pago_id} no encontrado.")
    if pago.estado == EstadoPagoEnum.cancelado:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El pago ya se encuentra cancelado.")

    res_cliente = await db.execute(select(Cliente).where(Cliente.id == pago.cliente_id).with_for_update())
    cliente = res_cliente.scalar_one_or_none()

    motivo_limpio = (motivo or "").strip() or "Error de captura"
    pago.estado = EstadoPagoEnum.cancelado
    pago.notas = f"{pago.notas or ''} [Cancelado por {usuario.nombre_usuario}: {motivo_limpio}]".strip()

    accion_mikrotik = None
    if cliente:
        res_ultimo = await db.execute(
            select(Pago)
            .where(
                Pago.cliente_id == cliente.id,
                Pago.estado == EstadoPagoEnum.activo,
                Pago.id != pago.id,
            )
            .order_by(Pago.periodo_fin.desc(), Pago.id.desc())
            .limit(1)
        )
        ultimo_activo = res_ultimo.scalar_one_or_none()
        if ultimo_activo:
            cliente.fecha_vencimiento = ultimo_activo.periodo_fin
            cliente.ultimo_pago_fecha = ultimo_activo.fecha_pago
        else:
            cliente.ultimo_pago_fecha = None
            cliente.fecha_vencimiento = (
                cliente.periodo_gratis_fin
                if (cliente.mes_gratis and cliente.periodo_gratis_fin)
                else (cliente.fecha_instalacion or cliente.fecha_registro)
            )

        ahora_utc = datetime.now(timezone.utc)
        res_prom = await db.execute(
            select(PromesaPago)
            .where(
                PromesaPago.cliente_id == cliente.id,
                PromesaPago.estado == EstadoPromesaEnum.cumplida.value,
                PromesaPago.fecha_limite >= ahora_utc,
            )
            .order_by(PromesaPago.id.desc())
            .limit(1)
        )
        prom_cumplida = res_prom.scalar_one_or_none()
        if prom_cumplida and pago.folio in (prom_cumplida.notas or ""):
            prom_cumplida.estado = EstadoPromesaEnum.activa.value
            prom_cumplida.notas = f"{prom_cumplida.notas} [Reactivada por cancelación de {pago.folio}]".strip()

        res_prom_act = await db.execute(
            select(PromesaPago.id)
            .where(
                PromesaPago.cliente_id == cliente.id,
                PromesaPago.estado == EstadoPromesaEnum.activa.value,
                PromesaPago.fecha_limite >= ahora_utc,
            )
            .limit(1)
        )
        tiene_promesa = res_prom_act.scalar_one_or_none() is not None

        hoy = date.today()
        es_bueno = (getattr(cliente, "clasificacion_cliente", None) or "").lower() == "bueno"
        modalidad = cliente.modalidad_cobro or "mensual"
        if (
            cliente.estado == EstadoClienteEnum.activo
            and cliente.plan_id is not None
            and cliente.tipo_cliente_id != 3
            and cliente.fecha_vencimiento is not None
            and hoy > cliente.fecha_vencimiento
            and not es_bueno
            and not tiene_promesa
        ):
            dias_vencido = (hoy - cliente.fecha_vencimiento).days
            if modalidad == "diario" or dias_vencido > settings.DIAS_GRACIA:
                await establecer_contexto_historial_cliente(
                    db,
                    origen="cancelacion_pago",
                    usuario_id=usuario.id,
                    motivo=f"Suspensión por cancelación de pago {pago.folio}: {motivo_limpio}",
                )
                cliente.estado = EstadoClienteEnum.suspendido
                accion_mikrotik = {
                    "cliente_id": cliente.id,
                    "comentario": f"Suspensión por cancelación de pago {pago.folio}: {cliente.nombre_completo}",
                }

    db.add(LogAuditoria(
        usuario_id=usuario.id,
        accion="CANCELAR_PAGO",
        modulo="PAGOS",
        referencia_tabla="pagos",
        referencia_id=pago.id,
        datos_anteriores={"estado": "activo", "monto": float(pago.monto), "folio": pago.folio},
        datos_nuevos={
            "estado": "cancelado",
            "motivo": motivo_limpio,
            "cliente_suspendido": accion_mikrotik is not None,
        },
    ))

    await db.flush()
    await db.refresh(pago)
    setattr(pago, "_accion_mikrotik_cancelacion", accion_mikrotik)
    return pago
