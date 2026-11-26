import os
from datetime import date, timedelta
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from cryptography.fernet import Fernet

os.environ.setdefault("ENCRYPTION_KEY", Fernet.generate_key().decode())
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:x@localhost/x")
os.environ.setdefault("SECRET_KEY", "pytest_secret_key_for_unit_testing_tsee_2026")

from app.core.security import (  # noqa: E402
    hash_password,
    verify_password,
    create_access_token,
    decode_token,
    generar_firma_recibo,
    verificar_firma_recibo,
    crear_token_portal,
    verificar_token_portal,
    comparar_secreto,
    revocar_token_jti,
    esta_token_revocado,
    firma_version_password,
)
from app.core.crypto import EncryptedString  # noqa: E402
from app.core.dependencies import RolIdEnum, get_current_admin  # noqa: E402
from app.models.clientes import Cliente, EstadoClienteEnum  # noqa: E402
from app.models.usuarios import TipoCuentaEnum  # noqa: E402
from app.routers.portal import (  # noqa: E402
    _normalizar_telefono,
    _validar_titularidad_portal,
    _enmascarar_nombre,
    _enmascarar_telefono,
)
from app.routers.sectores import _cifrar_secreto, _descifrar_secreto  # noqa: E402
from app.routers.dashboard import construir_serie_diaria  # noqa: E402
from app.routers.agente import ConfiguracionUpdateRequest  # noqa: E402
from app.services.pdf_service import generar_html_recibo  # noqa: E402


class TestPasswordsAndJWT:
    def test_hash_and_verify_password(self):
        hashed = hash_password("MiClaveSegura#2026")
        assert verify_password("MiClaveSegura#2026", hashed) is True
        assert verify_password("ClaveIncorrecta", hashed) is False

    def test_jwt_create_and_decode(self):
        token = create_access_token({"sub": "admin", "rol": 1})
        payload = decode_token(token)
        assert payload["sub"] == "admin"
        assert payload["rol"] == 1
        assert "exp" in payload
        assert "jti" in payload

    def test_password_mas_de_72_bytes_no_lanza_error(self):
        larga = "ClaveMuyLargaConUTF8_ñáéíóú_" * 5
        hashed = hash_password(larga)
        assert verify_password(larga, hashed) is True
        assert verify_password(larga + "x", hashed) is False

    def test_revocacion_jti_y_version_password(self):
        token = create_access_token({"sub": "admin"})
        payload = decode_token(token)
        jti = payload["jti"]
        assert esta_token_revocado(jti) is False
        revocar_token_jti(jti, payload["exp"])
        assert esta_token_revocado(jti) is True

        h1 = hash_password("Clave1")
        h2 = hash_password("Clave2")
        assert firma_version_password(h1) != firma_version_password(h2)


class TestFirmaReciboHMAC:
    def test_firma_valida_para_mismo_pago(self):
        firma = generar_firma_recibo(42)
        assert verificar_firma_recibo(42, firma) is True

    def test_firma_rechaza_otro_pago_id(self):
        firma = generar_firma_recibo(42)
        assert verificar_firma_recibo(43, firma) is False

    def test_firma_rechaza_nulo_o_manipulado(self):
        assert verificar_firma_recibo(42, None) is False
        assert verificar_firma_recibo(42, "") is False
        assert verificar_firma_recibo(42, "000000000000000000000000") is False


class TestSemaforoCobranza:
    def test_semaforo_verde_al_corriente(self):
        c = Cliente(
            estado=EstadoClienteEnum.activo,
            fecha_vencimiento=date.today() + timedelta(days=5),
        )
        assert c.semaforo == "verde"

    def test_semaforo_ambar_en_gracia_dia_1_a_5(self):
        for dias in (1, 3, 5):
            c = Cliente(
                estado=EstadoClienteEnum.activo,
                fecha_vencimiento=date.today() - timedelta(days=dias),
            )
            assert c.semaforo == "ambar"

    def test_semaforo_rojo_despues_de_5_dias_gracia(self):
        c = Cliente(
            estado=EstadoClienteEnum.activo,
            fecha_vencimiento=date.today() - timedelta(days=6),
        )
        assert c.semaforo == "rojo"

    def test_semaforo_rojo_si_suspendido(self):
        c = Cliente(
            estado=EstadoClienteEnum.suspendido,
            fecha_vencimiento=date.today() + timedelta(days=10),
        )
        assert c.semaforo == "rojo"

    def test_semaforo_sin_servicio_comprador_o_cancelado(self):
        comprador = Cliente(estado=EstadoClienteEnum.activo, fecha_vencimiento=None)
        cancelado = Cliente(
            estado=EstadoClienteEnum.cancelado,
            fecha_vencimiento=date.today() + timedelta(days=10),
        )
        assert comprador.semaforo == "sin_servicio"
        assert cancelado.semaforo == "sin_servicio"


