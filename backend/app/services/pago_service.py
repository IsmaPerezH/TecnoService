import logging
from datetime import date, timedelta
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
from app.services.whatsapp_service import encolar_notificacion, obtener_telefono_soporte
from app.services.router_resolver import reactivar_cliente_mikrotik, suspender_cliente_mikrotik
from app.services.facturacion import contar_dias_activos, fin_ciclo, sumar_dias_activos, tarifa_diaria

logger = logging.getLogger(__name__)


async def generar_folio_pago(db: AsyncSession) -> str:
    anio = date.today().year
    prefijo = f"REC-{anio}-"

    await db.execute(text("SELECT pg_advisory_xact_lock(202602)"))

    res = await db.execute(
        select(Pago.folio)
        .where(Pago.folio.like(f"{prefijo}%"))
        .order_by(Pago.id.desc())
        .limit(1)
    )
    ultimo = res.scalar_one_or_none()
    consecutivo = 1
    if ultimo:
        try:
            consecutivo = int(ultimo.split("-")[-1]) + 1
        except ValueError:
            res_cnt = await db.execute(select(func.count(Pago.id)).where(Pago.folio.like(f"{prefijo}%")))
            consecutivo = (res_cnt.scalar() or 0) + 1
    return f"{prefijo}{consecutivo:05d}"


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
    dias_semana = cliente.dias_semana
    precio_base = cliente.precio_contratado or plan.precio

    if modalidad == "diario":
        tarifa = tarifa_diaria(precio_base)
        if tarifa <= 0:
            raise HTTPException(status_code=400, detail="El plan no tiene una tarifa válida para calcular los días de servicio.")
        dias_pagados = int((Decimal(monto) * Decimal("30")) / Decimal(str(precio_base)))
        if dias_pagados < 1:
            raise HTTPException(status_code=400, detail=f"El monto no cubre ni un día de servicio. Tarifa diaria: ${tarifa}.")
        periodo_inicio = max(hoy, cliente.fecha_vencimiento + timedelta(days=1)) if cliente.fecha_vencimiento else hoy
        periodo_fin = sumar_dias_activos(periodo_inicio, dias_pagados, dias_semana)
        dias_cubiertos = dias_pagados
    else:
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
            periodo_inicio = cliente.fecha_vencimiento + timedelta(days=1) if en_ventana else hoy

        cant_meses = max(1, int(meses or 1))
        cur = periodo_inicio
        periodo_fin = cur
        for _ in range(cant_meses):
            periodo_fin = fin_ciclo(cur, ancla)
            if periodo_fin < cur:
                periodo_fin = fin_ciclo(cur + timedelta(days=1), ancla)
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

    db.add(LogAuditoria(
        usuario_id=usuario.id,
        accion="CANCELAR_PAGO",
        modulo="PAGOS",
        referencia_tabla="pagos",
        referencia_id=pago.id,
        datos_anteriores={"estado": "activo", "monto": float(pago.monto), "folio": pago.folio},
        datos_nuevos={"estado": "cancelado", "motivo": motivo_limpio},
    ))

    await db.flush()
    await db.refresh(pago)
    return pago
