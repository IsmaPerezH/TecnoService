"""Funciones puras de apoyo para el cliente MikroTik (limpieza, parseo y búsqueda)."""

import ipaddress
import re
import time
import unicodedata

from app.schemas.routers import RouterConexionDTO


def _limpiar_ascii(texto: str | None) -> str:
    """Quita acentos y caracteres no ASCII para nombres compatibles con RouterOS."""
    if not texto:
        return ""
    normalizado = unicodedata.normalize("NFKD", str(texto))
    return normalizado.encode("ascii", "ignore").decode("ascii")


def _limpiar_tag_ros(texto: str | None, fallback: str = "TSEE") -> str:
    """Genera un identificador corto solo con letras, números, guion y guion bajo."""
    ascii_txt = _limpiar_ascii(texto).strip()
    limpio = re.sub(r"[^A-Za-z0-9_-]+", "_", ascii_txt).strip("_")
    return limpio or fallback


def _limpiar_ip(ip: str | None) -> str:
    """Extrae la IP sin máscara CIDR ni espacios."""
    return (str(ip) if ip is not None else "").split("/")[0].strip()


def _lista_morosos(router: RouterConexionDTO | None = None, lista: str | None = None) -> str:
    """Obtiene el nombre de la lista de corte configurada en el router o 'morosos'."""
    explicit = (lista or "").strip()
    if explicit:
        return explicit
    configurada = (getattr(router, "lista_morosos", None) or "").strip()
    return configurada or "morosos"


def _es_disabled_ros(val) -> bool:
    """Interpreta los valores booleanos de RouterOS para saber si un elemento está deshabilitado."""
    return val in (True, "true", "yes")


def _es_ipv4_host(addr: str | None) -> bool:
    """Verifica si una dirección representa un host IPv4 individual (sin subred)."""
    clean = _limpiar_ip(addr)
    if not clean or "/" in (addr or "") and not str(addr).strip().endswith("/32"):
        return False
    try:
        return ipaddress.ip_address(clean).version == 4
    except ValueError:
        return False


def _slug_plan_pcq(
    prefijo: str | None,
    plan_id: int | None,
    bajada_mbps: int,
    subida_mbps: int,
) -> tuple[str, str]:
    """Genera el prefijo limpio y el nombre único de lista/cola PCQ para un plan."""
    prefijo_raw = (prefijo or "TSEE_PLAN_").strip()
    prefijo_limpio = re.sub(r"[^A-Za-z0-9_-]+", "_", _limpiar_ascii(prefijo_raw)) or "TSEE_PLAN_"
    sufijo_plan = f"_P{plan_id}" if plan_id is not None else ""
    return prefijo_limpio, f"{prefijo_limpio}{bajada_mbps}M_{subida_mbps}M{sufijo_plan}"


def _formatear_limites_unidireccional(
    rate_mbps: int,
    limit_at_mbps: int | None = None,
    burst_limit_mbps: int | None = None,
    burst_threshold_mbps: int | None = None,
    burst_time_segundos: int | None = None,
    prioridad: int = 8,
) -> dict:
    """Construye los parámetros de límite, ráfaga y prioridad para una cola de subida o bajada."""
    datos: dict[str, str] = {"max-limit": f"{rate_mbps}M"}
    if limit_at_mbps and limit_at_mbps > 0:
        datos["limit-at"] = f"{limit_at_mbps}M"
    if burst_limit_mbps and burst_limit_mbps > 0:
        datos["burst-limit"] = f"{burst_limit_mbps}M"
        umbral = burst_threshold_mbps if (burst_threshold_mbps and burst_threshold_mbps > 0) else rate_mbps
        if umbral > burst_limit_mbps:
            umbral = rate_mbps
        tiempo = burst_time_segundos or 16
        datos["burst-threshold"] = f"{umbral}M"
        datos["burst-time"] = f"{tiempo}s"
    if prioridad and 1 <= prioridad <= 8:
        datos["priority"] = str(prioridad)
    return datos


