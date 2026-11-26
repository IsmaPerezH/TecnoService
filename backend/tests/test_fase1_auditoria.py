import os
from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from pydantic import ValidationError

os.environ.setdefault("ENCRYPTION_KEY", Fernet.generate_key().decode())
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:x@localhost/x")
os.environ.setdefault("SECRET_KEY", "pytest_secret_key_for_unit_testing_tsee_2026")

from app.core.dependencies import RolIdEnum, get_current_user  # noqa: E402
from app.core.security import create_access_token, crear_token_portal  # noqa: E402
from app.models.clientes import EstadoClienteEnum  # noqa: E402
from app.models.usuarios import TipoCuentaEnum  # noqa: E402
from app.routers.agente import ConfiguracionUpdateRequest  # noqa: E402
from app.routers.clientes import _serializar_cliente  # noqa: E402
from app.routers.portal import cambiar_password_portal, consultar_suscriptor  # noqa: E402
from app.schemas.clientes import ClienteUpdate  # noqa: E402
from app.schemas.portal import PortalCambiarPasswordRequest, PortalConsultaRequest  # noqa: E402
from app.schemas.promesas import PromesaPagoCreate  # noqa: E402


class TestFase1SeguridadYValidacion:
    @pytest.mark.asyncio
    async def test_portal_rechaza_consulta_sin_password_configurada(self):
        cliente_sin_pwd = SimpleNamespace(
            id=1,
            portal_password=None,
            estado=EstadoClienteEnum.activo,
            tipo_cliente_id=1,
        )
        res_mock = MagicMock()
        res_mock.scalars.return_value.first.return_value = cliente_sin_pwd
        db = AsyncMock()
        db.execute.return_value = res_mock

        with pytest.raises(HTTPException) as exc:
            await consultar_suscriptor(PortalConsultaRequest(identificador="1", password=None), db=db)
        assert exc.value.status_code == 401

    @pytest.mark.asyncio
    async def test_portal_no_permite_fijar_password_inicial_con_portal_token(self):
        cliente_sin_pwd = SimpleNamespace(
            id=7,
            portal_password=None,
            usuario_id=None,
        )
        db = AsyncMock()
        db.get.return_value = cliente_sin_pwd
        token = crear_token_portal(7)

        with pytest.raises(HTTPException) as exc:
            await cambiar_password_portal(
                payload=PortalCambiarPasswordRequest(
                    cliente_id=7,
                    password_actual=None,
                    nueva_password="nueva_clave_segura",
                ),
                optional_user=None,
                portal_token=token,
                db=db,
            )
        assert exc.value.status_code == 403

    def test_serializar_cliente_oculta_secretos_a_cobranza(self):
        cliente = SimpleNamespace(
            id=10,
            tipo_cliente_id=1,
            nombre_completo="Cliente Prueba",
            telefono="9531234567",
            telefono_alternativo=None,
            correo=None,
            direccion="Calle 1",
            latitud=None,
            longitud=None,
            ip_asignada="192.168.30.10",
            tipo_conexion="auto",
            pppoe_usuario="usr10",
            plan_id=1,
            sector_id=1,
            tipo_precio_pred_id=1,
            dia_pago=15,
            precio_contratado=Decimal("350.00"),
            modalidad_cobro="mensual",
            fecha_instalacion=date(2026, 1, 15),
            dia_ancla=15,
            dias_semana=None,
            mes_gratis=False,
            periodo_gratis_fin=None,
            fuera_de_horario=False,
            estado=EstadoClienteEnum.activo,
            fecha_registro=date(2026, 1, 15),
            fecha_vencimiento=date(2026, 2, 15),
            ultimo_pago_fecha=None,
            router_modelo="TP-Link",
            router_user_default="admin",
            router_pass_default="sec123",
            router_user_custom="adm",
            router_pass_custom="sec456",
            wifi_ssid="TSEE",
            wifi_password="wifi_secret",
            portal_password="portal_secret",
            antena_modelo="LiteBeam",
            antena_ip="192.168.1.20",
            antena_mac="aa:bb:cc:dd:ee:ff",
            antena_user="ubnt",
            antena_pass="ubnt_secret",
            semaforo="verde",
            creado_en=datetime.now(timezone.utc),
        )
        cobranza_user = SimpleNamespace(rol_id=RolIdEnum.COBRANZA_VENTAS)
        dto = _serializar_cliente(cliente, cobranza_user, es_listado=False)
        assert dto.portal_password is None
        assert dto.wifi_password is None
        assert dto.router_pass_default is None
        assert dto.router_pass_custom is None
        assert dto.antena_pass is None

    def test_schemas_rechazan_ssrf_path_traversal_y_overflow_fernet(self):
        with pytest.raises(ValidationError):
            ConfiguracionUpdateRequest(evolution_instance="../../instance/delete/x")

        with pytest.raises(ValidationError):
            ConfiguracionUpdateRequest(evolution_url="http://[::ffff:169.254.169.254]/latest")

        with pytest.raises(ValidationError):
            ClienteUpdate(portal_password="x" * 150)

        with pytest.raises(ValidationError):
            ClienteUpdate(precio_contratado=Decimal("-10.00"))

        with pytest.raises(ValidationError):
            PromesaPagoCreate(cliente_id=1, horas_prorroga=999)

    @pytest.mark.asyncio
    async def test_get_current_user_exige_claim_pwd_v(self):
        usuario = SimpleNamespace(
            id=1,
            nombre_usuario="admin",
            activo=True,
            contrasena_hash="$2b$12$abcdefghijklmnopqrstuuABCDEFGHIJKLMNOPQRSTUVWXYZ01234",
            tipo_cuenta=TipoCuentaEnum.personal,
            rol_id=1,
        )
        res_mock = MagicMock()
        res_mock.scalar_one_or_none.return_value = usuario
        db = AsyncMock()
        db.execute.return_value = res_mock

        token_sin_pwd_v = create_access_token({"sub": "admin", "rol_id": 1})
        request = SimpleNamespace(cookies={})
        with pytest.raises(HTTPException) as exc:
            await get_current_user(request=request, token=token_sin_pwd_v, db=db)
        assert exc.value.status_code == 401
