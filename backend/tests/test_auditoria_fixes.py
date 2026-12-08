"""Pruebas unitarias para los fixes de cobranza, clientes sin mes gratis y liquidación de vales."""

from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.core.dependencies import RolIdEnum
from app.models.clientes import EstadoClienteEnum, MetodoPagoEnum
from app.models.inventario import EstadoValeEnum
from app.models.usuarios import LogAuditoria
from app.routers import clientes as clientes_router
from app.routers import inventario as inventario_router
from app.schemas.clientes import ClienteCreate, ClienteUpdate
from app.schemas.inventario import DetalleValeLiquidarItem, ValeLiquidarRequest
from app.services import pago_service
from app.services.facturacion import fin_mes_gratis


class _FakeResult:
    def __init__(self, value=None):
        self._value = value

    def scalar_one_or_none(self):
        return self._value

    def scalar_one(self):
        return self._value

    def scalar(self):
        return self._value

    def first(self):
        return self._value


class _FakeDB:
    def __init__(self, execute_results=None, get_map=None):
        self._execute_results = list(execute_results or [])
        self._get_map = dict(get_map or {})
        self.added = []
        self.committed = False

    async def execute(self, *args, **kwargs):
        if not self._execute_results:
            return _FakeResult(None)
        return _FakeResult(self._execute_results.pop(0))

    async def get(self, model, key):
        return self._get_map.get((model, key))

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        pass

    async def refresh(self, obj):
        pass

    async def commit(self):
        self.committed = True

    async def rollback(self):
        pass


def _cliente_mensual(
    *,
    cliente_id=10,
    estado=EstadoClienteEnum.activo,
    precio=Decimal("350.00"),
    fecha_vencimiento=date(2026, 5, 10),
    dia_ancla=15,
):
    return SimpleNamespace(
        id=cliente_id,
        estado=estado,
        plan_id=1,
        precio_contratado=precio,
        modalidad_cobro="mensual",
        dias_semana=None,
        dia_ancla=dia_ancla,
        dia_pago=min(dia_ancla, 28) if dia_ancla else None,
        fecha_instalacion=date(2026, 1, 15),
        fecha_vencimiento=fecha_vencimiento,
        ultimo_pago_fecha=None,
        fuera_de_horario=False,
        clasificacion_cliente=None,
        nombre_completo="Juan Perez",
        telefono=None,
    )


@pytest.mark.asyncio
async def test_pago_mensual_rechaza_monto_distinto_para_cobranza():
    cliente = _cliente_mensual()
    plan = SimpleNamespace(id=1, nombre="Basico", precio=Decimal("350.00"))
    db = _FakeDB(
        execute_results=[cliente, None],
        get_map={(pago_service.Plan, 1): plan},
    )
    cajero = SimpleNamespace(id=2, rol_id=RolIdEnum.COBRANZA_VENTAS, nombre_usuario="caja1")

    with pytest.raises(HTTPException) as exc:
        await pago_service.registrar_pago_transaccional(
            db=db,
            cliente_id=10,
            monto=Decimal("1.00"),
            metodo_pago=MetodoPagoEnum.efectivo,
            referencia_bancaria=None,
            notas=None,
            registrado_por_usuario=cajero,
            meses=12,
            ejecutar_mikrotik=False,
        )

    assert exc.value.status_code == 400
    assert "4200.00" in exc.value.detail


@pytest.mark.asyncio
async def test_pago_mensual_permite_monto_personalizado_a_admin(monkeypatch):
    cliente = _cliente_mensual(fecha_vencimiento=date(2026, 5, 14))
    plan = SimpleNamespace(id=1, nombre="Basico", precio=Decimal("350.00"))
    db = _FakeDB(
        execute_results=[cliente, None, None, None],
        get_map={(pago_service.Plan, 1): plan},
    )
    admin = SimpleNamespace(id=1, rol_id=RolIdEnum.ADMINISTRADOR, nombre_usuario="admin")

    monkeypatch.setattr(pago_service, "date", SimpleNamespace(today=lambda: date(2026, 5, 15)))
    monkeypatch.setattr(pago_service, "generar_folio_pago", AsyncMock(return_value="REC-2026-00001"))
    monkeypatch.setattr(pago_service, "establecer_contexto_historial_cliente", AsyncMock())

    pago = await pago_service.registrar_pago_transaccional(
        db=db,
        cliente_id=10,
        monto=Decimal("200.00"),
        metodo_pago=MetodoPagoEnum.efectivo,
        referencia_bancaria=None,
        notas="Descuento autorizado",
        registrado_por_usuario=admin,
        meses=1,
        ejecutar_mikrotik=False,
    )

    assert pago.monto == Decimal("200.00")
    assert pago.periodo_inicio == date(2026, 5, 15)
    assert pago.periodo_fin == date(2026, 6, 14)