def _buscar_packet_marks_por_ip(mangles: list[dict], ip: str) -> dict:
    """Inspecciona /ip/firewall/mangle soportando mark-connection+mark-packet y mark-packet directo."""
    clean = _limpiar_ip(ip)
    if not clean:
        return {"down": None, "up": None, "shared": None, "comment": "", "disabled": False}

    conn_marks: list[tuple[str, bool, str]] = []
    direct_down: list[tuple[str, bool, str]] = []
    direct_up: list[tuple[str, bool, str]] = []

    for m in mangles:
        action = str(m.get("action") or "").strip().lower()
        dis = _es_disabled_ros(m.get("disabled"))
        comment = (m.get("comment") or "").strip()
        src = _limpiar_ip(m.get("src-address"))
        dst = _limpiar_ip(m.get("dst-address"))

        if action == "mark-connection" and (src == clean or dst == clean):
            cmark = m.get("new-connection-mark")
            if cmark:
                conn_marks.append((cmark, dis, comment))
        elif action == "mark-packet" and not m.get("connection-mark"):
            pmark = m.get("new-packet-mark")
            if pmark:
                if dst == clean:
                    direct_down.append((pmark, dis, comment))
                elif src == clean:
                    direct_up.append((pmark, dis, comment))

    shared_marks: list[tuple[str, bool, str]] = []
    conn_names = {c[0] for c in conn_marks}
    if conn_names:
        for m in mangles:
            action = str(m.get("action") or "").strip().lower()
            cmark = m.get("connection-mark")
            if action == "mark-packet" and cmark in conn_names:
                pmark = m.get("new-packet-mark")
                if pmark:
                    dis = _es_disabled_ros(m.get("disabled"))
                    comment = (m.get("comment") or "").strip()
                    shared_marks.append((pmark, dis, comment))

    def _elegir(lista_tuplas):
        if not lista_tuplas:
            return None
        activas = [t for t in lista_tuplas if not t[1]]
        return activas[0] if activas else lista_tuplas[0]

    sel_shared = _elegir(shared_marks)
    sel_down = _elegir(direct_down)
    sel_up = _elegir(direct_up)

    pm_down = sel_down[0] if sel_down else (sel_shared[0] if sel_shared else None)
    pm_up = sel_up[0] if sel_up else (sel_shared[0] if sel_shared else None)

    relevantes = [t for t in (conn_marks + shared_marks + direct_down + direct_up)]
    comment_final = next((t[2] for t in relevantes if t[2]), "")
    todas_disabled = bool(relevantes) and all(t[1] for t in relevantes)

    return {
        "down": pm_down,
        "up": pm_up,
        "shared": sel_shared[0] if sel_shared else None,
        "comment": comment_final,
        "disabled": todas_disabled,
    }


def _encontrar_colas_tree_por_marcas(
    tree_queues: list[dict],
    pm_down: str | None,
    pm_up: str | None,
    parent_down: str | None = None,
    parent_up: str | None = None,
) -> tuple[dict | None, dict | None]:
    """Encuentra las colas de bajada y subida del árbol que corresponden a las marcas de paquetes."""
    p_down_l = (parent_down or "").strip().lower()
    p_up_l = (parent_up or "").strip().lower()

    def _match_sentido(q: dict, parent_pref: str, keywords: tuple[str, ...]) -> int:
        parent = str(q.get("parent") or "").strip().lower()
        name = str(q.get("name") or "").strip().lower()
        dis = _es_disabled_ros(q.get("disabled"))
        score = 0 if not dis else -10
        if parent_pref and parent == parent_pref:
            score += 5
        if any(k in parent or k in name for k in keywords):
            score += 2
        return score

    q_down = None
    if pm_down:
        cands_down = [q for q in tree_queues if q.get("packet-mark") == pm_down]
        if cands_down:
            cands_down.sort(
                key=lambda q: _match_sentido(q, p_down_l, ("down", "descarg", "baj")),
                reverse=True,
            )
            q_down = cands_down[0]

    q_up = None
    if pm_up:
        cands_up = [q for q in tree_queues if q.get("packet-mark") == pm_up]
        if pm_up == pm_down and q_down is not None and len(cands_up) > 1:
            cands_up = [q for q in cands_up if q is not q_down]
        if cands_up:
            cands_up.sort(
                key=lambda q: _match_sentido(q, p_up_l, ("up", "sub")),
                reverse=True,
            )
            q_up = cands_up[0]
            if q_up is q_down and pm_up == pm_down:
                # Solo había una cola para esa marca: ubicarla según su parent/nombre
                score_up = _match_sentido(q_up, p_up_l, ("up", "sub"))
                score_down = _match_sentido(q_up, p_down_l, ("down", "descarg", "baj"))
                if score_up > score_down:
                    q_down = None
                else:
                    q_up = None

    return q_down, q_up


