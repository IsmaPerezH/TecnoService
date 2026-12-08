"""Catálogo de routers MikroTik, pruebas de conexión y topología de red."""

import asyncio
import ipaddress
import re
import time
from datetime import date
from typing import List, Optional
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, cast, update, func
from sqlalchemy.orm import selectinload
from sqlalchemy.dialects.postgresql import INET

from app.database import get_db
from app.core.dependencies import UsuarioActual, AdminActual
from app.core.crypto import encrypt_secret
from app.models.routers import Router
from app.models.clientes import Cliente, Titular, Plan, EstadoClienteEnum, TipoCliente, Sector
from app.schemas.routers import RouterCreate, RouterRead, RouterUpdate, RouterEstado
from app.services.router_resolver import obtener_router_por_id, detalle_error_router
from app.services import mikrotik_service
from app.services.monitor_service import ping_ip_async

router = APIRouter(prefix="/routers", tags=["Routers MikroTik"])


class ImportarClienteItem(BaseModel):
    """Datos de un cliente detectado en el router para importar al sistema."""

    tipo: str = Field(..., description="auto, simple_queue, pppoe, pcq_address_list, queue_tree_cliente, solo_corte o address_list")
    nombre: str = Field(..., min_length=2)
    ip: Optional[str] = None
    usuario: Optional[str] = None
    password: Optional[str] = None
    plan_id: Optional[int] = None
    precio_contratado: Optional[float] = None
    sector_id: Optional[int] = None


class ImportarClientesRequest(BaseModel):
    """Lista de clientes seleccionados para importar desde un router."""

    elementos: List[ImportarClienteItem]


_HOSTNAME_REGEX = re.compile(
    r"^(?=.{1,253}$)(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))+$"
)


def _validar_ip_router(host_raw: str) -> str:
    """Valida que el host del router sea una IPv4/IPv6 válida o un dominio/DDNS seguro."""
    host_str = (host_raw or "").strip()
    if (
        not host_str
        or host_str.startswith("-")
        or any(c in host_str for c in (" ", "\t", "\n", "\r", "/", ":", "@"))
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"El host '{host_str}' no es una dirección IPv4 ni un dominio/DDNS válido "
                "(ej. 192.168.88.1, 10.8.0.2 o xxxx.sn.mynetname.net)."
            ),
        )

    try:
        return str(ipaddress.ip_address(host_str))
    except ValueError:
        if not re.fullmatch(r"[\d.]+", host_str) and _HOSTNAME_REGEX.fullmatch(host_str):
            return host_str.lower()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"El host '{host_str}' no es una dirección IPv4 ni un dominio/DDNS válido "
                "(ej. 192.168.88.1, 10.8.0.2 o xxxx.sn.mynetname.net)."
            ),
        )


def _marcar_item_importacion(item: dict, cliente_existente: Optional[Cliente], plan_sugerido: Optional[dict]) -> dict:
    """Agrega si un elemento del router ya existe en base de datos y sugiere un plan."""
    return {
        **item,
        "ya_importado": cliente_existente is not None,
        "cliente_id": cliente_existente.id if cliente_existente else None,
        "cliente_nombre": cliente_existente.nombre_completo if cliente_existente else None,
        "plan_sugerido_id": plan_sugerido["id"] if plan_sugerido else None,
        "precio_sugerido": plan_sugerido["precio"] if plan_sugerido else 350.0,
    }


@router.get("", response_model=List[RouterRead])
async def listar_routers(
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
) -> List[RouterRead]:
    """Lista todos los routers MikroTik registrados."""
    res = await db.execute(select(Router).order_by(Router.id))
    return res.scalars().all()


@router.post("", response_model=RouterRead, status_code=status.HTTP_201_CREATED)
async def crear_router(
    data: RouterCreate,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
) -> RouterRead:
    """Registra un router MikroTik nuevo validando su host y cifrando su contraseña."""
    host_ip = _validar_ip_router(data.host)

    res_dup = await db.execute(
        select(Router).where(func.lower(Router.host) == host_ip.lower(), Router.puerto == data.puerto)
    )
    if res_dup.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un router registrado con la dirección {host_ip}:{data.puerto}.",
        )

    nuevo_router = Router(
        nombre=data.nombre.strip(),
        descripcion=data.descripcion,
        host=host_ip,
        puerto=data.puerto,
        puerto_ssh=data.puerto_ssh,
        usuario=(data.usuario or "admin").strip(),
        password_enc=encrypt_secret(data.password or ""),
        ubicacion=data.ubicacion,
        modelo_hardware=data.modelo_hardware,
        modo_control=data.modo_control,
        modo_corte=data.modo_corte,
        lista_morosos=data.lista_morosos,
        queue_parent_down=data.queue_parent_down,
        queue_parent_up=data.queue_parent_up,
        queue_type_down=data.queue_type_down,
        queue_type_up=data.queue_type_up,
        interfaz_lan=data.interfaz_lan,
        interfaz_wan=data.interfaz_wan,
        prefijo_address_list=data.prefijo_address_list,
        amarre_arp=data.amarre_arp,
        notas=data.notas,
        activo=True,
    )
    db.add(nuevo_router)
    await db.flush()
    await db.refresh(nuevo_router)
    return nuevo_router