@pytest.mark.asyncio
async def test_pago_suspendido_fuera_de_gracia_reancla_a_mes_completo(monkeypatch):
    cliente = _cliente_mensual(
        estado=EstadoClienteEnum.suspendido,
        fecha_vencimiento=date(2026, 4, 14),
        dia_ancla=15,
    )
    plan = SimpleNamespace(id=1, nombre="Basico", precio=Decimal("350.00"))
    db = _FakeDB(
        execute_results=[cliente, None, None, None],
        get_map={(pago_service.Plan, 1): plan},
    )
    cajero = SimpleNamespace(id=2, rol_id=RolIdEnum.COBRANZA_VENTAS, nombre_usuario="caja1")

    # Antes del fix: pagar el 14 de mayo con dia_ancla=15 daba solo 1 día (2026-05-14 al 2026-05-14).
    monkeypatch.setattr(pago_service, "date", SimpleNamespace(today=lambda: date(2026, 5, 14)))
    monkeypatch.setattr(pago_service, "generar_folio_pago", AsyncMock(return_value="REC-2026-00002"))
    monkeypatch.setattr(pago_service, "establecer_contexto_historial_cliente", AsyncMock())

    pago = await pago_service.registrar_pago_transaccional(
        db=db,
        cliente_id=10,
        monto=Decimal("350.00"),
        metodo_pago=MetodoPagoEnum.efectivo,
        referencia_bancaria=None,
        notas=None,
        registrado_por_usuario=cajero,
        meses=1,
        ejecutar_mikrotik=False,
    )

    assert pago.periodo_inicio == date(2026, 5, 14)
    assert pago.periodo_fin == date(2026, 6, 13)
    assert cliente.dia_ancla == 14
    assert cliente.fecha_vencimiento == date(2026, 6, 13)


@pytest.mark.asyncio
async def test_crear_cliente_sin_mes_gratis_no_regala_mes(monkeypatch):
    hoy = date(2026, 5, 10)
    tipo = SimpleNamespace(id=1, codigo="inter01", nombre="Residencial", campos_requeridos=[])
    plan = SimpleNamespace(id=1, nombre="Basico", precio=Decimal("350.00"), activo=True)
    capturado = {}

    class _FakeCliente:
        def __init__(self, **kwargs):
            capturado.update(kwargs)
            self.__dict__.update(kwargs)
            self.id = 99
            self.estado = kwargs.get("estado", EstadoClienteEnum.activo)
            self.ip_asignada = None
            self.pppoe_usuario = None
            self.nombre_completo = "Maria Lopez"

    db = _FakeDB(
        execute_results=[None, SimpleNamespace(id=99)],
        get_map={
            (clientes_router.TipoCliente, 1): tipo,
            (clientes_router.Plan, 1): plan,
        },
    )
    admin = SimpleNamespace(id=1, rol_id=RolIdEnum.ADMINISTRADOR, nombre_usuario="admin")

    monkeypatch.setattr(clientes_router, "date", SimpleNamespace(today=lambda: hoy))
    monkeypatch.setattr(clientes_router, "Cliente", _FakeCliente)
    monkeypatch.setattr(clientes_router, "_validar_integridad_cliente", AsyncMock())
    monkeypatch.setattr(clientes_router, "establecer_contexto_historial_cliente", AsyncMock())
    monkeypatch.setattr(clientes_router, "_sincronizar_servicio_cliente", AsyncMock())
    monkeypatch.setattr(clientes_router, "suspender_cliente_mikrotik", AsyncMock())
    monkeypatch.setattr(clientes_router, "_serializar_cliente", lambda c, *a, **k: c)

    payload = ClienteCreate(
        nombre_completo="Maria Lopez",
        telefono="9531234567",
        direccion="Calle Centro 1",
        tipo_cliente_id=1,
        plan_id=1,
        mes_gratis=False,
    )

    await clientes_router.crear_cliente(payload, admin, db)

    assert capturado["mes_gratis"] is False
    assert capturado["periodo_gratis_fin"] is None
    assert capturado["fecha_vencimiento"] == hoy - timedelta(days=1)
    assert capturado["fecha_vencimiento"] != fin_mes_gratis(hoy)


