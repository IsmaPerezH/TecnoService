"""Encola y envía notificaciones por WhatsApp usando Evolution API."""

import asyncio
import json
import logging
import os
import re
import uuid
from datetime import date, datetime, timezone
from typing import Optional
import httpx
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.crypto import cifrar_opcional, descifrar_opcional
from app.database import AsyncSessionLocal
from app.models.clientes import (
    Cliente,
    Notificacion,
    TipoNotifEnum,
    CanalNotifEnum,
    EstadoNotifEnum,
)

logger = logging.getLogger(__name__)

CONFIG_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "data", "whatsapp_agente_config.json")
)

DEFAULT_CONFIG = {
    "whatsapp_provider": "evolution",
    "evolution_url": settings.WHATSAPP_API_URL or "http://localhost:8080",
    "evolution_api_key_enc": "",
    "evolution_instance": "tsee_instance",
    "whatsapp_soporte": settings.WHATSAPP_SOPORTE or "9531281949",
    "whatsapp_admin_numeros": settings.WHATSAPP_ADMIN_NUMEROS or "",
    "ai_provider": "gemini",
    "gemini_api_key_enc": "",
    "gemini_model": "gemini-3-flash-preview",
    "sintesis_ia": "auto",
}

MODOS_SINTESIS = ("auto", "siempre", "nunca")


def _solo_digitos(telefono: str | None) -> str:
    """Extrae únicamente los dígitos de un número telefónico."""
    return "".join(filter(str.isdigit, str(telefono or "")))


def formatear_telefono_legible(telefono: str | None) -> str:
    """Formatea un número de 10 dígitos en grupos legibles (ej. 953 128 1949)."""
    limpio = _solo_digitos(telefono)
    if len(limpio) == 10:
        return f"{limpio[:3]} {limpio[3:6]} {limpio[6:]}"
    return telefono or "953 128 1949"


def obtener_telefono_soporte() -> str:
    """Devuelve el teléfono de soporte configurado en formato legible."""
    cfg = obtener_configuracion()
    return formatear_telefono_legible(cfg.get("whatsapp_soporte") or settings.WHATSAPP_SOPORTE or "9531281949")


_INSTANCE_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_CFG_CACHE: Optional[tuple[str, int, dict]] = None
_HTTP_CLIENT: Optional[httpx.AsyncClient] = None


def _obtener_http_client() -> httpx.AsyncClient:
    """Devuelve el cliente HTTP compartido para comunicarse con Evolution API."""
    global _HTTP_CLIENT
    if _HTTP_CLIENT is None or _HTTP_CLIENT.is_closed:
        _HTTP_CLIENT = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=3.0, read=10.0, write=5.0, pool=3.0),
            limits=httpx.Limits(max_connections=30, max_keepalive_connections=15),
            follow_redirects=False,
        )
    return _HTTP_CLIENT


async def cerrar_http_client() -> None:
    """Cierra el cliente HTTP compartido al apagar la aplicación."""
    global _HTTP_CLIENT
    if _HTTP_CLIENT is not None and not _HTTP_CLIENT.is_closed:
        await _HTTP_CLIENT.aclose()
    _HTTP_CLIENT = None


def _sanitizar_instancia(valor: str | None) -> str:
    """Valida que el nombre de la instancia solo tenga letras, números, guion y guion bajo."""
    limpio = (valor or "tsee_instance").strip()
    if not _INSTANCE_RE.fullmatch(limpio):
        raise ValueError("evolution_instance solo puede contener letras, números, '-' y '_' (máx. 64 caracteres).")
    return limpio


