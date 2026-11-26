import asyncio
import os
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException

os.environ.setdefault("ENCRYPTION_KEY", Fernet.generate_key().decode())
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:x@localhost/x")
os.environ.setdefault("SECRET_KEY", "pytest_secret_key_for_unit_testing_tsee_2026")

from app.models.inventario import MovimientoInventario, TipoMovEnum  # noqa: E402
from app.routers import clientes as clientes_router  # noqa: E402
from app.routers import inventario as inventario_router  # noqa: E402
from app.routers import tickets as tickets_router  # noqa: E402
from app.schemas.inventario import DetalleValeItemCreate, ValeSalidaCreate  # noqa: E402
from app.schemas.tickets import TicketUpdate  # noqa: E402
from app.services import (  # noqa: E402
    agente_service,
    cron_service,
    mikrotik_service,
    monitor_service,
    orden_service,
    respaldo_bd_service,
    whatsapp_agente_service,
)


def _scalar_result(valor):
    res = MagicMock()
    res.scalar.return_value = valor
    return res


def _scalar_one_or_none_result(valor):
    res = MagicMock()
    res.scalar_one_or_none.return_value = valor
    return res


def _scalar_one_result(valor):
    res = MagicMock()
    res.scalar_one.return_value = valor
    return res


def _scalars_all_result(valores):
    res = MagicMock()
    res.scalars.return_value.all.return_value = valores
    return res


def _scalars_first_result(valor):
    res = MagicMock()
    res.scalars.return_value.first.return_value = valor
    return res


def _rows_all_result(filas):
    res = MagicMock()
    res.all.return_value = filas
    return res