@pytest.mark.asyncio
async def test_actualizar_cliente_quitar_mes_gratis_recalcula_vencimiento(monkeypatch):
    fi = date(2026, 5, 10)
    cliente = SimpleNamespace(
        id=10,
        estado=EstadoClienteEnum.activo,
        plan_id=1,
        precio_contratado=Decimal("350.00"),
        modalidad_cobro="mensual",
        fecha_instalacion=fi,
        dia_ancla=10,
        dia_pago=10,
        dias_semana=None,
        mes_gratis=True,
        periodo_gratis_fin=fin_mes_gratis(fi),
        fecha_vencimiento=fin_mes_gratis(fi),
        fuera_de_horario=False,
        ip_asignada=None,
        pppoe_usuario=None,
        latitud=None,
        longitud=None,
        titular=SimpleNamespace(nombre_completo="Ana", telefono="9531234567"),
    )
    db = _FakeDB(
        execute_results=[0],
        get_map={(clientes_router.Cliente, 10): cliente},
    )
    admin = SimpleNamespace(id=1, rol_id=RolIdEnum.ADMINISTRADOR, nombre_usuario="admin")

    monkeypatch.setattr(clientes_router, "establecer_contexto_historial_cliente", AsyncMock())
    monkeypatch.setattr(clientes_router, "_validar_integridad_cliente", AsyncMock())
    monkeypatch.setattr(clientes_router, "_sincronizar_servicio_cliente", AsyncMock())
    monkeypatch.setattr(clientes_router, "_reactivar_cliente_mikrotik", AsyncMock())
    monkeypatch.setattr(clientes_router, "_serializar_cliente", lambda c, *a, **k: c)

    await clientes_router.actualizar_cliente(10, ClienteUpdate(mes_gratis=False), admin, db)

    assert cliente.mes_gratis is False
    assert cliente.periodo_gratis_fin is None
    assert cliente.fecha_vencimiento == fi - timedelta(days=1)


def _vale_pendiente(detalles):
    return SimpleNamespace(
        id=7,
        folio="VAL-2026-00007",
        estado=EstadoValeEnum.pendiente,
        fecha_liquidacion=None,
        notas_liquidacion=None,
        detalles=detalles,
    )


@pytest.mark.asyncio
async def test_liquidar_vale_rechaza_detalle_duplicado():
    det = SimpleNamespace(id=5, producto_id=1, cantidad_entregada=Decimal("10"), cantidad_utilizada=Decimal("0"), cantidad_devuelta=Decimal("0"))
    vale = _vale_pendiente([det])
    db = _FakeDB(execute_results=[vale])
    admin = SimpleNamespace(id=1, rol_id=RolIdEnum.ADMINISTRADOR, nombre_usuario="admin")

    payload = ValeLiquidarRequest(detalles=[
        DetalleValeLiquidarItem(detalle_id=5, cantidad_utilizada=Decimal("0"), cantidad_devuelta=Decimal("10")),
        DetalleValeLiquidarItem(detalle_id=5, cantidad_utilizada=Decimal("0"), cantidad_devuelta=Decimal("10")),
    ])

    with pytest.raises(HTTPException) as exc:
        await inventario_router.liquidar_vale_salida(7, payload, admin, db)

    assert exc.value.status_code == 400
    assert "duplicado" in exc.value.detail.lower()


