"""Procesa comandos administrativos recibidos por WhatsApp."""

import asyncio
import logging
import re
import time
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import RolIdEnum
from app.models.usuarios import Usuario
from app.services import agente_service
from app.services.whatsapp_service import es_numero_admin_whatsapp, normalizar_clave_telefono

logger = logging.getLogger(__name__)

TTL_SESION_SEGUNDOS = 300
MAX_HISTORIAL = 6
_MESSAGE_IDS_TTL = 600.0
_MAX_MESSAGE_IDS = 2000

_CONFIRMAR_RE = re.compile(r"^(?:si|s|1|confirmo|confirmar|ok|dale|adelante|hazlo|va)$")
_CANCELAR_RE = re.compile(r"^(?:no|n|0|2|cancelar|cancela|nel|detener)$")
_SELECCION_NUM_RE = re.compile(r"^(?:opcion\s*)?#?(\d+)$")
_IPV4_EXACT_RE = re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$")

# Sesiones activas y control para evitar procesar mensajes repetidos
_sesiones_wa: dict[str, dict] = {}
_message_ids_procesados: dict[str, float] = {}
_message_ids_lock = asyncio.Lock()


def limpiar_sesiones_wa() -> None:
    """Reinicia el estado en memoria de conversaciones WhatsApp (útil en pruebas)."""
    _sesiones_wa.clear()
    _message_ids_procesados.clear()


def _limpiar_expiradas(ahora: float) -> None:
    """Elimina de memoria las conversaciones que superaron el tiempo de inactividad."""
    expiradas = [
        k for k, v in _sesiones_wa.items()
        if ahora - float(v.get("updated_at", 0)) > TTL_SESION_SEGUNDOS
    ]
    for k in expiradas:
        _sesiones_wa.pop(k, None)


def _obtener_sesion(clave: str) -> dict:
    """Obtiene o crea la sesión conversacional en memoria para un número telefónico."""
    ahora = time.monotonic()
    _limpiar_expiradas(ahora)
    sesion = _sesiones_wa.get(clave)
    if not sesion:
        sesion = {
            "historial": [],
            "pendiente_confirmacion": None,
            "pendiente_desambiguacion": None,
            "updated_at": ahora,
        }
        _sesiones_wa[clave] = sesion
    else:
        sesion["updated_at"] = ahora
    return sesion


def _markdown_a_whatsapp(texto: str) -> str:
    """Adapta las negritas de Markdown (**texto**) al formato de WhatsApp (*texto*)."""
    if not texto:
        return ""
    convertido = re.sub(r"\*\*(.+?)\*\*", r"*\1*", texto)
    return convertido.strip()


def _extraer_tarjeta(res: dict, tipo: str) -> Optional[dict]:
    """Busca y devuelve la primera tarjeta del tipo indicado en la respuesta del agente."""
    for t in res.get("tarjetas") or []:
        if isinstance(t, dict) and t.get("tipo") == tipo:
            return t
    return None


def _formatear_desambiguacion_wa(tarjeta: dict) -> tuple[str, list[dict]]:
    """Convierte la lista de clientes coincidentes en un menú numerado para WhatsApp."""
    candidatos = list(tarjeta.get("candidatos") or [])
    accion_label = tarjeta.get("accion_label") or "esta acción"
    lineas = [f"Encontré *{len(candidatos)} suscriptores* para *{accion_label}*:\n"]
    opciones = []
    for idx, c in enumerate(candidatos, start=1):
        ip_txt = c.get("ip_asignada") or "Sin IP"
        sector_txt = c.get("sector") or "N/A"
        lineas.append(f"{idx}. *{c.get('nombre_completo')}* (#{c.get('id')}) — IP `{ip_txt}` ({sector_txt})")
        opciones.append({
            "id": c.get("id"),
            "nombre": c.get("nombre_completo"),
            "ip": ip_txt,
            "comando": c.get("comando"),
        })
    lineas.append(
        f"\nResponde con el *número* (1-{len(opciones)}) o escribe la *IP* directamente. "
        "Responde *NO* para cancelar."
    )
    return "\n".join(lineas), opciones


def _formatear_confirmacion_wa(res: dict, tarjeta: dict) -> str:
    """Formatea la solicitud de confirmación (SI / NO) para enviarla por WhatsApp."""
    cliente = tarjeta.get("cliente") or {}
    ip_txt = cliente.get("ip_asignada")
    base = _markdown_a_whatsapp(res.get("respuesta") or "¿Confirmas ejecutar esta acción?")
    if ip_txt and ip_txt not in base:
        base = f"{base}\nIP: `{ip_txt}`"
    return f"{base}\n\nResponde *SI* para confirmar o *NO* para cancelar."


async def _obtener_admin_por_defecto(db: AsyncSession) -> Optional[Usuario]:
    """Obtiene el primer administrador activo para registrar auditorías de comandos WhatsApp."""
    res = await db.execute(
        select(Usuario)
        .where(
            Usuario.rol_id == int(RolIdEnum.ADMINISTRADOR),
            Usuario.activo.is_(True),
        )
        .order_by(Usuario.id.asc())
        .limit(1)
    )
    return res.scalar_one_or_none()


async def _reservar_message_id(message_id: Optional[str]) -> Optional[str]:
    """Registra temporalmente un message_id entrante para evitar reejecución en reintentos."""
    msg_id = (message_id or "").strip()
    if not msg_id:
        return None
    ahora = time.monotonic()
    limite = ahora - _MESSAGE_IDS_TTL
    async with _message_ids_lock:
        for clave in [k for k, ts in _message_ids_procesados.items() if ts < limite]:
            _message_ids_procesados.pop(clave, None)
        if msg_id in _message_ids_procesados:
            return ""
        while len(_message_ids_procesados) >= _MAX_MESSAGE_IDS:
            _message_ids_procesados.pop(next(iter(_message_ids_procesados)), None)
        _message_ids_procesados[msg_id] = ahora
    return msg_id


