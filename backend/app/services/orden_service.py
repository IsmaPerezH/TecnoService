import asyncio
from datetime import date, timedelta
from decimal import Decimal
import re
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, text
from sqlalchemy.orm import selectinload
from fastapi import HTTPException, status
from app.models.ordenes import (
    OrdenServicio, DetalleOrdenServicio, EquipoCliente,
    TipoOrdenEnum, EstadoOrdenEnum, EstadoEquipoEnum,
)
from app.models.clientes import Cliente, EstadoClienteEnum, Plan
from app.models.inventario import (
    Producto, MovimientoInventario, TipoMovEnum,
    ValeSalidaCampo, DetalleValeSalida, EstadoValeEnum, StockTecnico,
)
from app.models.usuarios import Usuario
from app.schemas.ordenes import OrdenServicioCreate, InstalacionWizardCreate
from app.core.crypto import encrypt_secret, is_encrypted
from app.services import mikrotik_service
from app.services.router_resolver import aprovisionar_servicio_mikrotik
from app.services.facturacion import fin_mes_gratis


def normalizar_mac(mac: str | None) -> str | None:
    if not mac:
        return None
    limpia = re.sub(r"[^a-fA-F0-9]", "", mac.strip())
    if len(limpia) == 12:
        return ":".join(limpia[i : i + 2] for i in range(0, 12, 2)).lower()
    return mac.strip() or None


async def generar_folio_orden(db: AsyncSession) -> str:
    anio = date.today().year
    prefijo = f"ORD-{anio}-"

    await db.execute(text("SELECT pg_advisory_xact_lock(202603)"))

    res = await db.execute(
        select(OrdenServicio.folio)
        .where(OrdenServicio.folio.like(f"{prefijo}%"))
        .order_by(OrdenServicio.id.desc())
        .limit(1)
    )
    ultimo = res.scalar_one_or_none()
    siguiente = 1
    if ultimo:
        try:
            siguiente = int(ultimo.split("-")[-1]) + 1
        except ValueError:
            res_cnt = await db.execute(
                select(func.count(OrdenServicio.id)).where(OrdenServicio.folio.like(f"{prefijo}%"))
            )
            siguiente = (res_cnt.scalar() or 0) + 1
    return f"{prefijo}{siguiente:05d}"


async def _cargar_vales_tecnico(
    db: AsyncSession, tecnico_id: int | None
) -> list[ValeSalidaCampo]:
    if not tecnico_id:
        return []
    res = await db.execute(
        select(ValeSalidaCampo)
        .options(selectinload(ValeSalidaCampo.detalles))
        .where(
            ValeSalidaCampo.tecnico_id == tecnico_id,
            ValeSalidaCampo.estado == EstadoValeEnum.pendiente.value,
        )
        .order_by(ValeSalidaCampo.id.asc())
        .with_for_update()
    )
    return list(res.scalars().all())


async def _cargar_stock_tecnico(
    db: AsyncSession, tecnico_id: int | None
) -> dict[int, StockTecnico]:
    if not tecnico_id:
        return {}
    res = await db.execute(
        select(StockTecnico)
        .where(
            StockTecnico.tecnico_id == tecnico_id,
            StockTecnico.cantidad > 0,
        )
        .with_for_update()
    )
    return {st.producto_id: st for st in res.scalars().all()}