class TestFase1CorreccionesOperativas:
    @pytest.mark.asyncio
    async def test_a_cron_omite_si_advisory_lock_no_disponible(self, monkeypatch):
        mock_db = AsyncMock()
        mock_db.execute = AsyncMock(return_value=_scalar_result(False))
        mk_lote = AsyncMock()
        monkeypatch.setattr(cron_service, "suspender_lote_mikrotik", mk_lote)

        res = await cron_service.ejecutar_barrido_nocturno_tolerancia(db=mock_db)

        assert res["omitido"] is True
        assert res["motivo"] == "barrido_en_curso"
        assert res["total_revisados"] == 0
        assert mock_db.execute.await_count == 1
        assert mk_lote.await_count == 0

    @pytest.mark.asyncio
    async def test_b_crear_vale_rechaza_tecnico_inexistente_o_inactivo_y_ordena_productos(
        self, monkeypatch
    ):
        admin = SimpleNamespace(id=1, nombre_usuario="admin")

        # 1) Técnico no encontrado -> 404
        db_missing = AsyncMock()
        db_missing.get = AsyncMock(return_value=None)
        payload = ValeSalidaCreate(
            tecnico_id=999999,
            motivo="Prueba",
            detalles=[DetalleValeItemCreate(producto_id=2, cantidad=Decimal("1"))],
        )
        with pytest.raises(HTTPException) as exc1:
            await inventario_router.crear_vale_salida(payload, admin, db_missing)
        assert exc1.value.status_code == 404

        # 2) Técnico inactivo -> 404
        db_inactivo = AsyncMock()
        db_inactivo.get = AsyncMock(return_value=SimpleNamespace(id=5, activo=False))
        with pytest.raises(HTTPException) as exc2:
            await inventario_router.crear_vale_salida(payload, admin, db_inactivo)
        assert exc2.value.status_code == 404

        # 3) Orden determinista ascendente por producto_id (entra [9, 2], debe procesar [2, 9])
        orden_procesado: list[int] = []

        async def _fake_mov(db, producto_id, tipo, cantidad, motivo, usuario):
            orden_procesado.append(producto_id)
            return SimpleNamespace(id=100 + producto_id)

        monkeypatch.setattr(inventario_router, "registrar_movimiento_almacen", _fake_mov)
        monkeypatch.setattr(inventario_router, "_mapear_vale_read", lambda v: v)

        db_ok = AsyncMock()
        db_ok.get = AsyncMock(return_value=SimpleNamespace(id=5, activo=True))
        db_ok.add = MagicMock(side_effect=lambda obj: setattr(obj, "id", getattr(obj, "id", None) or 77))
        vale_creado = SimpleNamespace(id=77, folio="VAL-CAMPO-TEST", detalles=[])
        db_ok.execute = AsyncMock(
            side_effect=[
                _scalar_result(None),  # advisory lock
                _scalar_one_or_none_result(None),  # folio duplicado check
                _scalar_one_result(vale_creado),  # recarga final con selectinload
            ]
        )

        payload_desordenado = ValeSalidaCreate(
            tecnico_id=5,
            motivo="Ruta norte",
            detalles=[
                DetalleValeItemCreate(producto_id=9, cantidad=Decimal("2")),
                DetalleValeItemCreate(producto_id=2, cantidad=Decimal("5")),
            ],
        )
        await inventario_router.crear_vale_salida(payload_desordenado, admin, db_ok)
        assert orden_procesado == [2, 9]

    @pytest.mark.asyncio
    async def test_c_actualizar_ticket_rechaza_usuario_asignado_inexistente(self):
        admin = SimpleNamespace(id=1, nombre_usuario="admin")
        ticket_fake = SimpleNamespace(
            id=12,
            cliente_id=1,
            creado_por_usuario_id=1,
            estado="abierto",
            resuelto_en=None,
            comentarios=[],
            cliente=None,
        )
        mock_db = AsyncMock()
        mock_db.execute = AsyncMock(return_value=_scalar_one_or_none_result(ticket_fake))
        mock_db.get = AsyncMock(return_value=None)

        with pytest.raises(HTTPException) as exc:
            await tickets_router.actualizar_ticket(
                ticket_id=12,
                data=TicketUpdate(asignado_a_usuario_id=999999),
                current_user=admin,
                db=mock_db,
            )
        assert exc.value.status_code == 404

    @pytest.mark.asyncio
    async def test_d_descontar_material_orden_no_duplica_kardex_bodega_con_camioneta(self):
        orden = SimpleNamespace(id=50, folio="ORD-2026-0050")
        detalle = SimpleNamespace(id=500)

        # Caso 1: 100% cubierto por camioneta -> 0 movimientos nuevos en bodega y stock_actual intacto
        prod1 = SimpleNamespace(id=1, nombre="Cable UTP", stock_actual=Decimal("100"), es_serializable=False)
        st1 = SimpleNamespace(producto_id=1, cantidad=Decimal("20"))
        db1 = AsyncMock()
        db1.add = MagicMock()
        db1.execute = AsyncMock(return_value=_scalar_one_or_none_result(prod1))

        await orden_service._descontar_material_orden(
            db=db1,
            orden=orden,
            detalle=detalle,
            cliente_id=1,
            producto_id=1,
            cantidad=Decimal("15"),
            numero_serie=None,
            mac_address=None,
            usuario_id=1,
            vales_activos=[],
            stock_tecnico_map={1: st1},
            origen_material="camioneta",
        )
        assert st1.cantidad == Decimal("5")
        assert prod1.stock_actual == Decimal("100")
        movs1 = [c.args[0] for c in db1.add.call_args_list if isinstance(c.args[0], MovimientoInventario)]
        assert len(movs1) == 0

        # Caso 2: Mixto ("auto"): 4 en camioneta + 11 de bodega (=15) -> solo 11 en Kardex de bodega
        prod2 = SimpleNamespace(id=1, nombre="Cable UTP", stock_actual=Decimal("100"), es_serializable=False)
        st2 = SimpleNamespace(producto_id=1, cantidad=Decimal("4"))
        db2 = AsyncMock()
        db2.add = MagicMock()
        db2.execute = AsyncMock(return_value=_scalar_one_or_none_result(prod2))

        await orden_service._descontar_material_orden(
            db=db2,
            orden=orden,
            detalle=detalle,
            cliente_id=1,
            producto_id=1,
            cantidad=Decimal("15"),
            numero_serie=None,
            mac_address=None,
            usuario_id=1,
            vales_activos=[],
            stock_tecnico_map={1: st2},
            origen_material="auto",
        )
        assert st2.cantidad == Decimal("0")
        assert prod2.stock_actual == Decimal("89")
        movs2 = [c.args[0] for c in db2.add.call_args_list if isinstance(c.args[0], MovimientoInventario)]
        assert len(movs2) == 1
        assert movs2[0].tipo == TipoMovEnum.salida_instalacion
        assert movs2[0].cantidad == Decimal("11")

    @pytest.mark.asyncio
    async def test_e_whatsapp_deduplica_message_id_concurrente(self, monkeypatch):
        whatsapp_agente_service.limpiar_sesiones_wa()
        try:
            monkeypatch.setattr(whatsapp_agente_service, "es_numero_admin_whatsapp", lambda _: True)
            monkeypatch.setattr(
                whatsapp_agente_service,
                "_obtener_admin_por_defecto",
                AsyncMock(return_value=SimpleNamespace(id=1, nombre_usuario="admin")),
            )
            agente_mock = AsyncMock(
                return_value={"respuesta": "Resumen operativo OK", "intencion": "consulta"}
            )
            monkeypatch.setattr(agente_service, "procesar_mensaje_agente", agente_mock)

            mock_db = AsyncMock()
            r1, r2 = await asyncio.gather(
                whatsapp_agente_service.procesar_mensaje_whatsapp_entrante(
                    db=mock_db,
                    remitente="5219531281949",
                    mensaje="cuantos clientes hay",
                    message_id="wamid.dedup.999",
                ),
                whatsapp_agente_service.procesar_mensaje_whatsapp_entrante(
                    db=mock_db,
                    remitente="5219531281949",
                    mensaje="cuantos clientes hay",
                    message_id="wamid.dedup.999",
                ),
            )

            assert agente_mock.await_count == 1
            duplicados = [r for r in (r1, r2) if r.get("duplicado") is True]
            procesados = [r for r in (r1, r2) if not r.get("duplicado")]
            assert len(duplicados) == 1
            assert duplicados[0]["motivo"] == "message_id_duplicado"
            assert duplicados[0]["respuesta"] is None
            assert len(procesados) == 1
            assert "Resumen operativo OK" in procesados[0]["respuesta"]
        finally:
            whatsapp_agente_service.limpiar_sesiones_wa()

    @pytest.mark.asyncio
    async def test_f_respaldos_bd_concurrentes_generan_nombres_unicos(self, tmp_path, monkeypatch):
        monkeypatch.setattr(respaldo_bd_service.settings, "BACKUPS_BD_DIR", str(tmp_path), raising=False)
        monkeypatch.setattr(
            respaldo_bd_service,
            "obtener_configuracion_respaldos_bd",
            lambda: {"comprimir": True, "retencion_dias": 30, "drive_habilitado": False},
        )
        monkeypatch.setattr(
            respaldo_bd_service,
            "parsear_database_url",
            lambda: {"host": "127.0.0.1", "port": 5432, "user": "u", "password": "p", "database": "tecno_service"},
        )
        monkeypatch.setattr(respaldo_bd_service, "aplicar_retencion_bd_local", AsyncMock(return_value=0))

        class _FixedDateTime:
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 11, 20, 12, 0, 0, tzinfo=tz)

        monkeypatch.setattr(respaldo_bd_service, "datetime", _FixedDateTime)

        def _fake_dump(params_db, ruta_destino, comprimir=True):
            os.makedirs(os.path.dirname(ruta_destino), exist_ok=True)
            with open(ruta_destino, "wb") as f:
                f.write(b"dummy-sql-gz")
            return {
                "metodo": "pg_dump",
                "archivo": os.path.basename(ruta_destino),
                "ruta": ruta_destino,
                "tamano_bytes": 12,
                "sha256": "abc123",
            }

        monkeypatch.setattr(respaldo_bd_service, "_generar_dump_sync", _fake_dump)

        def _make_db():
            db = AsyncMock()
            db.add = MagicMock()
            db.flush = AsyncMock()
            db.refresh = AsyncMock()
            return db

        res1, res2 = await asyncio.gather(
            respaldo_bd_service.ejecutar_respaldo_bd(db=_make_db()),
            respaldo_bd_service.ejecutar_respaldo_bd(db=_make_db()),
        )

        arch1 = res1["respaldo"].archivo
        arch2 = res2["respaldo"].archivo
        assert arch1 != arch2
        assert arch1.endswith(".sql.gz") and arch2.endswith(".sql.gz")
        assert os.path.isfile(tmp_path / arch1)
        assert os.path.isfile(tmp_path / arch2)


