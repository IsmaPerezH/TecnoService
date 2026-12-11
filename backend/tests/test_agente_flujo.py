"""Pruebas del flujo del agente: vía rápida local y síntesis configurable."""

from types import SimpleNamespace

import pytest


def _resumen_falso() -> dict:
    """Devuelve la estructura mínima que espera el resumen operativo."""
    return {
        "total_clientes": 0,
        "clientes_activos": 0,
        "clientes_en_gracia": 0,
        "clientes_suspendidos": 0,
        "cobrado_hoy": 0.0,
        "cobrado_mes": 0.0,
        "tickets_abiertos": 0,
        "alertas_stock": [],
        "router": {"en_linea": False, "nombre": "Sin router", "host": None},
    }


@pytest.mark.asyncio
async def test_resumen_no_consulta_llm_cuando_la_regla_local_es_clara(monkeypatch):
    """Un comando explícito no debe pagar una segunda clasificación con Gemini."""
    from app.services import agente_service

    llamadas_llm: list[str] = []

    async def _clasificar(mensaje: str):
        llamadas_llm.append(mensaje)
        return {"intencion": "consultar_planes"}

    async def _resumen(_db):
        return _resumen_falso()

    monkeypatch.setattr(agente_service, "clasificar_intencion_con_llm", _clasificar)
    monkeypatch.setattr(agente_service, "tool_resumen_operativo", _resumen)
    monkeypatch.setattr(agente_service, "sintesis_ia_habilitada", lambda _intencion: False)

    res = await agente_service.procesar_mensaje_agente(
        db=object(),
        usuario_admin=SimpleNamespace(id=1, nombre_usuario="admin"),
        mensaje="Resumen de ingresos del mes",
    )

    assert llamadas_llm == []
    assert res["intencion"] == "resumen_operativo"


@pytest.mark.asyncio
async def test_diagnostico_generico_si_consulta_llm(monkeypatch):
    """Si la regla local se queda en diagnóstico genérico, Gemini puede corregir."""
    from app.services import agente_service

    llamadas_llm: list[tuple[str, list | None]] = []

    async def _clasificar(mensaje: str, historial=None):
        llamadas_llm.append((mensaje, historial))
        return {"intencion": "resumen_operativo", "busqueda_cliente": ""}

    async def _resumen(_db):
        return _resumen_falso()

    monkeypatch.setattr(agente_service, "clasificar_intencion_con_llm", _clasificar)
    monkeypatch.setattr(agente_service, "tool_resumen_operativo", _resumen)
    monkeypatch.setattr(agente_service, "sintesis_ia_habilitada", lambda _intencion: False)

    historial = [
        {"rol": "usuario", "texto": "Diagnostica a Juan Perez"},
        {"rol": "agente", "texto": "Diagnóstico listo para Juan Perez."},
    ]
    res = await agente_service.procesar_mensaje_agente(
        db=object(),
        usuario_admin=SimpleNamespace(id=1, nombre_usuario="admin"),
        mensaje="El internet anda lento hoy",
        historial=historial,
    )

    assert llamadas_llm == [("El internet anda lento hoy", historial)]
    assert res["intencion"] == "resumen_operativo"


def test_sintesis_ia_respeta_el_modo_configurado(monkeypatch):
    """'auto' solo redacta donde interpretar aporta valor; 'nunca' y 'siempre' mandan."""
    from app.services import whatsapp_service

    casos = [
        ("auto", "consultar_saldo", False),
        ("auto", "consultar_planes", False),
        ("auto", "diagnostico_cliente", True),
        ("auto", "resumen_operativo", True),
        ("nunca", "diagnostico_cliente", False),
        ("siempre", "consultar_saldo", True),
        ("modo_invalido", "consultar_saldo", False),
    ]
    for modo, intencion, esperado in casos:
        monkeypatch.setattr(
            whatsapp_service,
            "obtener_configuracion",
            lambda m=modo: {"sintesis_ia": m},
        )
        assert whatsapp_service.sintesis_ia_habilitada(intencion) is esperado