async def _descontar_material_orden(
    db: AsyncSession,
    orden: OrdenServicio,
    detalle: DetalleOrdenServicio,
    cliente_id: int,
    producto_id: int,
    cantidad: Decimal,
    numero_serie: str | None,
    mac_address: str | None,
    usuario_id: int,
    vales_activos: list[ValeSalidaCampo],
    stock_tecnico_map: dict[int, StockTecnico] | None = None,
    origen_material: str = "auto",
    exigir_serie: bool = False,
    registrar_equipo: bool = False,
) -> None:
    res_prod = await db.execute(select(Producto).where(Producto.id == producto_id).with_for_update())
    producto = res_prod.scalar_one_or_none()
    if not producto:
        raise HTTPException(status_code=400, detail=f"Producto ID {producto_id} no existe.")

    cant_req = Decimal(cantidad)
    stock_bodega = Decimal(producto.stock_actual)
    st_cam = (stock_tecnico_map or {}).get(producto.id)
    disp_cam = Decimal(st_cam.cantidad) if st_cam and Decimal(st_cam.cantidad) > 0 else Decimal("0")

    candidatos_vale: list[tuple[ValeSalidaCampo, DetalleValeSalida, Decimal]] = []
    if origen_material != "bodega":
        for vale in vales_activos:
            for d in (vale.detalles or []):
                if d.producto_id == producto.id:
                    disp = max(
                        Decimal("0"),
                        Decimal(d.cantidad_entregada) - Decimal(d.cantidad_utilizada),
                    )
                    if disp > 0:
                        candidatos_vale.append((vale, d, disp))

    disp_vales_total = sum((disp for _, _, disp in candidatos_vale), Decimal("0"))
    disp_total_tecnico = disp_cam + disp_vales_total

    if origen_material == "bodega":
        if stock_bodega < cant_req:
            raise HTTPException(
                status_code=400,
                detail=f"Stock insuficiente en bodega para '{producto.nombre}'. En bodega: {stock_bodega}, requerido: {cant_req}.",
            )
    elif origen_material == "camioneta":
        if disp_total_tecnico < cant_req:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Stock insuficiente en camioneta del técnico para '{producto.nombre}'. "
                    f"En camioneta: {disp_total_tecnico}, requerido: {cant_req}."
                ),
            )
    elif disp_total_tecnico + stock_bodega < cant_req:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Stock insuficiente para '{producto.nombre}'. "
                f"En camioneta: {disp_total_tecnico}, en bodega: {stock_bodega}, requerido: {cant_req}."
            ),
        )

    if exigir_serie and producto.es_serializable and not numero_serie:
        raise HTTPException(
            status_code=400,
            detail=f"El equipo '{producto.nombre}' es serializable; se requiere el numero de serie.",
        )

    if (exigir_serie and producto.es_serializable) or (registrar_equipo and (numero_serie or mac_address)):
        db.add(EquipoCliente(
            cliente_id=cliente_id,
            producto_id=producto.id,
            detalle_orden_id=detalle.id,
            numero_serie=numero_serie,
            mac_address=mac_address,
            estado=EstadoEquipoEnum.instalado,
            fecha_instalacion=date.today(),
            notas=f"Instalado en orden {orden.folio}",
        ))

    restante = cant_req
    fuentes: list[str] = []

    if origen_material != "bodega":
        if st_cam and disp_cam > 0 and restante > 0:
            tomar_cam = min(disp_cam, restante)
            st_cam.cantidad = Decimal(st_cam.cantidad) - tomar_cam
            restante -= tomar_cam
            fuentes.append("Camioneta")

        folios_usados: list[str] = []
        for vale, d_vale, disp in candidatos_vale:
            if restante <= 0:
                break
            tomar = min(disp, restante)
            d_vale.cantidad_utilizada = Decimal(d_vale.cantidad_utilizada) + tomar
            restante -= tomar
            if vale.folio not in folios_usados:
                folios_usados.append(vale.folio)
        if folios_usados:
            fuentes.append(f"Kit {', '.join(folios_usados)}")

    if restante > 0:
        producto.stock_actual -= restante
        fuentes.append("Bodega directa" if origen_material == "bodega" else "Bodega")

        sufijo = f" [{' + '.join(fuentes)}]" if fuentes else ""
        motivo = f"Instalación en domicilio de cliente ID {cliente_id} ({orden.folio}){sufijo}"

        db.add(MovimientoInventario(
            producto_id=producto.id,
            tipo=TipoMovEnum.salida_instalacion,
            cantidad=restante,
            motivo=motivo,
            orden_servicio_id=orden.id,
            detalle_orden_id=detalle.id,
            usuario_id=usuario_id,
        ))


