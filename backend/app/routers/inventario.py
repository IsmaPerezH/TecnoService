import base64
import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, func, case, text
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models.inventario import (
    Producto, PrecioProducto, MovimientoInventario, CategoriaProdEnum, UnidadMedEnum, TipoMovEnum,
    ValeSalidaCampo, DetalleValeSalida, EstadoValeEnum, StockTecnico,
)
from app.models.usuarios import Usuario, LogAuditoria
from app.schemas.inventario import (
    ProductoRead, ProductoCreate, ProductoUpdate, MovimientoCreate, MovimientoRead,
    ValeSalidaCreate, ValeSalidaRead, DetalleValeRead, ValeLiquidarRequest,
    StockTecnicoItemRead, TraspasoTecnicoRequest, DevolucionTecnicoRequest,
    AnalizarFotoProductoRequest, AnalizarFotoProductoResponse,
)
from app.core.dependencies import CurrentUser, CurrentAdmin, RolIdEnum
from app.core.ratelimit import rate_limit
from app.services.agente_service import _invocar_gemini
from app.services.inventario_service import registrar_movimiento_almacen
from app.services.pdf_service import generar_html_vale_salida
from app.services.whatsapp_service import obtener_gemini_api_keys

router = APIRouter(prefix="/inventario", tags=["Inventario"])

_VALE_LOAD_OPTIONS = (
    selectinload(ValeSalidaCampo.tecnico),
    selectinload(ValeSalidaCampo.registrado_por),
    selectinload(ValeSalidaCampo.detalles).selectinload(DetalleValeSalida.producto),
)


def _enum_str(val, default: str = "") -> str:
    if val is None:
        return default
    return val.value if hasattr(val, "value") else str(val)


def _nombre_usuario_completo(u: Optional[Usuario], fallback: str) -> str:
    return f"{u.nombre} {u.apellido}".strip() if u else fallback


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
            unidad_medida=_enum_str(d.producto.unidad_medida, "pieza") if d.producto else "pieza",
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
        nombre_tecnico=_nombre_usuario_completo(v.tecnico, f"Técnico #{v.tecnico_id}"),
        registrado_por_usuario_id=v.registrado_por_usuario_id,
        nombre_registrador=_nombre_usuario_completo(v.registrado_por, f"Usuario #{v.registrado_por_usuario_id}"),
        estado=_enum_str(v.estado),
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


