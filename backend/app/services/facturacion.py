"""Calcula fechas de vencimiento, días de gracia y estado de pago de clientes."""

from calendar import monthrange
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable, Optional
from sqlalchemy import case, exists, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

DIAS_BASE_MES = 30
DIAS_SEMANA_VALIDOS = range(1, 8)


def ultimo_dia_mes(anio: int, mes: int) -> int:
    """Devuelve el último día calendario del mes indicado."""
    return monthrange(anio, mes)[1]


def ancla_en_mes(anio: int, mes: int, ancla: int) -> int:
    """Ajusta el día de corte al rango válido del mes (por ejemplo, 28 en febrero)."""
    return min(max(int(ancla), 1), ultimo_dia_mes(anio, mes))


def siguiente_ancla(desde: date, ancla: int) -> date:
    """Calcula la próxima fecha de corte posterior a la fecha indicada."""
    candidata = date(desde.year, desde.month, ancla_en_mes(desde.year, desde.month, ancla))
    if candidata <= desde:
        if desde.month == 12:
            anio, mes = desde.year + 1, 1
        else:
            anio, mes = desde.year, desde.month + 1
        candidata = date(anio, mes, ancla_en_mes(anio, mes, ancla))
    return candidata


def fin_ciclo(desde: date, ancla: int) -> date:
    """Devuelve el último día cubierto antes del siguiente día de corte."""
    return siguiente_ancla(desde, ancla) - timedelta(days=1)


def fin_mes_gratis(fecha_instalacion: date) -> date:
    """Calcula la fecha en que termina el primer mes de cortesía desde la instalación."""
    if fecha_instalacion.month == 12:
        anio, mes = fecha_instalacion.year + 1, 1
    else:
        anio, mes = fecha_instalacion.year, fecha_instalacion.month + 1
    dia = min(fecha_instalacion.day, ultimo_dia_mes(anio, mes))
    return date(anio, mes, dia) - timedelta(days=1)


def normalizar_dias_semana(dias: Optional[Iterable[int]]) -> Optional[list[int]]:
    """Limpia los días de la semana activos (1 a 7); devuelve None si aplican todos."""
    if not dias:
        return None
    validos: set[int] = set()
    for d in dias:
        try:
            val = int(d)
        except (TypeError, ValueError):
            continue
        if val in DIAS_SEMANA_VALIDOS:
            validos.add(val)
    normalizados = sorted(validos)
    if len(normalizados) == 7:
        return None
    return normalizados or None


def contar_dias_activos(desde: date, hasta: date, dias_semana: Optional[list[int]]) -> int:
    """Cuenta cuántos días dentro del rango corresponden a los días activos del cliente."""
    if desde > hasta:
        return 0
    dias_norm = normalizar_dias_semana(dias_semana)
    if not dias_norm:
        return (hasta - desde).days + 1
    total = 0
    actual = desde
    while actual <= hasta:
        if actual.isoweekday() in dias_norm:
            total += 1
        actual += timedelta(days=1)
    return total


def sumar_dias_activos(desde: date, cantidad: int, dias_semana: Optional[list[int]]) -> date:
    """Avanza la cantidad indicada contando solo los días de la semana habilitados."""
    cantidad = max(int(cantidad), 1)
    dias_norm = normalizar_dias_semana(dias_semana)
    if not dias_norm:
        return desde + timedelta(days=cantidad - 1)
    actual = desde
    contados = 0
    while True:
        if actual.isoweekday() in dias_norm:
            contados += 1
            if contados >= cantidad:
                return actual
        actual += timedelta(days=1)


