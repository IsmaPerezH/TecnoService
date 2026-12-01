"""Renderiza recibos de pago y vales de salida en HTML listo para imprimir."""

import base64
from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape
from app.config import settings

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
LOGO_PATH = Path(__file__).resolve().parents[3] / "frontend" / "public" / "logo-tsee.png"

env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
    auto_reload=settings.is_development,
)

_LOGO_DATA_URI_CACHE: str | None = None


def _obtener_logo_data_uri() -> str:
    """Carga el logotipo institucional en base64 y lo mantiene en caché para las plantillas."""
    global _LOGO_DATA_URI_CACHE
    if _LOGO_DATA_URI_CACHE is not None:
        return _LOGO_DATA_URI_CACHE
    try:
        if LOGO_PATH.exists():
            encoded = base64.b64encode(LOGO_PATH.read_bytes()).decode("ascii")
            _LOGO_DATA_URI_CACHE = f"data:image/png;base64,{encoded}"
            return _LOGO_DATA_URI_CACHE
    except OSError:
        pass
    _LOGO_DATA_URI_CACHE = ""
    return _LOGO_DATA_URI_CACHE


_UNIDADES = (
    "", "UN", "DOS", "TRES", "CUATRO", "CINCO", "SEIS", "SIETE", "OCHO", "NUEVE",
    "DIEZ", "ONCE", "DOCE", "TRECE", "CATORCE", "QUINCE", "DIECISEIS", "DIECISIETE",
    "DIECIOCHO", "DIECINUEVE", "VEINTE",
)
_DECENAS = (
    "", "DIEZ", "VEINTI", "TREINTA", "CUARENTA", "CINCUENTA",
    "SESENTA", "SETENTA", "OCHENTA", "NOVENTA",
)
_CENTENAS = (
    "", "CIENTO", "DOSCIENTOS", "TRESCIENTOS", "CUATROCIENTOS", "QUINIENTOS",
    "SEISCIENTOS", "SETECIENTOS", "OCHOCIENTOS", "NOVECIENTOS",
)


def _convertir_menor_1000(n: int) -> str:
    """Convierte un número entero entre 1 y 999 a texto en español."""
    if n == 0:
        return ""
    if n == 100:
        return "CIEN"
    partes = []
    c, resto = divmod(n, 100)
    if c:
        partes.append(_CENTENAS[c])
    if resto <= 20:
        if resto:
            partes.append(_UNIDADES[resto])
    elif resto < 30:
        partes.append(f"VEINTI{_UNIDADES[resto - 20]}")
    else:
        d, u = divmod(resto, 10)
        partes.append(_DECENAS[d] if u == 0 else f"{_DECENAS[d]} Y {_UNIDADES[u]}")
    return " ".join(partes)


def monto_a_letras_es(monto: float) -> str:
    """Convierte una cantidad monetaria a texto en pesos mexicanos."""
    total = max(0.0, float(monto or 0.0))
    entero = int(total)
    centavos = int(round((total - entero) * 100))
    if centavos == 100:
        entero += 1
        centavos = 0

    if entero == 0:
        letras = "CERO"
    else:
        millones, resto = divmod(entero, 1_000_000)
        miles, unidades = divmod(resto, 1_000)
        partes = []
        if millones:
            partes.append("UN MILLON" if millones == 1 else f"{_convertir_menor_1000(millones)} MILLONES")
        if miles:
            partes.append("MIL" if miles == 1 else f"{_convertir_menor_1000(miles)} MIL")
        if unidades:
            partes.append(_convertir_menor_1000(unidades))
        letras = " ".join(partes)

    moneda = "PESO" if entero == 1 else "PESOS"
    if centavos > 0:
        return f"{letras} {moneda} {centavos:02d}/100 M.N."
    return f"{letras} {moneda}"


_CODE39_MAP = {
    "0": "nnnwwnwnn", "1": "wnnwnnnnw", "2": "nnwwnnnnw", "3": "wnwwnnnnn",
    "4": "nnnwwnnnw", "5": "wnnwwnnnn", "6": "nnwwwnnnn", "7": "nnnwnnwnw",
    "8": "wnnwnnwnn", "9": "nnwwnnwnn", "A": "wnnnnwnnw", "B": "nnwnnwnnw",
    "C": "wnwnnwnnn", "D": "nnnnwwnnw", "E": "wnnnwwnnn", "F": "nnwnwwnnn",
    "G": "nnnnnwwnw", "H": "wnnnnwwnn", "I": "nnwnnwwnn", "J": "nnnnwwwnn",
    "K": "wnnnnnnww", "L": "nnwnnnnww", "M": "wnwnnnnwn", "N": "nnnnwnnww",
    "O": "wnnnwnnwn", "P": "nnwnwnnwn", "Q": "nnnnnnwww", "R": "wnnnnnwwn",
    "S": "nnwnnnwwn", "T": "nnnnwnwwn", "U": "wwnnnnnnw", "V": "nwwnnnnnw",
    "W": "wwwnnnnnn", "X": "nwnnwnnnw", "Y": "wwnnwnnnn", "Z": "nwwnwnnnn",
    "-": "nwnnnnwnw", ".": "wwnnnnwnn", " ": "nwwnnnwnn", "*": "nwnnwnwnn",
}


def generar_svg_codigo_barras(texto: str, alto: int = 44) -> str:
    """Genera un código de barras Code 39 en formato SVG para el folio del recibo."""
    limpio = "".join(ch for ch in str(texto or "").upper() if ch in _CODE39_MAP and ch != "*")
    if not limpio:
        limpio = "000000"
    secuencia = f"*{limpio}*"
    narrow = 1.4
    wide = 3.2
    x = 2.0
    rects = []

    for ch in secuencia:
        patron = _CODE39_MAP[ch]
        for idx, tipo in enumerate(patron):
            ancho = wide if tipo == "w" else narrow
            if idx % 2 == 0:
                rects.append(f'<rect x="{x:.1f}" y="0" width="{ancho:.1f}" height="{alto}" fill="#111827"/>')
            x += ancho
        x += narrow  # espacio entre caracteres

    total_w = x + 2.0
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total_w:.1f} {alto}" '
        f'width="195" height="{alto}" role="img" aria-label="Código de barras {limpio}">'
        + "".join(rects)
        + "</svg>"
    )


def generar_html_recibo(datos_recibo: dict) -> str:
    """Rellena la plantilla HTML del recibo media carta con logo, importe en letra y código de barras."""
    template = env.get_template("recibo_media_carta.html")
    contexto = dict(datos_recibo)
    contexto.setdefault("logo_data_uri", _obtener_logo_data_uri())
    contexto.setdefault("monto_en_letras", monto_a_letras_es(contexto.get("monto", 0)))
    contexto.setdefault("barcode_svg", generar_svg_codigo_barras(contexto.get("folio", "")))
    return template.render(**contexto)


def generar_html_vale_salida(datos_vale: dict) -> str:
    """Rellena la plantilla HTML imprimible del vale de salida de campo."""
    template = env.get_template("vale_salida_campo.html")
    contexto = dict(datos_vale)
    contexto.setdefault("logo_data_uri", _obtener_logo_data_uri())
    return template.render(**contexto)
