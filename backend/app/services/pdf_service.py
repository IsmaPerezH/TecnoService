from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape
from app.config import settings

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
    auto_reload=settings.is_development,
)


def generar_html_recibo(datos_recibo: dict) -> str:
    template = env.get_template("recibo_media_carta.html")
    return template.render(**datos_recibo)


def generar_html_vale_salida(datos_vale: dict) -> str:
    template = env.get_template("vale_salida_campo.html")
    return template.render(**datos_vale)
