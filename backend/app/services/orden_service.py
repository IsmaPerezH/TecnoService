"""Gestiona órdenes de instalación, consumo de material y activación del cliente."""

import asyncio
import logging
from datetime import date, timedelta
from decimal import Decimal
import re
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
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
from app.services.facturacion import (
    establecer_contexto_historial_cliente,
    fin_mes_gratis,
    generar_folio_secuencial,
    normalizar_dias_semana,
)

logger = logging.getLogger(__name__)


def normalizar_mac(mac: str | None) -> str | None:
    """Da formato estándar separado por dos puntos a una dirección MAC."""
    if not mac:
        return None
    limpia = re.sub(r"[^a-fA-F0-9]", "", mac.strip())
    if len(limpia) == 12:
        return ":".join(limpia[i : i + 2] for i in range(0, 12, 2)).lower()
    return mac.strip() or None


async def generar_folio_orden(db: AsyncSession) -> str:
    """Genera el siguiente folio anual consecutivo para órdenes de servicio."""
    return await generar_folio_secuencial(db, OrdenServicio, "ORD", 202603)


async def _prebloquear_productos_ordenados(
    db: AsyncSession, producto_ids: list[int]
) -> dict[int, Producto]:
    """Bloquea los productos en orden de ID para evitar choques entre instalaciones simultáneas."""
    ids_unicos = sorted({int(pid) for pid in producto_ids if pid})
    if not ids_unicos:
        return {}
    res = await db.execute(
        select(Producto)
        .where(Producto.id.in_(ids_unicos))
        .order_by(Producto.id.asc())
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return {p.id: p for p in res.scalars().all()}


async def _cargar_vales_tecnico(
    db: AsyncSession, tecnico_id: int | None
) -> list[ValeSalidaCampo]:
    """Obtiene los vales de salida pendientes del técnico para descontar material usado."""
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
    db: AsyncSession, tecnico_id: int | None, producto_ids: list[int] | None = None
) -> dict[int, StockTecnico]:
    """Obtiene las existencias disponibles en la camioneta del técnico en orden fijo por producto."""
    if not tecnico_id:
        return {}
    consulta = select(StockTecnico).where(
        StockTecnico.tecnico_id == tecnico_id,
        StockTecnico.cantidad > 0,
    )
    if producto_ids is not None:
        ids_unicos = sorted({int(pid) for pid in producto_ids if pid})
        if not ids_unicos:
            return {}
        consulta = consulta.where(StockTecnico.producto_id.in_(ids_unicos))
    res = await db.execute(
        consulta.order_by(StockTecnico.producto_id.asc()).with_for_update()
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
    """Descuenta el material de camioneta, vales o bodega y registra el equipo instalado."""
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
    costo_u = Decimal(str(producto.precio_costo or 0))

    if origen_material != "bodega":
        if st_cam and disp_cam > 0 and restante > 0:
            tomar_cam = min(disp_cam, restante)
            nuevo_cam = disp_cam - tomar_cam
            st_cam.cantidad = nuevo_cam
            restante -= tomar_cam
            fuentes.append("Camioneta")
            db.add(MovimientoInventario(
                producto_id=producto.id,
                tipo=TipoMovEnum.salida_instalacion,
                ubicacion="camioneta",
                tecnico_id=orden.tecnico_id,
                cantidad=tomar_cam,
                stock_antes=disp_cam,
                stock_despues=nuevo_cam,
                costo_unitario=costo_u,
                motivo=f"Instalación en domicilio de cliente ID {cliente_id} ({orden.folio}) [Camioneta]",
                orden_servicio_id=orden.id,
                detalle_orden_id=detalle.id,
                usuario_id=usuario_id,
            ))

        folios_usados: list[str] = []
        vale_ids_usados: list[int] = []
        tomado_vales = Decimal("0.00")
        for vale, d_vale, disp in candidatos_vale:
            if restante <= 0:
                break
            tomar = min(disp, restante)
            d_vale.cantidad_utilizada = Decimal(d_vale.cantidad_utilizada) + tomar
            restante -= tomar
            tomado_vales += tomar
            if vale.folio not in folios_usados:
                folios_usados.append(vale.folio)
                vale_ids_usados.append(vale.id)
        if folios_usados and tomado_vales > 0:
            etiqueta_kit = f"Kit {', '.join(folios_usados)}"
            fuentes.append(etiqueta_kit)
            db.add(MovimientoInventario(
                producto_id=producto.id,
                tipo=TipoMovEnum.salida_instalacion,
                ubicacion="vale_campo",
                tecnico_id=orden.tecnico_id,
                vale_id=vale_ids_usados[0] if len(vale_ids_usados) == 1 else None,
                cantidad=tomado_vales,
                costo_unitario=costo_u,
                motivo=f"Instalación en domicilio de cliente ID {cliente_id} ({orden.folio}) [{etiqueta_kit}]",
                orden_servicio_id=orden.id,
                detalle_orden_id=detalle.id,
                usuario_id=usuario_id,
            ))

    if restante > 0:
        nuevo_bodega = stock_bodega - restante
        producto.stock_actual = nuevo_bodega
        fuentes.append("Bodega directa" if origen_material == "bodega" else "Bodega")

        sufijo = f" [{' + '.join(fuentes)}]" if fuentes else ""
        motivo = f"Instalación en domicilio de cliente ID {cliente_id} ({orden.folio}){sufijo}"

        db.add(MovimientoInventario(
            producto_id=producto.id,
            tipo=TipoMovEnum.salida_instalacion,
            ubicacion="bodega",
            cantidad=restante,
            stock_antes=stock_bodega,
            stock_despues=nuevo_bodega,
            costo_unitario=costo_u,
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
    """Crea una orden de servicio, descuenta sus materiales y registra los equipos entregados."""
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

    # Pre-bloquear productos en orden ascendente antes de StockTecnico y DetalleOrdenServicio
    # para prevenir deadlocks AB-BA y escalados FOR KEY SHARE -> FOR UPDATE.
    ids_productos_orden = [p.producto_id for p in data.detalles if p.producto_id]
    productos_lock_map = await _prebloquear_productos_ordenados(db, ids_productos_orden)
    vales_activos = await _cargar_vales_tecnico(db, data.tecnico_id) if data.origen_material != "bodega" else []
    stock_tecnico_map = (
        await _cargar_stock_tecnico(db, data.tecnico_id, ids_productos_orden)
        if data.origen_material != "bodega"
        else {}
    )

    for partida in data.detalles:
        subtotal_item = Decimal(partida.cantidad) * Decimal(partida.precio_unitario)
        prod_snap = productos_lock_map.get(partida.producto_id) if partida.producto_id else None
        costo_snap = Decimal(str(prod_snap.precio_costo or 0)) if prod_snap else Decimal("0.00")
        detalle = DetalleOrdenServicio(
            orden_servicio_id=orden.id,
            producto_id=partida.producto_id,
            descripcion=partida.descripcion,
            cantidad=partida.cantidad,
            precio_unitario=partida.precio_unitario,
            costo_unitario_snapshot=costo_snap,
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
    if router_nombre_modelo:
        cliente.router_modelo = router_nombre_modelo[:100]

    for campo in (
        "antena_ip",
        "antena_user",
        "antena_pass",
        "router_user_custom",
        "router_pass_custom",
        "wifi_ssid",
        "wifi_password",
    ):
        val = getattr(data, campo, None)
        if val and val.strip():
            setattr(cliente, campo, val.strip())

    if data.latitud is not None and data.longitud is not None:
        cliente.latitud = data.latitud
        cliente.longitud = data.longitud


async def ejecutar_aprovisionamiento_pos_instalacion(
    db: AsyncSession,
    accion_mk: dict | None,
) -> None:
    """Ejecuta el alta de cola/PPPoE y amarre ARP en MikroTik fuera de los bloqueos FOR UPDATE."""
    if not accion_mk or not accion_mk.get("plan_id"):
        return

    cliente_id = accion_mk["cliente_id"]
    try:
        cliente = await db.get(Cliente, cliente_id)
        plan_obj = await db.get(Plan, accion_mk["plan_id"])
        if not cliente or not plan_obj:
            return

        _, router_dto = await aprovisionar_servicio_mikrotik(
            cliente,
            db,
            plan_obj,
            suspender_si_fuera_horario=True,
        )
        antena_mac_norm = accion_mk.get("antena_mac")
        router_mac_norm = accion_mk.get("router_mac")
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
                logger.warning("No se pudo fijar ARP para %s: %s", cliente.ip_asignada, arp_err)
    except Exception as e:
        logger.warning("No se pudo aprovisionar el cliente %s durante la instalación: %s", cliente_id, e)


async def procesar_instalacion_wizard(
    db: AsyncSession,
    data: InstalacionWizardCreate,
    usuario: Usuario,
    ejecutar_mikrotik: bool = True,
) -> OrdenServicio:
    """Completa una instalación nueva: descuenta material, actualiza la ficha y activa el servicio."""
    res_cli = await db.execute(select(Cliente).where(Cliente.id == data.cliente_id).with_for_update())
    cliente = res_cli.scalar_one_or_none()
    if not cliente:
        raise HTTPException(status_code=404, detail=f"Cliente con ID {data.cliente_id} no encontrado.")
    if data.origen_material == "camioneta" and not data.tecnico_id:
        raise HTTPException(status_code=400, detail="Selecciona un técnico para descontar material de su camioneta.")

    es_sin_stock = data.origen_material == "sin_stock"
    folio = await generar_folio_orden(db)
    partidas = []

    async def _agregar_equipo(
        prod_id: int | None, modelo_manual: str | None, etiqueta: str, serie: str | None, mac: str | None
    ) -> str | None:
        nombre, pid, costo_snap = None, None, Decimal("0.00")
        if prod_id:
            prod = await db.get(Producto, prod_id)
            if prod:
                nombre, pid = f"{prod.nombre} {prod.modelo or ''}".strip(), prod.id
                costo_snap = Decimal(str(prod.precio_costo or 0))
        elif modelo_manual and modelo_manual.strip():
            nombre = modelo_manual.strip()
        if nombre:
            partidas.append({
                "producto_id": pid,
                "descripcion": f"{etiqueta}: {nombre}",
                "cantidad": Decimal("1.00"),
                "precio_unitario": Decimal("0.00"),
                "costo_unitario_snapshot": costo_snap,
                "numero_serie": serie.strip() if serie else None,
                "mac_address": normalizar_mac(mac),
                "es_equipo": True,
            })
        return nombre

    antena_nombre_modelo = await _agregar_equipo(
        data.antena_producto_id, data.antena_modelo_manual, "Antena CPE", data.antena_serie, data.antena_mac
    )
    router_nombre_modelo = await _agregar_equipo(
        data.router_producto_id, data.router_modelo_manual, "Router WiFi", data.router_serie, data.router_mac
    )

    if not es_sin_stock:
        for pid, cant_raw, desc in (
            (data.cable_producto_id, data.cable_metros, f"Cable UTP ({data.cable_metros} metros)"),
            (data.conectores_producto_id, data.conectores_cant, f"Conectores RJ45 ({data.conectores_cant} piezas)"),
        ):
            prod_insumo = await db.get(Producto, pid) if (pid and cant_raw and cant_raw > 0) else None
            if prod_insumo:
                partidas.append({
                    "producto_id": pid,
                    "descripcion": desc,
                    "cantidad": Decimal(cant_raw),
                    "precio_unitario": Decimal("0.00"),
                    "costo_unitario_snapshot": Decimal(str(prod_insumo.precio_costo or 0)),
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

    ids_productos_inst = [item["producto_id"] for item in partidas if item.get("producto_id")]
    if not es_sin_stock:
        await _prebloquear_productos_ordenados(db, ids_productos_inst)
    vales_activos = (
        await _cargar_vales_tecnico(db, data.tecnico_id)
        if data.origen_material not in ("bodega", "sin_stock")
        else []
    )
    stock_tecnico_map = (
        await _cargar_stock_tecnico(db, data.tecnico_id, ids_productos_inst)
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
            costo_unitario_snapshot=item.get("costo_unitario_snapshot", Decimal("0.00")),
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

    await establecer_contexto_historial_cliente(
        db,
        origen="instalacion",
        usuario_id=usuario.id,
        motivo=f"Orden de instalación {orden.folio}",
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

    dias_norm = normalizar_dias_semana(cliente.dias_semana)
    cliente.fuera_de_horario = bool(
        dias_norm and hoy_inst.isoweekday() not in dias_norm
    )

    await db.flush()

    accion_mikrotik = None
    if cliente.plan_id:
        accion_mikrotik = {
            "cliente_id": cliente.id,
            "plan_id": cliente.plan_id,
            "antena_mac": normalizar_mac(data.antena_mac),
            "router_mac": normalizar_mac(data.router_mac),
        }
        if ejecutar_mikrotik:
            await ejecutar_aprovisionamiento_pos_instalacion(db, accion_mikrotik)

    await db.refresh(orden)
    setattr(orden, "_accion_mikrotik_pendiente", accion_mikrotik)
    return orden
