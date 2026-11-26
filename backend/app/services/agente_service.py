import asyncio
import json
import logging
import re
import socket
import unicodedata
from datetime import date, datetime
from typing import Optional
import httpx
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.clientes import (
    Cliente,
    EstadoClienteEnum,
    Plan,
    Sector,
    Pago,
    EstadoPagoEnum,
    TipoNotifEnum,
)
from app.models.routers import Router
from app.models.ordenes import EquipoCliente
from app.models.inventario import Producto
from app.models.tickets import Ticket, EstadoTicketEnum, PrioridadEnum, TipoTicketEnum
from app.models.promesas import PromesaPago, EstadoPromesaEnum
from app.models.usuarios import Usuario, LogAuditoria
from app.services import mikrotik_service
from app.services.router_resolver import (
    obtener_router_de_cliente,
    obtener_router_activo_o_primero,
    suspender_cliente_mikrotik,
    reactivar_cliente_mikrotik,
)
from app.services.whatsapp_service import (
    obtener_configuracion,
    obtener_telefono_soporte,
    obtener_gemini_api_keys,
    registrar_y_enviar_notificacion,
)

logger = logging.getLogger(__name__)

STOPWORDS_RAG = {
    "reinicia", "reiniciar", "reiniciale", "reinicialo", "patea", "patear", "sesion", "equipo",
    "antena", "router", "modem", "ont", "cpe", "enlace", "arp", "pppoe", "dhcp",
    "suspende", "suspender", "suspendele", "suspendelo", "corta", "cortar", "cortale",
    "bloquea", "bloquear", "cancelar", "cancela", "baja", "definitiva",
    "reactiva", "reactivar", "reactivale", "activalo", "activa", "activar", "habilita", "habilitar",
    "diagnostica", "diagnosticar", "ping", "estado", "conexion", "red", "cola", "trafico", "velocidad",
    "busca", "buscar", "consulta", "consultar", "informacion", "datos", "ficha", "saldo", "revisa", "revisar",
    "envia", "enviar", "enviale", "manda", "mandar", "mandale", "whatsapp", "aviso", "recordatorio",
    "mensaje", "notifica", "notificar", "notificacion",
    "crea", "crear", "abre", "abrir", "levanta", "levantar", "registra", "registrar",
    "ticket", "reporte", "falla", "soporte", "incidencia",
    "lento", "lentitud", "intermitente", "intermitencia", "noche", "tarde", "manana", "dia",
    "hoy", "ayer", "rato", "cada", "solo", "sola", "senal", "caido", "caida", "sin", "internet",
    "urgente", "alta", "media", "baja", "prioridad", "morosos", "moroso", "vencidos", "vencido",
    "todos", "todas", "lote", "masivo", "general", "resumen", "cuantos", "total", "ingresos",
    "cobrado", "cobranza", "inventario", "stock",
    "del", "de", "al", "el", "la", "los", "las", "un", "una", "unos", "unas", "por", "para",
    "con", "en", "se", "le", "lo", "me", "te", "su", "sus", "mi", "mis", "tu", "tus", "ya",
    "no", "si", "que", "como", "esta", "estan", "tiene", "tienen", "porque", "cuando", "donde",
    "quien", "cual", "pero", "mas", "muy", "este", "ese", "esa", "cliente", "clientes",
    "suscriptor", "suscriptores", "servicio", "favor", "dice", "llego", "pago", "pagado", "ahora",
}


def _normalizar_texto(texto: str) -> str:
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto.strip().lower())
    return nfkd.encode("ascii", "ignore").decode("ascii")


def _respuesta_agente(intencion: str, respuesta: str, acciones: list = None, tarjetas: list = None, **extra) -> dict:
    return {
        "intencion": intencion,
        "respuesta": respuesta,
        "acciones": acciones or [],
        "tarjetas": tarjetas or [],
        "timestamp": datetime.now().strftime("%H:%M:%S"),
        **extra,
    }


def _extraer_horas_prorroga(texto: str) -> int:
    norm = _normalizar_texto(texto)
    m_horas = re.search(r"\b(24|48|72)\s*(?:h|hrs|horas)?\b", norm)
    if m_horas:
        return int(m_horas.group(1))
    if re.search(r"\b(?:1|un)\s*dia\b", norm):
        return 24
    if re.search(r"\b(?:2|dos)\s*dias\b", norm):
        return 48
    if re.search(r"\b(?:3|tres)\s*dias\b", norm):
        return 72
    return 24


def clasificar_intencion_local(mensaje: str) -> str:
    raw = mensaje.strip()
    norm = _normalizar_texto(raw)

    patrones_saludo = (
        r"^(?:hola|buenos?\s*dias?|buenas?\s*tardes?|buenas?\s*noches?|que\s*tal|buenas?|saludos?|hey)\b",
    )
    if any(re.search(p, norm) for p in patrones_saludo) and len(norm.split()) <= 4:
        return "saludo" 

    patrones_ticket = (
        r"\b(?:crea|crear|abre|abrir|levanta|levantar|genera|generar|registra|registrar)\b.*\b(?:ticket|reporte|folio|incidencia)\b",
        r"\b(?:nuevo|un)\s+ticket\b",
    )
    if any(re.search(p, norm) for p in patrones_ticket):
        return "crear_ticket"

    # Promesas de pago / prórrogas
    patrones_promesa = (
        r"\b(?:promesa\s+de\s+pago|prorroga|extension\s+de\s+pago)\b",
        r"\b(?:dale|darle|dar|concede\w*|otorga\w*)\b.*\b(?:gracia|prorroga|promesa)\b",
    )
    if any(re.search(p, norm) for p in patrones_promesa):
        return "promesa_pago"

    # Consulta de saldo / fecha de pago / corte
    patrones_saldo = (
        r"\b(?:cuanto\s+debe|saldo|deuda|adeudo|cuanto\s+tiene\s+que\s+pagar|cuando\s+vence|fecha\s+de\s+(?:corte|vencimiento|pago)|estado\s+de\s+cuenta)\b",
        r"\b(?:al\s+corriente|va\s+al\s+corriente|esta\s+al\s+corriente|debe\s+meses)\b",
    )
    if any(re.search(p, norm) for p in patrones_saldo):
        return "consultar_saldo"

    # Catálogo de planes y tarifas
    patrones_planes = (
        r"\b(?:que\s+planes|lista\s+de\s+planes|paquetes\s+de\s+internet|tarifas|cuanto\s+cuesta\s+el\s+plan|planes\s+disponibles|megas\s+ofrecemos|velocidades\s+disponibles)\b",
        r"\bplanes\s+de\s+internet\b",
    )
    if any(re.search(p, norm) for p in patrones_planes):
        return "consultar_planes"

    es_pregunta = "por que" in norm or "porque no" in norm or raw.startswith("¿") or raw.endswith("?")
    tiene_negacion = bool(
        re.search(r"\bno\s+(?:le\s+|lo\s+|la\s+)?(?:suspend\w+|cort\w+|bloque\w+|reinici\w+|cancel\w+|mand\w+|envi\w+)\b", norm)
    )

    if not es_pregunta and not tiene_negacion:
        if re.search(r"\b(?:cancela|cancelar|da\s+de\s+baja|dar\s+de\s+baja)\b.*\b(?:servicio|cliente|suscriptor|contrato)\b", norm):
            return "cancelar_servicio"

        if (
            re.search(r"\b(?:suspende|suspender|suspendele|suspendelo|bloquea|bloquear)\b", norm)
            or re.search(r"\b(?:corta|cortar|cortale)\s+(?:el\s+)?(?:servicio|internet|a\b)", norm)
        ) and not re.search(r"\bse\s+(?:le\s+)?(?:corta|suspende|bloquea)\b", norm):
            return "suspender_servicio"

        if (
            re.search(r"\b(?:reactiva\w*|activa\w*|habilita\w*)\b|\bquita\w*\s+de\s+morosos\b", norm)
            and not re.search(r"\b(?:desactiva\w*|inactiva\w*)\b", norm)
        ):
            return "reactivar_servicio"

        if (
            re.search(r"\b(?:reinicia|reiniciar|reiniciale|reinicialo|patea|patear)\b|\b(?:renueva|libera)\s+(?:la\s+)?(?:sesion|arp)\b", norm)
            and not re.search(r"\bse\s+(?:le\s+)?reinicia\b|\breinicia\s+solo\b", norm)
        ):
            return "reiniciar_sesion"

        pide_wa = bool(
            re.search(r"\b(?:envia\w*|enviar|manda\w*|mandar|notifica\w*|notificar)\b.*\b(?:whatsapp|aviso|recordatorio|mensaje)\b", norm)
            or re.search(r"\b(?:whatsapp|aviso|recordatorio)\b.*\b(?:a|para)\b", norm)
        ) and not re.search(r"\bno\s+(?:le\s+)?llego\b", norm)

        if pide_wa:
            if re.search(r"\b(?:todos|todas|vencidos|morosos|lote|masivo)\b", norm):
                return "whatsapp_masivo_vencidos"
            return "enviar_whatsapp"

    if re.search(r"\b(?:cuantos|resumen|metricas|ingresos|cobrado|recaudacion|inventario|stock|estado\s+del\s+router|como\s+esta\s+el\s+router|como\s+esta\s+la\s+red)\b", norm):
        return "resumen_operativo"

    return "diagnostico_cliente"