@router.get("/topologia")
async def consultar_topologia_red(
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
    escanear_ping: bool = False,
):
    """Devuelve el mapa jerárquico de routers, sectores y clientes con ping opcional en vivo."""
    res_r = await db.execute(select(Router).order_by(Router.id))
    routers = res_r.scalars().all()

    res_s = await db.execute(
        select(Sector)
        .options(
            selectinload(Sector.clientes).selectinload(Cliente.plan)
        )
        .order_by(Sector.nombre)
    )
    sectores = res_s.scalars().all()

    ping_resultados = {}
    wan_ping = {"ip": "8.8.8.8", "en_linea": True, "latencia_ms": None}

    if escanear_ping:
        tareas = []
        claves = []

        tareas.append(ping_ip_async("8.8.8.8", timeout=1.0))
        claves.append("wan")

        for r in routers:
            host_str = str(r.host) if r.host else None
            if host_str:
                tareas.append(ping_ip_async(host_str, timeout=1.0))
                claves.append(f"router_{r.id}")

        for s in sectores:
            if s.ip_antena:
                tareas.append(ping_ip_async(str(s.ip_antena), timeout=1.0))
                claves.append(f"sector_{s.id}")

        respuestas = await asyncio.gather(*tareas, return_exceptions=True)
        for clave, res in zip(claves, respuestas):
            if isinstance(res, dict):
                ping_resultados[clave] = res
            else:
                ping_resultados[clave] = {"en_linea": False, "latencia_ms": None}

        wan_ping = ping_resultados.get("wan", wan_ping)

    sectores_por_router = {}
    sectores_sin_router = []

    for s in sectores:
        c_validos = [c for c in s.clientes if str(getattr(c, "estado", "")).lower() != "cancelado"]
        c_activos = sum(1 for c in c_validos if "activo" in str(getattr(c, "estado", "")).lower())
        c_suspendidos = sum(1 for c in c_validos if "suspendido" in str(getattr(c, "estado", "")).lower())

        s_ping = ping_resultados.get(f"sector_{s.id}")
        en_linea = s_ping["en_linea"] if (escanear_ping and s_ping) else s.activo
        lat_ms = s_ping.get("latencia_ms") if (escanear_ping and s_ping) else None

        muestra_clientes = []
        for c in c_validos[:10]:
            p_nom = c.plan.nombre if c.plan else "Sin plan"
            muestra_clientes.append({
                "id": c.id,
                "nombre": c.nombre_completo,
                "ip": str(c.ip_asignada) if c.ip_asignada else None,
                "estado": str(c.estado.value if hasattr(c.estado, "value") else c.estado),
                "plan": p_nom,
            })

        sector_dto = {
            "id": s.id,
            "nombre": s.nombre,
            "tipo_antena": s.tipo_antena or "repetidor",
            "ip_antena": str(s.ip_antena) if s.ip_antena else None,
            "mac": s.mac,
            "ssid": s.ssid,
            "canal": s.canal,
            "frecuencia": s.frecuencia,
            "ubicacion": s.ubicacion,
            "activo": s.activo,
            "en_linea": en_linea,
            "latencia_ms": lat_ms,
            "router_id": s.router_id,
            "total_clientes": len(c_validos),
            "clientes_activos": c_activos,
            "clientes_suspendidos": c_suspendidos,
            "clientes_muestra": muestra_clientes,
        }

        if s.router_id:
            sectores_por_router.setdefault(s.router_id, []).append(sector_dto)
        else:
            sectores_sin_router.append(sector_dto)

    routers_dto = []
    total_clientes_global = 0
    total_activos_global = 0
    total_suspendidos_global = 0
    routers_online_count = 0
    sectores_online_count = 0

    for r in routers:
        r_ping = ping_resultados.get(f"router_{r.id}")
        en_linea = r_ping["en_linea"] if (escanear_ping and r_ping) else r.activo
        lat_ms = r_ping.get("latencia_ms") if (escanear_ping and r_ping) else None
        if en_linea:
            routers_online_count += 1

        sec_list = sectores_por_router.get(r.id, [])
        sec_clientes = sum(s["total_clientes"] for s in sec_list)
        sec_activos = sum(s["clientes_activos"] for s in sec_list)
        sec_suspendidos = sum(s["clientes_suspendidos"] for s in sec_list)
        sectores_online_count += sum(1 for s in sec_list if s["en_linea"])

        total_clientes_global += sec_clientes
        total_activos_global += sec_activos
        total_suspendidos_global += sec_suspendidos

        routers_dto.append({
            "id": r.id,
            "nombre": r.nombre,
            "host": str(r.host),
            "puerto": r.puerto,
            "usuario": r.usuario,
            "modelo_hardware": r.modelo_hardware or "MikroTik RouterOS",
            "ubicacion": r.ubicacion or "NOC Principal",
            "descripcion": r.descripcion,
            "modo_control": getattr(r, "modo_control", "simple_queue"),
            "modo_corte": getattr(r, "modo_corte", "address_list"),
            "activo": r.activo,
            "en_linea": en_linea,
            "latencia_ms": lat_ms,
            "total_sectores": len(sec_list),
            "total_clientes": sec_clientes,
            "clientes_activos": sec_activos,
            "clientes_suspendidos": sec_suspendidos,
            "sectores": sec_list,
        })

    for s in sectores_sin_router:
        total_clientes_global += s["total_clientes"]
        total_activos_global += s["clientes_activos"]
        total_suspendidos_global += s["clientes_suspendidos"]
        if s["en_linea"]:
            sectores_online_count += 1

    total_nodos = 1 + len(routers) + len(sectores)
    nodos_online = (1 if wan_ping.get("en_linea") else 0) + routers_online_count + sectores_online_count
    disponibilidad = round((nodos_online / max(total_nodos, 1)) * 100, 1)

    return {
        "resumen": {
            "total_nodos": total_nodos,
            "nodos_online": nodos_online,
            "total_routers": len(routers),
            "routers_online": routers_online_count,
            "total_sectores": len(sectores),
            "sectores_online": sectores_online_count,
            "total_clientes": total_clientes_global,
            "clientes_activos": total_activos_global,
            "clientes_suspendidos": total_suspendidos_global,
            "disponibilidad_pct": disponibilidad,
            "escaneado_en_vivo": escanear_ping,
        },
        "wan": {
            "nombre": "Enlace Troncal ISP (WAN)",
            "ip_referencia": "8.8.8.8",
            "en_linea": wan_ping.get("en_linea", True),
            "latencia_ms": wan_ping.get("latencia_ms"),
            "tipo": "Fibra Óptica / Microondas Troncal",
        },
        "routers": routers_dto,
        "sectores_sin_router": sectores_sin_router,
    }


