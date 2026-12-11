"""Resuelve qué router MikroTik corresponde a cada cliente y ejecuta cortes o altas."""

import asyncio
import ipaddress
import logging
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import settings
from app.models.clientes import Cliente, Plan, Sector
from app.models.routers import Router
from app.schemas.routers import MODOS_CONTROL_ROUTER, RouterConexionDTO
from app.core.crypto import decrypt_secret, descifrar_opcional, is_encrypted
from app.services import mikrotik_service

logger = logging.getLogger(__name__)


def detalle_error_router(exc: Exception, mensaje_prod: str = "Error de comunicación con RouterOS.") -> str:
    """Devuelve el detalle real del error solo en desarrollo y un mensaje genérico en producción."""
    logger.warning("Error de conexion/operacion RouterOS: %s", exc)
    return str(exc) if settings.is_development else mensaje_prod


def _construir_dto(router: Router) -> RouterConexionDTO:
    """Convierte el registro de router en un objeto de conexión con la contraseña descifrada."""
    raw_pwd = getattr(router, "password_enc", None) or ""
    if raw_pwd and is_encrypted(raw_pwd):
        raw_pwd = decrypt_secret(raw_pwd)
    return RouterConexionDTO(
        id=getattr(router, "id", None),
        host=str(router.host),
        puerto=getattr(router, "puerto", 8728) or 8728,
        puerto_ssh=getattr(router, "puerto_ssh", 22) or 22,
        usuario=getattr(router, "usuario", "admin") or "admin",
        password=raw_pwd,
        modo_control=getattr(router, "modo_control", None) or "simple_queue",
        modo_corte=getattr(router, "modo_corte", None) or "address_list",
        lista_morosos=getattr(router, "lista_morosos", None) or "morosos",
        queue_parent_down=getattr(router, "queue_parent_down", None) or "Download",
        queue_parent_up=getattr(router, "queue_parent_up", None) or "Upload",
        queue_type_down=getattr(router, "queue_type_down", None) or "default-small",
        queue_type_up=getattr(router, "queue_type_up", None) or "default-small",
        interfaz_lan=getattr(router, "interfaz_lan", None),
        interfaz_wan=getattr(router, "interfaz_wan", None),
        prefijo_address_list=getattr(router, "prefijo_address_list", None) or "TSEE_PLAN_",
        amarre_arp=bool(getattr(router, "amarre_arp", False)),
    )


def resolver_modo_control(cliente: Cliente, router_dto: RouterConexionDTO | None) -> str:
    """Determina cómo se controla la velocidad del cliente: su modo propio o el del router."""
    c_tipo = (getattr(cliente, "tipo_conexion", None) or "auto").strip().lower()
    r_modo = (getattr(router_dto, "modo_control", None) or "simple_queue").strip().lower()
    if c_tipo == "auto":
        return r_modo if r_modo in MODOS_CONTROL_ROUTER else "simple_queue"
    if c_tipo in MODOS_CONTROL_ROUTER:
        return c_tipo
    return r_modo if r_modo in MODOS_CONTROL_ROUTER else "simple_queue"


def resolver_modo_corte(cliente: Cliente, router_dto: RouterConexionDTO | None) -> str:
    """Determina cómo suspender al cliente según su tipo de conexión y la configuración del router."""
    modo_ctrl = resolver_modo_control(cliente, router_dto)
    r_corte = (getattr(router_dto, "modo_corte", None) or "address_list").strip().lower()
    if modo_ctrl == "pppoe" and getattr(cliente, "pppoe_usuario", None):
        return "pppoe_address_list" if r_corte == "pppoe_address_list" else "pppoe_disable"
    return "address_list"


async def obtener_router_por_id(
    router_id: int,
    db: AsyncSession,
) -> RouterConexionDTO | None:
    """Busca un router activo por ID y devuelve sus datos de conexión."""
    router: Router | None = await db.get(Router, router_id)
    if not router or not router.activo:
        return None
    return _construir_dto(router)