class TestPortalTitularidad:
    def test_normalizar_telefono(self):
        assert _normalizar_telefono("953-128-1949") == "9531281949"
        assert _normalizar_telefono("(953) 128 1949") == "9531281949"

    def test_portal_rechaza_acceso_sin_token_ni_sesion(self):
        cliente = SimpleNamespace(id=5, telefono="9531281949", telefono_alternativo=None)
        with pytest.raises(HTTPException) as exc:
            _validar_titularidad_portal(cliente, None, None)
        assert exc.value.status_code == 403

    def test_portal_telefono_ya_no_concede_acceso(self):
        cliente = SimpleNamespace(id=5, telefono="9531281949", telefono_alternativo=None)
        with pytest.raises(HTTPException) as exc:
            _validar_titularidad_portal(cliente, "9531281949", None)
        assert exc.value.status_code == 403

    def test_portal_acepta_token_del_mismo_cliente(self):
        cliente = SimpleNamespace(id=5, telefono="9531281949", telefono_alternativo=None)
        _validar_titularidad_portal(cliente, crear_token_portal(5), None)

    def test_portal_rechaza_token_de_otro_cliente(self):
        cliente = SimpleNamespace(id=5, telefono="9531281949", telefono_alternativo=None)
        with pytest.raises(HTTPException) as exc:
            _validar_titularidad_portal(cliente, crear_token_portal(6), None)
        assert exc.value.status_code == 403

    def test_portal_rechaza_jwt_interno_como_token_portal(self):
        cliente = SimpleNamespace(id=5, telefono="9531281949", telefono_alternativo=None)
        jwt_interno = create_access_token({"sub": "5", "tipo": "portal_cliente"})
        with pytest.raises(HTTPException):
            _validar_titularidad_portal(cliente, jwt_interno, None)

    def test_token_portal_expirado_o_manipulado(self):
        assert verificar_token_portal(crear_token_portal(7)) == 7
        assert verificar_token_portal(crear_token_portal(7) + "x") is None
        assert verificar_token_portal("") is None
        assert verificar_token_portal(None) is None

    def test_comparar_secreto(self):
        assert comparar_secreto("abc123", "abc123") is True
        assert comparar_secreto(" abc123 ", "abc123") is True
        assert comparar_secreto("abc124", "abc123") is False
        assert comparar_secreto(None, "abc123") is False
        assert comparar_secreto("abc", None) is False

    def test_portal_acepta_personal_autenticado(self):
        cliente = SimpleNamespace(id=5, telefono="9531281949", telefono_alternativo=None)
        operador = SimpleNamespace(id=1, rol_id=RolIdEnum.ADMINISTRADOR, activo=True)
        _validar_titularidad_portal(cliente, None, operador)

    def test_portal_cuenta_portal_accede_solo_a_su_cuenta(self):
        cliente = SimpleNamespace(id=5, telefono="9531281949", telefono_alternativo=None, usuario_id=10)
        titular = SimpleNamespace(id=10, tipo_cuenta=TipoCuentaEnum.cliente_portal)
        _validar_titularidad_portal(cliente, None, titular)

    def test_portal_cuenta_portal_no_enumera_otros_clientes(self):
        cliente = SimpleNamespace(id=5, telefono="9531281949", telefono_alternativo=None, usuario_id=10)
        otro = SimpleNamespace(id=99, tipo_cuenta=TipoCuentaEnum.cliente_portal)
        with pytest.raises(HTTPException) as exc:
            _validar_titularidad_portal(cliente, None, otro)
        assert exc.value.status_code == 403


class TestPortalPasswordCifrada:
    def test_columna_cifra_y_descifra(self):
        col = EncryptedString(255)
        guardado = col.process_bind_param("Clave2026", None)
        assert guardado.startswith("gAAAAA") and "Clave2026" not in guardado
        assert col.process_result_value(guardado, None) == "Clave2026"

    def test_columna_no_cifra_doble_y_respeta_vacios(self):
        col = EncryptedString(255)
        guardado = col.process_bind_param("Clave2026", None)
        assert col.process_bind_param(guardado, None) == guardado
        assert col.process_bind_param(None, None) is None
        assert col.process_bind_param("", None) == ""

    def test_columna_lee_valores_heredados_en_texto_plano(self):
        assert EncryptedString(255).process_result_value("legacy123", None) == "legacy123"


class TestCifradoSectores:
    def test_roundtrip_cifra_y_descifra(self):
        secreto = "ClaveWiFi#2026"
        token = _cifrar_secreto(secreto)
        assert token != secreto
        assert token.startswith("gAAAAA")
        assert _descifrar_secreto(token) == secreto

    def test_tolera_texto_plano_legacy(self):
        assert _descifrar_secreto("texto_plano_legacy") == "texto_plano_legacy"

    def test_none_y_vacio(self):
        assert _cifrar_secreto(None) is None
        assert _descifrar_secreto(None) is None
        assert _descifrar_secreto("") is None