_CACHE_SECTORES_EN_VIVO: dict = {}
_CACHE_TTL_SECTOR: float = 3.5  # Caché de 3.5s para no saturar la CPU de MikroTik con ráfagas


@router.get("/topologia/sector/{sector_id}/en-vivo")
async def consultar_sector_en_vivo(
    sector_id: int,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
    forzar: bool = False,
):
    """Consulta en vivo qué clientes de un sector están conectados usando el router y ping limitado."""
    ahora_ts = time.time()
    if not forzar and sector_id in _CACHE_SECTORES_EN_VIVO:
        cached_ts, cached_data = _CACHE_SECTORES_EN_VIVO[sector_id]
        if (ahora_ts - cached_ts) < _CACHE_TTL_SECTOR:
            return cached_data

    res = await db.execute(
        select(Sector)
        .where(Sector.id == sector_id)
        .options(selectinload(Sector.clientes).selectinload(Cliente.plan))
    )
    sec = res.scalar_one_or_none()
    if not sec:
        raise HTTPException(status_code=404, detail="Sector no encontrado")

    arp_activos = {}
    if sec.router_id:
        try:
            dto = await obtener_router_por_id(sec.router_id, db)

            def _fetch_mikrotik():
                api_mk = mikrotik_service.obtener_conexion_mikrotik(dto, timeout=1.8)
                try:
                    arps = list(api_mk.path("ip", "arp"))
                    ppp = list(api_mk.path("ppp", "active"))
                    try:
                        leases = list(api_mk.path("ip", "dhcp-server", "lease"))
                    except Exception:
                        leases = []
                    return arps, ppp, leases
                finally:
                    try:
                        api_mk.close()
                    except Exception:
                        pass

            arps, ppp, leases = await asyncio.to_thread(_fetch_mikrotik)
            for a in arps:
                addr = a.get("address")
                es_valido = not a.get("disabled") and a.get("complete") is True
                # En RouterOS 7, las entradas dinámicas activas tienen status 'reachable' o 'delay'.
                # Las entradas 'stale' son equipos que ya se desconectaron de la red.
                status_arp = str(a.get("status") or "").lower()
                es_activo_real = False
                if es_valido:
                    if a.get("dynamic") is True:
                        es_activo_real = status_arp in ("reachable", "delay")
                    else:
                        # Si es estática permanente, sólo marcar activo si no está en status 'stale'
                        es_activo_real = status_arp != "stale"
                if addr and es_activo_real:
                    arp_activos[addr] = a.get("mac-address")
            for p in ppp:
                addr = p.get("address")
                if addr:
                    arp_activos[addr] = p.get("caller-id")
            for l in leases:
                addr = l.get("active-address") or l.get("address")
                if addr and not l.get("disabled") and l.get("status") == "bound":
                    arp_activos[addr] = l.get("active-mac-address") or l.get("mac-address")
        except Exception:
            pass

    clientes_validos = [
        c for c in sec.clientes
        if str(getattr(c, "estado", "")).lower() != "cancelado"
    ]

    # Concurrencia acotada a máximo 6 pings en paralelo para no sobrecargar CPU MIPS de MikroTik
    semaforo = asyncio.Semaphore(6)

    async def _ping_limitado(ip: str):
        async with semaforo:
            return await ping_ip_async(ip, timeout=0.5)

    tareas_ping = []
    if sec.ip_antena:
        tareas_ping.append(_ping_limitado(str(sec.ip_antena)))
    else:
        tareas_ping.append(asyncio.sleep(0, result={"en_linea": sec.activo, "latencia_ms": None}))

    for c in clientes_validos:
        if c.ip_asignada:
            tareas_ping.append(_ping_limitado(str(c.ip_asignada)))
        else:
            tareas_ping.append(asyncio.sleep(0, result={"en_linea": False, "latencia_ms": None}))

    respuestas_ping = await asyncio.gather(*tareas_ping)
    ping_antena = respuestas_ping[0]
    pings_clientes = respuestas_ping[1:]

    clientes_dto = []
    for c, p in zip(clientes_validos, pings_clientes):
        ip_str = str(c.ip_asignada) if c.ip_asignada else None
        mac_detectada = arp_activos.get(ip_str) or c.antena_mac
        # Un cliente está en línea si:
        # 1. Responde ping ICMP directamente, ó
        # 2. Su IP está en arp_activos (tráfico ARP activo 'reachable' o DHCP lease 'bound' en RouterOS), ó
        # 3. Tiene sesión activa PPPoE en RouterOS
        online = bool(
            p.get("en_linea")
            or (ip_str and ip_str in arp_activos)
            or (c.tipo_conexion == "pppoe" and ip_str and ip_str in arp_activos)
        )
        lat = p.get("latencia_ms")
        # Si MikroTik confirma que está activo por ARP/DHCP pero el dispositivo descarta ICMP (ej. celular en reposo),
        # estimamos una latencia estándar de 4ms para calcular señal saludable.
        if online and lat is None:
            lat = 4.0

        if online:
            estado_senal = "buena" if (lat is None or lat < 35) else "regular"
            dbm = -50 - min(int((lat or 1.0) * 0.4), 28)
        else:
            estado_senal = "sin_conexion"
            dbm = None

        clientes_dto.append({
            "id": c.id,
            "nombre": c.nombre_completo,
            "ip": ip_str,
            "en_linea": online,
            "latencia_ms": lat if p.get("en_linea") else None,
            "mac": mac_detectada,
            "estadoSenal": estado_senal,
            "senalDbm": dbm,
            "plan": c.plan.nombre if c.plan else "Sin plan",
        })

    clientes_dto.sort(key=lambda x: (not x["en_linea"], x["nombre"]))

    online_count = sum(1 for c in clientes_dto if c["en_linea"])
    clientes_con_senal = [c for c in clientes_dto if c["senalDbm"] is not None]
    promedio_dbm = (
        round(sum(c["senalDbm"] for c in clientes_con_senal) / len(clientes_con_senal))
        if clientes_con_senal
        else None
    )

    resultado = {
        "sector_id": sec.id,
        "nombre": sec.nombre,
        "antena_en_linea": ping_antena.get("en_linea", sec.activo),
        "antena_latencia_ms": ping_antena.get("latencia_ms"),
        "total_clientes": len(clientes_dto),
        "clientes_online": online_count,
        "clientes_offline": len(clientes_dto) - online_count,
        "senal_promedio_dbm": promedio_dbm or -60,
        "clientes": clientes_dto,
    }
    _CACHE_SECTORES_EN_VIVO[sector_id] = (time.time(), resultado)
    return resultado


