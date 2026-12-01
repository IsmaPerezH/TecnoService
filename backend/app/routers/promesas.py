"""Registro y consulta de promesas de pago temporales (24h, 48h, 72h)."""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.database import get_db
from app.core.dependencies import UsuarioActual, UsuarioCobranza
from app.models.promesas import PromesaPago, EstadoPromesaEnum
from app.models.clientes import Cliente
from app.schemas.promesas import PromesaPagoCreate, PromesaPagoRead, PromesaPagoRespuesta
from app.services.promesa_service import otorgar_promesa_pago

router = APIRouter(prefix="/promesas-pago", tags=["Promesas de Pago"])


@router.post("", response_model=PromesaPagoRespuesta, status_code=status.HTTP_201_CREATED)
async def crear_promesa_pago(
    payload: PromesaPagoCreate,
    usuario_actual: UsuarioCobranza,
    db: AsyncSession = Depends(get_db),
) -> PromesaPagoRespuesta:
    """Otorga una prórroga temporal de pago a un cliente y reactiva su servicio."""
    cliente = await db.get(Cliente, payload.cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado.")

    promesa = await otorgar_promesa_pago(
        db=db,
        cliente_id=payload.cliente_id,
        horas_prorroga=payload.horas_prorroga,
        otorgado_por_usuario=usuario_actual,
        notas=payload.notas,
    )

    servicio_reactivado = bool(getattr(promesa, "_servicio_reactivado", True))
    limite_txt = promesa.fecha_limite.strftime("%d/%m/%Y a las %H:%M hrs")
    msg_red = "Servicio reactivado." if servicio_reactivado else "Aviso: pendiente de sincronizar en router."
    return PromesaPagoRespuesta(
        mensaje=f"Promesa de {promesa.horas_prorroga}h otorgada exitosamente. {msg_red}",
        promesa=PromesaPagoRead.model_validate(promesa),
        servicio_reactivado=servicio_reactivado,
        cliente_nombre=cliente.nombre_completo,
        fecha_limite_txt=limite_txt,
    )


@router.get("/cliente/{cliente_id}", response_model=List[PromesaPagoRead])
async def listar_promesas_cliente(
    cliente_id: int,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
) -> List[PromesaPagoRead]:
    """Lista el historial de promesas de pago otorgadas a un cliente."""
    res = await db.execute(
        select(PromesaPago).where(PromesaPago.cliente_id == cliente_id).order_by(desc(PromesaPago.creado_en))
    )
    return [PromesaPagoRead.model_validate(p) for p in res.scalars().all()]


@router.get("/cliente/{cliente_id}/activa", response_model=PromesaPagoRead | None)
async def obtener_promesa_activa(
    cliente_id: int,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
) -> PromesaPagoRead | None:
    """Devuelve la promesa de pago activa del cliente, si existe."""
    res = await db.execute(
        select(PromesaPago).where(
            PromesaPago.cliente_id == cliente_id,
            PromesaPago.estado == EstadoPromesaEnum.activa.value,
        )
    )
    activa = res.scalar_one_or_none()
    return PromesaPagoRead.model_validate(activa) if activa else None
