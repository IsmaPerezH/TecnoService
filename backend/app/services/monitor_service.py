import asyncio
import ipaddress
import platform
import re
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc, func

from app.database import AsyncSessionLocal
from app.models.clientes import Sector, Cliente, EstadoClienteEnum
from app.models.monitoreo import SectorIncidente

_PING_SEMAPHORE = asyncio.Semaphore(24)
MAX_MUESTRA_PING_POR_SECTOR = 20
_HOSTNAME_PING_REGEX = re.compile(
    r"^(?=.{1,253}$)(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))+$"
)


async def ping_ip_async(ip: str, timeout: float = 1.0) -> Dict:
    if not ip or ip in ("Sin IP", "None", ""):
        return {"ip": ip, "en_linea": False, "latencia_ms": None}

    host_raw = str(ip).strip()
    if not host_raw or host_raw.startswith("-") or any(c.isspace() for c in host_raw):
        return {"ip": ip, "en_linea": False, "latencia_ms": None}

    try:
        ip_limpia = str(ipaddress.ip_address(host_raw))
    except ValueError:
        if not re.fullmatch(r"[\d.]+", host_raw) and _HOSTNAME_PING_REGEX.fullmatch(host_raw):
            ip_limpia = host_raw.lower()
        else:
            return {"ip": ip, "en_linea": False, "latencia_ms": None}

    es_windows = platform.system().lower() == "windows"
    if es_windows:
        cmd = ["ping", "-n", "1", "-w", str(int(timeout * 1000)), ip_limpia]
    else:
        cmd = ["ping", "-c", "1", "-W", str(int(timeout)), ip_limpia]

    try:
        async with _PING_SEMAPHORE:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout + 0.5)
        salida = stdout.decode("cp1252" if es_windows else "utf-8", errors="ignore")

        if proc.returncode == 0:
            match = re.search(
                r"tiempo[<=](\d+)ms" if es_windows else r"time=(\d+(\.\d+)?)",
                salida,
                re.IGNORECASE,
            )
            latencia = float(match.group(1)) if match else 1.0
            return {"ip": ip, "en_linea": True, "latencia_ms": latencia}
        return {"ip": ip, "en_linea": False, "latencia_ms": None}
    except Exception:
        return {"ip": ip, "en_linea": False, "latencia_ms": None}


async def escanear_salud_sector(sector: Sector, db: AsyncSession) -> Dict:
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

    if (total_clientes >= 2 and pct_offline >= umbral) or (res_antena and not antena_online):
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
        if not inc:
            inc = SectorIncidente(
                sector_id=sector.id,
                estado_falla="abierto",
                tipo_falla="caida_torre" if (res_antena and not antena_online) else "caida_masiva",
                total_clientes=total_clientes,
                clientes_afectados=offline,
                porcentaje_afectacion=Decimal(str(pct_offline)),
                iniciado_en=ahora,
                notas=f"Detección automática: {offline} de {total_clientes} clientes caídos ({pct_offline}%).",
            )
            db.add(inc)
            await db.flush()

        inc_dict = {
            "id": inc.id,
            "tipo": inc.tipo_falla,
            "iniciado_en": inc.iniciado_en.isoformat(),
            "afectados": offline,
        }
    elif inc:
        inc.estado_falla = "resuelto"
        inc.resuelto_en = ahora
        duracion = int((ahora - inc.iniciado_en).total_seconds() / 60)
        inc.duracion_minutos = max(duracion, 1)
        inc.notas = (inc.notas or "") + f" Resuelto automáticamente el {ahora.strftime('%d/%m/%Y %H:%M')}."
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

        async def _escanear(sector: Sector) -> Dict:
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
