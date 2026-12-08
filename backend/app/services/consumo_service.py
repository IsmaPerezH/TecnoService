"""Recolecta y consulta el historial de consumo de internet por cliente (24h, 7d, 30d)."""

import asyncio
import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo
from typing import Optional

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal
from app.models.clientes import Cliente, EstadoClienteEnum, Plan
from app.models.monitoreo import ConsumoCliente
from app.services import mikrotik_service
from app.services.router_resolver import obtener_router_de_cliente

logger = logging.getLogger(__name__)

RETENCION_DIAS = 35
INTERVALO_SEGUNDOS = 300


def _parsear_bytes(bytes_total: str | None) -> tuple[int, int]:
    """RouterOS devuelve 'subida/bajada' en bytes acumulados."""
    if not bytes_total or "/" not in str(bytes_total):
        return 0, 0
    partes = str(bytes_total).split("/", 1)
    try:
        sub = max(0, int(partes[0].strip()))
        baj = max(0, int(partes[1].strip()))
        return sub, baj
    except (ValueError, TypeError):
        return 0, 0


def _calcular_delta(actual: int, anterior: int, bps: float, segundos: float) -> int:
    """Calcula bytes consumidos en el intervalo; si el contador se reinició estima con bps."""
    if actual > 0 and anterior > 0 and actual >= anterior:
        return actual - anterior
    if actual > 0 and anterior == 0:
        # Primera lectura: estimar según tasa actual para no inflar con el acumulado histórico
        return max(0, int((bps / 8.0) * min(segundos, INTERVALO_SEGUNDOS)))
    if bps > 0:
        return max(0, int((bps / 8.0) * min(segundos, INTERVALO_SEGUNDOS)))
    return 0


async def _ultimas_muestras(db: AsyncSession, ids: list[int]) -> dict[int, ConsumoCliente]:
    """Obtiene la última muestra guardada para cada cliente indicado."""
    if not ids:
        return {}
    subq = (
        select(
            ConsumoCliente.cliente_id,
            func.max(ConsumoCliente.id).label("max_id"),
        )
        .where(ConsumoCliente.cliente_id.in_(ids))
        .group_by(ConsumoCliente.cliente_id)
        .subquery()
    )
    rows = (
        await db.execute(
            select(ConsumoCliente).join(subq, ConsumoCliente.id == subq.c.max_id)
        )
    ).scalars().all()
    return {r.cliente_id: r for r in rows}


async def _guardar_muestra(
    db: AsyncSession,
    cliente_id: int,
    lectura: dict,
    previa: Optional[ConsumoCliente],
    ahora: datetime,
) -> ConsumoCliente:
    cont_sub, cont_baj = _parsear_bytes(lectura.get("bytes_total"))
    baj_mbps = round(float(lectura.get("bajada_mbps") or 0), 2)
    sub_mbps = round(float(lectura.get("subida_mbps") or 0), 2)
    baj_bps = float(lectura.get("bajada_bps") or 0)
    sub_bps = float(lectura.get("subida_bps") or 0)

    segundos = (
        max(10.0, (ahora - previa.fecha).total_seconds())
        if previa and previa.fecha
        else float(INTERVALO_SEGUNDOS)
    )
    delta_baj = _calcular_delta(cont_baj, previa.contador_bajada if previa else 0, baj_bps, segundos)
    delta_sub = _calcular_delta(cont_sub, previa.contador_subida if previa else 0, sub_bps, segundos)

    muestra = ConsumoCliente(
        cliente_id=cliente_id,
        fecha=ahora,
        bajada_mbps=Decimal(str(baj_mbps)),
        subida_mbps=Decimal(str(sub_mbps)),
        bytes_bajada=delta_baj,
        bytes_subida=delta_sub,
        contador_bajada=cont_baj,
        contador_subida=cont_sub,
    )
    db.add(muestra)
    return muestra


