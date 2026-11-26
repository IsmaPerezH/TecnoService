from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi import HTTPException, status
from app.models.inventario import Producto, MovimientoInventario, TipoMovEnum
from app.models.usuarios import Usuario


async def registrar_movimiento_almacen(
    db: AsyncSession,
    producto_id: int,
    tipo: TipoMovEnum,
    cantidad: Decimal,
    motivo: str | None,
    usuario: Usuario,
    venta_id: int | None = None,
    detalle_venta_id: int | None = None,
    orden_id: int | None = None,
    detalle_orden_id: int | None = None,
) -> MovimientoInventario:
    res = await db.execute(
        select(Producto)
        .where(Producto.id == producto_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    producto = res.scalar_one_or_none()
    if not producto:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Producto con ID {producto_id} no encontrado en catalogo.")
    if not producto.activo:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El producto se encuentra inactivo.")

    es_entrada = tipo in (TipoMovEnum.entrada, TipoMovEnum.devolucion, TipoMovEnum.ajuste_entrada)
    if es_entrada:
        producto.stock_actual += cantidad
    else:
        if producto.stock_actual < cantidad:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Stock insuficiente en bodega para '{producto.nombre}'. Stock disponible: {producto.stock_actual}, solicitado: {cantidad}.",
            )
        producto.stock_actual -= cantidad

    movimiento = MovimientoInventario(
        producto_id=producto.id,
        tipo=tipo,
        cantidad=cantidad,
        motivo=motivo,
        venta_id=venta_id,
        detalle_venta_id=detalle_venta_id,
        orden_servicio_id=orden_id,
        detalle_orden_id=detalle_orden_id,
        usuario_id=usuario.id,
    )
    db.add(movimiento)
    await db.flush()
    await db.refresh(movimiento)
    return movimiento
