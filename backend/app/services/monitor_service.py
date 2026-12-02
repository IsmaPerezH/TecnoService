"""Verifica conectividad de clientes y antenas mediante ping ICMP."""

import asyncio
import ipaddress
import logging
import platform
import re
import shutil
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select, desc, func

from app.database import AsyncSessionLocal
from app.models.clientes import Sector, Cliente, EstadoClienteEnum
from app.models.monitoreo import SectorIncidente
from app.models.routers import Router
from app.models.usuarios import LogAuditoria

logger = logging.getLogger(__name__)
_PING_SEMAPHORE = asyncio.Semaphore(24)
MAX_CONCURRENCIA_DB_NOC = 5
MAX_MUESTRA_PING_POR_SECTOR = 20
_HOSTNAME_PING_REGEX = re.compile(
    r"^(?=.{1,253}$)(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))+$"
)


def validar_ip_monitoreable(ip_raw: str | None) -> tuple[bool, Optional[str]]:
    """Valida que una IP sea unicast utilizable para un equipo/host (descarta red .0, broadcast .255, loopback, etc.)."""
    raw = str(ip_raw or "").strip()
    if not raw or raw in ("Sin IP", "None"):
        return False, "Vacía o sin asignar"
    sin_cidr = raw.split("/", 1)[0].strip()
    try:
        ip_obj = ipaddress.ip_address(sin_cidr)
    except ValueError:
        return False, "Formato de dirección IP inválido"
    if ip_obj.is_unspecified:
        return False, "Dirección no especificada (0.0.0.0)"
    if ip_obj.is_loopback:
        return False, "Dirección loopback local"
    if ip_obj.is_multicast:
        return False, "Dirección multicast no monitoreable"
    if ip_obj.is_link_local:
        return False, "Dirección link-local (169.254.x.x)"
    if isinstance(ip_obj, ipaddress.IPv4Address):
        ultimo_octeto = ip_obj.packed[-1]
        if ultimo_octeto == 0:
            return False, "Dirección de red (termina en .0)"
        if ultimo_octeto == 255:
            return False, "Dirección de broadcast (termina en .255)"
    return True, None


def _ejecutar_ping_sync(cmd: list[str], timeout_seg: float, es_windows: bool) -> tuple[int, bytes]:
    """Ejecuta el comando ping del sistema sin abrir ventana en Windows."""
    kwargs = {"capture_output": True, "timeout": timeout_seg}
    if es_windows and hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    res = subprocess.run(cmd, **kwargs)
    return res.returncode, res.stdout or b""


async def ping_ip_async(ip: str, timeout: float = 1.0) -> Dict:
    """Envía un ping a una IP o dominio válido y devuelve si responde y su latencia."""
    if not ip or ip in ("Sin IP", "None", ""):
        return {"ip": ip, "en_linea": False, "latencia_ms": None}

    host_raw = str(ip).strip()
    if not host_raw or host_raw.startswith("-") or any(c.isspace() for c in host_raw):
        return {"ip": ip, "en_linea": False, "latencia_ms": None}

    sin_cidr = host_raw.split("/", 1)[0].strip()
    try:
        ipaddress.ip_address(sin_cidr)
        valida, _ = validar_ip_monitoreable(sin_cidr)
        if not valida:
            return {"ip": ip, "en_linea": False, "latencia_ms": None}
        ip_limpia = sin_cidr
    except ValueError:
        if not re.fullmatch(r"[\d.]+", host_raw) and _HOSTNAME_PING_REGEX.fullmatch(host_raw):
            ip_limpia = host_raw.lower()
        else:
            return {"ip": ip, "en_linea": False, "latencia_ms": None}

    es_windows = platform.system().lower() == "windows"
    if es_windows:
        cmd = ["ping", "-n", "1", "-w", str(max(200, int(timeout * 1000))), ip_limpia]
    else:
        cmd = ["ping", "-c", "1", "-W", str(max(1, int(round(timeout)))), ip_limpia]

    try:
        async with _PING_SEMAPHORE:
            if es_windows:
                try:
                    returncode, stdout = await asyncio.to_thread(
                        _ejecutar_ping_sync, cmd, timeout + 0.5, True
                    )
                except subprocess.TimeoutExpired:
                    return {"ip": ip, "en_linea": False, "latencia_ms": None}
            else:
                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                try:
                    stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout + 0.5)
                except asyncio.TimeoutError:
                    try:
                        proc.kill()
                    except ProcessLookupError:
                        pass
                    await proc.wait()
                    return {"ip": ip, "en_linea": False, "latencia_ms": None}
                returncode = proc.returncode
        salida = stdout.decode("cp1252" if es_windows else "utf-8", errors="ignore")

        if returncode == 0:
            match = re.search(
                r"(?:tiempo|time)[<=]\s*(\d+(?:\.\d+)?)\s*ms" if es_windows else r"time=(\d+(\.\d+)?)",
                salida,
                re.IGNORECASE,
            )
            latencia = float(match.group(1)) if match else 1.0
            return {"ip": ip, "en_linea": True, "latencia_ms": latencia}
        return {"ip": ip, "en_linea": False, "latencia_ms": None}
    except Exception as exc:
        logger.warning("Error ejecutando ping a %s: %r", ip_limpia, exc)
        return {"ip": ip, "en_linea": False, "latencia_ms": None}


