from datetime import datetime, timezone
from ipaddress import IPv4Address
from types import SimpleNamespace

from app.schemas.logs import LogAuditoriaRead


def test_log_auditoria_read_serializa_usuario_e_ip():
    usuario = SimpleNamespace(nombre="Admin", apellido="General", nombre_usuario="admin")
    log = SimpleNamespace(
        id=25,
        usuario_id=1,
        usuario=usuario,
        accion="AGENTE_SUSPENDER_CLIENTE",
        modulo="AGENTE_IA",
        referencia_tabla="clientes",
        referencia_id=10,
        datos_anteriores={"estado": "activo"},
        datos_nuevos={"estado": "suspendido"},
        ip_origen=IPv4Address("192.168.1.50"),
        fecha=datetime(2026, 11, 13, 10, 0, tzinfo=timezone.utc),
    )

    dto = LogAuditoriaRead.desde_modelo(log)
    assert dto.usuario_nombre == "Admin General"
    assert dto.usuario_username == "admin"
    assert dto.ip_origen == "192.168.1.50"
    assert dto.datos_nuevos == {"estado": "suspendido"}


def test_log_auditoria_read_tolera_ip_y_usuario_nulos():
    log = SimpleNamespace(
        id=20,
        usuario_id=1,
        usuario=None,
        accion="SUSPENDER_AUTOMATICO",
        modulo="CRON_NOCTURNO",
        referencia_tabla="clientes",
        referencia_id=7,
        datos_anteriores=None,
        datos_nuevos={"estado": "suspendido"},
        ip_origen=None,
        fecha=datetime(2026, 11, 13, 10, 0, tzinfo=timezone.utc),
    )

    dto = LogAuditoriaRead.desde_modelo(log)
    assert dto.usuario_nombre is None
    assert dto.usuario_username is None
    assert dto.ip_origen is None