def obtener_configuracion() -> dict:
    """Lee y cachea la configuración de WhatsApp e IA con las claves descifradas."""
    global _CFG_CACHE
    mtime_ns = -1
    if os.path.exists(CONFIG_PATH):
        try:
            mtime_ns = os.stat(CONFIG_PATH).st_mtime_ns
        except OSError:
            mtime_ns = -1

    if _CFG_CACHE is not None and _CFG_CACHE[0] == CONFIG_PATH and _CFG_CACHE[1] == mtime_ns:
        return dict(_CFG_CACHE[2])

    cfg = dict(DEFAULT_CONFIG)

    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                guardado = json.load(f)
                if isinstance(guardado, dict):
                    cfg.update(guardado)
        except Exception as exc:
            logger.warning("No se pudo leer %s: %s", CONFIG_PATH, exc)

    evolution_api_key = descifrar_opcional(cfg.get("evolution_api_key_enc")) or ""
    if (
        not evolution_api_key
        and settings.WHATSAPP_API_KEY
        and settings.WHATSAPP_API_KEY != "test_key"
    ):
        evolution_api_key = settings.WHATSAPP_API_KEY

    inst_raw = cfg.get("evolution_instance") or "tsee_instance"
    inst_segura = inst_raw if _INSTANCE_RE.fullmatch(str(inst_raw).strip()) else "tsee_instance"
    modo_sintesis = str(cfg.get("sintesis_ia") or "auto").strip().lower()
    if modo_sintesis not in MODOS_SINTESIS:
        modo_sintesis = "auto"

    resultado = {
        "whatsapp_provider": "evolution",
        "evolution_url": cfg.get("evolution_url") or "http://localhost:8080",
        "evolution_api_key": evolution_api_key,
        "evolution_instance": inst_segura,
        "whatsapp_soporte": cfg.get("whatsapp_soporte") or "9531281949",
        "whatsapp_admin_numeros": cfg.get("whatsapp_admin_numeros") or "",
        "ai_provider": "gemini",
        "gemini_api_key": descifrar_opcional(cfg.get("gemini_api_key_enc")) or "",
        "gemini_model": cfg.get("gemini_model") or "gemini-3-flash-preview",
        "sintesis_ia": modo_sintesis,
    }
    _CFG_CACHE = (CONFIG_PATH, mtime_ns, resultado)
    return dict(resultado)


def obtener_gemini_api_keys() -> list[str]:
    """Devuelve la lista de claves de Gemini configuradas separadas por coma o salto de línea."""
    cfg = obtener_configuracion()
    raw = cfg.get("gemini_api_key") or ""
    return [k.strip() for k in re.split(r"[\n,]+", raw) if k.strip()]


def obtener_configuracion_publica() -> dict:
    """Devuelve la configuración actual ocultando las claves secretas."""
    cfg = obtener_configuracion()
    keys = obtener_gemini_api_keys()
    return {
        "whatsapp_provider": "evolution",
        "evolution_url": cfg["evolution_url"],
        "evolution_api_key_configurada": bool(cfg["evolution_api_key"] and cfg["evolution_api_key"] != "test_key"),
        "evolution_instance": cfg["evolution_instance"],
        "whatsapp_soporte": cfg["whatsapp_soporte"],
        "whatsapp_admin_numeros": cfg["whatsapp_admin_numeros"],
        "ai_provider": "gemini",
        "gemini_api_key_configurada": len(keys) > 0,
        "gemini_api_keys_count": len(keys),
        "gemini_model": cfg["gemini_model"],
        "sintesis_ia": cfg["sintesis_ia"],
    }


def sintesis_ia_habilitada(intencion: str) -> bool:
    """Indica si conviene redactar la respuesta con Gemini según el modo configurado."""
    modo = (obtener_configuracion().get("sintesis_ia") or "auto").strip().lower()
    if modo == "nunca":
        return False
    if modo == "siempre":
        return True
    # En "auto" solo se usa el modelo donde interpretar aporta valor; las
    # consultas de saldo y planes ya traen todos los datos en la respuesta base.
    return intencion in ("diagnostico_cliente", "resumen_operativo")