@router.patch("/{router_id}", response_model=RouterRead)
async def actualizar_router(
    router_id: int,
    data: RouterUpdate,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
) -> RouterRead:
    """Actualiza datos de conexión, modo de control o contraseña de un router."""
    db_router = await db.get(Router, router_id)
    if not db_router:
        raise HTTPException(status_code=404, detail=f"Router con ID {router_id} no encontrado.")

    update_data = data.model_dump(exclude_unset=True)

    if "host" in update_data and update_data["host"] is not None:
        update_data["host"] = _validar_ip_router(update_data["host"])

    nuevo_host = update_data.get("host", db_router.host)
    nuevo_puerto = update_data.get("puerto", db_router.puerto)
    if "host" in update_data or "puerto" in update_data:
        res_dup = await db.execute(
            select(Router).where(
                Router.id != router_id,
                func.lower(Router.host) == str(nuevo_host).lower(),
                Router.puerto == nuevo_puerto,
            )
        )
        if res_dup.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Ya existe otro router registrado con el host {nuevo_host}:{nuevo_puerto}.",
            )

    if "password" in update_data:
        pwd_val = update_data.pop("password")
        if pwd_val is not None:
            update_data["password_enc"] = encrypt_secret(pwd_val)

    for field, value in update_data.items():
        setattr(db_router, field, value)

    await db.flush()
    await db.refresh(db_router)
    return db_router