def _obtener_modelos_gemini(cfg: dict) -> list[str]:
    modelo_cfg = cfg.get("gemini_model") or "gemini-3-flash-preview"
    modelos_unicos: list[str] = []
    for m in (modelo_cfg, "gemini-3-flash-preview", "gemini-2.5-flash", "gemini-1.5-flash"):
        if m and m not in modelos_unicos:
            modelos_unicos.append(m)
    return modelos_unicos


async def clasificar_intencion_con_llm(mensaje: str) -> Optional[dict]:
    cfg = obtener_configuracion()
    keys = obtener_gemini_api_keys()
    if not keys:
        return None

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

    modelos_unicos = _obtener_modelos_gemini(cfg)

    payload = {
        "system_instruction": {"parts": [{"text": instruccion}]},
        "contents": [{"parts": [{"text": mensaje}]}],
        "generationConfig": {
            "temperature": 0.0,
            "maxOutputTokens": 300,
            "responseMimeType": "application/json",
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }

    ips_locales: list[Optional[str]] = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip_cand = info[4][0]
            if (
                ip_cand
                and not ip_cand.startswith(("127.", "169.254.", "192.168.10.", "192.168.56.", "172.", "100."))
                and ip_cand not in ips_locales
            ):
                ips_locales.append(ip_cand)
    except Exception:
        pass
    ips_locales.append(None)

    for idx, key in enumerate(keys):
        headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
        for ip_loc in ips_locales:
            transport = httpx.AsyncHTTPTransport(local_address=ip_loc) if ip_loc else None
            try:
                async with httpx.AsyncClient(transport=transport, timeout=7.5) as client:
                    for model in modelos_unicos:
                        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                        r = await client.post(url, headers=headers, json=payload)
                        if r.status_code == 200:
                            data = r.json()
                            parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
                            for part in parts:
                                if part.get("text"):
                                    return json.loads(part["text"])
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
            except Exception:
                continue

    return None


async def sintetizar_respuesta_con_llm(
    mensaje_usuario: str,
    intencion: str,
    contexto_datos: dict,
    respuesta_base: str,
) -> str:
    cfg = obtener_configuracion()
    keys = obtener_gemini_api_keys()
    if not keys:
        return respuesta_base

    modelos_unicos = _obtener_modelos_gemini(cfg)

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

    payload = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 800,
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }

    try:
        async with httpx.AsyncClient(timeout=8.5) as client:
            for idx, key in enumerate(keys):
                headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
                for model in modelos_unicos:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                    r = await client.post(url, headers=headers, json=payload)
                    if r.status_code == 200:
                        data = r.json()
                        parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
                        text_out = "".join(p.get("text", "") for p in parts).strip()
                        if text_out:
                            return text_out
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
        logger.warning("No se pudo sintetizar respuesta con Gemini: %s", exc)

    return respuesta_base