def tarifa_diaria(precio_mensual: Decimal | float | int) -> Decimal:
    """Calcula el costo por día dividiendo la mensualidad entre 30 días."""
    return (Decimal(str(precio_mensual)) / Decimal(DIAS_BASE_MES)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def calcular_dias_pagados(monto: Decimal | float | int, precio_mensual: Decimal | float | int) -> int:
    """Convierte un monto abonado en la cantidad de días de servicio que cubre."""
    precio_dec = Decimal(str(precio_mensual))
    tarifa = tarifa_diaria(precio_dec)
    if precio_dec <= 0 or tarifa <= 0:
        return 0
    monto_dec = Decimal(str(monto))
    dias_proporcional = int((monto_dec * Decimal(DIAS_BASE_MES)) // precio_dec)
    dias_por_tarifa = int(monto_dec // tarifa)
    return max(dias_proporcional, dias_por_tarifa)


def monto_ciclo(
    precio_mensual: Decimal | float | int,
    ciclo_inicio: date,
    ciclo_fin: date,
    desde: date,
    hasta: date,
    dias_semana: Optional[list[int]] = None,
) -> Decimal:
    """Calcula el cobro completo o proporcional de un ciclo de facturación."""
    precio = Decimal(str(precio_mensual))
    dias_ciclo = contar_dias_activos(ciclo_inicio, ciclo_fin, dias_semana)
    dias_cubiertos = contar_dias_activos(desde, hasta, dias_semana)
    if dias_ciclo <= 0:
        return Decimal("0.00")
    if dias_cubiertos >= dias_ciclo:
        return precio.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return (precio * dias_cubiertos / dias_ciclo).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


async def generar_folio_secuencial(
    db: AsyncSession, modelo, prefijo_codigo: str, lock_id: int
) -> str:
    """Genera el siguiente folio anual consecutivo bloqueando la serie para evitar repetidos."""
    prefijo = f"{prefijo_codigo}-{date.today().year}-"
    await db.execute(text(f"SELECT pg_advisory_xact_lock({int(lock_id)})"))
    res = await db.execute(
        select(modelo.folio)
        .where(modelo.folio.like(f"{prefijo}%"))
        .order_by(modelo.id.desc())
        .limit(1)
    )
    ultimo = res.scalar_one_or_none()
    consecutivo = 1
    if ultimo:
        try:
            consecutivo = int(ultimo.split("-")[-1]) + 1
        except ValueError:
            res_cnt = await db.execute(
                select(func.count(modelo.id)).where(modelo.folio.like(f"{prefijo}%"))
            )
            consecutivo = (res_cnt.scalar() or 0) + 1
    return f"{prefijo}{consecutivo:05d}"


async def establecer_contexto_historial_cliente(
    db: AsyncSession,
    *,
    origen: str,
    usuario_id: Optional[int] = None,
    motivo: Optional[str] = None,
) -> None:
    """Guarda el origen, usuario y motivo del cambio para el registro automático de historial."""
    await db.execute(
        text(
            "SELECT "
            "set_config('tsee.origen_cambio', :origen, true), "
            "set_config('tsee.usuario_id', :uid, true), "
            "set_config('tsee.motivo_cambio', :motivo, true)"
        ),
        {
            "origen": (origen or "sistema")[:50],
            "uid": str(int(usuario_id)) if usuario_id is not None else "",
            "motivo": (motivo or "")[:500],
        },
    )


def tiene_promesa_activa_sql(ahora_utc: datetime):
    """Subconsulta que verifica si el cliente tiene una promesa de pago vigente."""
    from app.models.clientes import Cliente
    from app.models.promesas import EstadoPromesaEnum, PromesaPago

    return exists(
        select(PromesaPago.id).where(
            PromesaPago.cliente_id == Cliente.id,
            PromesaPago.estado == EstadoPromesaEnum.activa.value,
            PromesaPago.fecha_limite >= ahora_utc,
        )
    )


def expresion_semaforo_sql(hoy: date, ahora_utc: datetime):
    """Expresión de base de datos que clasifica al cliente en verde, ámbar, rojo o sin servicio."""
    from app.config import settings
    from app.models.clientes import Cliente, EstadoClienteEnum, Titular

    fecha_corte_gracia = hoy - timedelta(days=settings.DIAS_GRACIA)
    es_bueno_sql = exists(
        select(Titular.id)
        .where(
            Titular.id == Cliente.titular_id,
            func.lower(func.coalesce(Titular.clasificacion_cliente, "")) == "bueno",
        )
        .correlate(Cliente)
    )
    return case(
        (Cliente.estado.in_([EstadoClienteEnum.cancelado, EstadoClienteEnum.pendiente]), "sin_servicio"),
        (Cliente.estado == EstadoClienteEnum.suspendido, "rojo"),
        (Cliente.fecha_vencimiento.is_(None), "sin_servicio"),
        (Cliente.fecha_vencimiento >= hoy, "verde"),
        (tiene_promesa_activa_sql(ahora_utc), "ambar"),
        (es_bueno_sql, "ambar"),
        (func.coalesce(Cliente.modalidad_cobro, "mensual") == "diario", "rojo"),
        (Cliente.fecha_vencimiento >= fecha_corte_gracia, "ambar"),
        else_="rojo",
    )