@pytest.mark.asyncio
async def test_liquidar_vale_rechaza_bajar_cantidad_ya_instalada():
    det = SimpleNamespace(id=5, producto_id=1, cantidad_entregada=Decimal("10"), cantidad_utilizada=Decimal("8"), cantidad_devuelta=Decimal("0"))
    vale = _vale_pendiente([det])
    db = _FakeDB(execute_results=[vale])
    admin = SimpleNamespace(id=1, rol_id=RolIdEnum.ADMINISTRADOR, nombre_usuario="admin")

    payload = ValeLiquidarRequest(detalles=[
        DetalleValeLiquidarItem(detalle_id=5, cantidad_utilizada=Decimal("0"), cantidad_devuelta=Decimal("10")),
    ])

    with pytest.raises(HTTPException) as exc:
        await inventario_router.liquidar_vale_salida(7, payload, admin, db)

    assert exc.value.status_code == 400
    assert "ya instalado" in exc.value.detail.lower()


@pytest.mark.asyncio
async def test_liquidar_vale_rechaza_articulos_omitidos():
    d1 = SimpleNamespace(id=5, producto_id=1, cantidad_entregada=Decimal("5"), cantidad_utilizada=Decimal("0"), cantidad_devuelta=Decimal("0"))
    d2 = SimpleNamespace(id=6, producto_id=2, cantidad_entregada=Decimal("3"), cantidad_utilizada=Decimal("0"), cantidad_devuelta=Decimal("0"))
    vale = _vale_pendiente([d1, d2])
    db = _FakeDB(execute_results=[vale])
    admin = SimpleNamespace(id=1, rol_id=RolIdEnum.ADMINISTRADOR, nombre_usuario="admin")

    payload = ValeLiquidarRequest(detalles=[
        DetalleValeLiquidarItem(detalle_id=5, cantidad_utilizada=Decimal("5"), cantidad_devuelta=Decimal("0")),
    ])

    with pytest.raises(HTTPException) as exc:
        await inventario_router.liquidar_vale_salida(7, payload, admin, db)

    assert exc.value.status_code == 400
    assert "todos los artículos" in exc.value.detail.lower()


@pytest.mark.asyncio
async def test_liquidar_vale_registra_faltante_en_auditoria(monkeypatch):
    det = SimpleNamespace(id=5, producto_id=1, cantidad_entregada=Decimal("10"), cantidad_utilizada=Decimal("6"), cantidad_devuelta=Decimal("0"))
    vale = _vale_pendiente([det])
    db = _FakeDB(execute_results=[vale, vale])
    admin = SimpleNamespace(id=1, rol_id=RolIdEnum.ADMINISTRADOR, nombre_usuario="admin")

    mov_mock = AsyncMock()
    monkeypatch.setattr(inventario_router, "registrar_movimiento_almacen", mov_mock)
    monkeypatch.setattr(inventario_router, "_mapear_vale_read", lambda v: v)

    payload = ValeLiquidarRequest(
        detalles=[
            DetalleValeLiquidarItem(detalle_id=5, cantidad_utilizada=Decimal("6"), cantidad_devuelta=Decimal("3")),
        ],
        notas_liquidacion="1 conector dañado en campo",
    )

    await inventario_router.liquidar_vale_salida(7, payload, admin, db)

    assert mov_mock.await_count == 1
    assert mov_mock.await_args.kwargs["cantidad"] == Decimal("3")
    logs = [obj for obj in db.added if isinstance(obj, LogAuditoria)]
    assert len(logs) == 1
    assert logs[0].accion == "LIQUIDAR_VALE_CON_FALTANTE"
    assert logs[0].datos_nuevos["faltantes"][0]["cantidad_faltante"] == 1.0


def test_escanear_clientes_en_router_oculta_passwords_y_filtra_vpn(monkeypatch):
    from app.services import mikrotik_service

    class _FakeApi:
        def path(self, *parts):
            if parts == ("queue", "simple"):
                return []
            if parts == ("ppp", "secret"):
                return [
                    {".id": "*1", "name": "cliente_fibra", "password": "secreto_pppoe", "service": "pppoe"},
                    {".id": "*2", "name": "vpn_admin", "password": "secreto_vpn", "service": "l2tp"},
                    {".id": "*3", "name": "cliente_any", "password": "", "service": "any"},
                ]
            if parts == ("ip", "firewall", "address-list"):
                return []
            if parts in (("ip", "firewall", "mangle"), ("queue", "tree")):
                return []
            return []

        def close(self):
            pass

    monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda *a, **k: _FakeApi())

    res = mikrotik_service.escanear_clientes_en_router(SimpleNamespace(id=1))
    secrets = res["secrets"]
    assert [s["usuario"] for s in secrets] == ["cliente_fibra", "cliente_any"]
    assert all("password" not in s for s in secrets)
    assert secrets[0]["tiene_password"] is True
    assert secrets[1]["tiene_password"] is False