async def procesar_mensaje_whatsapp_entrante(
    db: AsyncSession,
    remitente: str,
    mensaje: str,
    message_id: Optional[str] = None,
) -> dict:
    """Procesa un comando enviado por WhatsApp validando lista blanca de administradores."""
    if not es_numero_admin_whatsapp(remitente):
        return {
            "autorizado": False,
            "respuesta": None,
            "motivo": "numero_no_autorizado",
        }

    texto = (mensaje or "").strip()
    if not texto:
        return {
            "autorizado": True,
            "respuesta": None,
            "motivo": "mensaje_vacio",
        }

    admin_user = await _obtener_admin_por_defecto(db)
    if not admin_user:
        logger.warning("No existe ningún administrador activo para ejecutar comandos vía WhatsApp.")
        return {
            "autorizado": False,
            "respuesta": None,
            "motivo": "sin_admin_activo",
        }

    msg_id_reservado = await _reservar_message_id(message_id)
    if msg_id_reservado == "":
        return {
            "autorizado": True,
            "duplicado": True,
            "respuesta": None,
            "motivo": "message_id_duplicado",
        }

    try:
        clave = normalizar_clave_telefono(remitente)
        sesion = _obtener_sesion(clave)
        norm = agente_service._normalizar_texto(texto)

        comando_a_ejecutar = texto
        confirmado = False

        # 1. Resolver confirmación pendiente (SI / NO)
        pend_conf = sesion.get("pendiente_confirmacion")
        if pend_conf:
            if _CONFIRMAR_RE.match(norm):
                comando_a_ejecutar = pend_conf["comando"]
                confirmado = True
                sesion["pendiente_confirmacion"] = None
            elif _CANCELAR_RE.match(norm):
                sesion["pendiente_confirmacion"] = None
                return {
                    "autorizado": True,
                    "respuesta": "Operación cancelada.",
                    "intencion": "cancelado_usuario",
                }
            else:
                # El usuario cambió de tema con una nueva instrucción
                sesion["pendiente_confirmacion"] = None

        # 2. Resolver desambiguación pendiente (1..N o IP)
        pend_desamb = sesion.get("pendiente_desambiguacion")
        if pend_desamb and not confirmado:
            opciones = pend_desamb.get("opciones") or []
            m_num = _SELECCION_NUM_RE.match(norm)
            if _CANCELAR_RE.match(norm):
                sesion["pendiente_desambiguacion"] = None
                return {
                    "autorizado": True,
                    "respuesta": "Selección cancelada.",
                    "intencion": "cancelado_usuario",
                }
            elif m_num:
                idx = int(m_num.group(1)) - 1
                if 0 <= idx < len(opciones):
                    comando_a_ejecutar = opciones[idx]["comando"]
                    sesion["pendiente_desambiguacion"] = None
                else:
                    return {
                        "autorizado": True,
                        "respuesta": f"Opción fuera de rango. Elige un número del 1 al {len(opciones)} o responde *NO* para cancelar.",
                        "intencion": "desambiguacion",
                    }
            elif _IPV4_EXACT_RE.match(texto):
                coincidencia = next((op for op in opciones if op.get("ip") == texto), None)
                if coincidencia:
                    comando_a_ejecutar = coincidencia["comando"]
                sesion["pendiente_desambiguacion"] = None
            else:
                sesion["pendiente_desambiguacion"] = None

        # 3. Ejecutar agente operativo reutilizando toda la lógica existente
        res = await agente_service.procesar_mensaje_agente(
            db=db,
            usuario_admin=admin_user,
            mensaje=comando_a_ejecutar,
            historial=sesion["historial"],
            confirmado=confirmado,
        )

        tarjeta_desamb = _extraer_tarjeta(res, "desambiguacion_clientes")
        if tarjeta_desamb and tarjeta_desamb.get("candidatos"):
            texto_wa, opciones = _formatear_desambiguacion_wa(tarjeta_desamb)
            sesion["pendiente_desambiguacion"] = {"opciones": opciones}
            sesion["pendiente_confirmacion"] = None
            return {
                "autorizado": True,
                "respuesta": texto_wa,
                "intencion": "desambiguacion",
            }

        tarjeta_conf = _extraer_tarjeta(res, "confirmacion_requerida")
        if tarjeta_conf or res.get("requiere_confirmacion"):
            cmd_conf = (tarjeta_conf or {}).get("comando_confirmado") or comando_a_ejecutar
            sesion["pendiente_confirmacion"] = {"comando": cmd_conf}
            sesion["pendiente_desambiguacion"] = None
            texto_wa = _formatear_confirmacion_wa(res, tarjeta_conf or {})
            return {
                "autorizado": True,
                "respuesta": texto_wa,
                "intencion": res.get("intencion"),
            }

        respuesta_wa = _markdown_a_whatsapp(res.get("respuesta") or "")
        sesion["historial"].extend([
            {"rol": "usuario", "texto": comando_a_ejecutar},
            {"rol": "agente", "texto": res.get("respuesta") or ""},
        ])
        if len(sesion["historial"]) > MAX_HISTORIAL:
            sesion["historial"] = sesion["historial"][-MAX_HISTORIAL:]

        return {
            "autorizado": True,
            "respuesta": respuesta_wa,
            "intencion": res.get("intencion"),
        }
    except Exception:
        if msg_id_reservado:
            async with _message_ids_lock:
                _message_ids_procesados.pop(msg_id_reservado, None)
        raise
