"""Gestión de tickets de soporte técnico y seguimiento de comentarios."""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models.tickets import Ticket, ComentarioTicket, EstadoTicketEnum, PrioridadEnum, TipoTicketEnum
from app.models.clientes import Cliente
from app.models.usuarios import Usuario
from app.schemas.tickets import TicketRead, TicketCreate, TicketUpdate, ComentarioRead, ComentarioCreate
from app.core.dependencies import UsuarioActual

router = APIRouter(prefix="/tickets", tags=["Tickets"])


def _serializar_ticket(t: Ticket, nombre_cliente: Optional[str] = None) -> TicketRead:
    """Convierte un ticket a su respuesta incluyendo el nombre del cliente."""
    t_read = TicketRead.model_validate(t)
    t_read.nombre_cliente = nombre_cliente or (t.cliente.nombre_completo if t.cliente else None)
    return t_read


@router.post("", response_model=TicketRead, status_code=status.HTTP_201_CREATED)
async def crear_ticket(
    data: TicketCreate,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
) -> TicketRead:
    """Crea un nuevo ticket de soporte para un cliente."""
    cliente = await db.get(Cliente, data.cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail=f"Cliente con ID {data.cliente_id} no encontrado.")

    if data.asignado_a_usuario_id:
        tecnico = await db.get(Usuario, data.asignado_a_usuario_id)
        if not tecnico:
            raise HTTPException(status_code=404, detail="El usuario asignado no existe.")

    ticket = Ticket(
        cliente_id=data.cliente_id,
        creado_por_usuario_id=usuario_actual.id,
        asignado_a_usuario_id=data.asignado_a_usuario_id,
        tipo=data.tipo,
        asunto=data.asunto,
        descripcion=data.descripcion,
        prioridad=data.prioridad,
        estado=EstadoTicketEnum.abierto,
    )
    db.add(ticket)
    await db.flush()
    await db.refresh(ticket)

    res = await db.execute(select(Ticket).where(Ticket.id == ticket.id).options(selectinload(Ticket.comentarios)))
    return _serializar_ticket(res.scalar_one(), nombre_cliente=cliente.nombre_completo)


@router.get("", response_model=List[TicketRead])
async def listar_tickets(
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
    estado: Optional[EstadoTicketEnum] = Query(None),
    prioridad: Optional[PrioridadEnum] = Query(None),
    tipo: Optional[TipoTicketEnum] = Query(None),
    cliente_id: Optional[int] = Query(None),
    tecnico_id: Optional[int] = Query(None),
    limite: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> List[TicketRead]:
    """Lista tickets de soporte aplicando filtros por estado, prioridad, tipo, cliente o técnico."""
    consulta = select(Ticket).options(selectinload(Ticket.comentarios), selectinload(Ticket.cliente)).order_by(Ticket.id.desc())

    if estado:
        consulta = consulta.where(Ticket.estado == estado)
    if prioridad:
        consulta = consulta.where(Ticket.prioridad == prioridad)
    if tipo:
        consulta = consulta.where(Ticket.tipo == tipo)
    if cliente_id:
        consulta = consulta.where(Ticket.cliente_id == cliente_id)
    if tecnico_id:
        consulta = consulta.where(Ticket.asignado_a_usuario_id == tecnico_id)

    res = await db.execute(consulta.limit(limite).offset(offset))
    return [_serializar_ticket(t) for t in res.scalars().all()]


@router.get("/{ticket_id}", response_model=TicketRead)
async def obtener_ticket(
    ticket_id: int,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
) -> TicketRead:
    """Obtiene el detalle y comentarios de un ticket por su ID."""
    res = await db.execute(
        select(Ticket).where(Ticket.id == ticket_id).options(selectinload(Ticket.comentarios), selectinload(Ticket.cliente))
    )
    ticket = res.scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket no encontrado.")
    return _serializar_ticket(ticket)


@router.patch("/{ticket_id}", response_model=TicketRead)
async def actualizar_ticket(
    ticket_id: int,
    data: TicketUpdate,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
) -> TicketRead:
    """Actualiza estado, prioridad o técnico asignado de un ticket."""
    res = await db.execute(
        select(Ticket).where(Ticket.id == ticket_id).options(selectinload(Ticket.comentarios), selectinload(Ticket.cliente))
    )
    ticket = res.scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket no encontrado.")

    update_data = data.model_dump(exclude_unset=True)
    if "asignado_a_usuario_id" in update_data and update_data["asignado_a_usuario_id"] is not None:
        tecnico = await db.get(Usuario, update_data["asignado_a_usuario_id"])
        if not tecnico:
            raise HTTPException(status_code=404, detail="El usuario asignado no existe.")

    nuevo_estado = update_data.get("estado")
    if nuevo_estado in (EstadoTicketEnum.resuelto, EstadoTicketEnum.cerrado) and not ticket.resuelto_en:
        ticket.resuelto_en = func.now()
    elif nuevo_estado in (EstadoTicketEnum.abierto, EstadoTicketEnum.en_proceso):
        ticket.resuelto_en = None

    for field, value in update_data.items():
        setattr(ticket, field, value)

    await db.flush()
    res_act = await db.execute(
        select(Ticket).where(Ticket.id == ticket_id).options(selectinload(Ticket.comentarios), selectinload(Ticket.cliente))
    )
    return _serializar_ticket(res_act.scalar_one())


@router.post("/{ticket_id}/comentarios", response_model=ComentarioRead, status_code=status.HTTP_201_CREATED)
async def agregar_comentario(
    ticket_id: int,
    data: ComentarioCreate,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
) -> ComentarioRead:
    """Agrega un comentario o nota interna de seguimiento a un ticket."""
    ticket = await db.get(Ticket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket no encontrado.")

    comentario = ComentarioTicket(
        ticket_id=ticket.id,
        usuario_id=usuario_actual.id,
        contenido=data.contenido,
        es_interno=data.es_interno,
    )
    db.add(comentario)
    await db.flush()
    await db.refresh(comentario)

    c_read = ComentarioRead.model_validate(comentario)
    c_read.nombre_usuario = usuario_actual.nombre_usuario
    return c_read