@pytest.mark.asyncio
async def test_importar_clientes_crea_titular_deduplica_y_obtiene_password(monkeypatch):
    from app.routers import routers_mikrotik as rm_router
    from app.models.clientes import Titular

    router_obj = SimpleNamespace(id=1, nombre="Core-1", modo_control="simple_queue")
    sector_obj = SimpleNamespace(id=4, nombre="Sector Core-1")
    tipo_obj = SimpleNamespace(id=1, codigo="inter01")
    db = _FakeDB(
        execute_results=[tipo_obj, None, sector_obj, None, sector_obj],
        get_map={(rm_router.Router, 1): router_obj},
    )
    admin = SimpleNamespace(id=1, rol_id=RolIdEnum.ADMINISTRADOR, nombre_usuario="admin")

    seq = {"id": 100}

    async def _flush_con_id():
        for obj in db.added:
            if isinstance(obj, Titular) and getattr(obj, "id", None) is None:
                seq["id"] += 1
                obj.id = seq["id"]

    db.flush = _flush_con_id

    monkeypatch.setattr(
        rm_router.mikrotik_service,
        "obtener_passwords_pppoe_router",
        lambda router_cfg, usuarios: {"pppoe_ana": "clave_real_123"} if "pppoe_ana" in usuarios else {},
    )

    payload = rm_router.ImportarClientesRequest(
        elementos=[
            rm_router.ImportarClienteItem(tipo="simple_queue", nombre="Juan Uno", ip="192.168.10.20"),
            rm_router.ImportarClienteItem(tipo="address_list", nombre="Juan Duplicado", ip="192.168.10.20"),
            rm_router.ImportarClienteItem(tipo="pppoe", nombre="Ana Fibra", usuario="pppoe_ana", password=None),
        ]
    )

    res = await rm_router.importar_clientes_desde_router(1, payload, admin, db)

    assert res["importados"] == 2
    assert res["ignorados"] == 1
    titulares = [obj for obj in db.added if isinstance(obj, Titular)]
    clientes = [obj for obj in db.added if isinstance(obj, rm_router.Cliente)]
    assert len(titulares) == 2
    assert len(clientes) == 2
    assert all(c.titular_id is not None and c.titular is not None for c in clientes)
    cliente_pppoe = next(c for c in clientes if c.pppoe_usuario == "pppoe_ana")
    assert cliente_pppoe.pppoe_password == "clave_real_123"


@pytest.mark.asyncio
@pytest.mark.parametrize("nuevo_estado", [EstadoClienteEnum.suspendido, EstadoClienteEnum.cancelado])
async def test_actualizar_cliente_suspende_mikrotik_al_suspender_o_cancelar(monkeypatch, nuevo_estado):
    cliente = SimpleNamespace(
        id=10,
        estado=EstadoClienteEnum.activo,
        plan_id=1,
        precio_contratado=Decimal("350.00"),
        modalidad_cobro="mensual",
        fecha_instalacion=date(2026, 5, 10),
        dia_ancla=10,
        dia_pago=10,
        dias_semana=None,
        mes_gratis=False,
        periodo_gratis_fin=None,
        fecha_vencimiento=date(2026, 6, 9),
        fuera_de_horario=False,
        ip_asignada="192.168.10.50",
        pppoe_usuario=None,
        latitud=None,
        longitud=None,
        nombre_completo="Carlos Ruiz",
        titular=SimpleNamespace(nombre_completo="Carlos Ruiz", telefono="9531234567"),
    )
    db = _FakeDB(get_map={(clientes_router.Cliente, 10): cliente})
    admin = SimpleNamespace(id=1, rol_id=RolIdEnum.ADMINISTRADOR, nombre_usuario="admin")
    suspender_mock = AsyncMock()

    monkeypatch.setattr(clientes_router, "establecer_contexto_historial_cliente", AsyncMock())
    monkeypatch.setattr(clientes_router, "_validar_integridad_cliente", AsyncMock())
    monkeypatch.setattr(clientes_router, "_sincronizar_servicio_cliente", AsyncMock())
    monkeypatch.setattr(clientes_router, "suspender_cliente_mikrotik", suspender_mock)
    monkeypatch.setattr(clientes_router, "_serializar_cliente", lambda c, *a, **k: c)

    await clientes_router.actualizar_cliente(10, ClienteUpdate(estado=nuevo_estado), admin, db)

    assert suspender_mock.await_count == 1
    assert nuevo_estado.value in suspender_mock.await_args.kwargs["comentario"]