async def crear_orden_servicio_transaccional(
    db: AsyncSession,
    data: OrdenServicioCreate,
    usuario: Usuario,
) -> OrdenServicio:
    cliente = await db.get(Cliente, data.cliente_id)
    if not cliente:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Cliente con ID {data.cliente_id} no encontrado.")
    if data.origen_material == "camioneta" and not data.tecnico_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Selecciona un técnico para descontar material de su camioneta.")

    folio = await generar_folio_orden(db)
    subtotal_mat = sum(Decimal(d.cantidad) * Decimal(d.precio_unitario) for d in data.detalles)
    costo_total = Decimal(data.costo_mano_obra) + subtotal_mat

    orden = OrdenServicio(
        folio=folio,
        cliente_id=data.cliente_id,
        tipo=data.tipo,
        concepto=data.concepto,
        observaciones=data.observaciones,
        costo_mano_obra=data.costo_mano_obra,
        costo_total=costo_total,
        meses_incluidos=data.meses_incluidos,
        estado=EstadoOrdenEnum.completada,
        fecha_orden=date.today(),
        fecha_programada=data.fecha_programada,
        fecha_entrega=date.today(),
        tecnico_id=data.tecnico_id,
        registrado_por_usuario_id=usuario.id,
        nombre_firma_cliente=data.nombre_firma_cliente,
    )
    db.add(orden)
    await db.flush()
    await db.refresh(orden)

    vales_activos = await _cargar_vales_tecnico(db, data.tecnico_id) if data.origen_material != "bodega" else []
    stock_tecnico_map = await _cargar_stock_tecnico(db, data.tecnico_id) if data.origen_material != "bodega" else {}

    for partida in data.detalles:
        subtotal_item = Decimal(partida.cantidad) * Decimal(partida.precio_unitario)
        detalle = DetalleOrdenServicio(
            orden_servicio_id=orden.id,
            producto_id=partida.producto_id,
            descripcion=partida.descripcion,
            cantidad=partida.cantidad,
            precio_unitario=partida.precio_unitario,
            subtotal=subtotal_item,
            numero_serie=partida.numero_serie,
            notas=partida.notas,
        )
        db.add(detalle)
        await db.flush()
        await db.refresh(detalle)

        if partida.producto_id:
            await _descontar_material_orden(
                db=db,
                orden=orden,
                detalle=detalle,
                cliente_id=cliente.id,
                producto_id=partida.producto_id,
                cantidad=Decimal(partida.cantidad),
                numero_serie=partida.numero_serie,
                mac_address=partida.mac_address,
                usuario_id=usuario.id,
                vales_activos=vales_activos,
                stock_tecnico_map=stock_tecnico_map,
                origen_material=data.origen_material,
                exigir_serie=True,
            )

    await db.flush()
    await db.refresh(orden)
    return orden


def _sincronizar_ficha_cliente_instalacion(
    cliente: Cliente,
    data: InstalacionWizardCreate,
    antena_nombre_modelo: str | None,
    router_nombre_modelo: str | None,
) -> None:
    """Sincroniza en la ficha del cliente los equipos, credenciales y GPS capturados en la instalación."""
    if antena_nombre_modelo:
        cliente.antena_modelo = antena_nombre_modelo[:100]
    antena_mac_norm = normalizar_mac(data.antena_mac)
    if antena_mac_norm:
        cliente.antena_mac = antena_mac_norm
    if data.antena_ip and data.antena_ip.strip():
        cliente.antena_ip = data.antena_ip.strip()
    if data.antena_user and data.antena_user.strip():
        cliente.antena_user = data.antena_user.strip()
    if data.antena_pass and data.antena_pass.strip():
        cliente.antena_pass = data.antena_pass.strip()

    if router_nombre_modelo:
        cliente.router_modelo = router_nombre_modelo[:100]
    if data.router_user_custom and data.router_user_custom.strip():
        cliente.router_user_custom = data.router_user_custom.strip()
    if data.router_pass_custom and data.router_pass_custom.strip():
        cliente.router_pass_custom = data.router_pass_custom.strip()

    if data.wifi_ssid and data.wifi_ssid.strip():
        cliente.wifi_ssid = data.wifi_ssid.strip()
    if data.wifi_password and data.wifi_password.strip():
        cliente.wifi_password = data.wifi_password.strip()

    if data.latitud is not None and data.longitud is not None:
        cliente.latitud = data.latitud
        cliente.longitud = data.longitud


