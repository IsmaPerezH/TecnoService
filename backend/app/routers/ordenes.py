from decimal import Decimal
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models.ordenes import OrdenServicio, EquipoCliente, EstadoOrdenEnum
from app.models.clientes import Cliente
from app.schemas.ordenes import OrdenServicioRead, OrdenServicioCreate, InstalacionWizardCreate, EquipoClienteRead
from app.core.dependencies import CurrentUser, TecnicoUser
from app.services.orden_service import (
    crear_orden_servicio_transaccional,
    ejecutar_aprovisionamiento_pos_instalacion,
    procesar_instalacion_wizard,
)

router = APIRouter(prefix="/ordenes", tags=["Ordenes de Servicio"])

_ORDEN_LOAD_OPTIONS = (
    selectinload(OrdenServicio.detalles),
    selectinload(OrdenServicio.cliente).selectinload(Cliente.plan),
    selectinload(OrdenServicio.tecnico),
)


def serializar_orden_con_relaciones(orden: OrdenServicio) -> OrdenServicioRead:
    dto = OrdenServicioRead.model_validate(orden)
    dto.costo_materiales_snapshot = sum(
        (
            Decimal(str(d.cantidad)) * Decimal(str(getattr(d, "costo_unitario_snapshot", None) or 0))
            for d in (orden.detalles or [])
        ),
        Decimal("0.00"),
    ).quantize(Decimal("0.01"))
    if orden.cliente:
        dto.nombre_cliente = orden.cliente.nombre_completo
        dto.telefono_cliente = orden.cliente.telefono
        dto.direccion_cliente = orden.cliente.direccion
        dto.ip_cliente = str(orden.cliente.ip_asignada) if orden.cliente.ip_asignada else None
        dto.dia_pago = orden.cliente.dia_pago
        dto.fecha_vencimiento = orden.cliente.fecha_vencimiento
        if orden.cliente.precio_contratado is not None:
            dto.precio_plan = orden.cliente.precio_contratado
        if orden.cliente.plan:
            dto.nombre_plan = orden.cliente.plan.nombre
            if dto.precio_plan is None:
                dto.precio_plan = orden.cliente.plan.precio
            tec = orden.cliente.plan.tecnologia
            dto.tecnologia_plan = tec.value if hasattr(tec, "value") else (str(tec) if tec else None)
    if orden.tecnico:
        dto.nombre_tecnico = f"{orden.tecnico.nombre} {orden.tecnico.apellido}".strip()
    return dto


@router.post("/instalacion", response_model=OrdenServicioRead, status_code=status.HTTP_201_CREATED)
async def registrar_instalacion_wizard(
    data: InstalacionWizardCreate,
    current_user: TecnicoUser,
    db: AsyncSession = Depends(get_db),
) -> OrdenServicioRead:
    orden = await procesar_instalacion_wizard(
        db=db,
        data=data,
        usuario=current_user,
        ejecutar_mikrotik=False,
    )
    accion_mk = getattr(orden, "_accion_mikrotik_pendiente", None)
    # Liberar bloqueos FOR UPDATE sobre Cliente, Producto, StockTecnico y Vales antes de I/O de red hacia MikroTik.
    await db.commit()
    if accion_mk:
        await ejecutar_aprovisionamiento_pos_instalacion(db, accion_mk)
    res = await db.execute(select(OrdenServicio).where(OrdenServicio.id == orden.id).options(*_ORDEN_LOAD_OPTIONS))
    return serializar_orden_con_relaciones(res.scalar_one())


@router.post("", response_model=OrdenServicioRead, status_code=status.HTTP_201_CREATED)
async def crear_orden(
    data: OrdenServicioCreate,
    current_user: TecnicoUser,
    db: AsyncSession = Depends(get_db),
) -> OrdenServicioRead:
    orden = await crear_orden_servicio_transaccional(db=db, data=data, usuario=current_user)
    res = await db.execute(select(OrdenServicio).where(OrdenServicio.id == orden.id).options(*_ORDEN_LOAD_OPTIONS))
    return serializar_orden_con_relaciones(res.scalar_one())


@router.get("", response_model=List[OrdenServicioRead])
async def listar_ordenes(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    cliente_id: Optional[int] = Query(None),
    tecnico_id: Optional[int] = Query(None),
    estado: Optional[EstadoOrdenEnum] = Query(None),
    limite: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> List[OrdenServicioRead]:
    query = select(OrdenServicio).options(*_ORDEN_LOAD_OPTIONS).order_by(OrdenServicio.id.desc())

    if cliente_id:
        query = query.where(OrdenServicio.cliente_id == cliente_id)
    if tecnico_id:
        query = query.where(OrdenServicio.tecnico_id == tecnico_id)
    if estado:
        query = query.where(OrdenServicio.estado == estado)

    res = await db.execute(query.limit(limite).offset(offset))
    return [serializar_orden_con_relaciones(o) for o in res.scalars().all()]


@router.get("/{orden_id}", response_model=OrdenServicioRead)
async def obtener_orden(
    orden_id: int,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> OrdenServicioRead:
    res = await db.execute(select(OrdenServicio).where(OrdenServicio.id == orden_id).options(*_ORDEN_LOAD_OPTIONS))
    orden = res.scalar_one_or_none()
    if not orden:
        raise HTTPException(status_code=404, detail="Orden de servicio no encontrada.")
    return serializar_orden_con_relaciones(orden)


@router.get("/equipos-cliente/{cliente_id}", response_model=List[EquipoClienteRead])
async def listar_equipos_cliente(
    cliente_id: int,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> List[EquipoClienteRead]:
    res = await db.execute(
        select(EquipoCliente)
        .options(selectinload(EquipoCliente.producto))
        .where(EquipoCliente.cliente_id == cliente_id)
        .order_by(EquipoCliente.id.desc())
    )
    return [
        EquipoClienteRead(
            id=eq.id,
            cliente_id=eq.cliente_id,
            producto_id=eq.producto_id,
            numero_serie=eq.numero_serie,
            mac_address=str(eq.mac_address) if eq.mac_address else None,
            estado=eq.estado,
            fecha_instalacion=eq.fecha_instalacion,
            nombre_producto=eq.producto.nombre if eq.producto else None,
        )
        for eq in res.scalars().all()
    ]