def test_iniciar_produccion_activa_environment_production():
    from pathlib import Path

    contenido = (Path(__file__).resolve().parents[2] / "iniciar_produccion.bat").read_text(encoding="utf-8")
    assert "ENVIRONMENT=production" in contenido
    assert "npm install" in contenido


@pytest.mark.asyncio
async def test_ventas_rechaza_tarifa_inactiva_mayoreo_y_producto_sin_precio():
    from app.routers import ventas as ventas_router
    from app.schemas.inventario import DetalleVentaCreate, VentaCreate

    cajero = SimpleNamespace(id=3, rol_id=RolIdEnum.COBRANZA_VENTAS, nombre_usuario="caja1")
    item_barato = DetalleVentaCreate(producto_id=1, cantidad=Decimal("1"), precio_unitario=Decimal("0.01"))

    # 1. Tarifa inactiva
    db_inactiva = _FakeDB(get_map={(ventas_router.TipoPrecio, 1): SimpleNamespace(id=1, activo=False)})
    with pytest.raises(HTTPException) as exc1:
        await ventas_router.crear_venta(VentaCreate(tipo_precio_id=1, detalles=[item_barato]), cajero, db_inactiva)
    assert exc1.value.status_code == 400

    # 2. Cajero intentando tarifa de mayoreo (id=2) para público general
    db_mayoreo = _FakeDB(get_map={(ventas_router.TipoPrecio, 2): SimpleNamespace(id=2, activo=True)})
    with pytest.raises(HTTPException) as exc2:
        await ventas_router.crear_venta(VentaCreate(tipo_precio_id=2, detalles=[item_barato]), cajero, db_mayoreo)
    assert exc2.value.status_code == 403

    # 3. Producto sin precio configurado vendido a $0.01 por cajero
    prod_sin_precio = SimpleNamespace(id=1, nombre="Router X", precios=[], precio_costo=Decimal("400.00"))

    class _FakeScalarsList:
        def scalars(self):
            return SimpleNamespace(all=lambda: [prod_sin_precio])

    class _FakeDBVenta(_FakeDB):
        async def execute(self, *args, **kwargs):
            return _FakeScalarsList()

    db_sin_precio = _FakeDBVenta(get_map={(ventas_router.TipoPrecio, 1): SimpleNamespace(id=1, activo=True)})
    with pytest.raises(HTTPException) as exc3:
        await ventas_router.crear_venta(VentaCreate(tipo_precio_id=1, detalles=[item_barato]), cajero, db_sin_precio)
    assert exc3.value.status_code == 400
    assert "no tiene un precio" in exc3.value.detail.lower()


