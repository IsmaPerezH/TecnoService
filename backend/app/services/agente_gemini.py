"""Integración con Google Gemini para clasificar y redactar respuestas del agente."""

import json
import logging
from typing import Optional

import httpx

from app.services.whatsapp_service import obtener_configuracion, obtener_gemini_api_keys

logger = logging.getLogger(__name__)


def obtener_modelos_gemini(cfg: dict) -> list[str]:
    """Devuelve la lista ordenada de modelos Gemini a intentar, empezando por el configurado."""
    modelo_cfg = cfg.get("gemini_model") or "gemini-3-flash-preview"
    modelos_unicos: list[str] = []
    for m in (modelo_cfg, "gemini-3-flash-preview", "gemini-2.5-flash", "gemini-1.5-flash"):
        if m and m not in modelos_unicos:
            modelos_unicos.append(m)
    return modelos_unicos


async def invocar_gemini(
    system_instruction: str,
    contenido: str,
    *,
    temperature: float,
    max_tokens: int,
    json_mode: bool = False,
    timeout: float = 8.0,
    imagen_base64: Optional[str] = None,
    mime_type: str = "image/jpeg",
) -> Optional[str]:
    """Envía una consulta a Gemini rotando entre las claves y modelos disponibles si falla cuota."""
    cfg = obtener_configuracion()
    keys = obtener_gemini_api_keys()
    if not keys:
        return None

    gen_cfg = {
        "temperature": temperature,
        "maxOutputTokens": max_tokens,
        "thinkingConfig": {"thinkingBudget": 0},
    }
    if json_mode:
        gen_cfg["responseMimeType"] = "application/json"

    parts_usuario: list[dict] = [{"text": contenido}]
    if imagen_base64:
        parts_usuario.append({"inline_data": {"mime_type": mime_type, "data": imagen_base64}})

    payload = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"parts": parts_usuario}],
        "generationConfig": gen_cfg,
    }
    modelos_unicos = obtener_modelos_gemini(cfg)

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            for idx, key in enumerate(keys):
                headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
                for model in modelos_unicos:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                    r = await client.post(url, headers=headers, json=payload)
                    if r.status_code == 200:
                        parts = (((r.json().get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
                        texto = "".join(p.get("text", "") for p in parts).strip()
                        if texto:
                            return texto
                    elif r.status_code in (429, 403, 503):
                        logger.warning(
                            "Gemini API Key #%d agotó cuota o arrojó HTTP %s con modelo %s. Probando siguiente clave...",
                            idx + 1,
                            r.status_code,
                            model,
                        )
                        break
                    elif r.status_code != 404:
                        break
    except Exception as exc:
        logger.warning("Fallo al consultar Gemini: %s", exc)
    return None


async def clasificar_intencion_con_llm(mensaje: str) -> Optional[dict]:
    """Usa Gemini para identificar la intención y el cliente mencionado en el mensaje."""
    instruccion = (
        "Eres el clasificador de herramientas del Agente de Red de Tecno Service Eben-Ezer (TSEE).\n"
        "Analiza la instrucción o consulta del operador y responde ÚNICAMENTE un objeto JSON válido con las claves:\n"
        "{\n"
        '  "intencion": "<una de: resumen_operativo | diagnostico_cliente | consultar_saldo | promesa_pago | consultar_planes | reiniciar_sesion | suspender_servicio | reactivar_servicio | cancelar_servicio | enviar_whatsapp | whatsapp_masivo_vencidos | crear_ticket>",\n'
        '  "busqueda_cliente": "<nombre completo, dirección IP, ID numérico o cadena vacía>",\n'
        '  "horas_prorroga": 24\n'
        "}\n\n"
        "Reglas estrictas:\n"
        "1. Si el usuario pregunta cuánto debe, cuándo vence el pago o su saldo, usa 'consultar_saldo'.\n"
        "2. Si pide prórroga, gracia o promesa de pago, usa 'promesa_pago' (extrae 24, 48 o 72 en horas_prorroga).\n"
        "3. Si pregunta por paquetes, costos, planes o megas de internet, usa 'consultar_planes'.\n"
        "4. Si el usuario pide abrir/crear un ticket o reportar una falla, usa 'crear_ticket'.\n"
        "5. Si es una pregunta ('¿por qué está lento...?') o tiene negación ('no suspendas'), usa 'diagnostico_cliente'."
    )
    raw = await invocar_gemini(instruccion, mensaje, temperature=0.0, max_tokens=300, json_mode=True, timeout=7.5)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


async def sintetizar_respuesta_con_llm(
    mensaje_usuario: str,
    intencion: str,
    contexto_datos: dict,
    respuesta_base: str,
) -> str:
    """Redacta una respuesta natural con Gemini usando únicamente los datos reales consultados."""
    system_instruction = (
        "Eres el asistente inteligente de operaciones y redes de Tecno Service Eben-Ezer (TSEE), un proveedor de internet (ISP) en México.\n"
        "Tu objetivo es dar una respuesta clara, concisa, técnica pero humana al operador.\n\n"
        "Reglas obligatorias:\n"
        "1. Basa tus respuestas estrictamente en los datos del sistema y de MikroTik proporcionados en el contexto.\n"
        "2. No inventes direcciones IP, pings, modelos de router ni saldos que no figuren en los datos.\n"
        "3. Sé conciso y profesional (máximo 2 a 4 párrafos cortos o viñetas según sea apropiado).\n"
        "4. En diagnósticos de red, interpreta los valores: si el ping es menor a 35ms es excelente; si la latencia es alta o hay pérdida, señálalo; si la cola simple está cerca del límite contratado, menciona saturación de ancho de banda local.\n"
        "5. Usa formato Markdown limpio con negritas para nombres y código para direcciones IP o comandos."
    )
    prompt = (
        f"Instrucción del operador: \"{mensaje_usuario}\"\n"
        f"Intención del sistema: {intencion}\n"
        f"Datos del sistema / RouterOS MikroTik:\n{json.dumps(contexto_datos, ensure_ascii=False, indent=2, default=str)}\n\n"
        f"Respuesta técnica preliminar de referencia:\n{respuesta_base}\n\n"
        "Genera la respuesta final para el operador en español, clara, profesional y lista para leer:"
    )
    texto = await invocar_gemini(system_instruction, prompt, temperature=0.2, max_tokens=800, timeout=8.5)
    return texto or respuesta_base