def test_configuracion_valida_los_modos_de_sintesis():
    """El endpoint solo acepta auto, siempre o nunca."""
    from pydantic import ValidationError

    from app.routers.agente import ConfiguracionUpdateRequest

    assert ConfiguracionUpdateRequest(sintesis_ia="nunca").sintesis_ia == "nunca"
    with pytest.raises(ValidationError):
        ConfiguracionUpdateRequest(sintesis_ia="otra")


@pytest.mark.asyncio
async def test_limite_de_peticiones_bloquea_al_superar_el_maximo():
    """El chat del panel debe cortar ráfagas con 429, igual que el webhook."""
    from fastapi import HTTPException

    from app.core import ratelimit

    clave = "agente_chat:test-limite"
    ratelimit._registros.pop(clave, None)

    for _ in range(3):
        await ratelimit.verificar_limite_clave(clave, 3, 60)

    with pytest.raises(HTTPException) as exc:
        await ratelimit.verificar_limite_clave(clave, 3, 60)
    assert exc.value.status_code == 429


def test_endpoint_chat_declara_el_rate_limit():
    """El endpoint del chat debe llevar la dependencia de límite por IP."""
    import inspect

    from app.routers import agente

    assert "_rl" in inspect.signature(agente.chat_agente_operativo).parameters


def test_formatear_historial_conserva_lo_mas_reciente_y_etiqueta_roles():
    """El contexto debe ser corto, legible y con el turno más nuevo al final."""
    from app.services.agente_gemini import _formatear_historial

    historial = [
        {"rol": "usuario", "texto": "Consulta el saldo de Juan Perez"},
        {"rol": "agente", "texto": "Juan Perez debe $350."},
    ]
    texto = _formatear_historial(historial)

    assert texto.splitlines() == [
        "Operador: Consulta el saldo de Juan Perez",
        "Asistente: Juan Perez debe $350.",
    ]
    assert _formatear_historial(None) == ""
    assert _formatear_historial([{"texto": ""}]) == ""


def test_formatear_historial_respeta_el_tope_de_caracteres():
    """Un historial largo no debe inflar la petición al clasificador."""
    from app.services.agente_gemini import _formatear_historial

    historial = [{"rol": "usuario", "texto": f"Mensaje {i} " + "x" * 200} for i in range(10)]
    texto = _formatear_historial(historial, max_items=10, max_chars=400)

    assert len(texto) <= 400
    assert texto.endswith("x" * 200)


@pytest.mark.asyncio
async def test_clasificador_incluye_historial_en_el_prompt(monkeypatch):
    """La memoria conversacional debe llegar a Gemini junto con el mensaje actual."""
    from app.services import agente_gemini

    capturado: dict = {}

    async def _invocar(system_instruction, contenido, **kwargs):
        capturado["instruccion"] = system_instruction
        capturado["contenido"] = contenido
        return '{"intencion": "consultar_saldo", "busqueda_cliente": "Juan Perez"}'

    monkeypatch.setattr(agente_gemini, "invocar_gemini", _invocar)

    historial = [{"rol": "usuario", "texto": "Revisa a Juan Perez"}, {"rol": "agente", "texto": "Listo."}]
    res = await agente_gemini.clasificar_intencion_con_llm("¿y cuánto debe?", historial=historial)

    assert res == {"intencion": "consultar_saldo", "busqueda_cliente": "Juan Perez"}
    assert "Operador: Revisa a Juan Perez" in capturado["contenido"]
    assert "Mensaje actual del operador: ¿y cuánto debe?" in capturado["contenido"]
    # Sin historial no se agrega contexto vacío.
    await agente_gemini.clasificar_intencion_con_llm("sin memoria")
    assert capturado["contenido"] == "sin memoria"
