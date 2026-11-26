import os
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from cryptography.fernet import Fernet

os.environ.setdefault("ENCRYPTION_KEY", Fernet.generate_key().decode())
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:x@localhost/x")
os.environ.setdefault("SECRET_KEY", "pytest_secret_key_for_unit_testing_tsee_2026")

from app.models.clientes import Cliente, EstadoClienteEnum  # noqa: E402
from app.schemas.clientes import ClienteCreate, ClienteUpdate  # noqa: E402
from app.services.cron_service import ejecutar_barrido_nocturno_tolerancia  # noqa: E402
from app.services.promesa_service import otorgar_promesa_pago  # noqa: E402


class TestClasificacionSchema:
    def test_clasificacion_es_opcional(self):
        c1 = ClienteCreate(
            nombre_completo="Cliente Sin Bandera",
            telefono="9531234567",
            direccion="Centro",
            tipo_cliente_id=1,
        )
        assert c1.clasificacion_cliente is None

        c2 = ClienteCreate(
            nombre_completo="Cliente Vacio",
            telefono="9531234567",
            direccion="Centro",
            tipo_cliente_id=1,
            clasificacion_cliente="   ",
        )
        assert c2.clasificacion_cliente is None

    def test_clasificacion_normaliza_valores_validos(self):
        for raw, esperado in [("bueno", "bueno"), ("REGULAR", "regular"), (" Malo ", "malo")]:
            upd = ClienteUpdate(clasificacion_cliente=raw)
            assert upd.clasificacion_cliente == esperado

    def test_clasificacion_rechaza_valor_invalido(self):
        with pytest.raises(ValidationError):
            ClienteCreate(
                nombre_completo="Cliente Invalido",
                telefono="9531234567",
                direccion="Centro",
                tipo_cliente_id=1,
                clasificacion_cliente="vip",
            )


class TestSemaforoClasificacion:
    def test_cliente_bueno_vencido_mas_de_5_dias_permanece_ambar(self):
        c = Cliente(
            estado=EstadoClienteEnum.activo,
            fecha_vencimiento=date.today() - timedelta(days=45),
            clasificacion_cliente="bueno",
        )
        assert c.semaforo == "ambar"

    def test_cliente_malo_vencido_mas_de_5_dias_pasa_a_rojo(self):
        c = Cliente(
            estado=EstadoClienteEnum.activo,
            fecha_vencimiento=date.today() - timedelta(days=6),
            clasificacion_cliente="malo",
        )
        assert c.semaforo == "rojo"

    def test_cliente_sin_clasificar_mantiene_regla_estandar_5_dias(self):
        c = Cliente(
            estado=EstadoClienteEnum.activo,
            fecha_vencimiento=date.today() - timedelta(days=6),
            clasificacion_cliente=None,
        )
        assert c.semaforo == "rojo"


@pytest.mark.asyncio
async def test_cron_no_corta_cliente_bueno_pero_si_notifica_y_corta_malo():
    hoy = date.today()
    cli_bueno_vencido = SimpleNamespace(
        id=1,
        nombre_completo="Don Jose Bueno",
        estado=EstadoClienteEnum.activo,
        tipo_cliente_id=1,
        plan_id=1,
        modalidad_cobro="mensual",
        clasificacion_cliente="bueno",
        fecha_vencimiento=hoy - timedelta(days=20),
        ip_asignada="192.168.10.20",
    )
    cli_bueno_aviso = SimpleNamespace(
        id=2,
        nombre_completo="Doña Maria Buena",
        estado=EstadoClienteEnum.activo,
        tipo_cliente_id=1,
        plan_id=1,
        modalidad_cobro="mensual",
        clasificacion_cliente="bueno",
        fecha_vencimiento=hoy - timedelta(days=1),
        ip_asignada="192.168.10.21",
    )
    cli_malo_vencido = SimpleNamespace(
        id=3,
        nombre_completo="Cliente Malo",
        estado=EstadoClienteEnum.activo,
        tipo_cliente_id=1,
        plan_id=1,
        modalidad_cobro="mensual",
        clasificacion_cliente="malo",
        fecha_vencimiento=hoy - timedelta(days=6),
        ip_asignada="192.168.10.22",
    )

    mock_db = AsyncMock()
    mock_db.add = MagicMock()

    res_lock = MagicMock()
    res_lock.scalar.return_value = True

    res_prom_activas = MagicMock()
    res_prom_activas.scalars.return_value.all.return_value = []

    res_clientes = MagicMock()
    res_clientes.scalars.return_value.all.return_value = [
        cli_bueno_vencido,
        cli_bueno_aviso,
        cli_malo_vencido,
    ]
    mock_db.execute.side_effect = [res_lock, res_prom_activas, res_clientes]

    with patch(
        "app.services.cron_service.revertir_promesas_vencidas",
        new=AsyncMock(return_value={"revisadas": 0, "suspendidas": 0}),
    ), patch(
        "app.services.cron_service.verificar_notificacion_duplicada_hoy",
        new=AsyncMock(return_value=False),
    ), patch(
        "app.services.cron_service.suspender_cliente_mikrotik",
        new=AsyncMock(),
    ) as mock_suspender:
        res = await ejecutar_barrido_nocturno_tolerancia(db=mock_db, despachar_ahora=False)

    assert cli_bueno_vencido.estado == EstadoClienteEnum.activo
    assert cli_bueno_aviso.estado == EstadoClienteEnum.activo
    assert cli_malo_vencido.estado == EstadoClienteEnum.suspendido
    assert res["suspendidos_por_corte"] == 1
    assert res["notificaciones_creadas"] == 2  # cli_bueno_aviso (día 1) + cli_malo_vencido (suspensión)
    mock_suspender.assert_awaited_once()
    assert mock_suspender.call_args.args[0].id == 3


@pytest.mark.asyncio
async def test_promesa_pago_rechaza_cliente_malo_y_acepta_regular():
    cli_malo = SimpleNamespace(
        id=10,
        nombre_completo="Cliente Malo",
        estado=EstadoClienteEnum.suspendido,
        clasificacion_cliente="malo",
    )
    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    res_malo = MagicMock()
    res_malo.scalar_one_or_none.return_value = cli_malo
    mock_db.execute.return_value = res_malo

    with pytest.raises(HTTPException) as exc:
        await otorgar_promesa_pago(db=mock_db, cliente_id=10, horas_prorroga=24)
    assert exc.value.status_code == 403

    cli_regular = SimpleNamespace(
        id=11,
        nombre_completo="Cliente Regular",
        estado=EstadoClienteEnum.suspendido,
        clasificacion_cliente="regular",
    )
    mock_db2 = AsyncMock()
    mock_db2.add = MagicMock()
    res_cli_reg = MagicMock()
    res_cli_reg.scalar_one_or_none.return_value = cli_regular
    res_activa = MagicMock()
    res_activa.scalar_one_or_none.return_value = None
    mock_db2.execute.side_effect = [res_cli_reg, res_activa]

    with patch("app.services.promesa_service.reactivar_cliente_mikrotik", new=AsyncMock()):
        promesa = await otorgar_promesa_pago(db=mock_db2, cliente_id=11, horas_prorroga=48)

    assert promesa.horas_prorroga == 48
    assert cli_regular.estado == EstadoClienteEnum.activo