def guardar_configuracion(nuevos_datos: dict) -> dict:
    """Actualiza y guarda en disco la configuración cifrando las claves sensibles."""
    global _CFG_CACHE
    actual = obtener_configuracion()

    for campo in ("evolution_url", "evolution_instance", "whatsapp_soporte", "whatsapp_admin_numeros", "gemini_model", "sintesis_ia"):
        if campo in nuevos_datos and nuevos_datos[campo] is not None:
            actual[campo] = str(nuevos_datos[campo]).strip()

    actual["evolution_instance"] = _sanitizar_instancia(actual.get("evolution_instance"))
    actual["whatsapp_provider"] = "evolution"
    actual["ai_provider"] = "gemini"
    modo_sintesis = str(actual.get("sintesis_ia") or "auto").strip().lower()
    actual["sintesis_ia"] = modo_sintesis if modo_sintesis in MODOS_SINTESIS else "auto"

    if actual["evolution_url"] and not actual["evolution_url"].startswith(("http://", "https://")):
        actual["evolution_url"] = f"http://{actual['evolution_url']}"

    for secret_key in ("evolution_api_key", "gemini_api_key"):
        if secret_key in nuevos_datos and nuevos_datos[secret_key] is not None:
            val = str(nuevos_datos[secret_key]).strip()
            if val == "__CLEAR__":
                actual[secret_key] = ""
            elif val:
                actual[secret_key] = val

    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    persistir = {
        "whatsapp_provider": "evolution",
        "evolution_url": actual["evolution_url"],
        "evolution_api_key_enc": cifrar_opcional(actual["evolution_api_key"]) or "",
        "evolution_instance": actual["evolution_instance"],
        "whatsapp_soporte": actual["whatsapp_soporte"],
        "whatsapp_admin_numeros": actual["whatsapp_admin_numeros"],
        "ai_provider": "gemini",
        "gemini_api_key_enc": cifrar_opcional(actual["gemini_api_key"]) or "",
        "gemini_model": actual["gemini_model"],
        "sintesis_ia": actual["sintesis_ia"],
    }

    tmp_path = f"{CONFIG_PATH}.{uuid.uuid4().hex[:6]}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(persistir, f, indent=2, ensure_ascii=False)
    os.replace(tmp_path, CONFIG_PATH)
    _CFG_CACHE = None

    return obtener_configuracion_publica()


def normalizar_clave_telefono(telefono: str | None) -> str:
    """Reduce un teléfono mexicano (52 o 521 + 10 dígitos) a su clave de 10 dígitos."""
    digitos = _solo_digitos(telefono)
    if len(digitos) == 13 and digitos.startswith("521"):
        return digitos[3:]
    if len(digitos) == 12 and digitos.startswith("52"):
        return digitos[2:]
    return digitos


def obtener_numeros_admin_whatsapp() -> list[str]:
    """Obtiene la lista única de teléfonos de administradores autorizados por WhatsApp."""
    cfg = obtener_configuracion()
    raw = cfg.get("whatsapp_admin_numeros") or ""
    claves = []
    for item in re.split(r"[\n,;]+", raw):
        clave = normalizar_clave_telefono(item)
        if len(clave) >= 10 and clave not in claves:
            claves.append(clave)
    return claves


def es_numero_admin_whatsapp(telefono: str | None) -> bool:
    """Indica si el número telefónico pertenece a un administrador autorizado."""
    clave = normalizar_clave_telefono(telefono)
    if len(clave) < 10:
        return False
    return clave in obtener_numeros_admin_whatsapp()


def normalizar_numero_whatsapp(telefono: str) -> str:
    """Agrega la lada 52 a teléfonos mexicanos de 10 dígitos para envío por WhatsApp."""
    limpio = _solo_digitos(telefono)
    return f"52{limpio}" if len(limpio) == 10 else limpio


