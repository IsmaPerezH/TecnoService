"""Lectura en vivo de colas, árboles, firewall, diagnóstico e importación WinBox."""

import asyncio
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.core.dependencies import UsuarioActual, AdminActual, UsuarioCobranza
from app.models.clientes import Cliente, Plan, Sector, EstadoClienteEnum
from app.models.usuarios import LogAuditoria
from app.services import mikrotik_service, monitor_service
from app.services.consumo_service import obtener_historial_consumo, muestrear_cliente_ahora
from app.services.router_resolver import (
    aprovisionar_servicio_mikrotik,
    ejecutar_reactivacion_mikrotik,
    ejecutar_suspension_mikrotik,
    obtener_router_activo_o_primero,
    obtener_router_de_cliente,
    resolver_modo_control,
    detalle_error_router,
)

router = APIRouter(prefix="/mikrotik", tags=["MikroTik RouterOS"])


class QueueConfigRequest(BaseModel):
    """Datos para crear o actualizar una cola simple en el router."""

    nombre_cliente: str = Field(..., min_length=2)
    ip_cliente: str
    bajada_mbps: int = Field(..., gt=0)
    subida_mbps: int = Field(..., gt=0)
    router_id: Optional[int] = None


class AccionIpRequest(BaseModel):
    """Datos para suspender o reactivar una dirección IP en el router."""

    ip: str
    motivo: str = "Gestion manual administrativa"
    router_id: Optional[int] = None


class AddressListAddRequest(BaseModel):
    """Datos para agregar una IP a una lista del firewall MikroTik."""

    ip: str
    lista: str = Field(..., min_length=1)
    comentario: str = ""
    router_id: Optional[int] = None


class AddressListDeleteRequest(BaseModel):
    """Datos para quitar una entrada de una lista del firewall MikroTik."""

    entry_id: Optional[str] = None
    ip: Optional[str] = None
    lista: Optional[str] = None
    router_id: Optional[int] = None


class AmarreMacRequest(BaseModel):
    """Datos para vincular de forma fija una MAC con la IP del cliente."""

    mac: str = Field(..., min_length=11, max_length=20)
    interfaz: Optional[str] = "all"


class TraficoLoteRequest(BaseModel):
    """Lista de IDs de clientes para consultar tráfico en tiempo real."""

    cliente_ids: list[int] = Field(..., min_length=1, max_length=10)


async def _ejecutar_router_opt(router_id: Optional[int], db: AsyncSession, vacio, fn, *args, **kwargs):
    """Ejecuta una consulta en el router o devuelve un valor vacío si no hay router configurado."""
    router_dto = await obtener_router_activo_o_primero(router_id, db)
    if not router_dto:
        return vacio
    try:
        return await asyncio.to_thread(fn, *args, router=router_dto, **kwargs)
    except Exception as e:
        raise HTTPException(status_code=503, detail=detalle_error_router(e))


async def _ejecutar_router_req(router_id: Optional[int], db: AsyncSession, fn, *args, **kwargs):
    """Ejecuta una operación en el router exigiendo que exista un router activo."""
    router_dto = await obtener_router_activo_o_primero(router_id, db)
    if not router_dto:
        raise HTTPException(status_code=400, detail="No hay ningún router MikroTik registrado en el sistema.")
    try:
        return await asyncio.to_thread(fn, *args, router=router_dto, **kwargs)
    except Exception as e:
        raise HTTPException(status_code=503, detail=detalle_error_router(e))