async def obtener_router_activo_o_primero(
    router_id: int | None,
    db: AsyncSession,
) -> RouterConexionDTO | None:
    """Devuelve el router indicado o el primer router activo registrado."""
    if router_id is not None:
        return await obtener_router_por_id(router_id, db)

    res = await db.execute(
        select(Router).where(Router.activo == True).order_by(Router.id).limit(1)
    )
    primero = res.scalar_one_or_none()
    return _construir_dto(primero) if primero else None


async def obtener_router_de_cliente(
    cliente: Cliente,
    db: AsyncSession,
) -> RouterConexionDTO | None:
    """Ubica el router del cliente por su sector, por segmento de IP o tomando el primero activo."""
    if cliente.sector_id:
        sector: Sector | None = await db.get(Sector, cliente.sector_id)
        if sector and sector.router_id:
            dto = await obtener_router_por_id(sector.router_id, db)
            if dto:
                return dto

    if cliente.ip_asignada:
        try:
            cli_ip = ipaddress.ip_address(str(cliente.ip_asignada).split("/")[0].strip())
            res_routers = await db.execute(select(Router).where(Router.activo == True).order_by(Router.id))
            for r in res_routers.scalars().all():
                try:
                    r_host = str(r.host).split("/")[0].strip()
                    if cli_ip in ipaddress.ip_network(f"{r_host}/24", strict=False):
                        return _construir_dto(r)
                except Exception:
                    continue
        except Exception:
            pass

    return await obtener_router_activo_o_primero(None, db)


async def ejecutar_reactivacion_mikrotik(
    cliente: Cliente,
    router_dto: RouterConexionDTO | None,
    plan_obj: Plan | None = None,
) -> str | None:
    """Quita el bloqueo del cliente en el router ya sea por PPPoE o por lista de morosos."""
    corte = resolver_modo_corte(cliente, router_dto)
    if corte in ("pppoe_disable", "pppoe_address_list") and getattr(cliente, "pppoe_usuario", None):
        profile_name = None
        if plan_obj:
            profile_name = await asyncio.to_thread(
                mikrotik_service.sincronizar_pppoe_profile,
                nombre_plan=plan_obj.nombre,
                bajada_mbps=plan_obj.velocidad_bajada_mbps,
                subida_mbps=plan_obj.velocidad_subida_mbps,
                router=router_dto,
            )
        await asyncio.to_thread(
            mikrotik_service.reactivar_pppoe_secret,
            cliente.pppoe_usuario,
            profile_nombre=profile_name,
            router=router_dto,
            limpiar_address_list=(corte == "pppoe_address_list"),
            remote_ip=str(cliente.ip_asignada) if cliente.ip_asignada else None,
        )
        return corte
    if cliente.ip_asignada:
        await asyncio.to_thread(
            mikrotik_service.reactivar_cliente_en_red,
            str(cliente.ip_asignada),
            router=router_dto,
        )
        return "address_list"
    return None


async def ejecutar_suspension_mikrotik(
    cliente: Cliente,
    router_dto: RouterConexionDTO | None,
    comentario: str | None = None,
) -> str | None:
    """Bloquea el servicio del cliente en el router según su modo de corte."""
    corte = resolver_modo_corte(cliente, router_dto)
    if corte in ("pppoe_disable", "pppoe_address_list") and getattr(cliente, "pppoe_usuario", None):
        await asyncio.to_thread(
            mikrotik_service.suspender_pppoe_secret,
            cliente.pppoe_usuario,
            router=router_dto,
            usar_address_list=(corte == "pppoe_address_list"),
            remote_ip=str(cliente.ip_asignada) if cliente.ip_asignada else None,
        )
        return corte
    if cliente.ip_asignada:
        motivo = comentario or f"Suspendido: {cliente.nombre_completo}"
        await asyncio.to_thread(
            mikrotik_service.suspender_cliente_en_red,
            str(cliente.ip_asignada),
            motivo,
            router=router_dto,
        )
        return "address_list"
    return None