@router.post("/analizar-foto", response_model=AnalizarFotoProductoResponse)
async def analizar_foto_producto(
    data: AnalizarFotoProductoRequest,
    current_user: CurrentAdmin,
    _rl: None = Depends(rate_limit(15, 60, "analizar_foto_prod")),
) -> AnalizarFotoProductoResponse:
    if not obtener_gemini_api_keys():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Configura primero una API Key de Gemini en Configuración / Agente para analizar fotos.",
        )

    b64_raw = data.imagen_base64.strip()
    if "," in b64_raw and b64_raw.lower().startswith("data:"):
        b64_raw = b64_raw.split(",", 1)[1].strip()
    try:
        decodificada = base64.b64decode(b64_raw, validate=True)
    except Exception:
        raise HTTPException(status_code=400, detail="La imagen enviada no es un base64 válido.")
    if len(decodificada) > 4 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="La imagen excede el tamaño máximo permitido (4 MB).")

    mime = "image/jpeg" if data.mime_type == "image/jpg" else data.mime_type
    instruccion = (
        "Eres un asistente de captura de inventario para un proveedor de internet (ISP) y tienda de tecnología.\n"
        "Analiza la foto de la caja, etiqueta o producto y devuelve ÚNICAMENTE un objeto JSON válido con estas claves:\n"
        "{\n"
        '  "nombre": "Nombre comercial corto y claro del producto (máx 120 chars)",\n'
        '  "marca": "Marca o fabricante, o null si no se distingue",\n'
        '  "modelo": "Modelo técnico o SKU (ej. LBE-5AC-Gen2, Archer C20, RB750Gr3), o null",\n'
        '  "codigo_barras": "Número de código de barras EAN/UPC/EAN13 visible en la etiqueta, o null",\n'
        '  "categoria": "antena | router | switch | cable | conector | fuente | accesorio | papeleria | computo | otro",\n'
        '  "unidad_medida": "pieza | metro | rollo | caja",\n'
        '  "es_serializable": true o false (true para antenas, routers, switches, equipos de cómputo con número de serie),\n'
        '  "descripcion": "Descripción técnica breve en español (máx 200 chars), o null"\n'
        "}\n"
        "No inventes datos que no sean visibles o deducibles con certeza; usa null cuando no aplique."
    )

    raw = await _invocar_gemini(
        instruccion,
        "Extrae los datos del producto visibles en esta fotografía.",
        temperature=0.1,
        max_tokens=450,
        json_mode=True,
        timeout=18.0,
        imagen_base64=b64_raw,
        mime_type=mime,
    )
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="No se pudo analizar la foto con Gemini. Verifica la conexión o tu API Key.",
        )

    try:
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("JSON no es un objeto")
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="No se pudieron interpretar los datos devueltos al analizar la foto.",
        )

    def _txt(clave: str, max_len: int) -> Optional[str]:
        val = parsed.get(clave)
        if not val:
            return None
        limpio = str(val).strip()
        return limpio[:max_len] if limpio else None

    cat_raw = str(parsed.get("categoria") or "").strip().lower()
    cat_val = next((c for c in CategoriaProdEnum if c.value == cat_raw), None)
    uni_raw = str(parsed.get("unidad_medida") or "").strip().lower()
    uni_val = next((u for u in UnidadMedEnum if u.value == uni_raw), None)
    ser_raw = parsed.get("es_serializable")

    return AnalizarFotoProductoResponse(
        nombre=_txt("nombre", 150),
        marca=_txt("marca", 100),
        modelo=_txt("modelo", 100),
        codigo_barras=_txt("codigo_barras", 100),
        categoria=cat_val,
        unidad_medida=uni_val,
        es_serializable=bool(ser_raw) if isinstance(ser_raw, bool) else None,
        descripcion=_txt("descripcion", 400),
    )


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
    producto = await db.get(Producto, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado.")

    try:
        await db.delete(producto)
        await db.commit()
    except Exception:
        await db.rollback()
        prod_soft = await db.get(Producto, producto_id)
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
    ubicacion: Optional[str] = Query(None, pattern=r"^(bodega|camioneta|vale_campo)$"),
    tecnico_id: Optional[int] = Query(None),
    limite: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> List[MovimientoRead]:
    producto = await db.get(Producto, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado.")

    query = (
        select(MovimientoInventario)
        .options(selectinload(MovimientoInventario.usuario))
        .where(MovimientoInventario.producto_id == producto_id)
        .order_by(MovimientoInventario.id.desc())
    )
    if ubicacion:
        query = query.where(MovimientoInventario.ubicacion == ubicacion)
    if tecnico_id is not None:
        query = query.where(MovimientoInventario.tecnico_id == tecnico_id)

    res = await db.execute(query.limit(limite).offset(offset))
    salida: List[MovimientoRead] = []
    for m in res.scalars().all():
        dto = MovimientoRead.model_validate(m)
        if m.usuario:
            dto.nombre_usuario = m.usuario.nombre_usuario
        salida.append(dto)
    return salida


@router.get("/reconciliacion")
async def reconciliar_kardex_inventario(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    """Audita que el saldo acumulado del Kardex coincida con stock_actual (bodega) y stock_tecnicos (camionetas)."""
    delta_expr = case(
        (
            MovimientoInventario.tipo.in_([
                TipoMovEnum.entrada,
                TipoMovEnum.devolucion,
                TipoMovEnum.ajuste_entrada,
            ]),
            MovimientoInventario.cantidad,
        ),
        else_=-MovimientoInventario.cantidad,
    )
    res_kardex = await db.execute(
        select(
            MovimientoInventario.producto_id,
            MovimientoInventario.ubicacion,
            func.coalesce(func.sum(delta_expr), 0).label("saldo"),
        )
        .where(MovimientoInventario.ubicacion.in_(["bodega", "camioneta"]))
        .group_by(MovimientoInventario.producto_id, MovimientoInventario.ubicacion)
    )
    kardex_map: dict[tuple[int, str], Decimal] = {
        (int(pid), str(ub)): Decimal(str(saldo))
        for pid, ub, saldo in res_kardex.all()
    }

    res_cam = await db.execute(
        select(StockTecnico.producto_id, func.coalesce(func.sum(StockTecnico.cantidad), 0))
        .group_by(StockTecnico.producto_id)
    )
    cam_map = {int(pid): Decimal(str(cant)) for pid, cant in res_cam.all()}

    res_vales = await db.execute(
        select(
            DetalleValeSalida.producto_id,
            func.coalesce(
                func.sum(
                    DetalleValeSalida.cantidad_entregada
                    - DetalleValeSalida.cantidad_utilizada
                    - DetalleValeSalida.cantidad_devuelta
                ),
                0,
            ),
        )
        .join(ValeSalidaCampo, ValeSalidaCampo.id == DetalleValeSalida.vale_id)
        .where(ValeSalidaCampo.estado == EstadoValeEnum.pendiente.value)
        .group_by(DetalleValeSalida.producto_id)
    )
    vales_map = {int(pid): Decimal(str(cant)) for pid, cant in res_vales.all()}

    productos = (await db.execute(select(Producto).order_by(Producto.id))).scalars().all()
    items = []
    todo_cuadrado = True
    for p in productos:
        st_bod = Decimal(str(p.stock_actual or 0))
        kx_bod = kardex_map.get((p.id, "bodega"), Decimal("0.00"))
        diff_bod = st_bod - kx_bod

        st_cam = cam_map.get(p.id, Decimal("0.00"))
        kx_cam = kardex_map.get((p.id, "camioneta"), Decimal("0.00"))
        diff_cam = st_cam - kx_cam

        en_vales = vales_map.get(p.id, Decimal("0.00"))
        costo_u = Decimal(str(p.precio_costo or 0))
        cuadra_item = (diff_bod == Decimal("0.00")) and (diff_cam == Decimal("0.00"))
        if not cuadra_item:
            todo_cuadrado = False

        items.append({
            "producto_id": p.id,
            "nombre": p.nombre,
            "unidad_medida": _enum_str(p.unidad_medida, "pieza"),
            "precio_costo": float(costo_u),
            "stock_bodega": float(st_bod),
            "saldo_kardex_bodega": float(kx_bod),
            "diferencia_bodega": float(diff_bod),
            "stock_camionetas": float(st_cam),
            "saldo_kardex_camionetas": float(kx_cam),
            "diferencia_camionetas": float(diff_cam),
            "stock_vales_pendientes": float(en_vales),
            "existencia_total_empresa": float(st_bod + st_cam + en_vales),
            "valor_total_costo": float(((st_bod + st_cam + en_vales) * costo_u).quantize(Decimal("0.01"))),
            "cuadrado": cuadra_item,
        })

    return {
        "cuadrado": todo_cuadrado,
        "total_productos": len(items),
        "productos_con_desfase": sum(1 for it in items if not it["cuadrado"]),
        "items": items,
    }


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

    now = datetime.now(timezone.utc)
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
            vale_id=vale.id,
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
            raise HTTPException(
                status_code=400,
                detail=f"El detalle_id {item.detalle_id} no pertenece al vale {vale.folio}.",
            )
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
                vale_id=vale.id,
            )

    vale.estado = "liquidado"
    vale.fecha_liquidacion = datetime.now(timezone.utc)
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

    datos = {
        "folio": str(vale.folio),
        "nombre_tecnico": _nombre_usuario_completo(vale.tecnico, f"Técnico #{vale.tecnico_id}"),
        "nombre_registrador": _nombre_usuario_completo(
            vale.registrado_por, f"Usuario #{vale.registrado_por_usuario_id}"
        ),
        "motivo": vale.motivo or "Salida regular a instalaciones",
        "estado": _enum_str(vale.estado).upper(),
        "fecha_salida": vale.fecha_salida.strftime("%d/%m/%Y %H:%M"),
        "detalles": [
            {
                "nombre": d.producto.nombre if d.producto else "Producto",
                "modelo": d.producto.modelo if d.producto and d.producto.modelo else "-",
                "unidad": _enum_str(d.producto.unidad_medida, "pieza") if d.producto else "pieza",
                "cantidad": f"{Decimal(d.cantidad_entregada).normalize():f}",
            }
            for d in (vale.detalles or [])
        ],
    }
    return HTMLResponse(content=generar_html_vale_salida(datos))


def _mapear_stock_tecnico_read(st: StockTecnico) -> StockTecnicoItemRead:
    prod = st.producto
    precio_costo = Decimal(prod.precio_costo) if prod and prod.precio_costo is not None else Decimal("0")
    cant = Decimal(st.cantidad)
    return StockTecnicoItemRead(
        id=st.id,
        tecnico_id=st.tecnico_id,
        nombre_tecnico=_nombre_usuario_completo(st.tecnico, f"Técnico #{st.tecnico_id}"),
        producto_id=st.producto_id,
        nombre_producto=prod.nombre if prod else f"Producto #{st.producto_id}",
        modelo_producto=prod.modelo if prod else None,
        categoria=_enum_str(prod.categoria, "otro") if prod else "otro",
        unidad_medida=_enum_str(prod.unidad_medida, "pieza") if prod else "pieza",
        cantidad=cant,
        precio_costo=precio_costo,
        valor_estimado=(cant * precio_costo).quantize(Decimal("0.01")),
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
        disp_previo = Decimal(str(st.cantidad)) if st else Decimal("0.00")
        nuevo_saldo = disp_previo + cant
        if st:
            st.cantidad = nuevo_saldo
        else:
            db.add(StockTecnico(tecnico_id=data.tecnico_id, producto_id=prod_id, cantidad=nuevo_saldo))

        db.add(MovimientoInventario(
            producto_id=prod_id,
            tipo=TipoMovEnum.entrada,
            ubicacion="camioneta",
            tecnico_id=data.tecnico_id,
            cantidad=cant,
            stock_antes=disp_previo,
            stock_despues=nuevo_saldo,
            costo_unitario=mov.costo_unitario,
            motivo=f"Ingreso a camioneta de {nombre_tec} desde bodega{sufijo_motivo}",
            usuario_id=current_user.id,
        ))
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

        nuevo_saldo_cam = disp - cant
        st.cantidad = nuevo_saldo_cam
        db.add(MovimientoInventario(
            producto_id=prod_id,
            tipo=TipoMovEnum.ajuste_salida,
            ubicacion="camioneta",
            tecnico_id=data.tecnico_id,
            cantidad=cant,
            stock_antes=disp,
            stock_despues=nuevo_saldo_cam,
            costo_unitario=Decimal(str(prod.precio_costo or 0)),
            motivo=f"Devolución a bodega desde camioneta de {nombre_tec}{sufijo_motivo}",
            usuario_id=current_user.id,
        ))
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
