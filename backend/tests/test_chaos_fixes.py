import os
import threading
import time
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from pydantic import ValidationError

os.environ.setdefault("ENCRYPTION_KEY", Fernet.generate_key().decode())
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:x@localhost/x")
os.environ.setdefault("SECRET_KEY", "pytest_secret_key_for_unit_testing_tsee_2026")

from app.models.clientes import EstadoClienteEnum, MetodoPagoEnum  # noqa: E402
from app.schemas.clientes import ClienteCreate, ClienteUpdate  # noqa: E402
from app.schemas.routers import RouterConexionDTO  # noqa: E402
from app.services import mikrotik_service  # noqa: E402
from app.services.pago_service import registrar_pago_transaccional  # noqa: E402


class TestValidacionEstrictaClientes:
    @pytest.mark.parametrize("ip_mala", ["999.999.1.1", "mi-casa-wifi", "192.168.10.1/24", "256.1.1.1"])
    def test_rechaza_ipv4_invalida_en_create_y_update(self, ip_mala):
        with pytest.raises(ValidationError):
            ClienteCreate(
                nombre_completo="Cliente Prueba",
                telefono="9511234567",
                tipo_cliente_id=1,
                ip_asignada=ip_mala,
            )
        with pytest.raises(ValidationError):
            ClienteUpdate(ip_asignada=ip_mala)

    def test_normaliza_ipv4_con_espacios(self):
        c = ClienteCreate(
            nombre_completo="  Ana   Lopez  ",
            telefono="(951) 123-45-67",
            tipo_cliente_id=1,
            ip_asignada="  192.168.30.221  ",
        )
        assert c.nombre_completo == "Ana   Lopez"
        assert c.telefono == "9511234567"
        assert str(c.ip_asignada) == "192.168.30.221"

    @pytest.mark.parametrize("tel_malo", ["abcdefghij", "12345", "abc-123-456"])
    def test_rechaza_telefono_sin_10_digitos(self, tel_malo):
        with pytest.raises(ValidationError):
            ClienteCreate(
                nombre_completo="Cliente Tel",
                telefono=tel_malo,
                tipo_cliente_id=1,
            )
        with pytest.raises(ValidationError):
            ClienteUpdate(telefono=tel_malo)

    def test_rechaza_nombre_solo_espacios(self):
        with pytest.raises(ValidationError):
            ClienteCreate(
                nombre_completo="     ",
                telefono="9511234567",
                tipo_cliente_id=1,
            )
        with pytest.raises(ValidationError):
            ClienteUpdate(nombre_completo="  ")


class TestMikrotikSemaforoEIdempotencia:
    def test_semaforo_limita_concurrencia_y_libera_en_error_y_cierre(self, monkeypatch):
        dto = RouterConexionDTO(host="10.254.254.1", puerto=8728, usuario="u", password="p")
        mikrotik_service._MIKROTIK_SEMAFOROS.pop(("10.254.254.1", 8728), None)

        activos = 0
        pico = 0
        lock = threading.Lock()

        class FakeRawApi:
            def __call__(self, *args, **kwargs):
                return [{"ok": True}]

            def close(self):
                nonlocal activos
                with lock:
                    activos -= 1

        def fake_connect(**kwargs):
            nonlocal activos, pico
            with lock:
                activos += 1
                pico = max(pico, activos)
            time.sleep(0.05)
            return FakeRawApi()

        monkeypatch.setattr(mikrotik_service.librouteros, "connect", fake_connect)

        def _worker():
            api = mikrotik_service.obtener_conexion_mikrotik(dto, timeout=1.0)
            try:
                assert api("/system/resource/print") == [{"ok": True}]
            finally:
                api.close()
                api.close()  # cierre doble debe ser idempotente

        hilos = [threading.Thread(target=_worker) for _ in range(7)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join(timeout=5.0)

        assert pico == mikrotik_service._MIKROTIK_MAX_CONEXIONES_POR_ROUTER
        assert activos == 0

        # Verificar que un fallo al conectar libera el permiso para llamadas futuras
        def fake_connect_fail(**kwargs):
            raise OSError("refused")

        monkeypatch.setattr(mikrotik_service.librouteros, "connect", fake_connect_fail)
        for _ in range(5):
            with pytest.raises(ConnectionError):
                mikrotik_service.obtener_conexion_mikrotik(dto, timeout=0.5)

        monkeypatch.setattr(mikrotik_service.librouteros, "connect", fake_connect)
        api_ok = mikrotik_service.obtener_conexion_mikrotik(dto, timeout=1.0)
        api_ok.close()

    def test_suspender_y_reactivar_idempotentes_ante_colision_routeros(self, monkeypatch):
        class PathCollision:
            def __iter__(self):
                return iter([])

            def add(self, **kwargs):
                raise RuntimeError("failure: already have such entry")

        class ApiSusp:
            def path(self, *args):
                return PathCollision()

            def close(self):
                pass

        monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda router=None: ApiSusp())
        res_susp = mikrotik_service.suspender_cliente_en_red("192.168.30.222", "test")
        assert res_susp["resultado"] == "ya_suspendido"

        class PathMissing:
            def __iter__(self):
                return iter([{".id": "*99", "list": "morosos", "address": "192.168.30.222"}])

            def remove(self, item_id):
                raise RuntimeError("no such item (4)")

        class ApiReac:
            def path(self, *args):
                return PathMissing()

            def close(self):
                pass

        monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda router=None: ApiReac())
        res_reac = mikrotik_service.reactivar_cliente_en_red("192.168.30.222")
        assert res_reac["resultado"] == "reactivado"


