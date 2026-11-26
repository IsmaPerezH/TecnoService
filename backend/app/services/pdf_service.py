from pathlib import Path
from jinja2 import Environment, FileSystemLoader, select_autoescape

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)


def generar_html_recibo(datos_recibo: dict) -> str:
    template = env.get_template("recibo_media_carta.html")
    return template.render(**datos_recibo)