async def muestrear_cliente_ahora(db: AsyncSession, cliente: Cliente) -> dict:
    """Consulta el router del cliente y guarda una muestra inmediata en su historial."""
    router_dto = await obtener_router_de_cliente(cliente, db)
    if not router_dto:
        return {"guardado": False, "motivo": "Sin router MikroTik asignado."}

    ip_str = str(cliente.ip_asignada) if cliente.ip_asignada else None
    if not ip_str and not cliente.pppoe_usuario:
        return {"guardado": False, "motivo": "El cliente no tiene IP ni usuario PPPoE."}

    lectura = await asyncio.to_thread(
        mikrotik_service.obtener_trafico_cola_cliente,
        target_ip=ip_str,
        pppoe_usuario=cliente.pppoe_usuario,
        router=router_dto,
    )
    ahora = datetime.now(timezone.utc)
    previas = await _ultimas_muestras(db, [cliente.id])
    muestra = await _guardar_muestra(db, cliente.id, lectura, previas.get(cliente.id), ahora)
    await db.commit()
    return {
        "guardado": True,
        "bajada_mbps": float(muestra.bajada_mbps),
        "subida_mbps": float(muestra.subida_mbps),
        "bytes_bajada": int(muestra.bytes_bajada),
        "bytes_subida": int(muestra.bytes_subida),
    }


async def recolectar_consumo_clientes() -> dict:
    """Toma una muestra de tráfico de todos los clientes activos agrupando consultas por router."""
    async with AsyncSessionLocal() as db:
        clientes = (
            await db.execute(
                select(Cliente).where(Cliente.estado == EstadoClienteEnum.activo)
            )
        ).scalars().all()

        elegibles = [c for c in clientes if c.ip_asignada or c.pppoe_usuario]
        if not elegibles:
            return {"muestras": 0, "routers": 0}

        plan_ids = {c.plan_id for c in elegibles if c.plan_id}
        planes = {}
        if plan_ids:
            for p in (await db.execute(select(Plan).where(Plan.id.in_(plan_ids)))).scalars().all():
                planes[p.id] = p

        por_router = {}
        for cli in elegibles:
            r_dto = await obtener_router_de_cliente(cli, db)
            if not r_dto:
                continue
            r_key = getattr(r_dto, "id", None) or getattr(r_dto, "host", "default")
            if r_key not in por_router:
                por_router[r_key] = (r_dto, [])
            plan = planes.get(cli.plan_id)
            por_router[r_key][1].append(
                {
                    "cliente_id": cli.id,
                    "ip": str(cli.ip_asignada) if cli.ip_asignada else None,
                    "pppoe_usuario": cli.pppoe_usuario,
                    "bajada_mbps": int(plan.velocidad_bajada_mbps) if plan else 20,
                    "subida_mbps": int(plan.velocidad_subida_mbps) if plan else 5,
                }
            )

        lecturas = {}
        for _, (r_dto, targets) in por_router.items():
            try:
                res_lote = await asyncio.to_thread(
                    mikrotik_service.obtener_trafico_lote_queues,
                    targets=targets,
                    router=r_dto,
                )
                lecturas.update(res_lote)
            except Exception as err:
                logger.warning("[CONSUMO] Error leyendo router %s: %s", getattr(r_dto, "host", "?"), err)

        if not lecturas:
            return {"muestras": 0, "routers": len(por_router)}

        ahora = datetime.now(timezone.utc)
        previas = await _ultimas_muestras(db, list(lecturas.keys()))

        guardadas = 0
        for cid, lec in lecturas.items():
            await _guardar_muestra(db, cid, lec, previas.get(cid), ahora)
            guardadas += 1

        # Limpiar muestras viejas para mantener ligera la tabla
        limite_purga = ahora - timedelta(days=RETENCION_DIAS)
        await db.execute(delete(ConsumoCliente).where(ConsumoCliente.fecha < limite_purga))
        await db.commit()
        return {"muestras": guardadas, "routers": len(por_router)}