def _parsear_bps_unico(valor) -> int:
    """Convierte a entero un valor de velocidad o bytes entregado por RouterOS."""
    s = str(valor or "0").strip()
    if "/" in s:
        s = s.split("/")[0].strip()
    try:
        return int(float(s))
    except (ValueError, TypeError):
        return 0


def _parsear_rate_bps(rate_str: str) -> tuple[int, int]:
    """Separa el campo 'subida/bajada' de una cola simple en dos enteros en bps."""
    partes = (rate_str or "0/0").split("/")
    if len(partes) == 2:
        try:
            return int(partes[0]), int(partes[1])
        except (ValueError, TypeError):
            pass
    return 0, 0


def _formatear_velocidad_legible(token: str) -> str:
    """Convierte un valor de límite de RouterOS ('3000000', '5M', '512k', '0') a etiqueta corta."""
    s = str(token or "").strip()
    if not s or s == "0":
        return "∞"
    if s[-1].upper() in ("K", "M", "G"):
        return s.upper()
    if s.isdigit():
        bps = int(s)
        if bps >= 1_000_000:
            val = bps / 1_000_000
            return f"{int(val) if val.is_integer() else round(val, 1)}M"
        if bps >= 1_000:
            val = bps / 1_000
            return f"{int(val) if val.is_integer() else round(val, 1)}K"
        return f"{bps}bps"
    return s


def _formatear_limite_max(limite_max: str | None) -> str:
    """Convierte 'subida/bajada' de RouterOS a formato legible '↓ X / ↑ Y'."""
    raw = str(limite_max or "").strip()
    if not raw:
        return "N/A"
    partes = raw.split("/")
    if len(partes) == 2 and all(re.match(r"^\d+(?:\.\d+)?[kKmMgG]?$", p.strip()) for p in partes):
        up_lbl = _formatear_velocidad_legible(partes[0])
        down_lbl = _formatear_velocidad_legible(partes[1])
        return f"↓ {down_lbl} / ↑ {up_lbl}"
    return raw


def _aplicar_metricas_trafico(resultado: dict, down_bps: int, up_bps: int, bytes_total: str, limite_max: str) -> dict:
    """Llena las métricas de subida y bajada en bps, kbps y Mbps dentro del diccionario de salida."""
    resultado["limite_max"] = _formatear_limite_max(limite_max)
    resultado["bytes_total"] = bytes_total or "0/0"
    resultado["subida_bps"] = up_bps
    resultado["bajada_bps"] = down_bps
    resultado["subida_kbps"] = round(up_bps / 1000, 1)
    resultado["bajada_kbps"] = round(down_bps / 1000, 1)
    resultado["subida_mbps"] = round(up_bps / 1_000_000, 2)
    resultado["bajada_mbps"] = round(down_bps / 1_000_000, 2)
    resultado["timestamp"] = round(time.time(), 3)
    return resultado


def _buscar_simple_queue(queues: list[dict], clean_ip: str | None, queue_name: str | None, pppoe_usuario: str | None) -> dict | None:
    """Busca la cola simple de un cliente por IP, nombre de cola o usuario PPPoE."""
    if clean_ip:
        for q in queues:
            t = q.get("target", "")
            if t in (f"{clean_ip}/32", clean_ip) or t.startswith(f"{clean_ip}/"):
                return q
    if queue_name:
        for q in queues:
            if q.get("name") == queue_name:
                return q
    if pppoe_usuario:
        p_user = pppoe_usuario.strip().lower()
        for q in queues:
            q_name = (q.get("name") or "").lower()
            if p_user in q_name or q_name == f"<{p_user}>":
                return q
    return None


def _parsear_limite_mbps(valor: str, por_defecto: int = 5) -> int:
    """Convierte cadenas de límite de RouterOS (ej. '10M', '512K', '1G') a Mbps enteros."""
    v = str(valor or "").strip().upper()
    if not v or v == "0":
        return por_defecto
    if v.endswith("G"):
        return max(1, int(float(v[:-1]) * 1000))
    if v.endswith("M"):
        return max(1, int(float(v[:-1])))
    if v.endswith("K"):
        return max(1, int(float(v[:-1]) / 1000))
    return max(1, int(float(v) / 1_000_000)) if v.isdigit() else por_defecto
