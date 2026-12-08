"""Registro, historial y cancelación de ventas en mostrador (POS)."""

from typing import List, Optional
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models.clientes import Cliente, TipoPrecio
from app.models.inventario import Venta, DetalleVenta, Producto, TipoMovEnum, EstadoVentaEnum
from app.models.usuarios import LogAuditoria
from app.schemas.inventario import VentaCreate, VentaRead, DetalleVentaRead, VentaCancelarRequest
from app.core.dependencies import UsuarioActual, AdminActual, UsuarioCobranza, RolIdEnum
from app.services.inventario_service import registrar_movimiento_almacen

router = APIRouter(prefix="/ventas", tags=["Ventas"])

_VENTA_LOAD_OPTIONS = (
    selectinload(Venta.detalles).selectinload(DetalleVenta.producto),
    selectinload(Venta.cliente),
    selectinload(Venta.tipo_precio),
    selectinload(Venta.registrado_por),
)


def _serializar_venta(v: Venta) -> VentaRead:
    """Construye la respuesta de una venta con sus productos, costo y utilidad bruta."""
    detalles_dto = []
    costo_acum = Decimal("0.00")
    for d in v.detalles:
        costo_u = Decimal(str(getattr(d, "costo_unitario_snapshot", None) or 0))
        costo_acum += Decimal(str(d.cantidad)) * costo_u
        detalles_dto.append(
            DetalleVentaRead(
                id=d.id,
                venta_id=d.venta_id,
                producto_id=d.producto_id,
                nombre_producto=d.producto.nombre if d.producto else "Producto",
                cantidad=d.cantidad,
                precio_unitario=d.precio_unitario,
                costo_unitario_snapshot=costo_u,
                subtotal=d.subtotal,
            )
        )
    costo_total_snap = costo_acum.quantize(Decimal("0.01"))
    es_activa = (v.estado.value if hasattr(v.estado, "value") else str(v.estado)) == "activa"
    utilidad = (Decimal(str(v.total)) - costo_total_snap).quantize(Decimal("0.01")) if es_activa else Decimal("0.00")

    return VentaRead(
        id=v.id,
        cliente_id=v.cliente_id,
        nombre_cliente=v.cliente.nombre_completo if v.cliente else None,
        nombre_comprador_snapshot=v.nombre_comprador_snapshot,
        tipo_precio_id=v.tipo_precio_id,
        nombre_tipo_precio=v.tipo_precio.nombre if v.tipo_precio else None,
        descuento=v.descuento,
        total=v.total,
        costo_total_snapshot=costo_total_snap,
        utilidad_bruta=utilidad,
        metodo_pago=v.metodo_pago,
        estado=v.estado.value if hasattr(v.estado, "value") else str(v.estado),
        fecha_venta=v.fecha_venta,
        creado_en=v.creado_en,
        registrado_por_usuario_id=v.registrado_por_usuario_id,
        nombre_usuario=v.registrado_por.nombre_usuario if v.registrado_por else None,
        notas=v.notas,
        detalles=detalles_dto,
    )


@router.get("/tipos-precio")
async def obtener_tipos_precio(
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
):
    """Lista las tarifas o niveles de precio activos para ventas en mostrador."""
    res = await db.execute(select(TipoPrecio).where(TipoPrecio.activo == True).order_by(TipoPrecio.orden))
    return [
        {
            "id": t.id,
            "nombre": t.nombre,
            "descripcion": t.descripcion,
            "orden": t.orden,
        }
        for t in res.scalars().all()
    ]