async def procesar_instalacion_wizard(
    db: AsyncSession,
    data: InstalacionWizardCreate,
    usuario: Usuario,
) -> OrdenServicio:
    cliente = await db.get(Cliente, data.cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail=f"Cliente con ID {data.cliente_id} no encontrado.")
    if data.origen_material == "camioneta" and not data.tecnico_id:
        raise HTTPException(status_code=400, detail="Selecciona un técnico para descontar material de su camioneta.")

    es_sin_stock = data.origen_material == "sin_stock"
    folio = await generar_folio_orden(db)
    partidas = []
    antena_nombre_modelo: str | None = None
    router_nombre_modelo: str | None = None

    if data.antena_producto_id:
        prod = await db.get(Producto, data.antena_producto_id)
        if prod:
            antena_nombre_modelo = f"{prod.nombre} {prod.modelo or ''}".strip()
            partidas.append({
                "producto_id": prod.id,
                "descripcion": f"Antena CPE: {antena_nombre_modelo}",
                "cantidad": Decimal("1.00"),
                "precio_unitario": Decimal("0.00"),
                "numero_serie": data.antena_serie.strip() if data.antena_serie else None,
                "mac_address": normalizar_mac(data.antena_mac),
                "es_equipo": True,
            })
    elif data.antena_modelo_manual and data.antena_modelo_manual.strip():
        antena_nombre_modelo = data.antena_modelo_manual.strip()
        partidas.append({
            "producto_id": None,
            "descripcion": f"Antena CPE: {antena_nombre_modelo}",
            "cantidad": Decimal("1.00"),
            "precio_unitario": Decimal("0.00"),
            "numero_serie": data.antena_serie.strip() if data.antena_serie else None,
            "mac_address": normalizar_mac(data.antena_mac),
            "es_equipo": True,
        })

    if data.router_producto_id:
        prod = await db.get(Producto, data.router_producto_id)
        if prod:
            router_nombre_modelo = f"{prod.nombre} {prod.modelo or ''}".strip()
            partidas.append({
                "producto_id": prod.id,
                "descripcion": f"Router WiFi: {router_nombre_modelo}",
                "cantidad": Decimal("1.00"),
                "precio_unitario": Decimal("0.00"),
                "numero_serie": data.router_serie.strip() if data.router_serie else None,
                "mac_address": normalizar_mac(data.router_mac),
                "es_equipo": True,
            })
    elif data.router_modelo_manual and data.router_modelo_manual.strip():
        router_nombre_modelo = data.router_modelo_manual.strip()
        partidas.append({
            "producto_id": None,
            "descripcion": f"Router WiFi: {router_nombre_modelo}",
            "cantidad": Decimal("1.00"),
            "precio_unitario": Decimal("0.00"),
            "numero_serie": data.router_serie.strip() if data.router_serie else None,
            "mac_address": normalizar_mac(data.router_mac),
            "es_equipo": True,
        })

    if not es_sin_stock and data.cable_producto_id and data.cable_metros and data.cable_metros > 0:
        prod = await db.get(Producto, data.cable_producto_id)
        if prod:
            partidas.append({
                "producto_id": prod.id,
                "descripcion": f"Cable UTP ({data.cable_metros} metros)",
                "cantidad": Decimal(data.cable_metros),
                "precio_unitario": Decimal("0.00"),
                "numero_serie": None,
                "mac_address": None,
                "es_equipo": False,
            })

    if not es_sin_stock and data.conectores_producto_id and data.conectores_cant and data.conectores_cant > 0:
        prod = await db.get(Producto, data.conectores_producto_id)
        if prod:
            partidas.append({
                "producto_id": prod.id,
                "descripcion": f"Conectores RJ45 ({data.conectores_cant} piezas)",
                "cantidad": Decimal(data.conectores_cant),
                "precio_unitario": Decimal("0.00"),
                "numero_serie": None,
                "mac_address": None,
                "es_equipo": False,
            })

    concepto_orden = data.concepto or "Instalación de Servicio de Internet Nuevo"
    if es_sin_stock and concepto_orden == "Instalación de Servicio de Internet Nuevo":
        concepto_orden = "Registro de Instalación Previa / Migración"

    costo_mano_obra = Decimal(data.costo_mano_obra or 0)
    orden = OrdenServicio(
        folio=folio,
        cliente_id=cliente.id,
        tipo=TipoOrdenEnum.instalacion,
        concepto=concepto_orden,
        observaciones=data.observaciones,
        costo_mano_obra=costo_mano_obra,
        costo_total=costo_mano_obra,
        estado=EstadoOrdenEnum.completada,
        fecha_orden=date.today(),
        fecha_programada=data.fecha_programada or date.today(),
        fecha_entrega=date.today(),
        tecnico_id=data.tecnico_id,
        registrado_por_usuario_id=usuario.id,
    )
    db.add(orden)
    await db.flush()
    await db.refresh(orden)

    vales_activos = (
        await _cargar_vales_tecnico(db, data.tecnico_id)
        if data.origen_material not in ("bodega", "sin_stock")
        else []
    )
    stock_tecnico_map = (
        await _cargar_stock_tecnico(db, data.tecnico_id)
        if data.origen_material not in ("bodega", "sin_stock")
        else {}
    )

    for item in partidas:
        cant = item["cantidad"]
        detalle = DetalleOrdenServicio(
            orden_servicio_id=orden.id,
            producto_id=item["producto_id"],
            descripcion=item["descripcion"],
            cantidad=cant,
            precio_unitario=item["precio_unitario"],
            subtotal=cant * item["precio_unitario"],
            numero_serie=item["numero_serie"],
            notas=f"MAC: {item['mac_address']}" if item["mac_address"] else None,
        )
        db.add(detalle)
        await db.flush()
        await db.refresh(detalle)

        if es_sin_stock:
            if item["producto_id"] and item["es_equipo"] and (item["numero_serie"] or item["mac_address"]):
                db.add(EquipoCliente(
                    cliente_id=cliente.id,
                    producto_id=item["producto_id"],
                    detalle_orden_id=detalle.id,
                    numero_serie=item["numero_serie"],
                    mac_address=item["mac_address"],
                    estado=EstadoEquipoEnum.instalado,
                    fecha_instalacion=cliente.fecha_instalacion or date.today(),
                    notas=f"Registrado en orden {orden.folio}",
                ))
        elif item["producto_id"]:
            await _descontar_material_orden(
                db=db,
                orden=orden,
                detalle=detalle,
                cliente_id=cliente.id,
                producto_id=item["producto_id"],
                cantidad=cant,
                numero_serie=item["numero_serie"],
                mac_address=item["mac_address"],
                usuario_id=usuario.id,
                vales_activos=vales_activos,
                stock_tecnico_map=stock_tecnico_map,
                origen_material=data.origen_material,
                exigir_serie=False,
                registrar_equipo=item["es_equipo"],
            )

    if data.plan_id:
        cliente.plan_id = data.plan_id
    if data.ip_asignada and data.ip_asignada.strip():
        cliente.ip_asignada = data.ip_asignada.strip()
    if data.sector_id:
        cliente.sector_id = data.sector_id
    if data.tipo_conexion:
        cliente.tipo_conexion = data.tipo_conexion
    if data.pppoe_usuario and data.pppoe_usuario.strip():
        cliente.pppoe_usuario = data.pppoe_usuario.strip()
    if data.pppoe_password and data.pppoe_password.strip():
        pwd = data.pppoe_password.strip()
        cliente.pppoe_password = encrypt_secret(pwd) if not is_encrypted(pwd) else pwd

    _sincronizar_ficha_cliente_instalacion(
        cliente=cliente,
        data=data,
        antena_nombre_modelo=antena_nombre_modelo,
        router_nombre_modelo=router_nombre_modelo,
    )

    hoy_inst = date.today()
    es_registro_previo = es_sin_stock and (
        cliente.estado == EstadoClienteEnum.activo or cliente.fecha_vencimiento is not None
    )

    if es_registro_previo:
        cliente.fecha_instalacion = cliente.fecha_instalacion or hoy_inst
        cliente.estado = EstadoClienteEnum.activo
    else:
        prev_inst = cliente.fecha_instalacion
        cliente.fecha_instalacion = hoy_inst
        cliente.estado = EstadoClienteEnum.activo

        modalidad = cliente.modalidad_cobro or ("diario" if cliente.tipo_cliente_id == 2 else "mensual")
        cliente.modalidad_cobro = modalidad

        if modalidad == "mensual":
            cliente.dia_ancla = hoy_inst.day
            cliente.dia_pago = min(hoy_inst.day, 28)
            cliente.mes_gratis = True
            cliente.periodo_gratis_fin = fin_mes_gratis(hoy_inst)
            cliente.fecha_vencimiento = cliente.periodo_gratis_fin
        else:
            cliente.mes_gratis = False
            cliente.periodo_gratis_fin = None
            if cliente.fecha_vencimiento and prev_inst and cliente.fecha_vencimiento >= prev_inst:
                dias_pactados = (cliente.fecha_vencimiento - prev_inst).days
                cliente.fecha_vencimiento = hoy_inst + timedelta(days=dias_pactados)
            elif not cliente.fecha_vencimiento or cliente.fecha_vencimiento < hoy_inst:
                cliente.fecha_vencimiento = hoy_inst

    cliente.fuera_de_horario = bool(
        cliente.dias_semana and hoy_inst.isoweekday() not in cliente.dias_semana
    )

    await db.flush()

    if cliente.plan_id:
        try:
            plan_obj = await db.get(Plan, cliente.plan_id)
            if plan_obj:
                _, router_dto = await aprovisionar_servicio_mikrotik(
                    cliente,
                    db,
                    plan_obj,
                    suspender_si_fuera_horario=True,
                )
                antena_mac_norm = normalizar_mac(data.antena_mac)
                router_mac_norm = normalizar_mac(data.router_mac)
                mac_cpe = antena_mac_norm or router_mac_norm
                ya_amarrado_en_aprov = bool(
                    router_dto and getattr(router_dto, "amarre_arp", False) and antena_mac_norm
                )
                if cliente.ip_asignada and mac_cpe and not ya_amarrado_en_aprov:
                    try:
                        await asyncio.to_thread(
                            mikrotik_service.vincular_arp_mac,
                            ip=str(cliente.ip_asignada),
                            mac=mac_cpe,
                            interfaz=getattr(router_dto, "interfaz_lan", None) if router_dto else None,
                            comentario=f"TSEE Suscriptor #{cliente.id} - {cliente.nombre_completo[:24]}",
                            router=router_dto,
                        )
                    except Exception as arp_err:
                        print(f"[AVISO MIKROTIK ARP] No se pudo fijar ARP para {cliente.ip_asignada}: {arp_err}")
        except Exception as e:
            print(f"[AVISO MIKROTIK] No se pudo aprovisionar el cliente durante la instalación: {e}")

    await db.refresh(orden)
    return orden