async def escanear_salud_sector(sector: Sector, db: AsyncSession) -> Dict:
    """Verifica antena y muestra de clientes del sector y abre o cierra incidentes automáticamente."""
    filtro_sector = (
        Cliente.sector_id == sector.id,
        Cliente.estado.in_([EstadoClienteEnum.activo, EstadoClienteEnum.pendiente]),
        Cliente.ip_asignada.isnot(None),
    )
    total_clientes = int((await db.execute(select(func.count(Cliente.id)).where(*filtro_sector))).scalar() or 0)
    res_ips = await db.execute(
        select(Cliente.ip_asignada)
        .where(*filtro_sector)
        .order_by(Cliente.id.asc())
        .limit(MAX_MUESTRA_PING_POR_SECTOR)
    )
    ips_muestra = res_ips.scalars().all()

    tareas = []
    tarea_antena = ping_ip_async(str(sector.ip_antena)) if sector.ip_antena else None
    if tarea_antena:
        tareas.append(tarea_antena)
    for ip_c in ips_muestra:
        tareas.append(ping_ip_async(str(ip_c)))

    resultados = await asyncio.gather(*tareas) if tareas else []

    if tarea_antena and resultados:
        res_antena = resultados[0]
        res_clientes = resultados[1:]
    else:
        res_antena = None
        res_clientes = resultados

    sample_n = len(res_clientes)
    sample_online = sum(1 for r in res_clientes if r["en_linea"])
    if total_clientes == sample_n:
        online = sample_online
    elif sample_n > 0:
        online = min(total_clientes, round(total_clientes * (sample_online / sample_n)))
    else:
        online = 0
    offline = max(0, total_clientes - online)

    latencias = [r["latencia_ms"] for r in res_clientes if r["en_linea"] and r["latencia_ms"] is not None]
    lat_prom = round(sum(latencias) / len(latencias), 1) if latencias else None

    pct_online = round((online / total_clientes) * 100, 1) if total_clientes > 0 else 100.0
    pct_offline = round(100.0 - pct_online, 1)

    antena_online = res_antena["en_linea"] if res_antena else True
    umbral = sector.umbral_caida_pct or 70

    # Solo declarar caída de sector/incidente operativo cuando existen suscriptores asignados al sector.
    if total_clientes >= 1 and (
        (total_clientes >= 2 and pct_offline >= umbral)
        or (res_antena and not antena_online)
    ):
        estado_noc = "caido"
    elif total_clientes >= 3 and pct_offline >= 30:
        estado_noc = "degradado"
    else:
        estado_noc = "operativo"

    ahora = datetime.now(timezone.utc)
    res_inc = await db.execute(
        select(SectorIncidente)
        .where(SectorIncidente.sector_id == sector.id, SectorIncidente.estado_falla == "abierto")
        .order_by(desc(SectorIncidente.iniciado_en))
    )
    inc = res_inc.scalars().first()
    inc_dict = None

    if estado_noc == "caido":
        tipo_detectado = "caida_torre" if (res_antena and not antena_online) else "caida_masiva"
        if not inc:
            try:
                async with db.begin_nested():
                    inc = SectorIncidente(
                        sector_id=sector.id,
                        estado_falla="abierto",
                        tipo_falla=tipo_detectado,
                        total_clientes=total_clientes,
                        clientes_afectados=offline,
                        porcentaje_afectacion=Decimal(str(pct_offline)),
                        iniciado_en=ahora,
                        notas=f"Detección automática: {offline} de {total_clientes} clientes caídos ({pct_offline}%).",
                    )
                    db.add(inc)
                    await db.flush()
            except IntegrityError:
                inc = (
                    await db.execute(
                        select(SectorIncidente)
                        .where(SectorIncidente.sector_id == sector.id, SectorIncidente.estado_falla == "abierto")
                        .order_by(desc(SectorIncidente.iniciado_en))
                    )
                ).scalars().first()
        else:
            inc.total_clientes = total_clientes
            inc.clientes_afectados = offline
            inc.porcentaje_afectacion = Decimal(str(pct_offline))
            await db.flush()

        if inc:
            inc_dict = {
                "id": inc.id,
                "tipo": inc.tipo_falla,
                "iniciado_en": inc.iniciado_en.isoformat(),
                "afectados": offline,
            }
    elif inc:
        es_sin_clientes = total_clientes == 0
        inc.estado_falla = "falso_positivo" if es_sin_clientes else "resuelto"
        inc.resuelto_en = ahora
        inicio_inc = inc.iniciado_en
        if inicio_inc.tzinfo is None:
            inicio_inc = inicio_inc.replace(tzinfo=timezone.utc)
        duracion = int((ahora - inicio_inc).total_seconds() / 60)
        inc.duracion_minutos = 0 if es_sin_clientes else max(duracion, 1)
        etiqueta = "Cerrado como falso positivo (sector sin clientes)" if es_sin_clientes else "Resuelto automáticamente"
        inc.notas = (inc.notas or "") + f" {etiqueta} el {ahora.strftime('%d/%m/%Y %H:%M')}."
        await db.flush()

    return {
        "sector_id": sector.id,
        "sector_nombre": sector.nombre,
        "ubicacion": sector.ubicacion,
        "ip_antena": str(sector.ip_antena) if sector.ip_antena else None,
        "antena_en_linea": antena_online if res_antena else None,
        "total_clientes": total_clientes,
        "clientes_online": online,
        "clientes_offline": offline,
        "porcentaje_online": pct_online,
        "estado_noc": estado_noc,
        "latencia_ms_promedio": lat_prom,
        "incidente_activo": inc_dict,
    }