class TestRBAC:
    @pytest.mark.asyncio
    async def test_get_current_admin_permite_administrador(self):
        admin = SimpleNamespace(id=1, rol_id=RolIdEnum.ADMINISTRADOR, activo=True)
        res = await get_current_admin(admin)
        assert res.id == 1

    @pytest.mark.asyncio
    async def test_get_current_admin_rechaza_tecnico(self):
        tecnico = SimpleNamespace(id=3, rol_id=RolIdEnum.TECNICO, activo=True)
        with pytest.raises(HTTPException) as exc:
            await get_current_admin(tecnico)
        assert exc.value.status_code == 403


class TestSerieIngresosDashboard:
    def test_genera_dias_consecutivos_y_termina_hoy(self):
        hoy = date(2026, 10, 19)
        serie = construir_serie_diaria(hoy, 14, {}, {})
        assert len(serie) == 14
        assert serie[0]["fecha"] == date(2026, 10, 6)
        assert serie[-1]["fecha"] == hoy
        for anterior, actual in zip(serie, serie[1:]):
            assert (actual["fecha"] - anterior["fecha"]).days == 1

    def test_rellena_dias_sin_movimientos_con_cero(self):
        hoy = date(2026, 10, 19)
        serie = construir_serie_diaria(
            hoy,
            3,
            {date(2026, 10, 19): 1500.0},
            {date(2026, 10, 18): 250.5},
        )
        assert serie[0] == {"fecha": date(2026, 10, 17), "internet": 0.0, "tienda": 0.0, "total": 0.0}
        assert serie[1]["tienda"] == 250.5
        assert serie[1]["total"] == 250.5
        assert serie[2]["internet"] == 1500.0
        assert serie[2]["total"] == 1500.0

    def test_total_es_la_suma_de_ambos_origenes(self):
        hoy = date(2026, 10, 19)
        serie = construir_serie_diaria(hoy, 1, {hoy: 100.25}, {hoy: 49.75})
        assert serie[0]["total"] == 150.0


class TestClienteCreation:
    def test_cliente_mensual_sin_ip_asignada(self):
        from app.schemas.clientes import ClienteCreate
        dto = ClienteCreate(
            nombre_completo="Cliente Sin IP Asignada",
            telefono="9531112233",
            direccion="Calle Morelos #5, Centro",
            tipo_cliente_id=1,
            plan_id=1,
            modalidad_cobro="mensual",
            fecha_instalacion=date.today(),
            ip_asignada=None,
        )
        assert dto.ip_asignada is None
        assert dto.modalidad_cobro == "mensual"
        assert dto.mes_gratis is True


