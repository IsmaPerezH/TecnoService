from datetime import datetime
from decimal import Decimal
import html
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, text
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models.inventario import (
    Producto, PrecioProducto, MovimientoInventario, CategoriaProdEnum, TipoMovEnum,
    ValeSalidaCampo, DetalleValeSalida, EstadoValeEnum, StockTecnico,
)
from app.models.usuarios import Usuario, LogAuditoria
from app.schemas.inventario import (
    ProductoRead, ProductoCreate, ProductoUpdate, MovimientoCreate, MovimientoRead,
    ValeSalidaCreate, ValeSalidaRead, DetalleValeRead, ValeLiquidarRequest,
    StockTecnicoItemRead, TraspasoTecnicoRequest, DevolucionTecnicoRequest,
)
from app.core.dependencies import CurrentUser, CurrentAdmin, RolIdEnum
from app.services.inventario_service import registrar_movimiento_almacen

router = APIRouter(prefix="/inventario", tags=["Inventario"])

_VALE_LOAD_OPTIONS = (
    selectinload(ValeSalidaCampo.tecnico),
    selectinload(ValeSalidaCampo.registrado_por),
    selectinload(ValeSalidaCampo.detalles).selectinload(DetalleValeSalida.producto),
)


def _serializar_producto(p: Producto) -> ProductoRead:
    p_read = ProductoRead.model_validate(p)
    umbral = p.stock_minimo if p.stock_minimo and p.stock_minimo > 0 else 3
    p_read.bajo_stock = bool(p.stock_actual <= umbral)
    return p_read


def _mapear_vale_read(v: ValeSalidaCampo) -> ValeSalidaRead:
    detalles_dto = [
        DetalleValeRead(
            id=d.id,
            vale_id=d.vale_id,
            producto_id=d.producto_id,
            nombre_producto=d.producto.nombre if d.producto else "Producto",
            modelo_producto=d.producto.modelo if d.producto else None,
            unidad_medida=(
                d.producto.unidad_medida.value
                if d.producto and hasattr(d.producto.unidad_medida, "value")
                else str(d.producto.unidad_medida)
            ) if d.producto else "pieza",
            cantidad_entregada=d.cantidad_entregada,
            cantidad_utilizada=d.cantidad_utilizada,
            cantidad_devuelta=d.cantidad_devuelta,
        )
        for d in (v.detalles or [])
    ]

    return ValeSalidaRead(
        id=v.id,
        folio=v.folio,
        tecnico_id=v.tecnico_id,
        nombre_tecnico=f"{v.tecnico.nombre} {v.tecnico.apellido}" if v.tecnico else f"Técnico #{v.tecnico_id}",
        registrado_por_usuario_id=v.registrado_por_usuario_id,
        nombre_registrador=f"{v.registrado_por.nombre} {v.registrado_por.apellido}" if v.registrado_por else f"Usuario #{v.registrado_por_usuario_id}",
        estado=v.estado.value if hasattr(v.estado, "value") else str(v.estado),
        motivo=v.motivo,
        fecha_salida=v.fecha_salida,
        fecha_liquidacion=v.fecha_liquidacion,
        notas_liquidacion=v.notas_liquidacion,
        detalles=detalles_dto,
    )


@router.get("/tecnicos")
async def listar_tecnicos(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Usuario).where(Usuario.activo == True).order_by(Usuario.nombre, Usuario.apellido))
    return [
        {
            "id": u.id,
            "nombre": u.nombre,
            "apellido": u.apellido,
            "nombre_completo": f"{u.nombre} {u.apellido}".strip(),
            "nombre_usuario": u.nombre_usuario,
        }
        for u in res.scalars().all()
    ]