_NOC_CACHE_DATA: Optional[Dict] = None
_NOC_CACHE_TIMESTAMP: float = 0.0
_NOC_CACHE_TTL_SECONDS: float = 120.0
_NOC_SCAN_LOCK = asyncio.Lock()


async def obtener_tablero_completo_noc(db: AsyncSession, forzar_recarga: bool = False) -> Dict:
    """Devuelve el estado de salud de todos los sectores usando caché de 2 minutos."""
    global _NOC_CACHE_DATA, _NOC_CACHE_TIMESTAMP
    ahora_ts = datetime.now(timezone.utc).timestamp()

    if not forzar_recarga and _NOC_CACHE_DATA is not None:
        if (ahora_ts - _NOC_CACHE_TIMESTAMP) < _NOC_CACHE_TTL_SECONDS or _NOC_SCAN_LOCK.locked():
            return _NOC_CACHE_DATA

    async with _NOC_SCAN_LOCK:
        ahora_ts = datetime.now(timezone.utc).timestamp()
        if not forzar_recarga and _NOC_CACHE_DATA is not None:
            if (ahora_ts - _NOC_CACHE_TIMESTAMP) < _NOC_CACHE_TTL_SECONDS:
                return _NOC_CACHE_DATA

        res_sec = await db.execute(select(Sector).where(Sector.activo == True).order_by(Sector.id))
        sectores = res_sec.scalars().all()

        sem_db = asyncio.Semaphore(MAX_CONCURRENCIA_DB_NOC)

        async def _escanear(sector: Sector) -> Dict:
            async with sem_db:
                async with AsyncSessionLocal() as sesion:
                    res = await escanear_salud_sector(sector, sesion)
                    await sesion.commit()
                    return res

        resultados = await asyncio.gather(*[_escanear(s) for s in sectores]) if sectores else []

        operativos = sum(1 for r in resultados if r["estado_noc"] == "operativo")
        degradados = sum(1 for r in resultados if r["estado_noc"] == "degradado")
        caidos = sum(1 for r in resultados if r["estado_noc"] == "caido")
        total_sec = len(resultados)

        disponibilidad = round((operativos / total_sec * 100), 1) if total_sec > 0 else 100.0

        tablero = {
            "total_sectores": total_sec,
            "sectores_operativos": operativos,
            "sectores_degradados": degradados,
            "sectores_caidos": caidos,
            "disponibilidad_global": disponibilidad,
            "fecha_escaneo": datetime.now(timezone.utc),
            "sectores": resultados,
        }

        _NOC_CACHE_DATA = tablero
        _NOC_CACHE_TIMESTAMP = datetime.now(timezone.utc).timestamp()
        return tablero


def info_entorno_monitoreo() -> dict:
    so = platform.system()
    ping_bin = shutil.which("ping")
    return {
        "sistema_operativo": so,
        "ping_disponible": bool(ping_bin),
        "ruta_ping": ping_bin,
    }