async def reactivar_cliente_mikrotik(
    cliente: Cliente,
    db: AsyncSession,
    plan: Plan | None = None,
) -> bool:
    """Resuelve el router del cliente y reactiva su servicio capturando errores de red."""
    plan_obj = plan or (await db.get(Plan, cliente.plan_id) if cliente.plan_id else None)
    try:
        router_dto = await obtener_router_de_cliente(cliente, db)
        modo = await ejecutar_reactivacion_mikrotik(cliente, router_dto, plan_obj=plan_obj)
        return modo is not None
    except Exception as exc:
        logger.warning("No se pudo reactivar cliente %s en RouterOS: %s", cliente.id, exc)
        return False


async def suspender_cliente_mikrotik(
    cliente: Cliente,
    db: AsyncSession,
    comentario: str | None = None,
) -> bool:
    """Resuelve el router del cliente y suspende su servicio capturando errores de red."""
    try:
        router_dto = await obtener_router_de_cliente(cliente, db)
        modo = await ejecutar_suspension_mikrotik(cliente, router_dto, comentario=comentario)
        return modo is not None
    except Exception as exc:
        logger.warning("No se pudo suspender cliente %s en RouterOS: %s", cliente.id, exc)
        return False


async def eliminar_arp_cliente_mikrotik(
    ip: str,
    cliente: Cliente,
    db: AsyncSession,
) -> None:
    """Elimina el amarre ARP de una IP cuando se cambia de dirección o se da de baja al cliente."""
    clean_ip = str(ip or "").split("/")[0].strip()
    if not clean_ip:
        return
    try:
        router_dto = await obtener_router_de_cliente(cliente, db)
        if router_dto and getattr(router_dto, "amarre_arp", False):
            await asyncio.to_thread(mikrotik_service.eliminar_arp_mac, ip=clean_ip, router=router_dto)
    except Exception as exc:
        logger.warning("No se pudo limpiar ARP de %s para cliente %s: %s", clean_ip, cliente.id, exc)


def _resolver_router_en_mapa(
    cliente: Cliente,
    sectores_router: dict[int, int],
    routers_dto: dict[int, RouterConexionDTO],
    router_redes: list[tuple[ipaddress.IPv4Network, RouterConexionDTO]],
    primer_router: RouterConexionDTO | None,
) -> RouterConexionDTO | None:
    """Busca el router del cliente usando mapas en memoria para evitar consultas repetidas."""
    if cliente.sector_id and cliente.sector_id in sectores_router:
        r_dto = routers_dto.get(sectores_router[cliente.sector_id])
        if r_dto:
            return r_dto
    if cliente.ip_asignada:
        try:
            cli_ip = ipaddress.ip_address(str(cliente.ip_asignada).split("/")[0].strip())
            for red, r_dto in router_redes:
                if cli_ip in red:
                    return r_dto
        except Exception:
            pass
    return primer_router