class TestFase2Escalabilidad:
    @pytest.mark.asyncio
    async def test_g_catalogos_rollover_multi_subred_24(self):
        # Todas las IPs 192.168.30.10..253 ocupadas para sector_id=1 -> debe brincar a 192.168.31.10
        ips_saturadas = [(f"192.168.30.{h}", 1) for h in range(10, 254)]
        mock_db = AsyncMock()
        mock_db.execute = AsyncMock(
            side_effect=[
                _scalars_all_result([]),  # tipos_cliente
                _scalars_all_result([]),  # sectores
                _scalars_all_result([]),  # planes
                _rows_all_result(ips_saturadas),  # IPs usadas
                _scalars_all_result([]),  # tipos_precio
            ]
        )

        user = SimpleNamespace(id=1, rol_id=1)
        res = await clientes_router.obtener_catalogos_cliente(
            current_user=user, sector_id=1, db=mock_db
        )
        assert res["siguiente_ip"] == "192.168.31.10"

    def test_h_suspender_lote_en_red_usa_una_sola_sesion_mikrotik(self, monkeypatch):
        class _FakeQuery:
            def __init__(self, rows):
                self._rows = rows

            def where(self, *exprs):
                return self

            def __iter__(self):
                return iter(self._rows)

        class _FakeAddressListPath:
            def __init__(self):
                self.added = []
                self.initial = [{"list": "morosos", "address": "10.0.0.10", ".id": "*1"}]

            def select(self, *keys):
                return _FakeQuery(self.initial)

            def add(self, **kwargs):
                self.added.append(kwargs)

        fake_path = _FakeAddressListPath()

        class _FakeConn:
            def __init__(self):
                self.close_calls = 0

            def path(self, *args):
                assert args == ("ip", "firewall", "address-list")
                return fake_path

            def close(self):
                self.close_calls += 1

        fake_conn = _FakeConn()
        get_conn_mock = MagicMock(return_value=fake_conn)
        monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", get_conn_mock)

        router = mikrotik_service.RouterConexionDTO(
            id=1, nombre="Core", host="127.0.0.1", puerto=8728,
            usuario="admin", password="pw", interface_lan="ether2", lista_morosos="morosos"
        )
        res = mikrotik_service.suspender_lote_en_red(
            [("10.0.0.10", "mora 10"), ("10.0.0.11", "mora 11"), ("10.0.0.12", "mora 12")],
            router=router,
        )

        assert get_conn_mock.call_count == 1
        assert fake_conn.close_calls == 1
        assert res == {"suspendidos": 2, "ya_suspendidos": 1, "errores": 0}
        assert [row["address"] for row in fake_path.added] == ["10.0.0.11", "10.0.0.12"]

    @pytest.mark.asyncio
    async def test_i_escanear_salud_sector_topa_20_pings_y_escala_proporcional(self, monkeypatch):
        sector = SimpleNamespace(
            id=3, nombre="Torre Sur", ubicacion="Cerro", ip_antena="10.0.1.254", umbral_caida_pct=70
        )
        ips_muestra = [f"10.0.1.{i}" for i in range(10, 30)]  # 20 IPs exactas

        mock_db = AsyncMock()
        mock_db.execute = AsyncMock(
            side_effect=[
                _scalar_result(100),  # total_clientes = 100
                _scalars_all_result(ips_muestra),  # muestra top 20
                _scalars_first_result(None),  # sin incidente previo
            ]
        )

        async def _fake_ping(ip: str, timeout: float = 1.0):
            if ip == "10.0.1.254":
                return {"ip": ip, "en_linea": True, "latencia_ms": 2.0}
            octeto = int(ip.split(".")[-1])
            return {
                "ip": ip,
                "en_linea": octeto < 20,  # 10 online (.10..19) y 10 offline (.20..29)
                "latencia_ms": 5.0 if octeto < 20 else None,
            }

        ping_mock = AsyncMock(side_effect=_fake_ping)
        monkeypatch.setattr(monitor_service, "ping_ip_async", ping_mock)

        res = await monitor_service.escanear_salud_sector(sector, mock_db)

        assert ping_mock.await_count == 21  # 1 antena + max 20 clientes
        assert res["total_clientes"] == 100
        assert res["clientes_online"] == 50
        assert res["clientes_offline"] == 50
        assert res["porcentaje_online"] == 50.0
        assert res["estado_noc"] == "degradado"