async def auditar_ips_sistema(db: AsyncSession) -> dict:
    clientes = (
        await db.execute(select(Cliente).where(Cliente.estado != EstadoClienteEnum.cancelado))
    ).scalars().all()
    sectores = (await db.execute(select(Sector).where(Sector.activo == True))).scalars().all()
    routers = (await db.execute(select(Router).where(Router.activo == True))).scalars().all()

    invalidas: list[dict] = []
    por_ip_cliente: dict[str, list[dict]] = defaultdict(list)
    por_ip_sector: dict[str, list[dict]] = defaultdict(list)

    for c in clientes:
        if c.ip_asignada:
            ip_s = str(c.ip_asignada).split("/", 1)[0].strip()
            ok, motivo = validar_ip_monitoreable(ip_s)
            if not ok:
                invalidas.append({
                    "entidad": "cliente",
                    "id": c.id,
                    "campo": "ip_asignada",
                    "nombre": c.nombre_completo,
                    "ip": ip_s,
                    "motivo": motivo,
                    "limpiable": True,
                })
            else:
                por_ip_cliente[ip_s].append({"id": c.id, "nombre": c.nombre_completo})
        if c.antena_ip:
            ip_a = str(c.antena_ip).split("/", 1)[0].strip()
            ok_a, motivo_a = validar_ip_monitoreable(ip_a)
            if not ok_a:
                invalidas.append({
                    "entidad": "cliente",
                    "id": c.id,
                    "campo": "antena_ip",
                    "nombre": c.nombre_completo,
                    "ip": ip_a,
                    "motivo": motivo_a,
                    "limpiable": True,
                })

    for s in sectores:
        if s.ip_antena:
            ip_s = str(s.ip_antena).split("/", 1)[0].strip()
            ok, motivo = validar_ip_monitoreable(ip_s)
            if not ok:
                invalidas.append({
                    "entidad": "sector",
                    "id": s.id,
                    "campo": "ip_antena",
                    "nombre": s.nombre,
                    "ip": ip_s,
                    "motivo": motivo,
                    "limpiable": True,
                })
            else:
                por_ip_sector[ip_s].append({"id": s.id, "nombre": s.nombre})

    for r in routers:
        if r.host:
            host_s = str(r.host).split("/", 1)[0].strip()
            try:
                ipaddress.ip_address(host_s)
                ok, motivo = validar_ip_monitoreable(host_s)
                if not ok:
                    invalidas.append({
                        "entidad": "router",
                        "id": r.id,
                        "campo": "host",
                        "nombre": r.nombre,
                        "ip": host_s,
                        "motivo": motivo,
                        "limpiable": False,
                    })
            except ValueError:
                pass

    duplicadas = [
        {"entidad": "cliente", "ip": ip, "registros": regs}
        for ip, regs in sorted(por_ip_cliente.items())
        if len(regs) > 1
    ] + [
        {"entidad": "sector", "ip": ip, "registros": regs}
        for ip, regs in sorted(por_ip_sector.items())
        if len(regs) > 1
    ]

    return {
        "entorno": info_entorno_monitoreo(),
        "resumen": {
            "clientes_revisados": len(clientes),
            "sectores_revisados": len(sectores),
            "routers_revisados": len(routers),
            "total_invalidas": len(invalidas),
            "total_duplicadas": len(duplicadas),
            "limpiables": sum(1 for x in invalidas if x["limpiable"]),
        },
        "invalidas": invalidas,
        "duplicadas": duplicadas,
    }


async def limpiar_ips_invalidas(db: AsyncSession, usuario_id: int) -> dict:
    auditoria = await auditar_ips_sistema(db)
    limpiados: list[dict] = []

    for item in auditoria["invalidas"]:
        if not item["limpiable"]:
            continue
        if item["entidad"] == "cliente":
            obj = await db.get(Cliente, item["id"])
            if obj:
                setattr(obj, item["campo"], None)
                limpiados.append(item)
        elif item["entidad"] == "sector":
            obj = await db.get(Sector, item["id"])
            if obj:
                obj.ip_antena = None
                limpiados.append(item)

    if limpiados:
        db.add(LogAuditoria(
            usuario_id=usuario_id,
            accion="LIMPIEZA_IPS_INVALIDAS",
            modulo="MONITOREO",
            referencia_tabla="clientes_sectores",
            datos_nuevos={"total": len(limpiados), "registros": limpiados[:50]},
        ))
        await db.flush()

    return {
        "limpiados": len(limpiados),
        "detalle": limpiados,
    }