@router.delete("/{router_id}")
async def desactivar_router(
    router_id: int,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Elimina un router y desvincula los sectores que apuntaban a él."""
    db_router = await db.get(Router, router_id)
    if not db_router:
        raise HTTPException(status_code=404, detail=f"Router con ID {router_id} no encontrado.")

    nombre = db_router.nombre
    await db.execute(update(Sector).where(Sector.router_id == router_id).values(router_id=None))
    await db.delete(db_router)
    await db.flush()
    return {"mensaje": f"Router '{nombre}' (ID: {router_id}) eliminado correctamente."}


@router.get("/{router_id}/estado", response_model=RouterEstado)
async def estado_router(
    router_id: int,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
) -> RouterEstado:
    """Prueba la conexión al router y devuelve su estado y recursos actuales."""
    db_router = await db.get(Router, router_id)
    if not db_router:
        raise HTTPException(status_code=404, detail=f"Router con ID {router_id} no encontrado.")

    router_dto = await obtener_router_por_id(router_id, db)
    if not router_dto:
        return RouterEstado(
            router_id=router_id,
            router_nombre=db_router.nombre,
            host=str(db_router.host),
            puerto=db_router.puerto,
            estado="desactivado",
            error="El router está marcado como inactivo en el sistema.",
        )

    try:
        recursos = await asyncio.to_thread(mikrotik_service.obtener_recursos_router, router=router_dto, timeout=2.0)
        return RouterEstado(
            router_id=router_id,
            router_nombre=db_router.nombre,
            host=str(db_router.host),
            puerto=db_router.puerto,
            estado="conectado",
            recursos=recursos,
        )
    except Exception as e:
        return RouterEstado(
            router_id=router_id,
            router_nombre=db_router.nombre,
            host=str(db_router.host),
            puerto=db_router.puerto,
            estado="sin_conexion",
            error=detalle_error_router(e),
        )


async def _obtener_router_activo_req(
    router_id: int, db: AsyncSession, msg_inactivo: str = "El router está inactivo en el sistema."
):
    """Obtiene el router y sus credenciales descifradas exigiendo que esté activo."""
    db_router = await db.get(Router, router_id)
    if not db_router:
        raise HTTPException(status_code=404, detail=f"Router con ID {router_id} no encontrado.")
    router_dto = await obtener_router_por_id(router_id, db)
    if not router_dto:
        raise HTTPException(status_code=400, detail=msg_inactivo)
    return db_router, router_dto


@router.get("/{router_id}/morosos")
async def morosos_de_router(
    router_id: int,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
):
    """Lista los clientes suspendidos actualmente en el firewall de un router."""
    _, router_dto = await _obtener_router_activo_req(router_id, db, "El router está desactivado en el sistema.")
    try:
        return await asyncio.to_thread(mikrotik_service.listar_clientes_suspendidos_mikrotik, router=router_dto)
    except Exception as e:
        raise HTTPException(status_code=503, detail=detalle_error_router(e))


@router.post("/{router_id}/aprovisionar-walled-garden")
async def aprovisionar_walled_garden_router(
    router_id: int,
    ip_servidor_aviso: str,
    current_admin: AdminActual,
    puerto_servidor_aviso: int = 8000,
    db: AsyncSession = Depends(get_db),
):
    """Configura en el router las reglas para mostrar la pantalla de aviso de corte a morosos."""
    db_router, router_dto = await _obtener_router_activo_req(router_id, db)
    try:
        resultado = await asyncio.to_thread(
            mikrotik_service.aprovisionar_walled_garden,
            ip_servidor_aviso=ip_servidor_aviso,
            puerto_servidor_aviso=puerto_servidor_aviso,
            router=router_dto,
        )
        return {
            "mensaje": f"Walled Garden aprovisionado exitosamente en router '{db_router.nombre}'.",
            "router_id": router_id,
            "ip_servidor_aviso": ip_servidor_aviso,
            "puerto_servidor_aviso": puerto_servidor_aviso,
            "detalle": resultado,
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=detalle_error_router(e, "Error al comunicar con la API de RouterOS."),
        )


@router.get("/{router_id}/vecinos")
async def escanear_vecinos_router(
    router_id: int,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Escanea vecinos físicos en Capa 2 (MNDP / CDP / LLDP) mediante /ip/neighbor en RouterOS."""
    db_router, router_dto = await _obtener_router_activo_req(router_id, db)
    try:
        vecinos_raw = await asyncio.to_thread(mikrotik_service.escanear_vecinos_en_router, router=router_dto)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=detalle_error_router(e, "No se pudo consultar vecinos MNDP/LLDP en RouterOS."),
        )

    routers_bd = (await db.execute(select(Router))).scalars().all()
    sectores_bd = (await db.execute(select(Sector))).scalars().all()
    routers_por_ip = {str(r.host).strip(): r for r in routers_bd if r.host}
    sectores_por_ip = {str(s.ip_antena).strip(): s for s in sectores_bd if s.ip_antena}
    sectores_por_mac = {s.mac.strip().upper(): s for s in sectores_bd if s.mac}

    vecinos_resultado = []
    for v in vecinos_raw:
        ip_v = (v.get("ip") or "").strip()
        mac_v = (v.get("mac") or "").strip().upper()
        reg_como, reg_obj = (
            ("router", routers_por_ip[ip_v]) if ip_v and ip_v in routers_por_ip
            else ("sector", sectores_por_ip[ip_v]) if ip_v and ip_v in sectores_por_ip
            else ("sector", sectores_por_mac[mac_v]) if mac_v and mac_v in sectores_por_mac
            else (None, None)
        )
        vecinos_resultado.append({
            **v,
            "ya_registrado": reg_obj is not None,
            "registrado_como": reg_como,
            "nombre_registrado": reg_obj.nombre if reg_obj else None,
        })

    return {
        "router_id": router_id,
        "router_nombre": db_router.nombre,
        "total": len(vecinos_resultado),
        "vecinos": vecinos_resultado,
    }