async def consultar_estado_conector_whatsapp() -> dict:
    """Consulta si la instancia de Evolution API está conectada y lista para enviar."""
    cfg = obtener_configuracion()
    if not cfg["evolution_api_key"] or cfg["evolution_api_key"] == "test_key":
        return {
            "provider": "evolution",
            "conectado": False,
            "estado": "sin_credenciales",
            "detalle": "Falta configurar la API Key de Evolution API.",
        }

    base_url = cfg["evolution_url"].rstrip("/")
    instance = cfg["evolution_instance"]
    base = {"provider": "evolution", "conectado": False, "instancia": instance}
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(
                f"{base_url}/instance/connectionState/{instance}",
                headers={"apikey": cfg["evolution_api_key"]},
            )
        if resp.status_code == 200:
            data = resp.json()
            state = (data.get("instance") or {}).get("state") or data.get("state") or "close"
            conectado = state == "open"
            return {
                **base,
                "conectado": conectado,
                "estado": state,
                "detalle": (
                    f"Instancia '{instance}' vinculada y en línea."
                    if conectado
                    else f"Instancia '{instance}' en estado '{state}'. Genera el código QR para vincular."
                ),
            }
        if resp.status_code in (401, 403):
            return {
                **base,
                "estado": "no_autorizado",
                "detalle": "La API Key configurada fue rechazada por el conector de WhatsApp (HTTP 401).",
            }
        return {
            **base,
            "estado": "instancia_no_creada",
            "detalle": f"La instancia '{instance}' aún no existe en Evolution API (HTTP {resp.status_code}).",
        }
    except Exception as e:
        detalle_err = (
            f"No se detectó Evolution API en {base_url} ({e})."
            if settings.is_development
            else "No se pudo conectar con el servicio de WhatsApp."
        )
        return {**base, "estado": "servidor_apagado", "detalle": detalle_err}


async def obtener_qr_evolution(forzar: bool = False) -> dict:
    """Solicita el código QR de vinculación a Evolution API o crea la instancia si no existe."""
    cfg = obtener_configuracion()
    if not cfg["evolution_api_key"] or cfg["evolution_api_key"] == "test_key":
        return {
            "ok": False,
            "mensaje": "Configura primero una API Key válida de Evolution API en esta sección.",
        }

    base_url = cfg["evolution_url"].rstrip("/")
    instance = cfg["evolution_instance"]
    headers = {"apikey": cfg["evolution_api_key"], "Content-Type": "application/json"}

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            if forzar:
                try:
                    await client.delete(f"{base_url}/instance/logout/{instance}", headers=headers)
                except Exception:
                    pass
                await asyncio.sleep(1.0)

            r_conn = await client.get(f"{base_url}/instance/connect/{instance}", headers=headers)
            if r_conn.status_code in (401, 403):
                return {
                    "ok": False,
                    "mensaje": "API Key inválida o desincronizada con el servicio de WhatsApp (HTTP 401).",
                }
            if r_conn.status_code == 200:
                data = r_conn.json()
                qr_b64 = data.get("base64") or (data.get("qrcode") or {}).get("base64")
                if not qr_b64 and forzar:
                    await asyncio.sleep(1.5)
                    r_retry = await client.get(f"{base_url}/instance/connect/{instance}", headers=headers)
                    if r_retry.status_code == 200:
                        data = r_retry.json()
                        qr_b64 = data.get("base64") or (data.get("qrcode") or {}).get("base64")
                if qr_b64:
                    return {
                        "ok": True,
                        "instancia": instance,
                        "qr_base64": qr_b64,
                        "mensaje": "Escanea el código QR desde WhatsApp -> Dispositivos vinculados.",
                    }
                inst_info = data.get("instance") or {}
                if inst_info.get("state") == "open":
                    phone = inst_info.get("phone") or data.get("phone") or ""
                    if not phone:
                        try:
                            r_st = await client.get(f"{base_url}/instance/connectionState/{instance}", headers=headers)
                            if r_st.status_code == 200:
                                phone = (r_st.json().get("instance") or {}).get("phone") or ""
                        except Exception:
                            pass
                    return {
                        "ok": True,
                        "conectado": True,
                        "phone": phone,
                        "instancia": instance,
                        "mensaje": f"La instancia ya está vinculada al número +{phone}." if phone else "La instancia ya se encuentra vinculada y activa.",
                    }

            payload_create = {
                "instanceName": instance,
                "qrcode": True,
                "integration": "WHATSAPP-BAILEYS",
            }
            r_create = await client.post(f"{base_url}/instance/create", headers=headers, json=payload_create)
            if r_create.status_code in (200, 201):
                data = r_create.json()
                qr_b64 = (data.get("qrcode") or {}).get("base64") or data.get("base64")
                return {
                    "ok": True,
                    "instancia": instance,
                    "qr_base64": qr_b64,
                    "mensaje": "Instancia creada. Escanea el código QR con tu teléfono.",
                }
            return {
                "ok": False,
                "mensaje": f"Evolution API respondió HTTP {r_create.status_code}."
                + (f" {r_create.text[:180]}" if settings.is_development else ""),
            }
    except Exception as e:
        return {
            "ok": False,
            "mensaje": (
                f"No se pudo conectar con Evolution API en {base_url}. Verifica que el contenedor esté encendido ({e})."
                if settings.is_development
                else "No se pudo conectar con el servicio de WhatsApp. Verifica que el contenedor esté encendido."
            ),
        }