@pytest.mark.asyncio
async def test_promesa_rechaza_encadenar_incumplida_y_respeta_gracia(monkeypatch):
    from datetime import datetime, timezone
    from app.models.promesas import EstadoPromesaEnum
    from app.services import promesa_service

    # 1. Rechaza encadenar nueva promesa tras una vencida sin pago posterior
    cli = SimpleNamespace(
        id=10,
        estado=EstadoClienteEnum.suspendido,
        plan_id=1,
        tipo_cliente_id=1,
        clasificacion_cliente=None,
        ultimo_pago_fecha=date(2026, 4, 1),
    )
    prom_vencida = SimpleNamespace(
        id=5,
        estado=EstadoPromesaEnum.vencida.value,
        fecha_solicitud=datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc),
    )
    db_chain = _FakeDB(execute_results=[cli, None, prom_vencida])
    with pytest.raises(HTTPException) as exc:
        await promesa_service.otorgar_promesa_pago(db_chain, 10, horas_prorroga=24)
    assert exc.value.status_code == 409

    # 2. Al vencer promesa de cliente aún dentro de DIAS_GRACIA, marca vencida sin suspender
    hoy = date(2026, 5, 12)
    cli_gracia = SimpleNamespace(
        id=11,
        estado=EstadoClienteEnum.activo,
        modalidad_cobro="mensual",
        clasificacion_cliente=None,
        fecha_vencimiento=date(2026, 5, 10),  # solo 2 días vencido (gracia = 5)
        nombre_completo="Luis",
    )
    prom_exp = SimpleNamespace(
        id=8,
        cliente_id=11,
        estado=EstadoPromesaEnum.activa.value,
        fecha_limite=datetime(2026, 5, 12, 1, 0, tzinfo=timezone.utc),
    )

    class _FakeDBProm(_FakeDB):
        async def execute(self, *args, **kwargs):
            val = self._execute_results.pop(0)
            if isinstance(val, list):
                return SimpleNamespace(all=lambda: val, scalars=lambda: SimpleNamespace(all=lambda: val))
            return _FakeResult(val)

    db_rev = _FakeDBProm(execute_results=[[(8, 11)], cli_gracia, prom_exp])
    suspender_mock = AsyncMock()
    monkeypatch.setattr(promesa_service, "date", SimpleNamespace(today=lambda: hoy))
    monkeypatch.setattr(promesa_service, "suspender_cliente_mikrotik", suspender_mock)

    res = await promesa_service.revertir_promesas_vencidas(db_rev)
    assert prom_exp.estado == EstadoPromesaEnum.vencida.value
    assert cli_gracia.estado == EstadoClienteEnum.activo
    assert res["suspendidas"] == 0
    assert suspender_mock.await_count == 0


def test_ssrf_evolution_url_y_rclone_remote_bloqueados():
    from pydantic import ValidationError
    from app.routers.agente import ConfiguracionUpdateRequest
    from app.services.respaldo_comun import limpiar_nombre_remote

    # Permite localhost configurado
    cfg_ok = ConfiguracionUpdateRequest(evolution_url="http://localhost:8080")
    assert cfg_ok.evolution_url == "http://localhost:8080"

    # Bloquea IP privada literal, IPv4-mapped metadata y host inexistente
    for url_mala in (
        "http://192.168.1.1:80",
        "http://[::ffff:169.254.169.254]/",
        "http://no-existe-jamaz-tsee.invalid",
    ):
        with pytest.raises(ValidationError):
            ConfiguracionUpdateRequest(evolution_url=url_mala)

    # Bloquea remoto rclone empezando con guion
    with pytest.raises(ValueError):
        limpiar_nombre_remote("--config")
    assert limpiar_nombre_remote("gdrive-tsee") == "gdrive-tsee"


def test_scheduler_usa_zona_horaria_mexico_y_corte_convierte_utc():
    from datetime import datetime, timezone
    from app.core.scheduler import scheduler
    from app.routers.pagos import _a_hora_mx

    assert str(scheduler.timezone) == "America/Mexico_City"
    # 01:30 UTC corresponde a las 19:30 del día anterior en Ciudad de México (UTC-6)
    dt_utc = datetime(2026, 5, 11, 1, 30, tzinfo=timezone.utc)
    assert _a_hora_mx(dt_utc).strftime("%H:%M") == "19:30"


def test_trafico_lote_no_colisiona_ip_subcadena(monkeypatch):
    from app.services import mikrotik_service

    class _FakeApi:
        def path(self, *parts):
            if parts == ("queue", "simple"):
                return [
                    {"name": "TSEE_192_168_1_100", "target": "192.168.1.100/32", "rate": "5000000/10000000", "bytes": "1/2"},
                    {"name": "TSEE_192_168_1_1", "target": "192.168.1.1/32", "rate": "1000000/2000000", "bytes": "3/4"},
                ]
            return []

        def close(self):
            pass

    monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda *a, **k: _FakeApi())
    res = mikrotik_service.obtener_trafico_lote_queues(
        targets=[{"cliente_id": 1, "ip": "192.168.1.1", "bajada_mbps": 20, "subida_mbps": 5}],
        router=SimpleNamespace(modo_control="simple_queue"),
    )
    assert res[1]["bajada_mbps"] == 2.0
    assert res[1]["subida_mbps"] == 1.0


