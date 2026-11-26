"""Pruebas de las reglas de ciclos, mes gratis y dias de servicio."""
from datetime import date
from decimal import Decimal

from app.services.facturacion import (
    contar_dias_activos,
    fin_ciclo,
    fin_mes_gratis,
    monto_ciclo,
    normalizar_dias_semana,
    sumar_dias_activos,
    tarifa_diaria,
)


def test_mes_gratis_instalacion_dia_20():
    assert fin_mes_gratis(date(2026, 10, 20)) == date(2026, 11, 19)


def test_mes_gratis_ajusta_fin_de_mes():
    assert fin_mes_gratis(date(2026, 1, 31)) == date(2026, 2, 27)
    assert fin_mes_gratis(date(2026, 12, 20)) == date(2027, 1, 19)


def test_ciclo_mensual_anclado_al_dia_de_instalacion():
    inicio = date(2026, 11, 20)
    assert fin_ciclo(inicio, 20) == date(2026, 12, 19)
    assert fin_ciclo(date(2026, 1, 31), 31) == date(2026, 2, 27)


def test_dias_activos_y_sumar_dias():
    dias = [5, 6, 7]
    assert contar_dias_activos(date(2026, 10, 20), date(2026, 11, 19), dias) == 12
    assert sumar_dias_activos(date(2026, 10, 20), 10, dias) == date(2026, 11, 13)


def test_normalizar_dias_semana():
    assert normalizar_dias_semana([7, 5, 6, 5]) == [5, 6, 7]
    assert normalizar_dias_semana(list(range(1, 8))) is None
    assert normalizar_dias_semana([]) is None


def test_tarifa_diaria_y_prorrateo():
    assert tarifa_diaria(350) == Decimal("11.67")
    assert tarifa_diaria(300) == Decimal("10.00")
    assert monto_ciclo(
        350,
        date(2026, 11, 20),
        date(2026, 12, 19),
        date(2026, 11, 20),
        date(2026, 12, 19),
        [5, 6, 7],
    ) == Decimal("350.00")