async def suspender_lote_mikrotik(
    items: list[tuple[Cliente, str]],
    db: AsyncSession,
) -> dict:
    """Agrupa suspensiones por router para aplicar cortes masivos en 1 sesión por MikroTik."""
    resumen = {"suspendidos": 0, "ya_suspendidos": 0, "pppoe": 0, "errores": 0}
    if not items:
        return resumen

    routers_activos = (
        await db.execute(select(Router).where(Router.activo == True).order_by(Router.id))
    ).scalars().all()
    if not routers_activos:
        return resumen

    routers_dto = {r.id: _construir_dto(r) for r in routers_activos}
    primer_router = routers_dto[routers_activos[0].id]
    router_redes: list[tuple[ipaddress.IPv4Network, RouterConexionDTO]] = []
    for r in routers_activos:
        try:
            r_host = str(r.host).split("/")[0].strip()
            net = ipaddress.ip_network(f"{r_host}/24", strict=False)
            if isinstance(net, ipaddress.IPv4Network):
                router_redes.append((net, routers_dto[r.id]))
        except Exception:
            continue

    sectores = (await db.execute(select(Sector.id, Sector.router_id).where(Sector.router_id.isnot(None)))).all()
    sectores_router = {int(sid): int(rid) for sid, rid in sectores if rid in routers_dto}

    lotes_address_list: dict[int, tuple[RouterConexionDTO, list[tuple[str, str]]]] = {}
    pppoe_pendientes: list[tuple[Cliente, RouterConexionDTO, str]] = []

    for cliente, comentario in items:
        r_dto = _resolver_router_en_mapa(cliente, sectores_router, routers_dto, router_redes, primer_router)
        if not r_dto:
            continue
        corte = resolver_modo_corte(cliente, r_dto)
        if corte in ("pppoe_disable", "pppoe_address_list") and getattr(cliente, "pppoe_usuario", None):
            pppoe_pendientes.append((cliente, r_dto, comentario))
        elif cliente.ip_asignada:
            rid = int(r_dto.id or 0)
            if rid not in lotes_address_list:
                lotes_address_list[rid] = (r_dto, [])
            lotes_address_list[rid][1].append((str(cliente.ip_asignada), comentario))

    for r_dto, entradas in lotes_address_list.values():
        try:
            res_r = await asyncio.to_thread(mikrotik_service.suspender_lote_en_red, entradas, router=r_dto)
            resumen["suspendidos"] += res_r.get("suspendidos", 0)
            resumen["ya_suspendidos"] += res_r.get("ya_suspendidos", 0)
            resumen["errores"] += res_r.get("errores", 0)
        except Exception as exc:
            resumen["errores"] += len(entradas)
            logger.warning("Error en lote de corte RouterOS %s: %s", r_dto.host, exc)

    for cliente, r_dto, comentario in pppoe_pendientes:
        try:
            await ejecutar_suspension_mikrotik(cliente, r_dto, comentario=comentario)
            resumen["pppoe"] += 1
        except Exception as exc:
            resumen["errores"] += 1
            logger.warning("Error al suspender PPPoE cliente %s en lote: %s", cliente.id, exc)

    return resumen