@router.get("/productos", response_model=List[ProductoRead])
async def listar_productos(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    categoria: Optional[CategoriaProdEnum] = Query(None),
    solo_bajos: bool = Query(False),
    buscar: Optional[str] = Query(None),
    limite: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> List[ProductoRead]:
    query = (
        select(Producto)
        .options(selectinload(Producto.precios))
        .where(Producto.activo == True)
        .order_by(Producto.categoria, Producto.nombre)
    )

    if categoria:
        query = query.where(Producto.categoria == categoria)
    if solo_bajos:
        query = query.where(Producto.stock_actual <= Producto.stock_minimo)
    if buscar:
        termino = f"%{buscar}%"
        query = query.where(
            or_(
                Producto.nombre.ilike(termino),
                Producto.codigo_barras.ilike(termino),
                Producto.marca.ilike(termino),
                Producto.modelo.ilike(termino),
            )
        )

    res = await db.execute(query.limit(limite).offset(offset))
    return [_serializar_producto(p) for p in res.scalars().all()]


@router.post("/productos", response_model=ProductoRead, status_code=status.HTTP_201_CREATED)
async def crear_producto(
    data: ProductoCreate,
    current_user: CurrentAdmin,
    db: AsyncSession = Depends(get_db),
) -> ProductoRead:
    prod_data = data.model_dump()
    stock_ini = prod_data.pop("stock_inicial", 0)
    precios_data = prod_data.pop("precios", [])

    prod_data["stock_actual"] = 0
    producto = Producto(**prod_data)
    db.add(producto)
    await db.flush()
    await db.refresh(producto)

    for p_item in precios_data:
        if p_item.get("precio") is not None:
            db.add(PrecioProducto(
                producto_id=producto.id,
                tipo_precio_id=p_item["tipo_precio_id"],
                precio=p_item["precio"],
            ))

    if stock_ini > 0:
        await registrar_movimiento_almacen(
            db=db,
            producto_id=producto.id,
            tipo=TipoMovEnum.entrada,
            cantidad=stock_ini,
            motivo="Inventario inicial de apertura de catalogo",
            usuario=current_user,
        )

    await db.commit()
    res = await db.execute(select(Producto).options(selectinload(Producto.precios)).where(Producto.id == producto.id))
    return _serializar_producto(res.scalar_one())


@router.get("/productos/{producto_id}", response_model=ProductoRead)
async def obtener_producto(
    producto_id: int,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> ProductoRead:
    res = await db.execute(select(Producto).options(selectinload(Producto.precios)).where(Producto.id == producto_id))
    producto = res.scalar_one_or_none()
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado.")
    return _serializar_producto(producto)


@router.patch("/productos/{producto_id}", response_model=ProductoRead)
async def actualizar_producto(
    producto_id: int,
    data: ProductoUpdate,
    current_user: CurrentAdmin,
    db: AsyncSession = Depends(get_db),
) -> ProductoRead:
    res = await db.execute(select(Producto).options(selectinload(Producto.precios)).where(Producto.id == producto_id))
    producto = res.scalar_one_or_none()
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado.")

    update_data = data.model_dump(exclude_unset=True)
    precios_data = update_data.pop("precios", None)

    for field, val in update_data.items():
        setattr(producto, field, val)

    if precios_data is not None:
        precios_existentes = {p.tipo_precio_id: p for p in producto.precios}
        for p_item in precios_data:
            t_id = p_item["tipo_precio_id"]
            pr = p_item["precio"]
            if t_id in precios_existentes:
                precios_existentes[t_id].precio = pr
            else:
                db.add(PrecioProducto(producto_id=producto.id, tipo_precio_id=t_id, precio=pr))

    await db.commit()
    res2 = await db.execute(select(Producto).options(selectinload(Producto.precios)).where(Producto.id == producto_id))
    return _serializar_producto(res2.scalar_one())


@router.delete("/productos/{producto_id}", status_code=status.HTTP_204_NO_CONTENT)
async def eliminar_producto(
    producto_id: int,
    current_user: CurrentAdmin,
    db: AsyncSession = Depends(get_db),
):
    producto = (await db.execute(select(Producto).where(Producto.id == producto_id))).scalar_one_or_none()
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado.")

    try:
        await db.delete(producto)
        await db.commit()
    except Exception:
        await db.rollback()
        prod_soft = (await db.execute(select(Producto).where(Producto.id == producto_id))).scalar_one_or_none()
        if prod_soft:
            prod_soft.activo = False
            await db.commit()
    return None


@router.post("/movimientos", response_model=MovimientoRead, status_code=status.HTTP_201_CREATED)
async def crear_movimiento(
    data: MovimientoCreate,
    current_user: CurrentAdmin,
    db: AsyncSession = Depends(get_db),
) -> MovimientoRead:
    mov = await registrar_movimiento_almacen(
        db=db,
        producto_id=data.producto_id,
        tipo=data.tipo,
        cantidad=data.cantidad,
        motivo=data.motivo,
        usuario=current_user,
    )
    m_read = MovimientoRead.model_validate(mov)
    m_read.nombre_usuario = current_user.nombre_usuario
    return m_read


@router.get("/kardex/{producto_id}", response_model=List[MovimientoRead])
async def consultar_kardex(
    producto_id: int,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    limite: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> List[MovimientoRead]:
    producto = await db.get(Producto, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado.")

    query = (
        select(MovimientoInventario)
        .where(MovimientoInventario.producto_id == producto_id)
        .order_by(MovimientoInventario.id.desc())
        .limit(limite)
        .offset(offset)
    )
    res = await db.execute(query)
    return [MovimientoRead.model_validate(m) for m in res.scalars().all()]


@router.post("/vales", response_model=ValeSalidaRead, status_code=status.HTTP_201_CREATED)
async def crear_vale_salida(
    data: ValeSalidaCreate,
    current_user: CurrentAdmin,
    db: AsyncSession = Depends(get_db),
) -> ValeSalidaRead:
    if not data.detalles:
        raise HTTPException(status_code=400, detail="El vale debe incluir al menos un producto.")

    tecnico = await db.get(Usuario, data.tecnico_id)
    if not tecnico or not tecnico.activo:
        raise HTTPException(status_code=404, detail="Técnico no encontrado o inactivo.")

    await db.execute(text("SELECT pg_advisory_xact_lock(202604)"))

    now = datetime.now()
    base_folio = f"VAL-CAMPO-{now.strftime('%Y%m%d%H%M%S')}"
    folio = base_folio
    sufijo = 1
    while (
        await db.execute(select(ValeSalidaCampo.id).where(ValeSalidaCampo.folio == folio).limit(1))
    ).scalar_one_or_none():
        sufijo += 1
        folio = f"{base_folio}-{sufijo}"

    vale = ValeSalidaCampo(
        folio=folio,
        tecnico_id=data.tecnico_id,
        registrado_por_usuario_id=current_user.id,
        estado="pendiente",
        motivo=data.motivo,
        fecha_salida=now,
    )
    db.add(vale)
    await db.flush()

    for item in sorted(data.detalles, key=lambda d: d.producto_id):
        await registrar_movimiento_almacen(
            db=db,
            producto_id=item.producto_id,
            tipo=TipoMovEnum.ajuste_salida,
            cantidad=item.cantidad,
            motivo=f"Salida a campo en resguardo de técnico. Folio: {folio}",
            usuario=current_user,
        )

        db.add(DetalleValeSalida(
            vale_id=vale.id,
            producto_id=item.producto_id,
            cantidad_entregada=item.cantidad,
            cantidad_utilizada=Decimal("0"),
            cantidad_devuelta=Decimal("0"),
        ))

    await db.commit()

    res = await db.execute(select(ValeSalidaCampo).options(*_VALE_LOAD_OPTIONS).where(ValeSalidaCampo.id == vale.id))
    return _mapear_vale_read(res.scalar_one())


@router.get("/vales", response_model=List[ValeSalidaRead])
async def listar_vales_salida(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    estado: Optional[EstadoValeEnum] = Query(None),
    tecnico_id: Optional[int] = Query(None),
    limite: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> List[ValeSalidaRead]:
    query = select(ValeSalidaCampo).options(*_VALE_LOAD_OPTIONS).order_by(ValeSalidaCampo.id.desc())

    if estado:
        query = query.where(ValeSalidaCampo.estado == estado)
    if current_user.rol_id == RolIdEnum.TECNICO:
        query = query.where(ValeSalidaCampo.tecnico_id == current_user.id)
    elif tecnico_id:
        query = query.where(ValeSalidaCampo.tecnico_id == tecnico_id)

    res = await db.execute(query.limit(limite).offset(offset))
    return [_mapear_vale_read(v) for v in res.scalars().all()]


@router.get("/vales/{vale_id}", response_model=ValeSalidaRead)
async def obtener_vale_salida(
    vale_id: int,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> ValeSalidaRead:
    res = await db.execute(select(ValeSalidaCampo).options(*_VALE_LOAD_OPTIONS).where(ValeSalidaCampo.id == vale_id))
    vale = res.scalar_one_or_none()
    if not vale:
        raise HTTPException(status_code=404, detail="Vale de salida no encontrado.")
    if current_user.rol_id == RolIdEnum.TECNICO and vale.tecnico_id != current_user.id:
        raise HTTPException(status_code=403, detail="Solo puedes consultar tus propios vales de resguardo.")
    return _mapear_vale_read(vale)


@router.post("/vales/{vale_id}/liquidar", response_model=ValeSalidaRead)
async def liquidar_vale_salida(
    vale_id: int,
    data: ValeLiquidarRequest,
    current_user: CurrentAdmin,
    db: AsyncSession = Depends(get_db),
) -> ValeSalidaRead:
    res = await db.execute(
        select(ValeSalidaCampo)
        .options(*_VALE_LOAD_OPTIONS)
        .where(ValeSalidaCampo.id == vale_id)
        .with_for_update()
    )
    vale = res.scalar_one_or_none()
    if not vale:
        raise HTTPException(status_code=404, detail="Vale de salida no encontrado.")
    if vale.estado != EstadoValeEnum.pendiente:
        raise HTTPException(status_code=400, detail="Este vale ya ha sido liquidado o cancelado.")

    map_detalles = {d.id: d for d in vale.detalles}

    for item in data.detalles:
        d = map_detalles.get(item.detalle_id)
        if not d:
            continue
        if item.cantidad_utilizada < 0 or item.cantidad_devuelta < 0:
            raise HTTPException(status_code=400, detail="Las cantidades utilizada y devuelta no pueden ser negativas.")
        if item.cantidad_utilizada + item.cantidad_devuelta > d.cantidad_entregada:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"La suma de cantidad utilizada ({item.cantidad_utilizada}) y devuelta "
                    f"({item.cantidad_devuelta}) excede la cantidad entregada ({d.cantidad_entregada})."
                ),
            )
        d.cantidad_utilizada = item.cantidad_utilizada
        d.cantidad_devuelta = item.cantidad_devuelta

        if item.cantidad_devuelta > 0:
            await registrar_movimiento_almacen(
                db=db,
                producto_id=d.producto_id,
                tipo=TipoMovEnum.devolucion,
                cantidad=item.cantidad_devuelta,
                motivo=f"Devolución de material de campo sobrante. Vale Folio: {vale.folio}",
                usuario=current_user,
            )

    vale.estado = "liquidado"
    vale.fecha_liquidacion = datetime.now()
    if data.notas_liquidacion:
        vale.notas_liquidacion = data.notas_liquidacion

    await db.commit()

    res2 = await db.execute(select(ValeSalidaCampo).options(*_VALE_LOAD_OPTIONS).where(ValeSalidaCampo.id == vale_id))
    return _mapear_vale_read(res2.scalar_one())


@router.get("/vales/{vale_id}/imprimir", response_class=HTMLResponse)
async def imprimir_vale_salida(
    vale_id: int,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(ValeSalidaCampo).options(*_VALE_LOAD_OPTIONS).where(ValeSalidaCampo.id == vale_id))
    vale = res.scalar_one_or_none()
    if not vale:
        raise HTTPException(status_code=404, detail="Vale no encontrado.")
    if current_user.rol_id == RolIdEnum.TECNICO and vale.tecnico_id != current_user.id:
        raise HTTPException(status_code=403, detail="Solo puedes imprimir tus propios vales de resguardo.")

    nombre_tec = html.escape(f"{vale.tecnico.nombre} {vale.tecnico.apellido}" if vale.tecnico else f"Técnico #{vale.tecnico_id}")
    nombre_reg = html.escape(
        f"{vale.registrado_por.nombre} {vale.registrado_por.apellido}"
        if vale.registrado_por
        else f"Usuario #{vale.registrado_por_usuario_id}"
    )
    folio_esc = html.escape(str(vale.folio))
    motivo_esc = html.escape(vale.motivo or "Salida regular a instalaciones")
    estado_esc = html.escape(vale.estado.value.upper() if hasattr(vale.estado, "value") else str(vale.estado).upper())
    fecha_str = vale.fecha_salida.strftime("%d/%m/%Y %H:%M")

    filas_html = ""
    for idx, d in enumerate(vale.detalles, 1):
        nombre_p = html.escape(d.producto.nombre if d.producto else "Producto")
        modelo_p = html.escape(d.producto.modelo if d.producto and d.producto.modelo else "-")
        unidad_p = html.escape(
            d.producto.unidad_medida.value
            if d.producto and hasattr(d.producto.unidad_medida, "value")
            else "pieza"
        )
        filas_html += f"""
        <tr>
            <td style="text-align: center;">{idx}</td>
            <td><strong>{nombre_p}</strong></td>
            <td>{modelo_p}</td>
            <td style="text-align: center;">{int(d.cantidad_entregada)} {unidad_p}</td>
            <td style="text-align: center;">________</td>
            <td style="text-align: center;">________</td>
        </tr>
        """

    html_content = f"""
    <!DOCTYPE html>
    <html lang="es">
    <head>
        <meta charset="UTF-8">
        <title>Vale de Salida a Campo - {folio_esc}</title>
        <style>
            body {{ font-family: Arial, sans-serif; margin: 20px; color: #1f2937; font-size: 13px; }}
            .header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #2563eb; padding-bottom: 12px; margin-bottom: 20px; }}
            .header h1 {{ margin: 0; font-size: 20px; color: #1e40af; }}
            .header p {{ margin: 2px 0 0 0; color: #6b7280; font-size: 12px; }}
            .badge {{ display: inline-block; background-color: #dbeafe; color: #1e40af; padding: 4px 10px; border-radius: 6px; font-weight: bold; font-size: 12px; }}
            .info-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 15px; margin-bottom: 20px; background-color: #f8fafc; padding: 12px; border-radius: 8px; border: 1px solid #e2e8f0; }}
            .info-item {{ font-size: 13px; }}
            .info-item strong {{ color: #374151; }}
            table {{ width: 100%; border-collapse: collapse; margin-bottom: 25px; }}
            th {{ background-color: #f1f5f9; color: #334155; text-align: left; padding: 8px 12px; border: 1px solid #cbd5e1; font-size: 12px; }}
            td {{ padding: 8px 12px; border: 1px solid #e2e8f0; font-size: 12px; }}
            .signatures {{ margin-top: 50px; display: flex; justify-content: space-between; gap: 40px; }}
            .sig-box {{ flex: 1; text-align: center; border-top: 1px solid #94a3b8; padding-top: 8px; }}
            .sig-box p {{ margin: 4px 0 0 0; font-size: 12px; color: #475569; }}
            @media print {{
                .no-print {{ display: none !important; }}
                body {{ margin: 0 !important; padding: 0 !important; background: #ffffff !important; color: #000000 !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
                .info-grid, table, th, td, div, span {{ box-shadow: none !important; text-shadow: none !important; filter: none !important; }}
                .info-grid {{ background: #ffffff !important; border: 1px solid #64748b !important; }}
                .badge {{ background: #ffffff !important; color: #000000 !important; border: 1px solid #1e40af !important; }}
                th {{ background: #f1f5f9 !important; color: #000000 !important; border: 1px solid #475569 !important; }}
                td {{ border: 1px solid #cbd5e1 !important; }}
            }}
        </style>
    </head>
    <body>
        <div class="no-print" style="margin-bottom: 15px; text-align: right;">
            <button onclick="window.print()" style="background-color: #2563eb; color: white; border: none; padding: 8px 16px; border-radius: 6px; cursor: pointer; font-weight: bold;">Imprimir Vale</button>
        </div>

        <div class="header">
            <div>
                <h1>TECNO-SERVICE ISP</h1>
                <p>Control de Inventario y Resguardo de Equipos en Campo</p>
            </div>
            <div>
                <span class="badge">FOLIO: {folio_esc}</span>
            </div>
        </div>

        <div class="info-grid">
            <div class="info-item"><strong>Técnico Asignado:</strong> {nombre_tec}</div>
            <div class="info-item"><strong>Fecha de Salida:</strong> {fecha_str}</div>
            <div class="info-item"><strong>Entregado Por:</strong> {nombre_reg}</div>
            <div class="info-item"><strong>Estado Vale:</strong> {estado_esc}</div>
            <div class="info-item" style="grid-column: span 2;"><strong>Motivo / Ruta:</strong> {motivo_esc}</div>
        </div>

        <h3>Material y Equipos Entregados en Resguardo</h3>
        <table>
            <thead>
                <tr>
                    <th style="width: 40px; text-align: center;">#</th>
                    <th>Producto / Equipo</th>
                    <th>Modelo</th>
                    <th style="text-align: center;">Cantidad Entregada</th>
                    <th style="text-align: center;">Usado (Campo)</th>
                    <th style="text-align: center;">Devuelto (Bodega)</th>
                </tr>
            </thead>
            <tbody>
                {filas_html}
            </tbody>
        </table>

        <p style="font-size: 11px; color: #64748b; margin-bottom: 40px;">
            * El técnico firmante se hace responsable del cuidado y custodia de los equipos descritos en este vale hasta su liquidación formal en almacén.
        </p>

        <div class="signatures">
            <div class="sig-box">
                <strong>{nombre_tec}</strong>
                <p>Firma de Conformidad del Técnico</p>
            </div>
            <div class="sig-box">
                <strong>{nombre_reg}</strong>
                <p>Firma del Almacenista / Responsable</p>
            </div>
        </div>
    </body>
    </html>
    """
    return HTMLResponse(content=html_content)


def _mapear_stock_tecnico_read(st: StockTecnico) -> StockTecnicoItemRead:
    prod = st.producto
    tec = st.tecnico
    precio_costo = Decimal(prod.precio_costo) if prod and prod.precio_costo is not None else Decimal("0")
    cant = Decimal(st.cantidad)
    valor_estimado = (cant * precio_costo).quantize(Decimal("0.01"))
    cat = (
        prod.categoria.value
        if prod and hasattr(prod.categoria, "value")
        else str(prod.categoria)
    ) if prod else "otro"
    uni = (
        prod.unidad_medida.value
        if prod and hasattr(prod.unidad_medida, "value")
        else str(prod.unidad_medida)
    ) if prod else "pieza"
    return StockTecnicoItemRead(
        id=st.id,
        tecnico_id=st.tecnico_id,
        nombre_tecnico=f"{tec.nombre} {tec.apellido}".strip() if tec else f"Técnico #{st.tecnico_id}",
        producto_id=st.producto_id,
        nombre_producto=prod.nombre if prod else f"Producto #{st.producto_id}",
        modelo_producto=prod.modelo if prod else None,
        categoria=cat,
        unidad_medida=uni,
        cantidad=cant,
        precio_costo=precio_costo,
        valor_estimado=valor_estimado,
        actualizado_en=st.actualizado_en,
    )


def _agrupar_cantidades_por_producto(detalles) -> list[tuple[int, Decimal]]:
    acumulado: dict[int, Decimal] = {}
    for item in detalles:
        acumulado[item.producto_id] = acumulado.get(item.producto_id, Decimal("0")) + Decimal(item.cantidad)
    return sorted(acumulado.items(), key=lambda par: par[0])


async def _obtener_stock_tecnico_actual(
    db: AsyncSession, tecnico_id: int | None = None, incluir_ceros: bool = False
) -> List[StockTecnicoItemRead]:
    query = (
        select(StockTecnico)
        .options(selectinload(StockTecnico.tecnico), selectinload(StockTecnico.producto))
        .order_by(StockTecnico.tecnico_id, StockTecnico.producto_id)
    )
    if tecnico_id is not None:
        query = query.where(StockTecnico.tecnico_id == tecnico_id)
    if not incluir_ceros:
        query = query.where(StockTecnico.cantidad > 0)
    res = await db.execute(query)
    return [_mapear_stock_tecnico_read(st) for st in res.scalars().all()]


@router.get("/stock-tecnicos", response_model=List[StockTecnicoItemRead])
async def listar_stock_tecnicos(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    tecnico_id: Optional[int] = Query(None),
    incluir_ceros: bool = Query(False),
) -> List[StockTecnicoItemRead]:
    filtro_tec = current_user.id if current_user.rol_id == RolIdEnum.TECNICO else tecnico_id
    return await _obtener_stock_tecnico_actual(db, tecnico_id=filtro_tec, incluir_ceros=incluir_ceros)


@router.post("/stock-tecnicos/traspasar", response_model=List[StockTecnicoItemRead], status_code=status.HTTP_201_CREATED)
async def traspasar_stock_a_tecnico(
    data: TraspasoTecnicoRequest,
    current_user: CurrentAdmin,
    db: AsyncSession = Depends(get_db),
) -> List[StockTecnicoItemRead]:
    tecnico = await db.get(Usuario, data.tecnico_id)
    if not tecnico or not tecnico.activo:
        raise HTTPException(status_code=404, detail="Técnico no encontrado o inactivo.")

    nombre_tec = f"{tecnico.nombre} {tecnico.apellido}".strip() or tecnico.nombre_usuario
    motivo_limpio = (data.motivo or "").strip()
    sufijo_motivo = f" ({motivo_limpio})" if motivo_limpio else ""
    resumen_log = []

    for prod_id, cant in _agrupar_cantidades_por_producto(data.detalles):
        mov = await registrar_movimiento_almacen(
            db=db,
            producto_id=prod_id,
            tipo=TipoMovEnum.ajuste_salida,
            cantidad=cant,
            motivo=f"Traspaso a camioneta de {nombre_tec}{sufijo_motivo}",
            usuario=current_user,
        )
        res_st = await db.execute(
            select(StockTecnico)
            .where(StockTecnico.tecnico_id == data.tecnico_id, StockTecnico.producto_id == prod_id)
            .with_for_update()
        )
        st = res_st.scalar_one_or_none()
        if st:
            st.cantidad = Decimal(st.cantidad) + cant
        else:
            db.add(StockTecnico(tecnico_id=data.tecnico_id, producto_id=prod_id, cantidad=cant))
        await db.flush()
        resumen_log.append({"producto_id": prod_id, "cantidad": float(cant), "movimiento_id": mov.id})

    db.add(LogAuditoria(
        usuario_id=current_user.id,
        accion="TRASPASO_STOCK_TECNICO",
        modulo="INVENTARIO",
        referencia_tabla="stock_tecnicos",
        referencia_id=data.tecnico_id,
        datos_nuevos={
            "tecnico_id": data.tecnico_id,
            "tecnico_nombre": nombre_tec,
            "motivo": motivo_limpio or None,
            "detalles": resumen_log,
        },
    ))
    await db.commit()
    return await _obtener_stock_tecnico_actual(db, tecnico_id=data.tecnico_id, incluir_ceros=False)


@router.post("/stock-tecnicos/devolver", response_model=List[StockTecnicoItemRead])
async def devolver_stock_de_tecnico(
    data: DevolucionTecnicoRequest,
    current_user: CurrentAdmin,
    db: AsyncSession = Depends(get_db),
) -> List[StockTecnicoItemRead]:
    tecnico = await db.get(Usuario, data.tecnico_id)
    if not tecnico:
        raise HTTPException(status_code=404, detail="Técnico no encontrado.")

    nombre_tec = f"{tecnico.nombre} {tecnico.apellido}".strip() or tecnico.nombre_usuario
    motivo_limpio = (data.motivo or "").strip()
    sufijo_motivo = f" ({motivo_limpio})" if motivo_limpio else ""
    resumen_log = []

    for prod_id, cant in _agrupar_cantidades_por_producto(data.detalles):
        res_prod = await db.execute(select(Producto).where(Producto.id == prod_id).with_for_update())
        prod = res_prod.scalar_one_or_none()
        if not prod:
            raise HTTPException(status_code=404, detail=f"Producto con ID {prod_id} no encontrado en catálogo.")

        res_st = await db.execute(
            select(StockTecnico)
            .where(StockTecnico.tecnico_id == data.tecnico_id, StockTecnico.producto_id == prod_id)
            .with_for_update()
        )
        st = res_st.scalar_one_or_none()
        disp = Decimal(st.cantidad) if st else Decimal("0")
        if disp < cant:
            raise HTTPException(
                status_code=400,
                detail=f"El técnico solo tiene {disp} disponible de '{prod.nombre}' en camioneta.",
            )

        st.cantidad = disp - cant
        mov = await registrar_movimiento_almacen(
            db=db,
            producto_id=prod_id,
            tipo=TipoMovEnum.devolucion,
            cantidad=cant,
            motivo=f"Devolución desde camioneta de {nombre_tec}{sufijo_motivo}",
            usuario=current_user,
        )
        resumen_log.append({"producto_id": prod_id, "cantidad": float(cant), "movimiento_id": mov.id})

    db.add(LogAuditoria(
        usuario_id=current_user.id,
        accion="DEVOLUCION_STOCK_TECNICO",
        modulo="INVENTARIO",
        referencia_tabla="stock_tecnicos",
        referencia_id=data.tecnico_id,
        datos_nuevos={
            "tecnico_id": data.tecnico_id,
            "tecnico_nombre": nombre_tec,
            "motivo": motivo_limpio or None,
            "detalles": resumen_log,
        },
    ))
    await db.commit()
    return await _obtener_stock_tecnico_actual(db, tecnico_id=data.tecnico_id, incluir_ceros=False)