@pytest.mark.asyncio
async def test_devolucion_permite_producto_inactivo_pero_salida_lo_rechaza():
    from app.models.inventario import TipoMovEnum
    from app.services.inventario_service import registrar_movimiento_almacen

    prod_inactivo = SimpleNamespace(
        id=5, nombre="Antena Vieja", activo=False, stock_actual=Decimal("2"), precio_costo=Decimal("500")
    )
    usuario = SimpleNamespace(id=1)

    db_dev = _FakeDB(execute_results=[prod_inactivo])
    await registrar_movimiento_almacen(db_dev, 5, TipoMovEnum.devolucion, Decimal("1"), "Cancelación", usuario)
    assert prod_inactivo.stock_actual == Decimal("3")

    db_sal = _FakeDB(execute_results=[prod_inactivo])
    with pytest.raises(HTTPException) as exc:
        await registrar_movimiento_almacen(db_sal, 5, TipoMovEnum.salida_venta, Decimal("1"), "Venta", usuario)
    assert exc.value.status_code == 400


def test_mapa_buscar_sin_doble_join_y_dia_pago_actualiza_dia_ancla():
    from sqlalchemy import select
    from app.models.clientes import Cliente, Titular

    base = select(Cliente.id, Titular.nombre_completo).join(Titular, Cliente.titular_id == Titular.id)
    consulta = clientes_router._aplicar_filtros_clientes(base, buscar="juan", titular_ya_unido=True)
    sql = str(consulta)
    assert sql.lower().count("join titulares") == 1

    c = Cliente(dia_ancla=10, modalidad_cobro="mensual")
    c.dia_pago = 20
    assert c.dia_ancla == 20
    assert c.dia_pago == 20


def test_ancla_de_fin_de_mes_no_se_recorta_al_crear_o_recalcular():
    from app.models.clientes import Cliente

    c = Cliente(dia_ancla=31, modalidad_cobro="mensual")
    assert c.dia_ancla == 31
    assert c.dia_pago == 28


def test_excel_sanitiza_formulas_e_incluye_depositos():
    import io
    from openpyxl import load_workbook
    from app.services.excel_service import generar_excel_corte

    corte = {
        "fecha": "2026-05-10",
        "fecha_desde": "2026-05-10",
        "fecha_hasta": "2026-05-10",
        "dias": 1,
        "total_operaciones": 2,
        "gran_total": 700.0,
        "totales_por_metodo": {
            "efectivo_total": 350.0,
            "spei_total": 150.0,
            "tarjeta_total": 0.0,
            "otros_total": 200.0,
        },
        "movimientos": [
            {"fecha": "2026-05-10", "hora": "10:00", "folio": "REC-1", "cliente": "=HYPERLINK(\"http://evil\")", "concepto": "+cmd", "metodo": "efectivo", "monto": 350.0},
            {"fecha": "2026-05-10", "hora": "11:00", "folio": "REC-2", "cliente": "Ana", "concepto": "Depósito", "metodo": "deposito", "monto": 350.0},
        ],
    }
    raw = generar_excel_corte(corte)
    wb = load_workbook(io.BytesIO(raw))
    ws = wb.active
    assert ws["C7"].value == 350.0  # spei_total (150) + otros_total (200)
    assert str(ws["C11"].value).startswith("'")
    assert str(ws["D11"].value).startswith("'")


def test_token_portal_se_invalida_al_cambiar_password_o_cancelar():
    from app.core.security import crear_token_portal, verificar_token_portal
    from app.routers.portal import _validar_titularidad_portal

    tok = crear_token_portal(42, "hash_viejo")
    assert verificar_token_portal(tok, expected_password_hash="hash_viejo") == 42
    assert verificar_token_portal(tok, expected_password_hash="hash_nuevo") is None

    cli_cancelado = SimpleNamespace(id=42, estado=EstadoClienteEnum.cancelado, portal_password="hash_viejo")
    with pytest.raises(HTTPException) as exc:
        _validar_titularidad_portal(cli_cancelado, tok, None)
    assert exc.value.status_code == 403


def test_whatsapp_dockerfile_no_corre_como_root():
    from pathlib import Path

    df = (Path(__file__).resolve().parents[2] / "whatsapp" / "Dockerfile").read_text(encoding="utf-8")
    assert "USER node" in df




