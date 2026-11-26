from datetime import datetime, timedelta, timezone
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi import HTTPException, status

from app.models.clientes import Cliente, EstadoClienteEnum
from app.models.promesas import PromesaPago, EstadoPromesaEnum
from app.models.usuarios import Usuario, LogAuditoria
from app.services.router_resolver import reactivar_cliente_mikrotik, suspender_cliente_mikrotik


async def otorgar_promesa_pago(
    db: AsyncSession,
    cliente_id: int,
    horas_prorroga: int = 24,
    otorgado_por_usuario: Usuario | None = None,
    notas: str | None = None,
) -> PromesaPago:
    if horas_prorroga not in (24, 48, 72):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Las horas de prórroga permitidas son exclusivamente 24, 48 o 72 horas.",
        )

    res_cliente = await db.execute(select(Cliente).where(Cliente.id == cliente_id).with_for_update())
    cliente = res_cliente.scalar_one_or_none()
    if not cliente:
        raise HTTPException(status_code=404, detail=f"Cliente con ID {cliente_id} no encontrado.")

    if cliente.estado == EstadoClienteEnum.cancelado:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se puede otorgar promesa de pago a un cliente cancelado.",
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

    cliente.estado = EstadoClienteEnum.activo
    await reactivar_cliente_mikrotik(cliente, db)

    db.add(LogAuditoria(
        usuario_id=otorgado_por_usuario.id if otorgado_por_usuario else 1,
        accion="OTORGAR_PROMESA_PAGO",
        modulo="PROMESAS_PAGO",
        referencia_tabla="promesas_pago",
        referencia_id=cliente_id,
        datos_anteriores=None,
        datos_nuevos={
            "cliente_id": cliente_id,
            "horas_prorroga": horas_prorroga,
            "fecha_limite": fecha_limite.isoformat(),
        },
    ))

    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El cliente ya cuenta con una promesa de pago activa. Debe liquidar su saldo para renovar el servicio.",
        )
    await db.refresh(nueva)
    return nueva


async def revertir_promesas_vencidas(db: AsyncSession) -> dict:
    ahora = datetime.now(timezone.utc)
    resumen = {"revisadas": 0, "suspendidas": 0, "detalles": []}

    res = await db.execute(
        select(PromesaPago).where(
            PromesaPago.estado == EstadoPromesaEnum.activa.value,
            PromesaPago.fecha_limite < ahora,
        )
    )
    vencidas = res.scalars().all()
    resumen["revisadas"] = len(vencidas)

    for promesa in vencidas:
        promesa.estado = EstadoPromesaEnum.vencida.value
        cliente = await db.get(Cliente, promesa.cliente_id)

        if cliente and cliente.estado != EstadoClienteEnum.cancelado:
            cliente.estado = EstadoClienteEnum.suspendido
            resumen["suspendidas"] += 1

            await suspender_cliente_mikrotik(
                cliente,
                db,
                comentario=f"Promesa #{promesa.id} vencida sin pago: {cliente.nombre_completo}",
            )

            resumen["detalles"].append({
                "promesa_id": promesa.id,
                "cliente_id": cliente.id,
                "nombre": cliente.nombre_completo,
                "fecha_limite": promesa.fecha_limite.isoformat(),
            })

    await db.flush()
    return resumen