class TestXSSAndSSRFDefenses:
    def test_recibo_html_escapa_scripts_xss(self):
        html_out = generar_html_recibo({
            "folio": "REC-001",
            "fecha_pago": "2026-11-09",
            "cliente_id": 1,
            "cliente_nombre": "<script>alert('xss')</script>",
            "cliente_telefono": "9531112233",
            "cliente_direccion": "<img src=x onerror=alert(1)>",
            "plan_nombre": "Residencial <b>30M</b>",
            "folio_ift": "IFT-123",
            "velocidad_bajada": 30,
            "velocidad_subida": 10,
            "periodo_inicio": "2026-11-01",
            "periodo_fin": "2026-12-01",
            "metodo_pago": "efectivo",
            "referencia": "<svg onload=alert(2)>",
            "monto": 350.0,
            "cajero_nombre": "Admin",
            "autoprint": False,
        })
        assert "<script>alert('xss')</script>" not in html_out
        assert "&lt;script&gt;alert(&#39;xss&#39;)&lt;/script&gt;" in html_out
        assert "<img src=x onerror=alert(1)>" not in html_out
        assert "<svg onload=alert(2)>" not in html_out

    def test_ssrf_evolution_url_rechaza_esquemas_y_puertos_internos(self):
        with pytest.raises(ValueError):
            ConfiguracionUpdateRequest(evolution_url="file:///etc/passwd")
        with pytest.raises(ValueError):
            ConfiguracionUpdateRequest(evolution_url="http://169.254.169.254/latest/meta-data")
        with pytest.raises(ValueError):
            ConfiguracionUpdateRequest(evolution_url="http://127.0.0.1:5432")
        cfg = ConfiguracionUpdateRequest(evolution_url="http://localhost:8080/")
        assert cfg.evolution_url == "http://localhost:8080"

    def test_enmascarar_pii_walled_garden(self):
        assert _enmascarar_nombre("Juan Pérez García") == "Juan P*** G***"
        assert _enmascarar_telefono("9531281949") == "******1949"

    def test_bcrypt_soporta_passwords_largos_y_revoca_jti(self):
        pwd_largo = "A" * 120 + "ñ!#2026"
        h = hash_password(pwd_largo)
        assert verify_password(pwd_largo, h) is True
        assert verify_password(pwd_largo + "x", h) is False

        token = create_access_token({"sub": "1", "rol_id": 1})
        payload = decode_token(token)
        assert "jti" in payload
        assert esta_token_revocado(payload["jti"]) is False
        revocar_token_jti(payload["jti"], payload.get("exp"))
        assert esta_token_revocado(payload["jti"]) is True

    @pytest.mark.asyncio
    async def test_ping_ip_async_rechaza_argumentos_no_ip(self):
        from app.services.monitor_service import ping_ip_async
        res = await ping_ip_async("-t 127.0.0.1")
        assert res["en_linea"] is False
        assert res["latencia_ms"] is None

    @pytest.mark.asyncio
    async def test_corte_diario_validaciones_rango_y_modulo(self):
        from unittest.mock import AsyncMock
        from app.routers.pagos import obtener_corte_diario

        mock_db = AsyncMock()
        mock_user = SimpleNamespace(id=1, username="admin", rol_id=1)

        # Rango invertido
        with pytest.raises(HTTPException) as exc_inv:
            await obtener_corte_diario(
                fecha_desde=date(2026, 5, 10),
                fecha_hasta=date(2026, 5, 1),
                db=mock_db,
                current_user=mock_user,
            )
        assert exc_inv.value.status_code == 422
        assert "no puede ser posterior" in exc_inv.value.detail

        # Rango mayor al límite permitido
        with pytest.raises(HTTPException) as exc_max:
            await obtener_corte_diario(
                fecha_desde=date(2025, 1, 1),
                fecha_hasta=date(2026, 5, 1),
                db=mock_db,
                current_user=mock_user,
            )
        assert exc_max.value.status_code == 422
        assert "El rango máximo permitido es de" in exc_max.value.detail

    def test_obtener_gemini_api_keys_soporta_multiples_claves(self, monkeypatch):
        from app.services.whatsapp_service import obtener_gemini_api_keys
        monkeypatch.setattr(
            "app.services.whatsapp_service.obtener_configuracion",
            lambda: {"gemini_api_key": "AIzaSy_Key1\nAIzaSy_Key2, AIzaSy_Key3"},
        )
        keys = obtener_gemini_api_keys()
        assert keys == ["AIzaSy_Key1", "AIzaSy_Key2", "AIzaSy_Key3"]
        assert len(keys) == 3


class TestCorsOriginsRegex:
    def test_permite_red_local_y_tailscale_rechaza_externos(self):
        import re
        from main import _origins_regex

        assert _origins_regex is not None
        patron = re.compile(_origins_regex)
        assert patron.match("http://192.168.1.169:5174")
        assert patron.match("http://100.127.39.127:5174")
        assert patron.match("http://100.64.0.1:5174")
        assert patron.match("https://servidor.tail1a2b.ts.net")
        assert patron.match("http://servidor.local:5174")

        assert not patron.match("https://evil.com")
        assert not patron.match("http://100.128.0.1:5174")
        assert not patron.match("https://notts.net:5174")