async def enviar_mensaje_whatsapp(telefono: str, mensaje: str) -> dict:
    """Envía un mensaje de texto por WhatsApp a través de Evolution API."""
    cfg = obtener_configuracion()
    numero = normalizar_numero_whatsapp(telefono)

    if not numero or len(numero) < 10:
        return {
            "status": "error",
            "provider": "evolution",
            "detalle": f"Número de teléfono inválido: '{telefono}'",
        }

    if not cfg["evolution_api_key"] or cfg["evolution_api_key"] == "test_key":
        return {
            "status": "error",
            "provider": "evolution",
            "detalle": "Falta configurar una API Key válida de Evolution API.",
        }

    url = f"{cfg['evolution_url'].rstrip('/')}/message/sendText/{cfg['evolution_instance']}"
    headers = {"apikey": cfg["evolution_api_key"], "Content-Type": "application/json"}
    payload = {"number": numero, "text": mensaje}
    try:
        client = _obtener_http_client()
        resp = await client.post(url, json=payload, headers=headers, timeout=5.0)
        if resp.status_code in (200, 201):
            return {
                "status": "enviado",
                "provider": "evolution",
                "destinatario": numero,
                "respuesta": resp.json(),
            }
        return {
            "status": "error",
            "provider": "evolution",
            "codigo": resp.status_code,
            "detalle": resp.text[:250] if settings.is_development else f"Error HTTP {resp.status_code} al enviar mensaje.",
        }
    except Exception as e:
        return {
            "status": "error",
            "provider": "evolution",
            "detalle": str(e) if settings.is_development else "Error de comunicación con el conector de WhatsApp.",
        }


def _aplicar_resultado_envio(notif: Notificacion, res: dict) -> str:
    """Actualiza intentos, estado y error de una notificación tras intentar enviarla."""
    if res.get("status") == "enviado":
        notif.intentos = (notif.intentos or 0) + 1
        notif.estado = EstadoNotifEnum.enviada
        notif.enviado_en = datetime.now(timezone.utc)
        notif.error_mensaje = None
        return "enviada"
    notif.intentos = (notif.intentos or 0) + 1
    notif.estado = EstadoNotifEnum.fallida
    notif.error_mensaje = str(res.get("detalle") or "Error de conexión con pasarela WhatsApp")[:250]
    return "fallida"


async def verificar_notificacion_duplicada_hoy(
    db: AsyncSession,
    cliente_id: int,
    tipo: TipoNotifEnum,
) -> bool:
    """Verifica si ya se programó hoy (hora México) una notificación del mismo tipo para el cliente."""
    from zoneinfo import ZoneInfo

    tz_mx = ZoneInfo("America/Mexico_City")
    hoy_mx = datetime.now(tz_mx).date()
    inicio = datetime.combine(hoy_mx, datetime.min.time(), tzinfo=tz_mx).astimezone(timezone.utc)
    fin = datetime.combine(hoy_mx, datetime.max.time(), tzinfo=tz_mx).astimezone(timezone.utc)
    res = await db.execute(
        select(Notificacion.id)
        .where(
            Notificacion.cliente_id == cliente_id,
            Notificacion.tipo == tipo,
            Notificacion.programado_en >= inicio,
            Notificacion.programado_en <= fin,
        )
        .limit(1)
    )
    return res.scalar_one_or_none() is not None


