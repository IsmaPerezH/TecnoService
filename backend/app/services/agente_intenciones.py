"""Clasificación local de intenciones y normalización de texto del agente."""

import re
import unicodedata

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


def normalizar_texto(texto: str) -> str:
    """Convierte texto a minúsculas sin acentos para comparar comandos e intenciones."""
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto.strip().lower())
    return nfkd.encode("ascii", "ignore").decode("ascii")


def extraer_horas_prorroga(texto: str) -> int:
    """Detecta en el mensaje si se pidieron 24, 48 o 72 horas de prórroga (24 por defecto)."""
    norm = normalizar_texto(texto)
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
    """Detecta la intención del operador con reglas rápidas locales antes de consultar Gemini."""
    raw = mensaje.strip()
    norm = normalizar_texto(raw)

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
