from app.schemas.clientes import ClienteCreate
from decimal import Decimal

def test_sanitizacion_coordenadas_y_telefonos():
    # Coordenadas combinadas pegadas de Google Maps
    c = ClienteCreate(
        nombre_completo="Prueba Google Maps",
        telefono="953-123-4567",
        direccion="Calle Hidalgo 123",
        tipo_cliente_id=1,
        latitud="17.6978123, -97.4691234",
        longitud="",
        fecha_instalacion="",
        ip_asignada="",
    )
    assert c.telefono == "9531234567"
    assert c.latitud == Decimal("17.6978123")
    assert c.longitud is None
    assert c.fecha_instalacion is None
    assert c.ip_asignada is None

    # Test dirección vacía o corta
    c2 = ClienteCreate(
        nombre_completo="Prueba Direccion Vacia",
        telefono="9531234567",
        direccion="",
        tipo_cliente_id=1,
    )
    assert c2.direccion == "Domicilio conocido"

    c3 = ClienteCreate(
        nombre_completo="Prueba Direccion Corta",
        telefono="9531234567",
        direccion="SN",
        tipo_cliente_id=1,
    )
    assert "Domicilio conocido" in c3.direccion