@router.get("/{router_id}/detectar-configuracion")
async def detectar_configuracion_de_router(
    router_id: int,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Inspecciona un router MikroTik existente y sugiere su configuración de control, cortes y Queue Tree."""
    _, router_dto = await _obtener_router_activo_req(router_id, db)
    try:
        return await asyncio.to_thread(mikrotik_service.detectar_configuracion_router, router=router_dto)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=detalle_error_router(e, "No se pudo inspeccionar la configuración en RouterOS."),
        )


@router.get("/{router_id}/escanear-importacion")
async def escanear_importacion_router(
    router_id: int,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Lee colas, secretos PPPoE y listas del router para previsualizar clientes importables."""
    db_router, router_dto = await _obtener_router_activo_req(router_id, db)
    try:
        escaneo = await asyncio.to_thread(mikrotik_service.escanear_clientes_en_router, router=router_dto)
    except Exception as e:
        raise HTTPException(status_code=502, detail=detalle_error_router(e, "No se pudo conectar a la API de RouterOS."))

    clientes_bd = (await db.execute(select(Cliente))).scalars().all()
    ips_en_bd = {str(c.ip_asignada).strip(): c for c in clientes_bd if c.ip_asignada}
    pppoe_en_bd = {c.pppoe_usuario.strip(): c for c in clientes_bd if c.pppoe_usuario}

    planes = (await db.execute(select(Plan).where(Plan.activo == True).order_by(Plan.precio))).scalars().all()
    planes_data = [
        {
            "id": p.id,
            "nombre": p.nombre,
            "tecnologia": getattr(p.tecnologia, "value", p.tecnologia),
            "bajada_mbps": p.velocidad_bajada_mbps,
            "subida_mbps": p.velocidad_subida_mbps,
            "precio": float(p.precio),
        }
        for p in planes
    ]

    queues_resultado = []
    for q in escaneo.get("queues", []):
        plan_sugerido = next(
            (p for p in planes_data if p["bajada_mbps"] == q.get("bajada_mbps") and p["tecnologia"] == "inalambrico"),
            planes_data[0] if planes_data else None,
        )
        queues_resultado.append(_marcar_item_importacion(q, ips_en_bd.get(q.get("ip")), plan_sugerido))

    secrets_resultado = []
    plan_fibra = next((p for p in planes_data if p["tecnologia"] == "fibra_optica"), planes_data[0] if planes_data else None)
    for s in escaneo.get("secrets", []):
        secrets_resultado.append(_marcar_item_importacion(s, pppoe_en_bd.get(s.get("usuario")), plan_fibra))

    address_lists_resultado = []
    for a in escaneo.get("address_lists", []):
        lista_nom = (a.get("lista") or "").lower()
        plan_sugerido = next(
            (p for p in planes_data if str(p["bajada_mbps"]) in lista_nom or p["nombre"].lower() in lista_nom),
            planes_data[0] if planes_data else None,
        )
        address_lists_resultado.append(_marcar_item_importacion(a, ips_en_bd.get(a.get("ip")), plan_sugerido))

    queue_tree_resultado = []
    for qt in escaneo.get("queue_tree", []):
        plan_sugerido = next(
            (p for p in planes_data if p["bajada_mbps"] == qt.get("bajada_mbps")),
            planes_data[0] if planes_data else None,
        )
        queue_tree_resultado.append(_marcar_item_importacion(qt, ips_en_bd.get(qt.get("ip")), plan_sugerido))

    return {
        "router_id": router_id,
        "router_nombre": db_router.nombre,
        "router_modo_control": getattr(db_router, "modo_control", "simple_queue"),
        "total_queues": len(queues_resultado),
        "total_secrets": len(secrets_resultado),
        "total_address_lists": len(address_lists_resultado),
        "total_queue_tree": len(queue_tree_resultado),
        "queues": queues_resultado,
        "secrets": secrets_resultado,
        "address_lists": address_lists_resultado,
        "queue_tree": queue_tree_resultado,
        "planes": planes_data,
    }


@router.post("/{router_id}/importar-clientes")
async def importar_clientes_desde_router(
    router_id: int,
    data: ImportarClientesRequest,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Importa al catálogo de clientes los registros seleccionados desde el router omitiendo duplicados."""
    db_router = await db.get(Router, router_id)
    if not db_router:
        raise HTTPException(status_code=404, detail=f"Router con ID {router_id} no encontrado.")

    tipo_default = (await db.execute(select(TipoCliente).where(TipoCliente.codigo == "inter01").limit(1))).scalar_one_or_none()
    tipo_id = tipo_default.id if tipo_default else 1

    importados = 0
    ignorados = 0
    hoy = date.today()
    ips_vistas: set[str] = set()
    usuarios_vistos: set[str] = set()

    usuarios_sin_password = {
        item.usuario.strip()
        for item in data.elementos
        if item.usuario and item.usuario.strip() and not (item.password and item.password.strip())
    }
    passwords_router: dict[str, str] = {}
    if usuarios_sin_password:
        try:
            passwords_router = await asyncio.to_thread(
                mikrotik_service.obtener_passwords_pppoe_router,
                db_router,
                usuarios_sin_password,
            )
        except Exception:
            passwords_router = {}

    for item in data.elementos:
        ip_limpia = None
        if item.ip:
            ip_str = item.ip.split("/")[0].strip()
            try:
                ipaddress.ip_address(ip_str)
                ip_limpia = ip_str
            except ValueError:
                ip_limpia = None

        if ip_limpia:
            if ip_limpia in ips_vistas:
                ignorados += 1
                continue
            res_ip = await db.execute(select(Cliente).where(Cliente.ip_asignada == cast(ip_limpia, INET)))
            if res_ip.scalar_one_or_none():
                ips_vistas.add(ip_limpia)
                ignorados += 1
                continue

        usuario_limpio = item.usuario.strip() if item.usuario and item.usuario.strip() else None
        if usuario_limpio:
            if usuario_limpio in usuarios_vistos:
                ignorados += 1
                continue
            res_u = await db.execute(select(Cliente).where(Cliente.pppoe_usuario == usuario_limpio))
            if res_u.scalar_one_or_none():
                usuarios_vistos.add(usuario_limpio)
                ignorados += 1
                continue

        nombre_limpio = item.nombre.replace("TSEE_", "").replace("_", " ").strip()
        if not nombre_limpio or len(nombre_limpio) < 2:
            nombre_limpio = f"Cliente WinBox {ip_limpia or item.usuario or ''}".strip()

        plan_valido_id = None
        if item.plan_id:
            plan_obj = await db.get(Plan, item.plan_id)
            if plan_obj:
                plan_valido_id = plan_obj.id

        sector_valido_id = None
        if item.sector_id:
            sector_obj = await db.get(Sector, item.sector_id)
            if sector_obj:
                sector_valido_id = sector_obj.id

        if not sector_valido_id:
            sec_def = (await db.execute(select(Sector).where(Sector.router_id == router_id).limit(1))).scalar_one_or_none()
            if not sec_def:
                sec_def = Sector(
                    nombre=f"Sector {db_router.nombre}",
                    descripcion=f"Sector asignado al router {db_router.nombre}",
                    router_id=router_id,
                    activo=True,
                )
                db.add(sec_def)
                await db.flush()
            sector_valido_id = sec_def.id

        dia_cobro = 15
        if hoy.day < dia_cobro:
            proximo_venc = hoy.replace(day=dia_cobro)
        else:
            mes_sig = (hoy.month % 12) + 1
            ano_sig = hoy.year + (1 if hoy.month == 12 else 0)
            proximo_venc = hoy.replace(year=ano_sig, month=mes_sig, day=dia_cobro)

        router_modo = getattr(db_router, "modo_control", "simple_queue")
        tipo_item = (item.tipo or "auto").strip().lower()
        if tipo_item == "pppoe":
            tipo_conexion_final = "pppoe"
        elif tipo_item == "address_list":
            tipo_conexion_final = "auto"
        elif tipo_item == router_modo:
            tipo_conexion_final = "auto"
        elif tipo_item in ("auto", "simple_queue", "pcq_address_list", "queue_tree_cliente", "solo_corte"):
            tipo_conexion_final = tipo_item
        else:
            tipo_conexion_final = "auto"

        titular = Titular(
            nombre_completo=nombre_limpio,
            telefono="0000000000",
            direccion_fiscal="Importado desde WinBox / RouterOS",
        )
        db.add(titular)
        await db.flush()

        password_plano = (
            item.password.strip()
            if item.password and item.password.strip()
            else (passwords_router.get(usuario_limpio) if usuario_limpio else None)
        )

        nuevo_cliente = Cliente(
            titular_id=titular.id,
            titular=titular,
            direccion="Importado desde WinBox / RouterOS",
            tipo_cliente_id=tipo_id,
            tipo_conexion=tipo_conexion_final,
            ip_asignada=ip_limpia,
            pppoe_usuario=usuario_limpio,
            pppoe_password=password_plano or None,
            plan_id=plan_valido_id,
            precio_contratado=item.precio_contratado or 350.0,
            modalidad_cobro="mensual",
            fecha_instalacion=hoy,
            dia_ancla=dia_cobro,
            fecha_vencimiento=proximo_venc,
            estado=EstadoClienteEnum.activo,
            sector_id=sector_valido_id,
        )
        db.add(nuevo_cliente)
        if ip_limpia:
            ips_vistas.add(ip_limpia)
        if usuario_limpio:
            usuarios_vistos.add(usuario_limpio)
        importados += 1

    await db.commit()

    return {
        "mensaje": f"Proceso finalizado: {importados} clientes importados exitosamente, {ignorados} omitidos por duplicidad.",
        "importados": importados,
        "ignorados": ignorados,
        "router_id": router_id,
    }