async def buscar_clientes_rag(
    db: AsyncSession,
    texto_busqueda: str,
    historial: Optional[list[dict]] = None,
) -> list[Cliente]:
    res = await db.execute(
        select(Cliente)
        .options(selectinload(Cliente.plan), selectinload(Cliente.sector))
        .where(Cliente.estado != EstadoClienteEnum.cancelado)
        .order_by(Cliente.id.asc())
    )
    todos = list(res.scalars().all())
    if not todos:
        return []

    def _buscar_en_texto(raw_text: str) -> tuple[bool, list[Cliente]]:
        norm_query = _normalizar_texto(raw_text)

        ip_match = re.search(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", raw_text)
        if ip_match:
            ip_buscada = ip_match.group(0)
            return True, [c for c in todos if c.ip_asignada and str(c.ip_asignada).split("/")[0] == ip_buscada]

        id_match = re.search(r"(?:cliente|suscriptor|id|#)\s*#?(\d+)\b", norm_query) or re.match(r"^\s*#?(\d+)\s*$", norm_query)
        if id_match:
            cid = int(id_match.group(1))
            return True, [c for c in todos if c.id == cid]

        tokens = [t for t in re.findall(r"[a-z0-9]+", norm_query) if t not in STOPWORDS_RAG and len(t) >= 3]
        if not tokens:
            return False, []

        puntuados: list[tuple[int, Cliente]] = []
        for c in todos:
            palabras_nombre = _normalizar_texto(c.nombre_completo).split()
            tel_norm = _normalizar_texto(c.telefono or "")
            score = 0
            for tok in tokens:
                if tok in palabras_nombre:
                    score += 4
                elif any(p.startswith(tok) for p in palabras_nombre):
                    score += 2
                elif len(tok) >= 7 and tok in tel_norm:
                    score += 4
            if score > 0:
                puntuados.append((score, c))

        puntuados.sort(key=lambda x: (-x[0], x[1].id))
        if not puntuados:
            return True, []
        mejor = puntuados[0][0]
        return True, [c for sc, c in puntuados if sc == mejor]

    tiene_entidad, encontrados = _buscar_en_texto(texto_busqueda)
    if encontrados or tiene_entidad:
        return encontrados

    if historial:
        for item in reversed(historial[-4:]):
            texto_prev = (item or {}).get("texto") or (item or {}).get("mensaje") or ""
            if texto_prev:
                _, enc_prev = _buscar_en_texto(texto_prev)
                if len(enc_prev) == 1:
                    return enc_prev

    return []


async def _armar_ficha_cliente(db: AsyncSession, cliente: Cliente) -> dict:
    plan = cliente.plan or (await db.get(Plan, cliente.plan_id) if cliente.plan_id else None)
    sector = cliente.sector or (await db.get(Sector, cliente.sector_id) if cliente.sector_id else None)

    res_eq = await db.execute(
        select(EquipoCliente)
        .options(selectinload(EquipoCliente.producto))
        .where(EquipoCliente.cliente_id == cliente.id)
    )
    equipos = [
        {
            "producto": eq.producto.nombre if eq.producto else "Equipo",
            "serie": eq.numero_serie,
            "mac": str(eq.mac_address) if eq.mac_address else None,
        }
        for eq in res_eq.scalars().all()
    ]

    res_pago = await db.execute(
        select(Pago)
        .where(Pago.cliente_id == cliente.id, Pago.estado == EstadoPagoEnum.activo)
        .order_by(Pago.id.desc())
        .limit(1)
    )
    ult_pago = res_pago.scalar_one_or_none()

    return {
        "id": cliente.id,
        "nombre_completo": cliente.nombre_completo,
        "telefono": cliente.telefono,
        "direccion": cliente.direccion,
        "estado": cliente.estado.value if hasattr(cliente.estado, "value") else str(cliente.estado),
        "semaforo": cliente.semaforo,
        "ip_asignada": str(cliente.ip_asignada) if cliente.ip_asignada else None,
        "tipo_conexion": cliente.tipo_conexion,
        "plan": plan.nombre if plan else "Sin plan",
        "velocidad": f"{plan.velocidad_bajada_mbps}M / {plan.velocidad_subida_mbps}M" if plan else "N/A",
        "precio_mensual": float(cliente.precio_contratado or (plan.precio if plan else 0)),
        "sector": sector.nombre if sector else "Sin sector",
        "fecha_vencimiento": cliente.fecha_vencimiento.strftime("%d/%m/%Y") if cliente.fecha_vencimiento else "N/A",
        "ultimo_pago_folio": ult_pago.folio if ult_pago else None,
        "ultimo_pago_monto": float(ult_pago.monto) if ult_pago else None,
        "ultimo_pago_fecha": ult_pago.fecha_pago.strftime("%d/%m/%Y") if ult_pago and ult_pago.fecha_pago else None,
        "ultimo_pago_metodo": (ult_pago.metodo_pago.value if hasattr(ult_pago.metodo_pago, "value") else str(ult_pago.metodo_pago)) if ult_pago else None,
        "equipos": equipos,
    }


async def tool_resumen_operativo(db: AsyncSession) -> dict:
    hoy = date.today()
    primer_dia_mes = hoy.replace(day=1)

    res_cli = await db.execute(select(Cliente).where(Cliente.estado != EstadoClienteEnum.cancelado))
    clientes = list(res_cli.scalars().all())

    activos = sum(1 for c in clientes if c.estado == EstadoClienteEnum.activo)
    suspendidos = sum(1 for c in clientes if c.estado == EstadoClienteEnum.suspendido)
    en_gracia = sum(1 for c in clientes if c.semaforo == "ambar")

    res_cobro_hoy = await db.execute(
        select(func.coalesce(func.sum(Pago.monto), 0)).where(Pago.fecha_pago == hoy, Pago.estado == EstadoPagoEnum.activo)
    )
    cobrado_hoy = float(res_cobro_hoy.scalar() or 0)

    res_cobro_mes = await db.execute(
        select(func.coalesce(func.sum(Pago.monto), 0)).where(Pago.fecha_pago >= primer_dia_mes, Pago.estado == EstadoPagoEnum.activo)
    )
    cobrado_mes = float(res_cobro_mes.scalar() or 0)

    res_tkt = await db.execute(
        select(func.count(Ticket.id)).where(Ticket.estado.in_([EstadoTicketEnum.abierto, EstadoTicketEnum.en_proceso]))
    )
    tickets_abiertos = int(res_tkt.scalar() or 0)

    res_prod = await db.execute(
        select(Producto).where(Producto.activo == True, Producto.stock_actual <= Producto.stock_minimo)
    )
    alertas_stock = [
        {"nombre": p.nombre, "stock_actual": float(p.stock_actual), "unidad": p.unidad_medida.value}
        for p in res_prod.scalars().all()
    ]

    router_info = {"en_linea": False, "nombre": "Sin router", "host": None}
    res_r = await db.execute(select(Router).where(Router.activo == True).order_by(Router.id).limit(1))
    r_db = res_r.scalar_one_or_none()
    if r_db:
        r_dto = await obtener_router_activo_o_primero(r_db.id, db)
        router_info = {
            "id": r_db.id,
            "nombre": r_db.nombre,
            "host": str(r_db.host),
            "modelo": r_db.modelo_hardware,
            "en_linea": False,
        }
        if r_dto:
            try:
                rec = await asyncio.to_thread(mikrotik_service.obtener_recursos_router, router=r_dto, timeout=2.5)
                queues = await asyncio.to_thread(mikrotik_service.listar_simple_queues, router=r_dto)
                morosos = await asyncio.to_thread(mikrotik_service.listar_clientes_suspendidos_mikrotik, router=r_dto)
                router_info.update({
                    "en_linea": True,
                    "version": rec.get("version"),
                    "cpu_load": rec.get("cpu_load"),
                    "free_memory_mb": rec.get("free_memory_mb"),
                    "uptime": rec.get("uptime"),
                    "total_queues": len(queues),
                    "total_morosos_firewall": len(morosos),
                })
            except Exception as e:
                router_info["error"] = str(e)

    return {
        "total_clientes": len(clientes),
        "clientes_activos": activos,
        "clientes_en_gracia": en_gracia,
        "clientes_suspendidos": suspendidos,
        "cobrado_hoy": cobrado_hoy,
        "cobrado_mes": cobrado_mes,
        "tickets_abiertos": tickets_abiertos,
        "alertas_stock": alertas_stock,
        "router": router_info,
    }


async def tool_diagnosticar_cliente(db: AsyncSession, cliente: Cliente) -> dict:
    ficha = await _armar_ficha_cliente(db, cliente)
    ip_str = ficha["ip_asignada"]
    router_dto = await obtener_router_de_cliente(cliente, db)

    diag = {
        "router_conectado": False,
        "en_linea": False,
        "latencia_ms": None,
        "mac_detectada": None,
        "cola_nombre": None,
        "velocidad_actual": None,
        "bytes_transmitidos": None,
        "moroso": False,
        "detalle": "Sin conexión con el router MikroTik",
        "salud_enlace": "desconocido",
        "evaluacion": "",
    }
    if router_dto:
        try:
            diag = await asyncio.to_thread(
                mikrotik_service.diagnosticar_conexion_cliente,
                ip=ip_str,
                pppoe_usuario=cliente.pppoe_usuario if cliente.tipo_conexion == "pppoe" else None,
                router=router_dto,
            )
        except Exception as e:
            diag["router_conectado"] = False
            diag["detalle"] = f"Error al consultar RouterOS ({router_dto.host}): {e}"

    evaluaciones = []
    if not diag.get("router_conectado"):
        diag["salud_enlace"] = "sin_router"
        evaluaciones.append(f"No hay comunicación con el router MikroTik ({router_dto.host if router_dto else 'Sin router vinculado'}).")
    elif diag.get("moroso"):
        diag["salud_enlace"] = "moroso"
        evaluaciones.append("Servicio bloqueado: la IP se encuentra en la lista 'morosos' del firewall MikroTik.")
    elif not diag.get("en_linea"):
        diag["salud_enlace"] = "offline"
        evaluaciones.append("Equipo sin respuesta ICMP / offline (posible equipo apagado o falla de cableado).")
    else:
        lat = diag.get("latencia_ms")
        if lat is not None:
            if lat <= 35:
                evaluaciones.append(f"Latencia óptima ({lat} ms), enlace inalámbrico/fibra estable.")
                diag["salud_enlace"] = "optimo"
            elif lat <= 85:
                evaluaciones.append(f"Latencia moderada ({lat} ms), tráfico aceptable.")
                diag["salud_enlace"] = "moderado"
            else:
                evaluaciones.append(f"Latencia elevada ({lat} ms), posible interferencia o congestión en el sector.")
                diag["salud_enlace"] = "degradado"
        else:
            diag["salud_enlace"] = "activo"
            evaluaciones.append("Sesión detectada activa en RouterOS.")

    diag["evaluacion"] = " ".join(evaluaciones)

    return {
        "cliente": ficha,
        "diagnostico_mikrotik": diag,
        "router_host": router_dto.host if router_dto else None,
    }


async def tool_consultar_saldo(db: AsyncSession, cliente: Cliente) -> dict:
    ficha = await _armar_ficha_cliente(db, cliente)
    hoy = date.today()
    venc = cliente.fecha_vencimiento

    dias_diferencia = 0
    al_corriente = True
    situacion = "Al corriente"

    if venc:
        dias_diferencia = (hoy - venc).days
        if dias_diferencia <= 0:
            al_corriente = True
            dias_restantes = abs(dias_diferencia)
            situacion = f"Al corriente — Próximo corte en {dias_restantes} día(s) ({venc.strftime('%d/%m/%Y')})"
        elif dias_diferencia <= 3:
            al_corriente = False
            situacion = f"En periodo de gracia / tolerancia ({dias_diferencia} día(s) de atraso, corte {venc.strftime('%d/%m/%Y')})"
        else:
            al_corriente = False
            situacion = f"Vencido con mora ({dias_diferencia} días de atraso, venció {venc.strftime('%d/%m/%Y')})"
    else:
        situacion = "Sin fecha de vencimiento configurada"

    res_promesa = await db.execute(
        select(PromesaPago)
        .where(
            PromesaPago.cliente_id == cliente.id,
            PromesaPago.estado == EstadoPromesaEnum.activa.value,
        )
        .order_by(PromesaPago.id.desc())
        .limit(1)
    )
    promesa_activa = res_promesa.scalar_one_or_none()

    res_pagos = await db.execute(
        select(Pago)
        .where(Pago.cliente_id == cliente.id)
        .order_by(Pago.id.desc())
        .limit(3)
    )
    pagos_hist = [
        {
            "id": p.id,
            "folio": p.folio,
            "monto": float(p.monto),
            "fecha": p.fecha_pago.strftime("%d/%m/%Y") if p.fecha_pago else "N/A",
            "metodo": p.metodo_pago.value if hasattr(p.metodo_pago, "value") else str(p.metodo_pago),
            "estado": p.estado.value if hasattr(p.estado, "value") else str(p.estado),
        }
        for p in res_pagos.scalars().all()
    ]

    return {
        "cliente": ficha,
        "monto_mensual": ficha["precio_mensual"],
        "fecha_vencimiento": ficha["fecha_vencimiento"],
        "dias_diferencia": dias_diferencia,
        "situacion": situacion,
        "al_corriente": al_corriente,
        "promesa_activa": {
            "id": promesa_activa.id,
            "horas": promesa_activa.horas_prorroga,
            "fecha_limite": promesa_activa.fecha_limite.strftime("%d/%m/%Y a las %H:%M hrs"),
        } if promesa_activa else None,
        "ultimos_pagos": pagos_hist,
    }


async def tool_consultar_planes(db: AsyncSession) -> dict:
    res = await db.execute(
        select(Plan)
        .where(Plan.activo == True)
        .order_by(Plan.precio.asc())
    )
    planes = list(res.scalars().all())
    return {
        "total": len(planes),
        "planes": [
            {
                "id": p.id,
                "nombre": p.nombre,
                "bajada_mbps": p.velocidad_bajada_mbps,
                "subida_mbps": p.velocidad_subida_mbps,
                "precio": float(p.precio),
            }
            for p in planes
        ],
    }


async def _respuesta_desambiguacion(db: AsyncSession, candidatos: list[Cliente], accion_label: str, comando_plantilla: str) -> dict:
    opciones = []
    for c in candidatos[:6]:
        ficha = await _armar_ficha_cliente(db, c)
        opciones.append({
            "id": c.id,
            "nombre_completo": c.nombre_completo,
            "ip_asignada": ficha["ip_asignada"],
            "sector": ficha["sector"],
            "plan": ficha["plan"],
            "estado": ficha["estado"],
            "comando": comando_plantilla.format(id=c.id, nombre=c.nombre_completo),
        })
    return _respuesta_agente(
        "desambiguacion",
        f"Encontré **{len(candidatos)} suscriptores** que coinciden con tu búsqueda para **{accion_label}**. Selecciona a cuál te refieres:",
        tarjetas=[{"tipo": "desambiguacion_clientes", "accion_label": accion_label, "candidatos": opciones}],
    )


async def procesar_mensaje_agente(
    db: AsyncSession,
    usuario_admin: Usuario,
    mensaje: str,
    historial: Optional[list[dict]] = None,
    confirmado: bool = False,
) -> dict:
    intencion = clasificar_intencion_local(mensaje)
    busqueda_override = None

    norm = _normalizar_texto(mensaje)
    es_pregunta_o_neg = "por que" in norm or bool(
        re.search(r"\bno\s+(?:le\s+|lo\s+|la\s+)?(?:suspend\w+|cort\w+|bloque\w+|reinici\w+|cancel\w+)\b", norm)
    )
    horas_prorroga_detectadas = _extraer_horas_prorroga(mensaje)

    if intencion == "saludo":
        return _respuesta_agente(
            "saludo",
            "Hola. ¿En qué te ayudo hoy?",
        )

    if not es_pregunta_o_neg:
        llm_res = await clasificar_intencion_con_llm(mensaje)
        if llm_res and llm_res.get("intencion") in {
            "resumen_operativo",
            "diagnostico_cliente",
            "consultar_saldo",
            "promesa_pago",
            "consultar_planes",
            "reiniciar_sesion",
            "suspender_servicio",
            "reactivar_servicio",
            "cancelar_servicio",
            "enviar_whatsapp",
            "whatsapp_masivo_vencidos",
            "crear_ticket",
        }:
            if intencion != "crear_ticket":
                intencion = llm_res["intencion"]
            if llm_res.get("busqueda_cliente"):
                busqueda_override = str(llm_res["busqueda_cliente"])
            if llm_res.get("horas_prorroga") and int(llm_res["horas_prorroga"]) in (24, 48, 72):
                horas_prorroga_detectadas = int(llm_res["horas_prorroga"])

    texto_para_rag = f"{busqueda_override} {mensaje}" if busqueda_override else mensaje
    acciones_ejecutadas: list[dict] = []
    tarjetas: list[dict] = []
    respuesta_texto = ""

    if intencion == "reiniciar_sesion":
        candidatos = await buscar_clientes_rag(db, texto_para_rag, historial=historial)
        if not candidatos:
            return _respuesta_agente(
                intencion,
                "No encontré ningún suscriptor que coincida con tu indicación para reiniciar su sesión. Indica su nombre completo o su IP (ej. `192.168.30.10`).",
            )
        if len(candidatos) > 1:
            return await _respuesta_desambiguacion(db, candidatos, "reiniciar sesión", "Reinicia la sesión del cliente #{id}")

        cli = candidatos[0]
        ficha = await _armar_ficha_cliente(db, cli)
        if not confirmado:
            return _respuesta_agente(
                intencion,
                f"¿Confirmas reiniciar la sesión de **{cli.nombre_completo}**?",
                tarjetas=[{
                    "tipo": "confirmacion_requerida",
                    "accion_titulo": "Confirmar reinicio",
                    "comando_confirmado": f"Reinicia la sesión del cliente #{cli.id}",
                    "peligro": False,
                    "cliente": ficha,
                }],
                requiere_confirmacion=True,
            )

        router_dto = await obtener_router_de_cliente(cli, db)
        if not router_dto:
            return _respuesta_agente(
                intencion,
                f"El cliente **{cli.nombre_completo}** no tiene un router MikroTik activo vinculado.",
                acciones=[{"texto": "Sin router MikroTik asignado", "ok": False}],
            )

        try:
            res_mk = await asyncio.to_thread(
                mikrotik_service.reiniciar_sesion_cliente,
                ip=str(cli.ip_asignada) if cli.ip_asignada else None,
                pppoe_usuario=cli.pppoe_usuario,
                router=router_dto,
            )
        except Exception as e:
            res_mk = {"ok": False, "detalles": [f"No se pudo conectar al router ({router_dto.host}): {e}"]}

        ok_mk = bool(res_mk.get("ok"))
        db.add(LogAuditoria(
            usuario_id=usuario_admin.id,
            accion="AGENTE_REINICIAR_SESION",
            modulo="AGENTE_IA",
            referencia_tabla="clientes",
            referencia_id=cli.id,
            datos_nuevos={"ip": str(cli.ip_asignada), "ok": ok_mk, "resultado": res_mk},
        ))
        await db.commit()

        tarjetas.append({"tipo": "accion_red", "subtipo": "reinicio", "cliente": ficha, "mikrotik_ok": ok_mk, "resultado": res_mk})
        if ok_mk:
            acciones_ejecutadas.append({"texto": f"Sesión reiniciada en MikroTik ({router_dto.host})", "ok": True})
            respuesta_texto = (
                f"Se reinició la sesión en el router MikroTik (`{router_dto.host}`) para "
                f"**{cli.nombre_completo}** (IP `{cli.ip_asignada}`). {' · '.join(res_mk.get('detalles', []))}"
            )
        else:
            acciones_ejecutadas.append({"texto": f"Fallo al conectar con MikroTik ({router_dto.host})", "ok": False})
            respuesta_texto = (
                f"**No se pudo reiniciar la sesión** de **{cli.nombre_completo}** en el router `{router_dto.host}`: "
                f"{' '.join(res_mk.get('detalles', []))}"
            )

    elif intencion == "suspender_servicio":
        candidatos = await buscar_clientes_rag(db, texto_para_rag, historial=historial)
        if not candidatos:
            return _respuesta_agente(
                intencion,
                "No localicé al suscriptor que deseas suspender. Indica el nombre completo o la dirección IP del cliente.",
            )
        if len(candidatos) > 1:
            return await _respuesta_desambiguacion(db, candidatos, "suspender servicio", "Suspende el servicio del cliente #{id}")

        cli = candidatos[0]
        ficha = await _armar_ficha_cliente(db, cli)
        if not confirmado:
            return _respuesta_agente(
                intencion,
                f"¿Confirmas suspender el servicio de **{cli.nombre_completo}**?",
                tarjetas=[{
                    "tipo": "confirmacion_requerida",
                    "accion_titulo": "Confirmar suspensión",
                    "comando_confirmado": f"Suspende el servicio del cliente #{cli.id}",
                    "peligro": True,
                    "cliente": ficha,
                }],
                requiere_confirmacion=True,
            )

        estado_previo = cli.estado.value if hasattr(cli.estado, "value") else str(cli.estado)
        ok_mk = await suspender_cliente_mikrotik(cli, db, comentario=f"Corte por Agente ({usuario_admin.nombre_usuario})")
        if not ok_mk:
            ficha = await _armar_ficha_cliente(db, cli)
            acciones_ejecutadas.append({"texto": f"Fallo al aplicar corte en MikroTik para {cli.ip_asignada}", "ok": False})
            tarjetas.append({"tipo": "accion_red", "subtipo": "suspension", "cliente": ficha, "mikrotik_ok": False})
            respuesta_texto = (
                f"**No se pudo suspender a {cli.nombre_completo}** porque el router MikroTik no respondió o rechazó la conexión. "
                f"El estado en la base de datos se mantuvo en **{estado_previo}** para evitar desincronización."
            )
        else:
            cli.estado = EstadoClienteEnum.suspendido
            db.add(LogAuditoria(
                usuario_id=usuario_admin.id,
                accion="AGENTE_SUSPENDER_CLIENTE",
                modulo="AGENTE_IA",
                referencia_tabla="clientes",
                referencia_id=cli.id,
                datos_anteriores={"estado": estado_previo},
                datos_nuevos={"estado": "suspendido", "mikrotik_ok": True},
            ))
            await db.commit()
            ficha = await _armar_ficha_cliente(db, cli)
            acciones_ejecutadas.append({"texto": f"Corte en MikroTik ('morosos') aplicado a {cli.ip_asignada}", "ok": True})
            tarjetas.append({"tipo": "accion_red", "subtipo": "suspension", "cliente": ficha, "mikrotik_ok": True})
            respuesta_texto = (
                f"El servicio de **{cli.nombre_completo}** (IP `{cli.ip_asignada}`) fue cambiado a **suspendido** "
                f"y bloqueado en la lista `morosos` del router MikroTik."
            )

    elif intencion == "cancelar_servicio":
        candidatos = await buscar_clientes_rag(db, texto_para_rag, historial=historial)
        if not candidatos:
            return _respuesta_agente(
                intencion,
                "Indica el nombre o dirección IP del suscriptor cuyo servicio deseas cancelar.",
            )
        if len(candidatos) > 1:
            return await _respuesta_desambiguacion(db, candidatos, "cancelar servicio", "Cancela el servicio del cliente #{id}")

        cli = candidatos[0]
        ficha = await _armar_ficha_cliente(db, cli)
        if not confirmado:
            return _respuesta_agente(
                intencion,
                f"¿Confirmas dar de baja el servicio de **{cli.nombre_completo}**?",
                tarjetas=[{
                    "tipo": "confirmacion_requerida",
                    "accion_titulo": "Confirmar baja del servicio",
                    "comando_confirmado": f"Cancela el servicio del cliente #{cli.id}",
                    "peligro": True,
                    "cliente": ficha,
                }],
                requiere_confirmacion=True,
            )

        estado_previo = cli.estado.value if hasattr(cli.estado, "value") else str(cli.estado)
        ok_mk = await suspender_cliente_mikrotik(cli, db, comentario=f"Baja por Agente ({usuario_admin.nombre_usuario})")
        if not ok_mk:
            ficha = await _armar_ficha_cliente(db, cli)
            acciones_ejecutadas.append({"texto": f"Fallo al cortar tráfico en MikroTik para {cli.ip_asignada}", "ok": False})
            tarjetas.append({"tipo": "accion_red", "subtipo": "cancelacion", "cliente": ficha, "mikrotik_ok": False})
            respuesta_texto = (
                f"**No se pudo cancelar el servicio de {cli.nombre_completo}** porque el router MikroTik no respondió al bloqueo de tráfico. "
                f"El estado en la base de datos se mantuvo en **{estado_previo}** para no dejar la IP activa sin control."
            )
        else:
            cli.estado = EstadoClienteEnum.cancelado
            db.add(LogAuditoria(
                usuario_id=usuario_admin.id,
                accion="AGENTE_CANCELAR_CLIENTE",
                modulo="AGENTE_IA",
                referencia_tabla="clientes",
                referencia_id=cli.id,
                datos_anteriores={"estado": estado_previo},
                datos_nuevos={"estado": "cancelado", "mikrotik_ok": True},
            ))
            await db.commit()
            ficha = await _armar_ficha_cliente(db, cli)
            acciones_ejecutadas.append({"texto": f"Baja registrada y tráfico bloqueado en MikroTik ({cli.ip_asignada})", "ok": True})
            tarjetas.append({"tipo": "accion_red", "subtipo": "cancelacion", "cliente": ficha, "mikrotik_ok": True})
            respuesta_texto = f"El servicio de **{cli.nombre_completo}** quedó en estado **cancelado** y su IP fue bloqueada en MikroTik."

    elif intencion == "reactivar_servicio":
        candidatos = await buscar_clientes_rag(db, texto_para_rag, historial=historial)
        if not candidatos:
            return _respuesta_agente(
                intencion,
                "No localicé al suscriptor que deseas reactivar. Indica su nombre completo o dirección IP.",
            )
        if len(candidatos) > 1:
            return await _respuesta_desambiguacion(db, candidatos, "reactivar servicio", "Reactiva el servicio del cliente #{id}")

        cli = candidatos[0]
        ficha = await _armar_ficha_cliente(db, cli)
        if not confirmado:
            return _respuesta_agente(
                intencion,
                f"¿Confirmas activar el servicio de **{cli.nombre_completo}**?",
                tarjetas=[{
                    "tipo": "confirmacion_requerida",
                    "accion_titulo": "Confirmar activación",
                    "comando_confirmado": f"Activa el servicio del cliente #{cli.id}",
                    "peligro": False,
                    "cliente": ficha,
                }],
                requiere_confirmacion=True,
            )

        estado_previo = cli.estado.value if hasattr(cli.estado, "value") else str(cli.estado)
        ok_mk = await reactivar_cliente_mikrotik(cli, db)
        if not ok_mk:
            ficha = await _armar_ficha_cliente(db, cli)
            acciones_ejecutadas.append({"texto": f"Fallo al reactivar en MikroTik ({cli.ip_asignada})", "ok": False})
            tarjetas.append({"tipo": "accion_red", "subtipo": "reactivacion", "cliente": ficha, "mikrotik_ok": False})
            respuesta_texto = (
                f"**No se pudo reactivar a {cli.nombre_completo} en MikroTik** porque el router no respondió o rechazó las credenciales. "
                f"Verifica la conexión del router antes de reintentar."
            )
        else:
            cli.estado = EstadoClienteEnum.activo
            db.add(LogAuditoria(
                usuario_id=usuario_admin.id,
                accion="AGENTE_REACTIVAR_CLIENTE",
                modulo="AGENTE_IA",
                referencia_tabla="clientes",
                referencia_id=cli.id,
                datos_anteriores={"estado": estado_previo},
                datos_nuevos={"estado": "activo", "mikrotik_ok": True},
            ))
            await db.commit()
            ficha = await _armar_ficha_cliente(db, cli)
            acciones_ejecutadas.append({"texto": f"IP {cli.ip_asignada} retirada de 'morosos' en MikroTik", "ok": True})
            tarjetas.append({"tipo": "accion_red", "subtipo": "reactivacion", "cliente": ficha, "mikrotik_ok": True})
            respuesta_texto = (
                f"El servicio de **{cli.nombre_completo}** (IP `{cli.ip_asignada}`) ha sido **reactivado** "
                f"en el router MikroTik y en la base de datos."
            )

    elif intencion == "enviar_whatsapp":
        candidatos = await buscar_clientes_rag(db, texto_para_rag, historial=historial)
        if not candidatos:
            return _respuesta_agente(
                intencion,
                "No encontré al suscriptor a quien deseas enviar el aviso de WhatsApp. Verifica su nombre o IP (o indica explícitamente `'Envía recordatorio de WhatsApp a todos los vencidos'` si deseas un envío en lote).",
            )
        if len(candidatos) > 1:
            return await _respuesta_desambiguacion(db, candidatos, "enviar aviso de WhatsApp", "Envía aviso de WhatsApp al cliente #{id}")

        cli = candidatos[0]
        ficha = await _armar_ficha_cliente(db, cli)
        soporte = obtener_telefono_soporte()
        msg_wa = (
            f"Hola {cli.nombre_completo}, le saludamos de Tecno Service Eben-Ezer. "
            f"Su plan contratado ({ficha['plan']} - ${ficha['precio_mensual']:.2f}/mes) registra fecha de vencimiento "
            f"el {ficha['fecha_vencimiento']}. Para cualquier duda o reporte estamos a sus órdenes en el {soporte}."
        )
        notif = await registrar_y_enviar_notificacion(db, cli, TipoNotifEnum.recordatorio_3d, msg_wa)
        await db.commit()

        enviada_ok = notif.estado.value == "enviada"
        acciones_ejecutadas.append({
            "texto": f"WhatsApp #{notif.id} ({notif.estado.value}) -> {cli.nombre_completo} ({cli.telefono})",
            "ok": enviada_ok,
        })
        tarjetas.append({
            "tipo": "notificacion_whatsapp",
            "cliente": ficha,
            "notificacion_id": notif.id,
            "estado_envio": notif.estado.value,
            "error_mensaje": notif.error_mensaje,
            "mensaje": msg_wa,
        })
        if enviada_ok:
            respuesta_texto = f"Se envió la notificación por WhatsApp a **{cli.nombre_completo}** (`{cli.telefono}`) con estado **enviada**."
        else:
            respuesta_texto = (
                f"Se registró la notificación **#{notif.id}** para **{cli.nombre_completo}** (`{cli.telefono}`) "
                f"en estado **{notif.estado.value}** ({notif.error_mensaje or 'sin conexión con pasarela'}). "
                f"Puedes despacharla más tarde o abrir WhatsApp directo desde la tarjeta."
            )

    elif intencion == "whatsapp_masivo_vencidos":
        res_venc = await db.execute(
            select(Cliente).where(
                Cliente.estado != EstadoClienteEnum.cancelado,
                Cliente.fecha_vencimiento < date.today(),
            )
        )
        vencidos = list(res_venc.scalars().all())
        if not vencidos:
            respuesta_texto = "Actualmente todos los suscriptores están al corriente en sus pagos; no hay clientes vencidos."
        elif not confirmado:
            return _respuesta_agente(
                intencion,
                f"¿Confirmas enviar avisos de WhatsApp a los **{len(vencidos)} clientes vencidos**?",
                tarjetas=[{
                    "tipo": "confirmacion_requerida",
                    "accion_titulo": f"Confirmar envío masivo ({len(vencidos)} clientes)",
                    "comando_confirmado": "Envía aviso de WhatsApp a todos los clientes vencidos",
                    "peligro": True,
                }],
                requiere_confirmacion=True,
            )
        else:
            soporte = obtener_telefono_soporte()
            enviadas_ok = 0
            en_cola_o_fallidas = 0
            for c in vencidos:
                msg_wa = (
                    f"Aviso de Tecno Service Eben-Ezer: Estimado(a) {c.nombre_completo}, "
                    f"su mensualidad venció el {c.fecha_vencimiento.strftime('%d/%m/%Y')}. "
                    f"Evite la suspensión de su servicio realizando su pago. Soporte: {soporte}."
                )
                n = await registrar_y_enviar_notificacion(db, c, TipoNotifEnum.vencimiento, msg_wa)
                if n.estado.value == "enviada":
                    enviadas_ok += 1
                else:
                    en_cola_o_fallidas += 1
            await db.commit()
            acciones_ejecutadas.append({
                "texto": f"Lote procesado: {enviadas_ok} enviadas, {en_cola_o_fallidas} pendientes/fallidas",
                "ok": enviadas_ok > 0,
            })
            respuesta_texto = (
                f"Se procesaron **{len(vencidos)}** notificaciones para clientes vencidos: "
                f"**{enviadas_ok}** entregadas y **{en_cola_o_fallidas}** pendientes o sin pasarela activa."
            )

    elif intencion == "crear_ticket":
        candidatos = await buscar_clientes_rag(db, texto_para_rag, historial=historial)
        if not candidatos:
            return _respuesta_agente(
                intencion,
                "Indica el nombre completo o la IP del suscriptor para quien deseas abrir el ticket de soporte.",
            )
        if len(candidatos) > 1:
            return await _respuesta_desambiguacion(db, candidatos, "crear ticket de soporte", f"Crea un ticket para el cliente #{{id}}: {mensaje}")

        cli = candidatos[0]
        tipo_tkt = TipoTicketEnum.lentitud
        if any(w in norm for w in ("sin internet", "no tiene internet", "caido", "corta", "apagado")):
            tipo_tkt = TipoTicketEnum.sin_internet
        elif any(w in norm for w in ("antena", "modem", "router", "reinicia", "cable", "equipo")):
            tipo_tkt = TipoTicketEnum.equipo

        nuevo_tkt = Ticket(
            cliente_id=cli.id,
            creado_por_usuario_id=usuario_admin.id,
            asunto=f"Reporte registrado vía Agente ({cli.nombre_completo})",
            descripcion=mensaje,
            tipo=tipo_tkt,
            prioridad=PrioridadEnum.alta if "urgente" in norm else PrioridadEnum.media,
            estado=EstadoTicketEnum.abierto,
        )
        db.add(nuevo_tkt)
        await db.commit()
        await db.refresh(nuevo_tkt)
        folio_tkt = f"TKT-{nuevo_tkt.id:04d}"

        ficha = await _armar_ficha_cliente(db, cli)
        acciones_ejecutadas.append({"texto": f"Ticket #{nuevo_tkt.id} ({folio_tkt}) creado para {cli.nombre_completo}", "ok": True})
        tarjetas.append({
            "tipo": "ticket_creado",
            "ticket_id": nuevo_tkt.id,
            "folio": folio_tkt,
            "cliente": ficha,
            "prioridad": nuevo_tkt.prioridad.value,
            "categoria": nuevo_tkt.tipo.value,
            "descripcion": mensaje,
        })
        respuesta_texto = (
            f"Se registró el ticket de soporte **{folio_tkt}** (`{nuevo_tkt.tipo.value}`, prioridad `{nuevo_tkt.prioridad.value}`) "
            f"para **{cli.nombre_completo}** en estado **abierto**."
        )

    elif intencion == "consultar_saldo":
        candidatos = await buscar_clientes_rag(db, texto_para_rag, historial=historial)
        if not candidatos:
            return _respuesta_agente(
                intencion,
                "No encontré al suscriptor que deseas consultar. Indica su nombre completo o dirección IP.",
            )
        if len(candidatos) > 1:
            return await _respuesta_desambiguacion(db, candidatos, "consultar saldo", "Consulta el saldo del cliente #{id}")

        cli = candidatos[0]
        datos_saldo = await tool_consultar_saldo(db, cli)
        ficha = datos_saldo["cliente"]
        acciones_ejecutadas.append({
            "texto": f"Estado de cuenta consultado para {cli.nombre_completo} ({datos_saldo['situacion']})",
            "ok": True,
        })
        tarjetas.append({
            "tipo": "estado_cuenta",
            "datos": datos_saldo,
            "cliente": ficha,
        })
        respuesta_base = (
            f"Estado de cuenta para **{cli.nombre_completo}** (ID #{cli.id}, IP `{ficha['ip_asignada']}`):\n"
            f"- **Plan contratado:** {ficha['plan']} (${datos_saldo['monto_mensual']:.2f} MXN/mes en {ficha['sector']})\n"
            f"- **Situación:** {datos_saldo['situacion']}\n"
            f"- **Fecha de vencimiento:** {datos_saldo['fecha_vencimiento']}\n"
            f"- **Último pago registrado:** Folio `{ficha['ultimo_pago_folio'] or 'Sin pagos'}` "
            + (f"por ${ficha['ultimo_pago_monto']:.2f} MXN ({ficha.get('ultimo_pago_fecha') or ''})" if ficha['ultimo_pago_monto'] else "")
            + (f"\n- **Promesa activa:** Prórroga de {datos_saldo['promesa_activa']['horas']}h hasta {datos_saldo['promesa_activa']['fecha_limite']}" if datos_saldo.get("promesa_activa") else "")
        )
        respuesta_texto = await sintetizar_respuesta_con_llm(
            mensaje_usuario=mensaje,
            intencion=intencion,
            contexto_datos=datos_saldo,
            respuesta_base=respuesta_base,
        )

    elif intencion == "promesa_pago":
        candidatos = await buscar_clientes_rag(db, texto_para_rag, historial=historial)
        if not candidatos:
            return _respuesta_agente(
                intencion,
                "No localicé al suscriptor para quien deseas registrar la promesa de pago o prórroga. Indica su nombre completo o dirección IP.",
            )
        if len(candidatos) > 1:
            return await _respuesta_desambiguacion(db, candidatos, "promesa de pago", "Otorga promesa de pago al cliente #{id}")

        cli = candidatos[0]
        ficha = await _armar_ficha_cliente(db, cli)
        horas = horas_prorroga_detectadas

        if not confirmado:
            return _respuesta_agente(
                intencion,
                f"¿Confirmas otorgar prórroga de {horas}h a **{cli.nombre_completo}**?",
                tarjetas=[{
                    "tipo": "confirmacion_requerida",
                    "accion_titulo": f"Confirmar prórroga ({horas}h)",
                    "comando_confirmado": f"Otorga promesa de pago de {horas} horas al cliente #{cli.id}",
                    "peligro": False,
                    "cliente": ficha,
                }],
                requiere_confirmacion=True,
            )

        try:
            from app.services.promesa_service import otorgar_promesa_pago
            promesa = await otorgar_promesa_pago(
                db=db,
                cliente_id=cli.id,
                horas_prorroga=horas,
                otorgado_por_usuario=usuario_admin,
                notas=f"Prórroga de {horas}h concedida vía Agente IA ({usuario_admin.nombre_usuario}).",
            )
            await db.commit()
            await db.refresh(promesa)
            limite_txt = promesa.fecha_limite.strftime("%d/%m/%Y a las %H:%M hrs")

            ficha = await _armar_ficha_cliente(db, cli)
            acciones_ejecutadas.append({
                "texto": f"Promesa #{promesa.id} ({horas}h) registrada. Tráfico reactivado en MikroTik para {cli.nombre_completo}.",
                "ok": True,
            })
            tarjetas.append({
                "tipo": "promesa_pago",
                "cliente": ficha,
                "promesa_id": promesa.id,
                "horas": horas,
                "fecha_limite": limite_txt,
                "estado": promesa.estado,
            })
            respuesta_texto = (
                f"Se otorgó exitosamente la **promesa de pago de {horas} horas** a **{cli.nombre_completo}**.\n"
                f"- **Fecha límite de prórroga:** {limite_txt}\n"
                f"- **Router MikroTik:** Reactivado (retirado de la lista `morosos`).\n"
                f"- **Folio de promesa:** #{promesa.id}"
            )
        except Exception as exc:
            det = getattr(exc, "detail", str(exc))
            return _respuesta_agente(
                intencion,
                f"No se pudo otorgar la promesa de pago para **{cli.nombre_completo}**: {det}",
                acciones=[{"texto": f"Error: {det}", "ok": False}],
                tarjetas=[{"tipo": "estado_cuenta", "cliente": ficha}],
            )

    elif intencion == "consultar_planes":
        cat = await tool_consultar_planes(db)
        acciones_ejecutadas.append({
            "texto": f"Catálogo consultado: {cat['total']} planes activos",
            "ok": True,
        })
        tarjetas.append({
            "tipo": "catalogo_planes",
            "planes": cat["planes"],
        })
        lineas = [
            f"- **{p['nombre']}**: {p['bajada_mbps']} Mbps bajada / {p['subida_mbps']} Mbps subida — **${p['precio']:.2f} MXN**/mes"
            for p in cat["planes"]
        ]
        respuesta_base = (
            f"Tecno Service Eben-Ezer cuenta con **{cat['total']} planes de internet residenciales y comerciales activos**:\n\n"
            + "\n".join(lineas)
        )
        respuesta_texto = await sintetizar_respuesta_con_llm(
            mensaje_usuario=mensaje,
            intencion=intencion,
            contexto_datos=cat,
            respuesta_base=respuesta_base,
        )

    else:
        candidatos = (
            await buscar_clientes_rag(db, texto_para_rag, historial=historial)
            if intencion == "diagnostico_cliente"
            else []
        )
        if len(candidatos) > 1:
            return await _respuesta_desambiguacion(db, candidatos, "diagnosticar conexión", "Diagnostica la conexión del cliente #{id}")

        if len(candidatos) == 1:
            cli = candidatos[0]
            diag_completo = await tool_diagnosticar_cliente(db, cli)
            d_mk = diag_completo["diagnostico_mikrotik"]
            ficha = diag_completo["cliente"]
            router_ok = bool(d_mk.get("router_conectado"))
            acciones_ejecutadas.append({
                "texto": (
                    f"Diagnóstico MikroTik ejecutado para {cli.nombre_completo} ({ficha['ip_asignada']})"
                    if router_ok
                    else f"Ficha consultada en BD; router MikroTik ({diag_completo['router_host'] or 'N/A'}) sin conexión"
                ),
                "ok": router_ok,
            })
            tarjetas.append({
                "tipo": "diagnostico_cliente",
                "cliente": ficha,
                "mikrotik": d_mk,
                "router_host": diag_completo["router_host"],
            })
            if not router_ok:
                estado_red_linea = f"SIN CONEXIÓN AL ROUTER (`{diag_completo['router_host'] or 'N/A'}`) — {d_mk.get('detalle')}"
            else:
                estado_str = "EN LÍNEA" if d_mk.get("en_linea") else "SIN RESPUESTA ICMP"
                mora_str = "En lista morosos (BLOQUEADO)" if d_mk.get("moroso") else "Tráfico habilitado"
                lat_str = f" · Latencia: {d_mk.get('latencia_ms')}ms" if d_mk.get("latencia_ms") is not None else ""
                estado_red_linea = f"{estado_str} | {mora_str}{lat_str}"

            respuesta_base = (
                f"Diagnóstico para **{cli.nombre_completo}** (IP `{ficha['ip_asignada']}`, "
                f"{ficha['plan']} en `{ficha['sector']}`):\n"
                f"- **Estado en MikroTik:** {estado_red_linea}\n"
                f"- **Simple Queue:** `{d_mk.get('cola_nombre') or 'N/A'}` (`{d_mk.get('velocidad_actual') or 'N/A'}`)\n"
                f"- **MAC ARP detectada:** `{d_mk.get('mac_detectada') or 'N/A'}`\n"
                f"- **Evaluación del enlace:** {d_mk.get('evaluacion') or 'Normal'}\n"
                f"- **Estado en BD:** {ficha['estado'].upper()} · Vencimiento: {ficha['fecha_vencimiento']} (Último recibo: `{ficha['ultimo_pago_folio'] or 'Sin pagos'}`)"
            )
            respuesta_texto = await sintetizar_respuesta_con_llm(
                mensaje_usuario=mensaje,
                intencion=intencion,
                contexto_datos=diag_completo,
                respuesta_base=respuesta_base,
            )
        else:
            resumen = await tool_resumen_operativo(db)
            r_info = resumen["router"]
            router_ok = bool(r_info.get("en_linea"))
            acciones_ejecutadas.append({
                "texto": "Métricas consultadas en PostgreSQL" + (f" y MikroTik ({r_info.get('host')})" if router_ok else " (router MikroTik desconectado)"),
                "ok": True,
            })
            tarjetas.append({"tipo": "resumen_operativo", "datos": resumen})
            respuesta_base = (
                f"Resumen operativo actual:\n"
                f"- **Suscriptores:** {resumen['clientes_activos']} activos, {resumen['clientes_en_gracia']} en gracia, {resumen['clientes_suspendidos']} suspendidos.\n"
                f"- **Cobranza:** ${resumen['cobrado_hoy']:,.2f} MXN hoy (${resumen['cobrado_mes']:,.2f} MXN en el mes).\n"
                f"- **Tickets abiertos:** {resumen['tickets_abiertos']} · **Alertas de stock:** {len(resumen['alertas_stock'])}.\n"
                f"- **Router MikroTik (`{r_info.get('nombre')}` - `{r_info.get('host')}`):** "
                + (
                    f"Conectado | RouterOS {r_info.get('version', 'N/A')} | CPU {r_info.get('cpu_load', 'N/A')} | {r_info.get('total_queues', 0)} Simple Queues."
                    if router_ok
                    else f"Sin conexión ({r_info.get('error', 'No accesible')})."
                )
            )
            respuesta_texto = await sintetizar_respuesta_con_llm(
                mensaje_usuario=mensaje,
                intencion=intencion,
                contexto_datos=resumen,
                respuesta_base=respuesta_base,
            )

    return _respuesta_agente(intencion, respuesta_texto, acciones=acciones_ejecutadas, tarjetas=tarjetas)