async def encolar_notificacion(
    db: AsyncSession,
    cliente_id: int,
    tipo: TipoNotifEnum,
    mensaje: str,
) -> Notificacion:
    """Guarda una notificación de WhatsApp como pendiente en la base de datos."""
    notif = Notificacion(
        cliente_id=cliente_id,
        tipo=tipo,
        canal=CanalNotifEnum.whatsapp,
        mensaje=mensaje,
        estado=EstadoNotifEnum.pendiente,
        intentos=0,
        programado_en=datetime.now(timezone.utc),
    )
    db.add(notif)
    await db.flush()
    return notif


async def despachar_notificacion_por_id_background(notificacion_id: int) -> None:
    """Envía en segundo plano una notificación ya registrada usando su propia sesión."""
    try:
        async with AsyncSessionLocal() as db:
            notif = await db.get(Notificacion, notificacion_id)
            if not notif or notif.estado == EstadoNotifEnum.enviada:
                return
            cliente = await db.get(Cliente, notif.cliente_id)
            res = (
                await enviar_mensaje_whatsapp(cliente.telefono, notif.mensaje)
                if (cliente and cliente.telefono)
                else {"detalle": "El cliente no cuenta con número de teléfono válido."}
            )
            _aplicar_resultado_envio(notif, res)
            await db.commit()
    except Exception as exc:
        logger.warning("No se pudo despachar en background la notificación #%s: %s", notificacion_id, exc)


async def registrar_y_enviar_notificacion(
    db: AsyncSession,
    cliente: Cliente,
    tipo: TipoNotifEnum,
    mensaje: str,
) -> Notificacion:
    """Crea la notificación en base de datos y la envía inmediatamente por WhatsApp."""
    notif = await encolar_notificacion(db, cliente.id, tipo, mensaje)
    _aplicar_resultado_envio(notif, await enviar_mensaje_whatsapp(cliente.telefono, mensaje))
    await db.flush()
    await db.refresh(notif)
    return notif


async def despachar_notificaciones_pendientes(
    db: AsyncSession,
    reintentar_fallidas: bool = True,
    max_intentos: int = 3,
    limite: int = 200,
    pausa_entre_envios_seg: float = 0.0,
) -> dict:
    """Procesa y envía el lote de notificaciones pendientes o fallidas con reintentos disponibles."""
    condiciones = [Notificacion.estado == EstadoNotifEnum.pendiente]
    if reintentar_fallidas:
        condiciones.append(
            (Notificacion.estado == EstadoNotifEnum.fallida) & (Notificacion.intentos < max_intentos)
        )

    res = await db.execute(
        select(Notificacion)
        .where(or_(*condiciones))
        .order_by(Notificacion.id.asc())
        .limit(limite)
        .with_for_update(skip_locked=True)
    )
    cola = list(res.scalars().all())
    if not cola:
        return {"procesadas": 0, "enviadas": 0, "fallidas": 0}

    clientes_map: dict[int, Optional[Cliente]] = {}
    for n in cola:
        if n.cliente_id not in clientes_map:
            clientes_map[n.cliente_id] = await db.get(Cliente, n.cliente_id)

    sem = asyncio.Semaphore(5)
    conteo = {"enviada": 0, "fallida": 0}

    async def _procesar(n: Notificacion):
        cli = clientes_map.get(n.cliente_id)
        if not cli or not cli.telefono:
            conteo[_aplicar_resultado_envio(n, {"detalle": "El cliente no cuenta con número de teléfono válido."})] += 1
            return
        async with sem:
            r_envio = await enviar_mensaje_whatsapp(cli.telefono, n.mensaje)
        conteo[_aplicar_resultado_envio(n, r_envio)] += 1

    if pausa_entre_envios_seg > 0:
        for idx, n in enumerate(cola):
            await _procesar(n)
            if idx < len(cola) - 1:
                await asyncio.sleep(pausa_entre_envios_seg)
    else:
        await asyncio.gather(*(_procesar(n) for n in cola))
    await db.commit()

    return {
        "procesadas": len(cola),
        "enviadas": conteo["enviada"],
        "fallidas": conteo["fallida"],
    }