class TestCorreccionesOperativasISP:
    def test_reactivar_pppoe_secret_sin_profile_nombre(self, monkeypatch):
        from app.services import mikrotik_service

        llamadas_update = []

        class FakeSecretsPath:
            def __iter__(self):
                return iter([{".id": "*1", "name": "ftth_juan", "profile": "TSEE_Fibra_50M"}])

            def update(self, **kwargs):
                llamadas_update.append(kwargs)

        class FakeApi:
            def path(self, *args):
                assert args == ("ppp", "secret")
                return FakeSecretsPath()

            def close(self):
                pass

        monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda router=None: FakeApi())

        res = mikrotik_service.reactivar_pppoe_secret(usuario="ftth_juan")
        assert res["resultado"] == "reactivado"
        assert res["profile"] == "TSEE_Fibra_50M"
        assert llamadas_update == [{".id": "*1", "disabled": "false"}]

    def test_semaforo_con_promesa_activa_retorna_ambar(self):
        c = Cliente(
            estado=EstadoClienteEnum.activo,
            fecha_vencimiento=date.today() - timedelta(days=15),
        )
        assert c.semaforo == "rojo"
        setattr(c, "_tiene_promesa_activa", True)
        assert c.semaforo == "ambar"

    @pytest.mark.asyncio
    async def test_cancelar_pago_revierte_fecha_vencimiento(self):
        from decimal import Decimal
        from unittest.mock import AsyncMock, MagicMock
        from app.models.clientes import EstadoPagoEnum
        from app.services.pago_service import cancelar_pago_transaccional

        pago_actual = SimpleNamespace(
            id=10,
            cliente_id=5,
            folio="REC-2026-00010",
            monto=Decimal("450.00"),
            estado=EstadoPagoEnum.activo,
            notas="Pago mensual",
        )
        cliente = SimpleNamespace(
            id=5,
            fecha_vencimiento=date(2026, 12, 15),
            ultimo_pago_fecha=date(2026, 11, 15),
            mes_gratis=True,
            periodo_gratis_fin=date(2026, 10, 15),
            fecha_instalacion=date(2026, 9, 15),
            fecha_registro=date(2026, 9, 15),
        )
        pago_anterior = SimpleNamespace(
            id=9,
            periodo_fin=date(2026, 11, 15),
            fecha_pago=date(2026, 10, 15),
        )

        res1 = MagicMock()
        res1.scalar_one_or_none.return_value = pago_actual
        res2 = MagicMock()
        res2.scalar_one_or_none.return_value = cliente
        res3 = MagicMock()
        res3.scalar_one_or_none.return_value = pago_anterior

        mock_db = AsyncMock()
        mock_db.execute.side_effect = [res1, res2, res3]
        mock_db.add = MagicMock()
        admin = SimpleNamespace(id=1, nombre_usuario="admin")

        res = await cancelar_pago_transaccional(mock_db, 10, admin, motivo="Cliente homónimo")
        assert res.estado == EstadoPagoEnum.cancelado
        assert "Cliente homónimo" in res.notas
        assert cliente.fecha_vencimiento == date(2026, 11, 15)
        assert cliente.ultimo_pago_fecha == date(2026, 10, 15)
        assert mock_db.add.called

    @pytest.mark.asyncio
    async def test_dar_baja_cliente_suspende_en_mikrotik(self, monkeypatch):
        from unittest.mock import AsyncMock
        from app.routers import clientes as clientes_router

        cliente = SimpleNamespace(
            id=7,
            nombre_completo="Pedro López",
            ip_asignada="192.168.30.25",
            pppoe_usuario=None,
            estado=EstadoClienteEnum.activo,
        )
        mock_db = AsyncMock()
        mock_db.get.return_value = cliente
        llamadas_mk = []

        async def fake_suspender(cli, db, comentario=None):
            llamadas_mk.append((cli.id, comentario))
            return True

        monkeypatch.setattr(clientes_router, "suspender_cliente_mikrotik", fake_suspender)
        admin = SimpleNamespace(id=1, rol_id=RolIdEnum.ADMINISTRADOR, activo=True)

        resp = await clientes_router.dar_baja_cliente(
            cliente_id=7,
            current_user=admin,
            db=mock_db,
            permanente=False,
        )
        assert cliente.estado == EstadoClienteEnum.cancelado
        assert len(llamadas_mk) == 1
        assert llamadas_mk[0][0] == 7
        assert "dado de baja" in resp["mensaje"]

    def test_validar_ip_router_acepta_ipv4_vpn_y_ddns(self):
        from app.routers.routers_mikrotik import _validar_ip_router

        assert _validar_ip_router("192.168.88.1") == "192.168.88.1"
        assert _validar_ip_router(" 10.8.0.2 ") == "10.8.0.2"
        assert _validar_ip_router("A1B2C3D4.sn.mynetname.net") == "a1b2c3d4.sn.mynetname.net"
        assert _validar_ip_router("nodo-tepos.tail1234.ts.net") == "nodo-tepos.tail1234.ts.net"

    def test_validar_ip_router_rechaza_hosts_invalidos(self):
        from app.routers.routers_mikrotik import _validar_ip_router

        for invalido in (
            "",
            "   ",
            "999.999.1.1",
            "http://192.168.88.1",
            "192.168.88.1:8728",
            "-t 127.0.0.1",
            "localhost",
            "-malo.sn.mynetname.net",
        ):
            with pytest.raises(HTTPException) as exc:
                _validar_ip_router(invalido)
            assert exc.value.status_code == 400

    @pytest.mark.asyncio
    async def test_descontar_material_orden_usa_vale_con_bodega_en_cero(self):
        from decimal import Decimal
        from unittest.mock import AsyncMock, MagicMock
        from app.services.orden_service import _descontar_material_orden

        producto = SimpleNamespace(id=10, nombre="LiteBeam 5AC", stock_actual=Decimal("0"), es_serializable=False)
        res_prod = MagicMock()
        res_prod.scalar_one_or_none.return_value = producto

        mock_db = AsyncMock()
        mock_db.execute.return_value = res_prod
        agregados = []
        mock_db.add = MagicMock(side_effect=lambda obj: agregados.append(obj))

        detalle_vale = SimpleNamespace(
            producto_id=10,
            cantidad_entregada=Decimal("2"),
            cantidad_utilizada=Decimal("0"),
        )
        vale = SimpleNamespace(id=1, folio="VAL-CAMPO-001", detalles=[detalle_vale])
        orden = SimpleNamespace(id=50, folio="ORD-2026-00050")
        detalle_orden = SimpleNamespace(id=100)

        await _descontar_material_orden(
            db=mock_db,
            orden=orden,
            detalle=detalle_orden,
            cliente_id=3,
            producto_id=10,
            cantidad=Decimal("1"),
            numero_serie=None,
            mac_address=None,
            usuario_id=1,
            vales_activos=[vale],
            stock_tecnico_map={},
            exigir_serie=False,
            registrar_equipo=False,
        )

        assert producto.stock_actual == Decimal("0")
        assert detalle_vale.cantidad_utilizada == Decimal("1")
        assert len(agregados) == 0

    @pytest.mark.asyncio
    async def test_descontar_material_orden_fifo_multiples_vales_y_bodega(self):
        from decimal import Decimal
        from unittest.mock import AsyncMock, MagicMock
        from app.services.orden_service import _descontar_material_orden

        producto = SimpleNamespace(id=20, nombre="Cable UTP Cat6", stock_actual=Decimal("20"), es_serializable=False)
        res_prod = MagicMock()
        res_prod.scalar_one_or_none.return_value = producto

        mock_db = AsyncMock()
        mock_db.execute.return_value = res_prod
        agregados = []
        mock_db.add = MagicMock(side_effect=lambda obj: agregados.append(obj))

        d1 = SimpleNamespace(producto_id=20, cantidad_entregada=Decimal("10"), cantidad_utilizada=Decimal("0"))
        d2 = SimpleNamespace(producto_id=20, cantidad_entregada=Decimal("5"), cantidad_utilizada=Decimal("0"))
        v1 = SimpleNamespace(id=1, folio="VAL-001", detalles=[d1])
        v2 = SimpleNamespace(id=2, folio="VAL-002", detalles=[d2])

        await _descontar_material_orden(
            db=mock_db,
            orden=SimpleNamespace(id=51, folio="ORD-2026-00051"),
            detalle=SimpleNamespace(id=101),
            cliente_id=4,
            producto_id=20,
            cantidad=Decimal("18"),
            numero_serie=None,
            mac_address=None,
            usuario_id=1,
            vales_activos=[v1, v2],
            stock_tecnico_map={},
            exigir_serie=False,
            registrar_equipo=False,
        )

        assert d1.cantidad_utilizada == Decimal("10")
        assert d2.cantidad_utilizada == Decimal("5")
        assert producto.stock_actual == Decimal("17")
        assert "[Kit VAL-001, VAL-002 + Bodega]" in agregados[0].motivo
        assert agregados[0].cantidad == Decimal("3")

    @pytest.mark.asyncio
    async def test_descontar_material_orden_rechaza_si_kit_mas_bodega_insuficiente(self):
        from decimal import Decimal
        from unittest.mock import AsyncMock, MagicMock
        from app.services.orden_service import _descontar_material_orden

        producto = SimpleNamespace(id=30, nombre="Router WiFi", stock_actual=Decimal("1"), es_serializable=False)
        res_prod = MagicMock()
        res_prod.scalar_one_or_none.return_value = producto

        mock_db = AsyncMock()
        mock_db.execute.return_value = res_prod

        d1 = SimpleNamespace(producto_id=30, cantidad_entregada=Decimal("1"), cantidad_utilizada=Decimal("0"))
        v1 = SimpleNamespace(id=1, folio="VAL-003", detalles=[d1])

        with pytest.raises(HTTPException) as exc:
            await _descontar_material_orden(
                db=mock_db,
                orden=SimpleNamespace(id=52, folio="ORD-2026-00052"),
                detalle=SimpleNamespace(id=102),
                cliente_id=5,
                producto_id=30,
                cantidad=Decimal("3"),
                numero_serie=None,
                mac_address=None,
                usuario_id=1,
                vales_activos=[v1],
                stock_tecnico_map={},
                exigir_serie=False,
                registrar_equipo=False,
            )
        assert exc.value.status_code == 400
        assert "Stock insuficiente" in exc.value.detail

    @pytest.mark.asyncio
    async def test_descontar_material_orden_usa_stock_camioneta_sin_tocar_bodega(self):
        from decimal import Decimal
        from unittest.mock import AsyncMock, MagicMock
        from app.services.orden_service import _descontar_material_orden

        producto = SimpleNamespace(id=40, nombre="LiteBeam 5AC", stock_actual=Decimal("0"), es_serializable=False)
        res_prod = MagicMock()
        res_prod.scalar_one_or_none.return_value = producto

        mock_db = AsyncMock()
        mock_db.execute.return_value = res_prod
        agregados = []
        mock_db.add = MagicMock(side_effect=lambda obj: agregados.append(obj))

        st_cam = SimpleNamespace(tecnico_id=3, producto_id=40, cantidad=Decimal("3"))

        await _descontar_material_orden(
            db=mock_db,
            orden=SimpleNamespace(id=53, folio="ORD-2026-00053"),
            detalle=SimpleNamespace(id=103),
            cliente_id=6,
            producto_id=40,
            cantidad=Decimal("1"),
            numero_serie=None,
            mac_address=None,
            usuario_id=1,
            vales_activos=[],
            stock_tecnico_map={40: st_cam},
            origen_material="auto",
            exigir_serie=False,
            registrar_equipo=False,
        )

        assert st_cam.cantidad == Decimal("2")
        assert producto.stock_actual == Decimal("0")
        assert len(agregados) == 0

    @pytest.mark.asyncio
    async def test_descontar_material_orden_modo_bodega_directa_ignora_camioneta(self):
        from decimal import Decimal
        from unittest.mock import AsyncMock, MagicMock
        from app.services.orden_service import _descontar_material_orden

        producto = SimpleNamespace(id=41, nombre="Router Archer", stock_actual=Decimal("5"), es_serializable=False)
        res_prod = MagicMock()
        res_prod.scalar_one_or_none.return_value = producto

        mock_db = AsyncMock()
        mock_db.execute.return_value = res_prod
        agregados = []
        mock_db.add = MagicMock(side_effect=lambda obj: agregados.append(obj))

        st_cam = SimpleNamespace(tecnico_id=3, producto_id=41, cantidad=Decimal("3"))

        await _descontar_material_orden(
            db=mock_db,
            orden=SimpleNamespace(id=54, folio="ORD-2026-00054"),
            detalle=SimpleNamespace(id=104),
            cliente_id=7,
            producto_id=41,
            cantidad=Decimal("1"),
            numero_serie=None,
            mac_address=None,
            usuario_id=1,
            vales_activos=[],
            stock_tecnico_map={41: st_cam},
            origen_material="bodega",
            exigir_serie=False,
            registrar_equipo=False,
        )

        assert st_cam.cantidad == Decimal("3")
        assert producto.stock_actual == Decimal("4")
        assert "[Bodega directa]" in agregados[0].motivo

    @pytest.mark.asyncio
    async def test_descontar_material_orden_modo_camioneta_estricto_rechaza_sin_stock(self):
        from decimal import Decimal
        from unittest.mock import AsyncMock, MagicMock
        from app.services.orden_service import _descontar_material_orden

        producto = SimpleNamespace(id=42, nombre="Antena CPE", stock_actual=Decimal("10"), es_serializable=False)
        res_prod = MagicMock()
        res_prod.scalar_one_or_none.return_value = producto

        mock_db = AsyncMock()
        mock_db.execute.return_value = res_prod

        with pytest.raises(HTTPException) as exc:
            await _descontar_material_orden(
                db=mock_db,
                orden=SimpleNamespace(id=55, folio="ORD-2026-00055"),
                detalle=SimpleNamespace(id=105),
                cliente_id=8,
                producto_id=42,
                cantidad=Decimal("1"),
                numero_serie=None,
                mac_address=None,
                usuario_id=1,
                vales_activos=[],
                stock_tecnico_map={},
                origen_material="camioneta",
                exigir_serie=False,
                registrar_equipo=False,
            )
        assert exc.value.status_code == 400
        assert "camioneta" in exc.value.detail.lower()
        assert producto.stock_actual == Decimal("10")

    @pytest.mark.asyncio
    async def test_procesar_instalacion_sincroniza_ficha_cliente_y_gps(self, monkeypatch):
        from decimal import Decimal
        from unittest.mock import AsyncMock, MagicMock
        from app.schemas.ordenes import InstalacionWizardCreate
        from app.services import orden_service

        cliente = SimpleNamespace(
            id=1,
            nombre_completo="Ana López",
            plan_id=1,
            tipo_cliente_id=1,
            ip_asignada=None,
            sector_id=None,
            tipo_conexion="simple_queue",
            pppoe_usuario=None,
            pppoe_password=None,
            modalidad_cobro="mensual",
            fecha_instalacion=None,
            fecha_vencimiento=None,
            dias_semana=None,
            estado=EstadoClienteEnum.pendiente,
            antena_modelo=None,
            antena_mac=None,
            antena_ip=None,
            antena_user=None,
            antena_pass=None,
            router_modelo=None,
            router_user_custom=None,
            router_pass_custom=None,
            wifi_ssid=None,
            wifi_password=None,
            latitud=None,
            longitud=None,
        )
        prod_ant = SimpleNamespace(id=10, nombre="LiteBeam 5AC", modelo="Gen2")
        prod_rtr = SimpleNamespace(id=20, nombre="TP-Link", modelo="Archer C50")

        from app.models.inventario import Producto

        async def fake_get(model, obj_id):
            if model is Cliente and obj_id == 1:
                return cliente
            if model is Producto and obj_id == 10:
                return prod_ant
            if model is Producto and obj_id == 20:
                return prod_rtr
            return None

        mock_db = AsyncMock()
        mock_db.get.side_effect = fake_get
        mock_db.add = MagicMock()

        monkeypatch.setattr(orden_service, "generar_folio_orden", AsyncMock(return_value="ORD-2026-00090"))
        monkeypatch.setattr(orden_service, "_cargar_vales_tecnico", AsyncMock(return_value=[]))
        monkeypatch.setattr(orden_service, "_cargar_stock_tecnico", AsyncMock(return_value={}))
        monkeypatch.setattr(orden_service, "_descontar_material_orden", AsyncMock())

        payload = InstalacionWizardCreate(
            cliente_id=1,
            tecnico_id=3,
            antena_producto_id=10,
            antena_mac="78:8A:20:AA:BB:CC",
            antena_ip="192.168.1.20",
            router_producto_id=20,
            wifi_ssid="TSEE_Ana",
            wifi_password="ClaveWifi2026",
            latitud=Decimal("17.6978"),
            longitud=Decimal("-97.4691"),
            origen_material="auto",
        )
        admin = SimpleNamespace(id=1, nombre_usuario="admin")

        await orden_service.procesar_instalacion_wizard(mock_db, payload, admin)

        assert cliente.antena_modelo == "LiteBeam 5AC Gen2"
        assert cliente.antena_mac == "78:8a:20:aa:bb:cc"
        assert cliente.antena_ip == "192.168.1.20"
        assert cliente.router_modelo == "TP-Link Archer C50"
        assert cliente.wifi_ssid == "TSEE_Ana"
        assert cliente.wifi_password == "ClaveWifi2026"
        assert cliente.latitud == Decimal("17.6978")
        assert cliente.longitud == Decimal("-97.4691")
        assert cliente.estado == EstadoClienteEnum.activo
        assert cliente.mes_gratis is True

    @pytest.mark.asyncio
    async def test_procesar_instalacion_sin_stock_migracion_no_descuenta_ni_resetea_vencimiento(self, monkeypatch):
        from decimal import Decimal
        from unittest.mock import AsyncMock, MagicMock
        from app.schemas.ordenes import InstalacionWizardCreate
        from app.services import orden_service

        fecha_venc_actual = date(2026, 12, 10)
        fecha_inst_actual = date(2026, 1, 15)
        cliente = SimpleNamespace(
            id=2,
            nombre_completo="Carlos Migrado",
            plan_id=1,
            tipo_cliente_id=1,
            ip_asignada="192.168.30.88",
            sector_id=1,
            tipo_conexion="simple_queue",
            pppoe_usuario=None,
            pppoe_password=None,
            modalidad_cobro="mensual",
            fecha_instalacion=fecha_inst_actual,
            fecha_vencimiento=fecha_venc_actual,
            mes_gratis=False,
            periodo_gratis_fin=None,
            dias_semana=None,
            estado=EstadoClienteEnum.activo,
            antena_modelo=None,
            antena_mac=None,
            antena_ip=None,
            antena_user=None,
            antena_pass=None,
            router_modelo=None,
            router_user_custom=None,
            router_pass_custom=None,
            wifi_ssid=None,
            wifi_password=None,
            latitud=None,
            longitud=None,
        )

        mock_db = AsyncMock()
        mock_db.get.side_effect = lambda model, obj_id: cliente if (model is Cliente and obj_id == 2) else None
        mock_db.add = MagicMock()

        spy_descuento = AsyncMock()
        monkeypatch.setattr(orden_service, "generar_folio_orden", AsyncMock(return_value="ORD-2026-00091"))
        monkeypatch.setattr(orden_service, "_descontar_material_orden", spy_descuento)

        payload = InstalacionWizardCreate(
            cliente_id=2,
            antena_modelo_manual="LiteBeam M5 Migrada",
            antena_mac="00:15:6D:11:22:33",
            wifi_ssid="Familia_Carlos",
            origen_material="sin_stock",
        )
        admin = SimpleNamespace(id=1, nombre_usuario="admin")

        await orden_service.procesar_instalacion_wizard(mock_db, payload, admin)

        assert spy_descuento.await_count == 0
        assert cliente.fecha_vencimiento == fecha_venc_actual
        assert cliente.fecha_instalacion == fecha_inst_actual
        assert cliente.mes_gratis is False
        assert cliente.antena_modelo == "LiteBeam M5 Migrada"
        assert cliente.antena_mac == "00:15:6d:11:22:33"
        assert cliente.wifi_ssid == "Familia_Carlos"
