"""Pruebas de las reglas locales de intención del agente."""

import pytest

from app.services import agente_gemini, agente_service
from app.services.agente_gemini import obtener_modelos_gemini
from app.services.agente_intenciones import (
    clasificar_intencion_local,
    extraer_horas_prorroga,
    normalizar_texto,
)


@pytest.mark.parametrize(
    ("mensaje", "esperado"),
    [
        ("Hola", "saludo"),
        ("Buenos dias", "saludo"),
        ("Crea un ticket por falla de internet", "crear_ticket"),
        ("Dame una prorroga de 48 horas", "promesa_pago"),
        ("Cuanto debe el cliente Juan", "consultar_saldo"),
        ("Que planes tienen disponibles", "consultar_planes"),
        ("Suspende el servicio de Juan", "suspender_servicio"),
        ("No suspendas el servicio de Juan", "diagnostico_cliente"),
        ("Reactiva el servicio de Juan", "reactivar_servicio"),
        ("Reinicia la sesion de Juan", "reiniciar_sesion"),
        ("Envia un whatsapp a Juan", "enviar_whatsapp"),
        ("Manda aviso a todos los morosos", "whatsapp_masivo_vencidos"),
        ("Resumen de ingresos del mes", "resumen_operativo"),
        ("¿Por que esta lento el internet?", "diagnostico_cliente"),
        ("Da de baja el servicio del cliente 5", "cancelar_servicio"),
    ],
)
def test_clasificar_intencion_local(mensaje, esperado):
    assert clasificar_intencion_local(mensaje) == esperado


@pytest.mark.parametrize(
    ("mensaje", "esperado"),
    [
        ("dame 24 horas", 24),
        ("dame 48 horas", 48),
        ("dame 72 hrs", 72),
        ("dame un dia", 24),
        ("dame 2 dias", 48),
        ("dame tres dias", 72),
        ("dame una semana", 24),
        ("", 24),
    ],
)
def test_extraer_horas_prorroga(mensaje, esperado):
    assert extraer_horas_prorroga(mensaje) == esperado


def test_normalizar_texto_quita_acentos_y_espacios():
    assert normalizar_texto("  México  ") == "mexico"
    assert normalizar_texto("SESIÓN") == "sesion"
    assert normalizar_texto("") == ""
    assert normalizar_texto(None) == ""


def test_modelos_gemini_respeta_orden_y_evita_duplicados():
    assert obtener_modelos_gemini({"gemini_model": "gemini-2.5-flash"}) == [
        "gemini-2.5-flash",
        "gemini-3-flash-preview",
        "gemini-1.5-flash",
    ]
    assert obtener_modelos_gemini({}) == [
        "gemini-3-flash-preview",
        "gemini-2.5-flash",
        "gemini-1.5-flash",
    ]


def test_respuesta_agente_arma_estructura_estandar():
    res = agente_service._respuesta_agente("saludo", "Hola", tarjetas=[{"tipo": "x"}])
    assert res["intencion"] == "saludo"
    assert res["respuesta"] == "Hola"
    assert res["acciones"] == []
    assert res["tarjetas"] == [{"tipo": "x"}]
    assert "timestamp" in res


def test_alias_retrocompatibles_siguen_disponibles():
    assert agente_service._normalizar_texto("México") == "mexico"
    assert agente_service._extraer_horas_prorroga("48 horas") == 48
    assert agente_service._invocar_gemini is agente_gemini.invocar_gemini