class TestPagoAntiDobleCobroYLocksCortos:
    @pytest.mark.asyncio
    async def test_pago_rechaza_duplicado_reciente_y_diferir_mikrotik(self):
        hoy = date.today()
        cliente = SimpleNamespace(
            id=15,
            nombre_completo="Juan Pago",
            telefono="9511112233",
            estado=EstadoClienteEnum.activo,
            plan_id=1,
            modalidad_cobro="mensual",
            dias_semana=None,
            precio_contratado=Decimal("250.00"),
            dia_ancla=15,
            dia_pago=15,
            fecha_instalacion=hoy - timedelta(days=30),
            fecha_vencimiento=hoy + timedelta(days=5),
            ultimo_pago_fecha=None,
            fuera_de_horario=False,
        )
        plan = SimpleNamespace(id=1, nombre="Basico 3M", precio=Decimal("250.00"))
        usuario = SimpleNamespace(id=1, nombre_usuario="admin")

        # 1) Rechazo 409 por pago idéntico reciente (< 15s)
        mock_db_dup = AsyncMock()
        mock_db_dup.get.return_value = plan
        r_cli = MagicMock()
        r_cli.scalar_one_or_none.return_value = cliente
        r_reciente = MagicMock()
        r_reciente.first.return_value = SimpleNamespace(id=88, folio="REC-2026-00088")
        mock_db_dup.execute.side_effect = [r_cli, r_reciente]

        with pytest.raises(HTTPException) as exc:
            await registrar_pago_transaccional(
                db=mock_db_dup,
                cliente_id=15,
                monto=Decimal("250.00"),
                metodo_pago=MetodoPagoEnum.efectivo,
                referencia_bancaria=None,
                notas="doble clic",
                registrado_por_usuario=usuario,
                ejecutar_mikrotik=False,
            )
        assert exc.value.status_code == 409
        assert "REC-2026-00088" in exc.value.detail

        # 2) ejecutar_mikrotik=False no llama a RouterOS dentro de la transacción
        mock_db_ok = AsyncMock()
        mock_db_ok.add = MagicMock()
        mock_db_ok.get.return_value = plan

        def _make_scalar_res(val):
            m = MagicMock()
            m.scalar_one_or_none.return_value = val
            m.first.return_value = val
            return m

        mock_db_ok.execute.side_effect = [
            _make_scalar_res(cliente),        # select Cliente FOR UPDATE
            _make_scalar_res(None),           # res_reciente
            _make_scalar_res(None),           # duplicado periodo
            MagicMock(),                      # pg_advisory_xact_lock
            _make_scalar_res("REC-2026-00010"),  # ultimo folio
            _make_scalar_res(None),           # promesa activa
        ]

        with patch("app.services.pago_service.reactivar_cliente_mikrotik", new=AsyncMock()) as mock_reac, \
             patch("app.services.pago_service.encolar_notificacion", new=AsyncMock(return_value=SimpleNamespace(id=501))):
            pago = await registrar_pago_transaccional(
                db=mock_db_ok,
                cliente_id=15,
                monto=Decimal("250.00"),
                metodo_pago=MetodoPagoEnum.efectivo,
                referencia_bancaria=None,
                notas="ok",
                registrado_por_usuario=usuario,
                ejecutar_mikrotik=False,
            )

        mock_reac.assert_not_awaited()
        accion = getattr(pago, "_accion_mikrotik_pendiente", None)
        assert accion is not None
        assert accion["cliente_id"] == 15
        assert accion["plan_id"] == 1
        assert accion["debe_horario"] is True
        assert getattr(pago, "_notif_id_pendiente", None) == 501