@router.post("", response_model=VentaRead, status_code=status.HTTP_201_CREATED)
async def crear_venta(
    data: VentaCreate,
    usuario_actual: UsuarioCobranza,
    db: AsyncSession = Depends(get_db),
) -> VentaRead:
    """Registra una venta en mostrador, aplica precios y descuenta existencias en bodega."""
    tipo_precio = await db.get(TipoPrecio, data.tipo_precio_id)
    if not tipo_precio or not tipo_precio.activo:
        raise HTTPException(status_code=400, detail="La tarifa de precio seleccionada no existe o está inactiva.")

    es_admin = usuario_actual.rol_id == RolIdEnum.ADMINISTRADOR
    nombre_comprador = data.nombre_comprador_snapshot or "Público en General"
    cli = None
    if data.cliente_id:
        cli = await db.get(Cliente, data.cliente_id)
        if not cli:
            raise HTTPException(status_code=400, detail=f"El cliente_id {data.cliente_id} no existe.")
        nombre_comprador = cli.nombre_completo

    if not es_admin:
        tipo_precio_permitido = cli.tipo_precio_pred_id if (cli and cli.tipo_precio_pred_id) else 1
        if data.tipo_precio_id != tipo_precio_permitido:
            raise HTTPException(
                status_code=403,
                detail="Solo Administración puede aplicar una tarifa distinta a la asignada al cliente.",
            )

    # Bloquea los productos en orden fijo por ID para evitar choques entre ventas simultáneas
    ids_productos = sorted({item.producto_id for item in data.detalles})
    res_prods = await db.execute(
        select(Producto)
        .options(selectinload(Producto.precios))
        .where(Producto.id.in_(ids_productos))
        .order_by(Producto.id.asc())
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    productos_map = {p.id: p for p in res_prods.scalars().all()}
    for item in data.detalles:
        if item.producto_id not in productos_map:
            raise HTTPException(status_code=400, detail=f"El producto_id {item.producto_id} no existe.")
    precios_por_producto = {
        p.id: {pr.tipo_precio_id: Decimal(str(pr.precio)) for pr in (p.precios or [])}
        for p in productos_map.values()
    }

    nueva_venta = Venta(
        cliente_id=data.cliente_id,
        nombre_comprador_snapshot=nombre_comprador,
        tipo_precio_id=data.tipo_precio_id,
        descuento=data.descuento,
        total=Decimal("0.00"),
        metodo_pago=data.metodo_pago,
        estado=EstadoVentaEnum.activa,
        registrado_por_usuario_id=usuario_actual.id,
        notas=data.notas,
    )
    db.add(nueva_venta)
    await db.flush()
    await db.refresh(nueva_venta)

    subtotal_acumulado = Decimal("0.00")
    for item in data.detalles:
        producto = productos_map[item.producto_id]

        precios_map = precios_por_producto.get(item.producto_id, {})
        precio_oficial = (
            precios_map[data.tipo_precio_id]
            if data.tipo_precio_id in precios_map
            else precios_map.get(1)
        )

        if not es_admin:
            if precio_oficial is None or precio_oficial <= Decimal("0"):
                raise HTTPException(
                    status_code=400,
                    detail=f"El producto '{producto.nombre}' no tiene un precio de venta configurado.",
                )
            precio_final = precio_oficial
        else:
            if item.precio_unitario <= Decimal("0"):
                raise HTTPException(status_code=400, detail=f"Precio unitario inválido para '{producto.nombre}'.")
            precio_final = item.precio_unitario

        subtotal_item = item.cantidad * precio_final
        subtotal_acumulado += subtotal_item

        detalle = DetalleVenta(
            venta_id=nueva_venta.id,
            producto_id=item.producto_id,
            cantidad=item.cantidad,
            precio_unitario=precio_final,
            costo_unitario_snapshot=Decimal(str(producto.precio_costo or 0)),
            subtotal=subtotal_item,
        )
        db.add(detalle)
        await db.flush()
        await db.refresh(detalle)

        await registrar_movimiento_almacen(
            db=db,
            producto_id=item.producto_id,
            tipo=TipoMovEnum.salida_venta,
            cantidad=item.cantidad,
            motivo=f"Venta de mostrador #{nueva_venta.id} ({nombre_comprador})",
            usuario=usuario_actual,
            venta_id=nueva_venta.id,
            detalle_venta_id=detalle.id,
        )

    if data.descuento > Decimal("0") and not es_admin:
        raise HTTPException(status_code=403, detail="Solo Administración puede aplicar descuentos en ventas.")
    if data.descuento > subtotal_acumulado:
        raise HTTPException(status_code=400, detail="El descuento no puede ser mayor al subtotal de la venta.")
    nueva_venta.total = subtotal_acumulado - data.descuento

    await db.commit()

    res_venta = await db.execute(select(Venta).options(*_VENTA_LOAD_OPTIONS).where(Venta.id == nueva_venta.id))
    return _serializar_venta(res_venta.scalar_one())


@router.get("", response_model=List[VentaRead])
async def listar_ventas(
    usuario_actual: UsuarioCobranza,
    db: AsyncSession = Depends(get_db),
    limite: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> List[VentaRead]:
    """Lista las ventas registradas de la más reciente a la más antigua."""
    res = await db.execute(
        select(Venta).options(*_VENTA_LOAD_OPTIONS).order_by(Venta.id.desc()).limit(limite).offset(offset)
    )
    return [_serializar_venta(v) for v in res.scalars().all()]


@router.post("/{venta_id}/cancelar", response_model=VentaRead)
async def cancelar_venta(
    venta_id: int,
    current_admin: AdminActual,
    payload: Optional[VentaCancelarRequest] = None,
    db: AsyncSession = Depends(get_db),
) -> VentaRead:
    """Cancela una venta, regresa los productos a bodega y registra el evento en auditoría."""
    res = await db.execute(
        select(Venta).options(*_VENTA_LOAD_OPTIONS).where(Venta.id == venta_id).with_for_update()
    )
    venta = res.scalar_one_or_none()
    if not venta:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Venta con ID {venta_id} no encontrada.")
    if venta.estado == EstadoVentaEnum.cancelada:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="La venta ya se encuentra cancelada.")

    motivo_limpio = (payload.motivo.strip() if payload and payload.motivo else "") or "Error de captura"

    for det in sorted(venta.detalles, key=lambda d: d.producto_id):
        await registrar_movimiento_almacen(
            db=db,
            producto_id=det.producto_id,
            tipo=TipoMovEnum.devolucion,
            cantidad=det.cantidad,
            motivo=f"Cancelación de venta #{venta.id} ({motivo_limpio})",
            usuario=current_admin,
        )

    venta.estado = EstadoVentaEnum.cancelada
    venta.notas = f"{venta.notas or ''} [Cancelada por {current_admin.nombre_usuario}: {motivo_limpio}]".strip()

    db.add(LogAuditoria(
        usuario_id=current_admin.id,
        accion="CANCELAR_VENTA",
        modulo="VENTAS",
        referencia_tabla="ventas",
        referencia_id=venta.id,
        datos_anteriores={"estado": "activa", "total": float(venta.total)},
        datos_nuevos={"estado": "cancelada", "motivo": motivo_limpio},
    ))

    await db.commit()

    res_act = await db.execute(select(Venta).options(*_VENTA_LOAD_OPTIONS).where(Venta.id == venta.id))
    return _serializar_venta(res_act.scalar_one())