async def obtener_historial_consumo(
    db: AsyncSession,
    cliente_id: int,
    periodo: str = "24h",
) -> dict:
    """Devuelve resumen (GB, picos y promedio) y serie agrupada para 24h, 7d o 30d."""
    periodo_norm = periodo if periodo in ("24h", "7d", "30d") else "24h"
    ahora = datetime.now(timezone.utc)

    if periodo_norm == "24h":
        desde = ahora - timedelta(hours=24)
    elif periodo_norm == "7d":
        desde = ahora - timedelta(days=7)
    else:
        desde = ahora - timedelta(days=30)

    muestras = (
        await db.execute(
            select(ConsumoCliente)
            .where(ConsumoCliente.cliente_id == cliente_id, ConsumoCliente.fecha >= desde)
            .order_by(ConsumoCliente.fecha.asc())
        )
    ).scalars().all()

    total_baj_bytes = sum(int(m.bytes_bajada or 0) for m in muestras)
    total_sub_bytes = sum(int(m.bytes_subida or 0) for m in muestras)
    pico_baj = max((float(m.bajada_mbps or 0) for m in muestras), default=0.0)
    pico_sub = max((float(m.subida_mbps or 0) for m in muestras), default=0.0)
    prom_baj = (
        round(sum(float(m.bajada_mbps or 0) for m in muestras) / len(muestras), 2)
        if muestras
        else 0.0
    )

    # Agrupar puntos para que la gráfica sea legible en cada rango
    buckets: dict[str, dict] = defaultdict(
        lambda: {"etiqueta": "", "baj_list": [], "sub_list": [], "bytes_baj": 0, "bytes_sub": 0}
    )

    tz_mx = ZoneInfo("America/Mexico_City")
    for m in muestras:
        dt_local = m.fecha.astimezone(tz_mx)
        if periodo_norm == "24h":
            # Bloques de 15 min
            minuto_bloque = (dt_local.minute // 15) * 15
            clave = dt_local.strftime(f"%Y-%m-%d %H:{minuto_bloque:02d}")
            etiqueta = dt_local.strftime(f"%H:{minuto_bloque:02d}")
        elif periodo_norm == "7d":
            # Bloques de 4 horas
            hora_bloque = (dt_local.hour // 4) * 4
            clave = dt_local.strftime(f"%Y-%m-%d {hora_bloque:02d}")
            etiqueta = dt_local.strftime(f"%d/%m {hora_bloque:02d}h")
        else:
            # 1 punto por día
            clave = dt_local.strftime("%Y-%m-%d")
            etiqueta = dt_local.strftime("%d/%m")

        b = buckets[clave]
        b["etiqueta"] = etiqueta
        b["baj_list"].append(float(m.bajada_mbps or 0))
        b["sub_list"].append(float(m.subida_mbps or 0))
        b["bytes_baj"] += int(m.bytes_bajada or 0)
        b["bytes_sub"] += int(m.bytes_subida or 0)

    serie = []
    for clave in sorted(buckets.keys()):
        b = buckets[clave]
        baj_prom = round(sum(b["baj_list"]) / len(b["baj_list"]), 2) if b["baj_list"] else 0.0
        sub_prom = round(sum(b["sub_list"]) / len(b["sub_list"]), 2) if b["sub_list"] else 0.0
        serie.append(
            {
                "etiqueta": b["etiqueta"],
                "bajada_mbps": baj_prom,
                "subida_mbps": sub_prom,
                "bajada_mb": round(b["bytes_baj"] / (1024 * 1024), 2),
                "subida_mb": round(b["bytes_sub"] / (1024 * 1024), 2),
            }
        )

    gb_div = 1024 * 1024 * 1024
    return {
        "periodo": periodo_norm,
        "resumen": {
            "total_gb": round((total_baj_bytes + total_sub_bytes) / gb_div, 2),
            "bajada_gb": round(total_baj_bytes / gb_div, 2),
            "subida_gb": round(total_sub_bytes / gb_div, 2),
            "pico_bajada_mbps": round(pico_baj, 2),
            "pico_subida_mbps": round(pico_sub, 2),
            "promedio_bajada_mbps": prom_baj,
            "muestras": len(muestras),
        },
        "serie": serie,
    }
