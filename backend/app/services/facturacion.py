from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable, Optional

DIAS_BASE_MES = 30
DIAS_SEMANA_VALIDOS = range(1, 8)


def ultimo_dia_mes(anio: int, mes: int) -> int:
    return monthrange(anio, mes)[1]


def ancla_en_mes(anio: int, mes: int, ancla: int) -> int:
    return min(max(int(ancla), 1), ultimo_dia_mes(anio, mes))


def siguiente_ancla(desde: date, ancla: int) -> date:
    candidata = date(desde.year, desde.month, ancla_en_mes(desde.year, desde.month, ancla))
    if candidata <= desde:
        if desde.month == 12:
            anio, mes = desde.year + 1, 1
        else:
            anio, mes = desde.year, desde.month + 1
        candidata = date(anio, mes, ancla_en_mes(anio, mes, ancla))
    return candidata


def fin_ciclo(desde: date, ancla: int) -> date:
    return siguiente_ancla(desde, ancla) - timedelta(days=1)


def fin_mes_gratis(fecha_instalacion: date) -> date:
    if fecha_instalacion.month == 12:
        anio, mes = fecha_instalacion.year + 1, 1
    else:
        anio, mes = fecha_instalacion.year, fecha_instalacion.month + 1
    dia = min(fecha_instalacion.day, ultimo_dia_mes(anio, mes))
    return date(anio, mes, dia) - timedelta(days=1)


def normalizar_dias_semana(dias: Optional[Iterable[int]]) -> Optional[list[int]]:
    if not dias:
        return None
    normalizados = sorted({int(d) for d in dias if int(d) in DIAS_SEMANA_VALIDOS})
    if len(normalizados) == 7:
        return None
    return normalizados or None


def contar_dias_activos(desde: date, hasta: date, dias_semana: Optional[list[int]]) -> int:
    if desde > hasta:
        return 0
    if not dias_semana:
        return (hasta - desde).days + 1
    total = 0
    actual = desde
    while actual <= hasta:
        if actual.isoweekday() in dias_semana:
            total += 1
        actual += timedelta(days=1)
    return total


def sumar_dias_activos(desde: date, cantidad: int, dias_semana: Optional[list[int]]) -> date:
    cantidad = max(int(cantidad), 1)
    if not dias_semana:
        return desde + timedelta(days=cantidad - 1)
    actual = desde
    contados = 0
    while True:
        if actual.isoweekday() in dias_semana:
            contados += 1
            if contados >= cantidad:
                return actual
        actual += timedelta(days=1)


def tarifa_diaria(precio_mensual: Decimal | float | int) -> Decimal:
    return (Decimal(str(precio_mensual)) / Decimal(DIAS_BASE_MES)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def monto_ciclo(
    precio_mensual: Decimal | float | int,
    ciclo_inicio: date,
    ciclo_fin: date,
    desde: date,
    hasta: date,
    dias_semana: Optional[list[int]] = None,
) -> Decimal:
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