async def aprovisionar_servicio_mikrotik(
    cliente: Cliente,
    db: AsyncSession,
    plan: Plan | None = None,
    *,
    router_dto: RouterConexionDTO | None = None,
    suspender_si_fuera_horario: bool = False,
    usar_defaults_si_sin_plan: bool = False,
    requerir_password_pppoe: bool = False,
) -> tuple[str | None, RouterConexionDTO | None]:
    """Sincroniza el control de velocidad y corte en RouterOS según el perfil del router/cliente."""
    plan_obj = plan or (await db.get(Plan, cliente.plan_id) if cliente.plan_id else None)
    if not plan_obj and not usar_defaults_si_sin_plan:
        return None, router_dto

    target_router = router_dto or await obtener_router_de_cliente(cliente, db)
    modo = resolver_modo_control(cliente, target_router)
    modo_aplicado: str | None = None

    bajada_mbps = plan_obj.velocidad_bajada_mbps if plan_obj else 7
    subida_mbps = plan_obj.velocidad_subida_mbps if plan_obj else 3

    if modo == "pppoe" and cliente.pppoe_usuario:
        raw_pwd = descifrar_opcional(cliente.pppoe_password) or ""
        if requerir_password_pppoe and not raw_pwd:
            raise ValueError("El cliente PPPoE no tiene contraseña configurada en su expediente.")
        profile_name = (
            await asyncio.to_thread(
                mikrotik_service.sincronizar_pppoe_profile,
                nombre_plan=plan_obj.nombre,
                bajada_mbps=plan_obj.velocidad_bajada_mbps,
                subida_mbps=plan_obj.velocidad_subida_mbps,
                router=target_router,
            )
            if plan_obj
            else "default"
        )
        await asyncio.to_thread(
            mikrotik_service.crear_o_actualizar_pppoe_secret,
            usuario=cliente.pppoe_usuario,
            password=raw_pwd,
            profile_nombre=profile_name,
            remote_ip=str(cliente.ip_asignada) if cliente.ip_asignada else None,
            comentario=f"Suscriptor #{cliente.id} - {cliente.nombre_completo}",
            router=target_router,
        )
        modo_aplicado = "pppoe"
    elif modo == "solo_corte":
        modo_aplicado = "solo_corte"
    elif cliente.ip_asignada:
        ip_str = str(cliente.ip_asignada)
        burst_kw = {
            "burst_limit_bajada_mbps": plan_obj.burst_limit_bajada_mbps if plan_obj else None,
            "burst_limit_subida_mbps": plan_obj.burst_limit_subida_mbps if plan_obj else None,
            "burst_threshold_mbps": plan_obj.burst_threshold_mbps if plan_obj else None,
            "burst_time_segundos": plan_obj.burst_time_segundos if plan_obj else None,
            "prioridad": plan_obj.prioridad if plan_obj else 8,
        }
        limit_kw = {
            "limit_at_bajada_mbps": plan_obj.limit_at_bajada_mbps if plan_obj else None,
            "limit_at_subida_mbps": plan_obj.limit_at_subida_mbps if plan_obj else None,
        }
        if modo == "pcq_address_list":
            await asyncio.to_thread(
                mikrotik_service.configurar_pcq_address_list_cliente,
                nombre_cliente=cliente.nombre_completo,
                ip=ip_str,
                bajada_mbps=bajada_mbps,
                subida_mbps=subida_mbps,
                plan_id=plan_obj.id if plan_obj else None,
                nombre_plan=plan_obj.nombre if plan_obj else "Basico",
                router=target_router,
                cliente_id=cliente.id,
                **burst_kw,
            )
            modo_aplicado = "pcq_address_list"
        elif modo == "queue_tree_cliente":
            await asyncio.to_thread(
                mikrotik_service.configurar_queue_tree_cliente,
                nombre_cliente=cliente.nombre_completo,
                ip=ip_str,
                bajada_mbps=bajada_mbps,
                subida_mbps=subida_mbps,
                router=target_router,
                cliente_id=cliente.id,
                **limit_kw,
                **burst_kw,
            )
            modo_aplicado = "queue_tree_cliente"
        elif modo == "simple_queue" or usar_defaults_si_sin_plan:
            await asyncio.to_thread(
                mikrotik_service.configurar_simple_queue,
                nombre_cliente=f"TSEE-{cliente.id}-{cliente.nombre_completo[:24]}",
                ip=ip_str,
                bajada_mbps=bajada_mbps,
                subida_mbps=subida_mbps,
                router=target_router,
                **limit_kw,
                **burst_kw,
            )
            modo_aplicado = "simple_queue"

    if (
        modo_aplicado
        and target_router
        and getattr(target_router, "amarre_arp", False)
        and cliente.ip_asignada
        and getattr(cliente, "antena_mac", None)
    ):
        try:
            await asyncio.to_thread(
                mikrotik_service.vincular_arp_mac,
                ip=str(cliente.ip_asignada),
                mac=str(cliente.antena_mac),
                interfaz=getattr(target_router, "interfaz_lan", None),
                comentario=f"TSEE Suscriptor #{cliente.id} - {cliente.nombre_completo[:24]}",
                router=target_router,
            )
        except Exception as arp_exc:
            logger.warning("No se pudo fijar ARP automatico para %s: %s", cliente.ip_asignada, arp_exc)

    if modo_aplicado and suspender_si_fuera_horario and getattr(cliente, "fuera_de_horario", False):
        await ejecutar_suspension_mikrotik(
            cliente,
            target_router,
            comentario=f"Fuera de horario: {cliente.nombre_completo}",
        )

    return modo_aplicado, target_router