async def _cliente_y_router_req(
    cliente_id: int,
    db: AsyncSession,
    *,
    for_update: bool = False,
    msg_sin_router: str = "No hay ningún router MikroTik activo.",
):
    """Obtiene el cliente y su router asignado, lanzando error si falta alguno."""
    if for_update:
        cliente = (await db.execute(select(Cliente).where(Cliente.id == cliente_id).with_for_update())).scalar_one_or_none()
    else:
        cliente = await db.get(Cliente, cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Suscriptor no encontrado")
    router_dto = await obtener_router_de_cliente(cliente, db)
    if not router_dto:
        raise HTTPException(status_code=400, detail=msg_sin_router)
    return cliente, router_dto


@router.get("/estado")
async def verificar_estado_router(
    usuario_actual: UsuarioActual,
    router_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Consulta si el router MikroTik responde y devuelve sus recursos básicos."""
    router_dto = await obtener_router_activo_o_primero(router_id, db)
    if not router_dto:
        return {"estado": "sin_routers", "host": None, "recursos": {}}
    try:
        recursos = await asyncio.to_thread(mikrotik_service.obtener_recursos_router, router=router_dto, timeout=2.0)
        return {"estado": "conectado", "host": router_dto.host, "recursos": recursos}
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=detalle_error_router(e))


@router.get("/morosos")
async def listar_morosos_firewall(
    usuario_actual: UsuarioActual,
    router_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Lista las IPs actualmente suspendidas en la lista de morosos del router."""
    return await _ejecutar_router_opt(router_id, db, [], mikrotik_service.listar_clientes_suspendidos_mikrotik)


@router.get("/queues")
async def listar_simple_queues_mikrotik(
    usuario_actual: UsuarioActual,
    router_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Lista las colas simples configuradas en el router."""
    return await _ejecutar_router_opt(router_id, db, [], mikrotik_service.listar_simple_queues)


@router.post("/suspender")
async def suspender_cliente(
    data: AccionIpRequest,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Suspende una dirección IP directamente en el firewall del router."""
    return await _ejecutar_router_req(
        data.router_id, db, mikrotik_service.suspender_cliente_en_red, data.ip, data.motivo
    )


@router.post("/reactivar")
async def reactivar_cliente(
    data: AccionIpRequest,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Reactiva una dirección IP eliminándola de la lista de morosos del router."""
    return await _ejecutar_router_req(data.router_id, db, mikrotik_service.reactivar_cliente_en_red, data.ip)


@router.post("/configurar-queue")
async def configurar_queue_cliente(
    data: QueueConfigRequest,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Crea o ajusta la cola simple de velocidad para una IP en el router."""
    return await _ejecutar_router_req(
        data.router_id,
        db,
        mikrotik_service.configurar_simple_queue,
        nombre_cliente=data.nombre_cliente,
        ip=data.ip_cliente,
        bajada_mbps=data.bajada_mbps,
        subida_mbps=data.subida_mbps,
    )


@router.get("/arbol-colas")
async def obtener_arbol_colas(
    usuario_actual: UsuarioActual,
    router_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Lista las colas del árbol de tráfico (Queue Tree) del router."""
    return await _ejecutar_router_opt(router_id, db, [], mikrotik_service.listar_arbol_colas)


@router.get("/address-lists")
async def obtener_address_lists(
    usuario_actual: UsuarioActual,
    router_id: Optional[int] = Query(None),
    lista: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Lista las entradas de listas de direcciones del firewall del router."""
    vacio = {"total_entradas": 0, "listas": [], "entradas": []}
    return await _ejecutar_router_opt(router_id, db, vacio, mikrotik_service.listar_address_lists, nombre_lista=lista)


@router.post("/address-lists")
async def agregar_a_address_list(
    data: AddressListAddRequest,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Agrega una IP a una lista de direcciones del firewall del router."""
    return await _ejecutar_router_req(
        data.router_id,
        db,
        mikrotik_service.agregar_entrada_address_list,
        ip=data.ip,
        lista=data.lista,
        comentario=data.comentario,
    )


@router.post("/address-lists/eliminar")
async def eliminar_de_address_list(
    data: AddressListDeleteRequest,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Elimina una entrada de una lista de direcciones del firewall del router."""
    return await _ejecutar_router_req(
        data.router_id,
        db,
        mikrotik_service.eliminar_entrada_address_list,
        entry_id=data.entry_id,
        ip=data.ip,
        lista=data.lista,
    )


@router.get("/wireless")
async def obtener_interfaces_wireless(
    usuario_actual: UsuarioActual,
    router_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Lista las interfaces inalámbricas configuradas en el router."""
    return await _ejecutar_router_opt(router_id, db, [], mikrotik_service.listar_interfaces_wireless)


@router.get("/clientes/{cliente_id}/diagnostico")
async def diagnosticar_cliente(
    cliente_id: int,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
):
    """Realiza ping y consulta en el router el estado, velocidad y corte de un cliente."""
    cliente = await db.get(Cliente, cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Suscriptor no encontrado")

    ip_str = str(cliente.ip_asignada) if cliente.ip_asignada else None
    router_dto = await obtener_router_de_cliente(cliente, db)
    modo_efectivo = resolver_modo_control(cliente, router_dto)
    pppoe_user = cliente.pppoe_usuario if (modo_efectivo == "pppoe" or cliente.pppoe_usuario) else None

    ping_res = {"en_linea": False, "latencia_ms": None}
    if ip_str:
        ping_res = await monitor_service.ping_ip_async(ip_str, timeout=1.5)

    diag_router = {
        "en_linea": False,
        "uptime": None,
        "mac_detectada": None,
        "cola_nombre": None,
        "velocidad_actual": None,
        "bytes_transmitidos": None,
        "moroso": False,
        "detalle": "Router no disponible",
    }
    if router_dto:
        try:
            diag_router = await asyncio.to_thread(
                mikrotik_service.diagnosticar_conexion_cliente,
                ip=ip_str,
                pppoe_usuario=pppoe_user,
                router=router_dto,
            )
        except Exception as e:
            diag_router["detalle"] = detalle_error_router(e, "Error al consultar RouterOS.")

    en_linea = bool(ping_res.get("en_linea") or diag_router.get("en_linea"))
    latencia = diag_router.get("latencia_ms") if diag_router.get("latencia_ms") is not None else ping_res.get("latencia_ms")

    return {
        "cliente_id": cliente.id,
        "nombre_completo": cliente.nombre_completo,
        "ip": ip_str,
        "tipo_conexion": cliente.tipo_conexion,
        "modo_control_efectivo": modo_efectivo,
        "lista_morosos": getattr(router_dto, "lista_morosos", "morosos") if router_dto else "morosos",
        "en_linea": en_linea,
        "latencia_ms": latencia,
        "uptime": diag_router.get("uptime"),
        "mac_detectada": diag_router.get("mac_detectada"),
        "moroso": diag_router.get("moroso", False),
        "cola_nombre": diag_router.get("cola_nombre"),
        "velocidad_actual": diag_router.get("velocidad_actual"),
        "bytes_transmitidos": diag_router.get("bytes_transmitidos"),
        "detalle": diag_router.get("detalle"),
        "router_host": router_dto.host if router_dto else None,
    }


@router.get("/clientes/{cliente_id}/trafico")
async def trafico_cliente(
    cliente_id: int,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
):
    """Consulta el consumo de subida y bajada en tiempo real de un cliente."""
    cliente = await db.get(Cliente, cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Suscriptor no encontrado")

    router_dto = await obtener_router_de_cliente(cliente, db)
    if not router_dto:
        return {
            "bajada_bps": 0,
            "subida_bps": 0,
            "bajada_kbps": 0.0,
            "subida_kbps": 0.0,
            "bajada_mbps": 0.0,
            "subida_mbps": 0.0,
            "limite_max": "Sin router asignado",
        }

    ip_str = str(cliente.ip_asignada) if cliente.ip_asignada else None
    try:
        return await asyncio.to_thread(
            mikrotik_service.obtener_trafico_cola_cliente,
            target_ip=ip_str,
            pppoe_usuario=cliente.pppoe_usuario,
            router=router_dto,
        )
    except Exception as e:
        raise HTTPException(status_code=503, detail=detalle_error_router(e, "No se pudo consultar tráfico en tiempo real."))


@router.get("/clientes/{cliente_id}/consumo")
async def historial_consumo_cliente(
    cliente_id: int,
    usuario_actual: UsuarioActual,
    periodo: str = Query(default="24h", pattern="^(24h|7d|30d)$"),
    db: AsyncSession = Depends(get_db),
):
    """Devuelve el historial de consumo (velocidad Mbps y volumen GB) del cliente."""
    cliente = await db.get(Cliente, cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    return await obtener_historial_consumo(db, cliente_id, periodo=periodo)


@router.post("/clientes/{cliente_id}/consumo/muestrear")
async def muestrear_consumo_cliente(
    cliente_id: int,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
):
    """Toma una muestra inmediata del tráfico del cliente y la guarda en el historial."""
    cliente = await db.get(Cliente, cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    try:
        return await muestrear_cliente_ahora(db, cliente)
    except Exception as e:
        raise HTTPException(status_code=503, detail=detalle_error_router(e, "No se pudo muestrear el consumo."))


@router.post("/trafico-lote")
async def trafico_lote_clientes(
    data: TraficoLoteRequest,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
):
    """Consulta el tráfico actual de hasta 5 clientes en una sola llamada."""
    ids = data.cliente_ids[:5]
    if not ids:
        return {"status": "ok", "monitoreados": 0, "trafico": {}}

    clientes = (await db.execute(select(Cliente).where(Cliente.id.in_(ids)))).scalars().all()
    plan_ids = {c.plan_id for c in clientes if c.plan_id}
    planes_dict = {}
    if plan_ids:
        for p in (await db.execute(select(Plan).where(Plan.id.in_(plan_ids)))).scalars().all():
            planes_dict[p.id] = p

    router_map = {}
    for c in clientes:
        r_dto = await obtener_router_de_cliente(c, db)
        if not r_dto:
            continue
        plan = planes_dict.get(c.plan_id)
        target_info = {
            "cliente_id": c.id,
            "ip": str(c.ip_asignada) if c.ip_asignada else None,
            "pppoe_usuario": c.pppoe_usuario,
            "bajada_mbps": plan.velocidad_bajada_mbps if plan else 10,
            "subida_mbps": plan.velocidad_subida_mbps if plan else 3,
        }
        r_key = r_dto.id or 0
        if r_key not in router_map:
            router_map[r_key] = (r_dto, [])
        router_map[r_key][1].append(target_info)

    trafico_total = {
        cid: {
            "bajada_bps": 0,
            "subida_bps": 0,
            "bajada_kbps": 0.0,
            "subida_kbps": 0.0,
            "bajada_mbps": 0.0,
            "subida_mbps": 0.0,
            "porcentaje_bajada": 0,
            "porcentaje_subida": 0,
            "bytes_total": "0/0",
            "limite_max": "N/A",
            "online": False,
        }
        for cid in ids
    }

    for _, (r_dto, t_list) in router_map.items():
        try:
            res_lote = await asyncio.to_thread(mikrotik_service.obtener_trafico_lote_queues, targets=t_list, router=r_dto)
            trafico_total.update(res_lote)
        except Exception:
            pass

    return {"status": "ok", "monitoreados": len(ids), "trafico": trafico_total}


@router.post("/clientes/{cliente_id}/amarre-mac")
async def amarre_mac_cliente(
    cliente_id: int,
    data: AmarreMacRequest,
    usuario_actual: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Fija la dirección MAC del equipo del cliente a su IP en la tabla ARP del router."""
    cliente = await db.get(Cliente, cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Suscriptor no encontrado")
    if not cliente.ip_asignada:
        raise HTTPException(status_code=400, detail="El suscriptor no cuenta con una dirección IP asignada.")

    router_dto = await obtener_router_de_cliente(cliente, db)
    if not router_dto:
        raise HTTPException(status_code=400, detail="No hay ningún router MikroTik activo para vincular la MAC.")

    try:
        return await asyncio.to_thread(
            mikrotik_service.vincular_arp_mac,
            ip=str(cliente.ip_asignada),
            mac=data.mac,
            interfaz=data.interfaz,
            comentario=f"TSEE Cl #{cliente.id} - {cliente.nombre_completo}",
            router=router_dto,
        )
    except Exception as e:
        raise HTTPException(status_code=503, detail=detalle_error_router(e, "Error en RouterOS al fijar ARP."))


async def _cambiar_estado_cliente_directo(
    cliente_id: int,
    db: AsyncSession,
    *,
    suspender: bool,
    usuario_id: Optional[int] = None,
):
    """Aplica corte o reactivación en el router y actualiza el estado del cliente en BD."""
    cliente, router_dto = await _cliente_y_router_req(cliente_id, db, for_update=True)
    modo_efectivo = resolver_modo_control(cliente, router_dto)
    if not ((modo_efectivo == "pppoe" and cliente.pppoe_usuario) or cliente.ip_asignada):
        raise HTTPException(status_code=400, detail="El cliente no cuenta con IP o usuario PPPoE asignado.")

    verbo = "suspender" if suspender else "reactivar"
    try:
        if suspender:
            resultado = await ejecutar_suspension_mikrotik(
                cliente, router_dto, comentario=f"Corte manual admin - Cl #{cliente.id}"
            )
        else:
            plan = await db.get(Plan, cliente.plan_id) if cliente.plan_id else None
            resultado = await ejecutar_reactivacion_mikrotik(cliente, router_dto, plan_obj=plan)
        if not resultado:
            raise HTTPException(status_code=400, detail="El cliente no cuenta con IP o usuario PPPoE asignado.")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=detalle_error_router(e, f"No se pudo {verbo} en RouterOS; el estado en BD se mantuvo sin cambios."),
        )

    if suspender:
        cliente.estado = EstadoClienteEnum.suspendido
        participio = "suspendido"
    else:
        cliente.estado = EstadoClienteEnum.activo
        participio = "reactivado"
        db.add(LogAuditoria(
            usuario_id=usuario_id,
            accion="REACTIVAR_MANUAL_MIKROTIK",
            modulo="MIKROTIK",
            referencia_tabla="clientes",
            referencia_id=cliente.id,
            datos_nuevos={"estado": "activo"},
        ))
    await db.commit()
    return {"status": "ok", "mensaje": f"Servicio {participio} en MikroTik para {cliente.nombre_completo}."}


@router.post("/clientes/{cliente_id}/suspender")
async def suspender_cliente_directo(
    cliente_id: int,
    usuario_actual: UsuarioCobranza,
    db: AsyncSession = Depends(get_db),
):
    """Suspende el servicio de internet de un cliente en MikroTik y en base de datos."""
    return await _cambiar_estado_cliente_directo(cliente_id, db, suspender=True)


@router.post("/clientes/{cliente_id}/reactivar")
async def reactivar_cliente_directo(
    cliente_id: int,
    usuario_actual: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Reactiva el servicio de internet de un cliente y deja registro en auditoría."""
    return await _cambiar_estado_cliente_directo(cliente_id, db, suspender=False, usuario_id=usuario_actual.id)


@router.post("/clientes/{cliente_id}/reiniciar-sesion")
async def reiniciar_sesion_cliente_directo(
    cliente_id: int,
    usuario_actual: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Reinicia la conexión activa del cliente en el router para forzar reconexión."""
    cliente, router_dto = await _cliente_y_router_req(cliente_id, db)
    try:
        return await asyncio.to_thread(
            mikrotik_service.reiniciar_sesion_cliente,
            ip=str(cliente.ip_asignada) if cliente.ip_asignada else None,
            pppoe_usuario=cliente.pppoe_usuario,
            router=router_dto,
        )
    except Exception as e:
        raise HTTPException(status_code=503, detail=detalle_error_router(e, "Error en RouterOS al reiniciar sesión."))


@router.post("/clientes/{cliente_id}/sincronizar-cola")
async def sincronizar_cola_cliente_directo(
    cliente_id: int,
    usuario_actual: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Vuelve a aplicar el plan y control de velocidad del cliente en su router."""
    cliente, router_dto = await _cliente_y_router_req(cliente_id, db)
    plan = await db.get(Plan, cliente.plan_id) if cliente.plan_id else None
    max_limit = f"{plan.velocidad_subida_mbps}M/{plan.velocidad_bajada_mbps}M" if plan else "3M/7M"

    try:
        modo, _ = await aprovisionar_servicio_mikrotik(
            cliente,
            db,
            plan,
            router_dto=router_dto,
            usar_defaults_si_sin_plan=True,
            requerir_password_pppoe=True,
        )
        mensajes_modo = {
            "pppoe": f"Secret PPPoE sincronizado en RouterOS ({max_limit}).",
            "simple_queue": f"Cola Simple configurada en RouterOS ({max_limit}).",
            "pcq_address_list": f"Cliente asignado a Address List + Cola PCQ en RouterOS ({max_limit}).",
            "queue_tree_cliente": f"Reglas Mangle y Árbol de Colas sincronizados en RouterOS ({max_limit}).",
            "solo_corte": "Router en modo 'Solo cortes': no se modificaron colas de ancho de banda.",
        }
        if modo in mensajes_modo:
            return {"status": "ok", "modo": modo, "mensaje": mensajes_modo[modo]}
        raise HTTPException(status_code=400, detail="El cliente no cuenta con IP o usuario PPPoE asignado.")
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=503, detail=detalle_error_router(e, "Error en RouterOS al sincronizar cola."))


@router.get("/dispositivos-detectados")
async def listar_dispositivos_detectados(
    usuario_actual: UsuarioActual,
    router_id: Optional[int] = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    """Lista equipos detectados en DHCP Leases y ARP del router marcando cuáles están disponibles."""
    router_dto = await obtener_router_activo_o_primero(router_id, db)
    if not router_dto:
        return {"router_host": None, "dispositivos": []}

    try:
        dispositivos = await asyncio.to_thread(mikrotik_service.listar_dispositivos_router, router=router_dto)
    except Exception as e:
        raise HTTPException(status_code=503, detail=detalle_error_router(e))

    res_cli = await db.execute(
        select(Cliente)
        .options(selectinload(Cliente.titular), selectinload(Cliente.equipo_red))
        .where(Cliente.estado != EstadoClienteEnum.cancelado)
    )
    por_ip: dict[str, str] = {}
    por_mac: dict[str, str] = {}
    for c in res_cli.scalars().all():
        if c.ip_asignada:
            por_ip[str(c.ip_asignada).split("/")[0].strip()] = c.nombre_completo
        if c.antena_mac:
            por_mac[str(c.antena_mac).strip().upper()] = c.nombre_completo

    res_sec = await db.execute(select(Sector.ip_antena).where(Sector.ip_antena.isnot(None)))
    ips_sectores = {str(row[0]).split("/")[0].strip() for row in res_sec.fetchall() if row[0]}

    enriquecidos = []
    for d in dispositivos:
        ip_d = d["ip"]
        mac_d = d["mac"]
        comentario = d.get("comentario") or ""
        cliente_nombre = por_ip.get(ip_d) or por_mac.get(mac_d)
        registrado = cliente_nombre is not None
        es_infra = (ip_d in ips_sectores) or ("TSEE Servidor" in comentario)
        enriquecidos.append({
            **d,
            "registrado": registrado,
            "cliente_nombre": cliente_nombre,
            "es_infraestructura": es_infra,
        })

    enriquecidos.sort(
        key=lambda x: (
            1 if (x["registrado"] or x["es_infraestructura"]) else 0,
            0 if x["origen"] == "dhcp" else 1,
            x["ip"],
        )
    )
    return {"router_host": router_dto.host, "dispositivos": enriquecidos}
