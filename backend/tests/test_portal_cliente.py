import os
import pytest
from fastapi import HTTPException
from cryptography.fernet import Fernet

os.environ.setdefault("ENCRYPTION_KEY", Fernet.generate_key().decode())
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:x@localhost/x")
os.environ.setdefault("SECRET_KEY", "pytest_secret_key_for_unit_testing_tsee_2026")

from app.core.security import (
    crear_token_portal,
    verificar_token_portal,
    comparar_secreto,
)
from app.models.clientes import Cliente, EstadoClienteEnum
from app.routers.portal import (
    _normalizar_telefono,
    _validar_titularidad_portal,
)
from app.schemas.portal import (
    PortalConsultaRequest,
    PortalCambiarPasswordRequest,
)


class TestPortalClienteLogic:
    def test_portal_consulta_request_validation(self):
        # 10 dígitos estándar
        req1 = PortalConsultaRequest(identificador="9531234567")
        assert req1.identificador == "9531234567"
        assert req1.password is None

        # ID corto (#12 o 12)
        req2 = PortalConsultaRequest(identificador="#12", password="mi_pin_1234")
        assert req2.identificador == "#12"
        assert req2.password == "mi_pin_1234"

    def test_portal_cambiar_password_schema(self):
        req = PortalCambiarPasswordRequest(
            cliente_id=5,
            password_actual="antigua123",
            nueva_password="nueva_clave_2026",
        )
        assert req.cliente_id == 5
        assert req.nueva_password == "nueva_clave_2026"

    def test_normalizar_telefono(self):
        assert _normalizar_telefono("(953) 123-4567") == "9531234567"
        assert _normalizar_telefono("+52 953 107 2261") == "529531072261"
        assert _normalizar_telefono("#42") == "42"

    def test_portal_token_lifecycle(self):
        token = crear_token_portal(cliente_id=123)
        assert isinstance(token, str)
        assert len(token) > 20

        cid = verificar_token_portal(token)
        assert cid == 123

        # Token alterado
        assert verificar_token_portal("token.invalido.falso") is None
        assert verificar_token_portal(None) is None

    def test_validar_titularidad_portal(self):
        cliente = Cliente(
            id=77,
            nombre_completo="Juan Perez",
            telefono="9531234567",
            estado=EstadoClienteEnum.activo,
        )
        token_valido = crear_token_portal(77)
        token_otro = crear_token_portal(88)

        # Token correcto no debe lanzar excepción
        _validar_titularidad_portal(cliente, token_valido, None)

        # Token de otro cliente debe lanzar 403
        with pytest.raises(HTTPException) as exc:
            _validar_titularidad_portal(cliente, token_otro, None)
        assert exc.value.status_code == 403

        # Sin token
        with pytest.raises(HTTPException) as exc:
            _validar_titularidad_portal(cliente, None, None)
        assert exc.value.status_code == 403

    def test_comparar_secreto(self):
        assert comparar_secreto("1234", "1234") is True
        assert comparar_secreto(" 1234 ", "1234") is True
        assert comparar_secreto("1234", "9999") is False
        assert comparar_secreto("", "1234") is False
        assert comparar_secreto(None, "1234") is False
