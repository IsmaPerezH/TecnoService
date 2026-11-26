from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from app.routers.routers_mikrotik import (
    consultar_topologia_red,
    consultar_sector_en_vivo,
    escanear_vecinos_router,
)


@pytest.mark.asyncio
async def test_topologia_red_estructura_multi_router():
    mock_router_1 = SimpleNamespace(
        id=1,
        nombre="Core-MikroTik",
        host="192.168.10.1",
        puerto=8728,
        usuario="admin",
        modelo_hardware="hAP lite",
        ubicacion="Torre Central",
        descripcion="Router principal",
        activo=True,
    )
    mock_router_2 = SimpleNamespace(
        id=2,
        nombre="Nodo-Sur",
        host="192.168.20.1",
        puerto=8728,
        usuario="admin",
        modelo_hardware="RB750Gr3",
        ubicacion="Torre Sur",
        descripcion="Router secundario",
        activo=True,
    )

    mock_cliente = SimpleNamespace(
        id=10,
        nombre_completo="Juan Perez",
        ip_asignada="192.168.30.10",
        estado="activo",
        plan=SimpleNamespace(nombre="Plan Basico 10M"),
    )

    mock_sector_1 = SimpleNamespace(
        id=1,
        nombre="Sector Norte 5G",
        tipo_antena="emisor",
        ip_antena="192.168.25.100",
        mac="00:11:22:33:44:55",
        ssid="TSEE-Norte",
        canal="20MHz",
        frecuencia="5745MHz",
        ubicacion="Torre 1",
        activo=True,
        router_id=1,
        clientes=[mock_cliente],
    )
    mock_sector_2 = SimpleNamespace(
        id=2,
        nombre="Sector Sur 5G",
        tipo_antena="emisor",
        ip_antena="192.168.25.101",
        mac="00:11:22:33:44:66",
        ssid="TSEE-Sur",
        canal="20MHz",
        frecuencia="5805MHz",
        ubicacion="Torre 2",
        activo=True,
        router_id=2,
        clientes=[],
    )

    mock_db = AsyncMock()
    mock_res_r = MagicMock()
    mock_res_r.scalars.return_value.all.return_value = [mock_router_1, mock_router_2]

    mock_res_s = MagicMock()
    mock_res_s.scalars.return_value.all.return_value = [mock_sector_1, mock_sector_2]

    mock_db.execute.side_effect = [mock_res_r, mock_res_s]

    user = SimpleNamespace(id=1, rol_id=1, nombre="Admin Test")
    res = await consultar_topologia_red(current_user=user, db=mock_db, escanear_ping=False)

    assert res["resumen"]["total_routers"] == 2
    assert res["resumen"]["total_sectores"] == 2
    assert res["resumen"]["total_clientes"] == 1
    assert len(res["routers"]) == 2
    assert res["routers"][0]["sectores"][0]["nombre"] == "Sector Norte 5G"
    assert res["routers"][1]["sectores"][0]["nombre"] == "Sector Sur 5G"


@pytest.mark.asyncio
async def test_escanear_vecinos_router_mndp():
    mock_router = SimpleNamespace(
        id=1,
        nombre="Core-MikroTik",
        host="192.168.10.1",
        puerto=8728,
        usuario="admin",
        activo=True,
    )
    mock_sector = SimpleNamespace(
        id=1,
        nombre="AP-Existente",
        ip_antena="192.168.10.50",
        mac="AA:BB:CC:DD:EE:FF",
    )

    mock_db = AsyncMock()
    mock_db.get.return_value = mock_router

    res_routers = MagicMock()
    res_routers.scalars.return_value.all.return_value = [mock_router]
    res_sectores = MagicMock()
    res_sectores.scalars.return_value.all.return_value = [mock_sector]
    mock_db.execute.side_effect = [res_routers, res_sectores]

    vecinos_simulados = [
        {
            "identity": "AP-Existente",
            "ip": "192.168.10.50",
            "mac": "AA:BB:CC:DD:EE:FF",
            "interfaz": "ether2",
            "plataforma": "UBNT",
            "modelo": "LiteAP AC",
            "version": "8.7.1",
            "tipo_sugerido": "sector",
            "es_mikrotik": False,
        },
        {
            "identity": "Torre-Norte-RB",
            "ip": "192.168.10.99",
            "mac": "11:22:33:44:55:66",
            "interfaz": "ether3",
            "plataforma": "MikroTik",
            "modelo": "RB750Gr3",
            "version": "7.14",
            "tipo_sugerido": "router",
            "es_mikrotik": True,
        },
    ]

    user = SimpleNamespace(id=1, rol_id=1, nombre="Admin Test")
    with patch(
        "app.routers.routers_mikrotik.obtener_router_por_id",
        new=AsyncMock(return_value=mock_router),
    ), patch(
        "app.routers.routers_mikrotik.mikrotik_service.escanear_vecinos_en_router",
        return_value=vecinos_simulados,
    ):
        res = await escanear_vecinos_router(router_id=1, current_admin=user, db=mock_db)

    assert res["total"] == 2
    assert res["vecinos"][0]["ya_registrado"] is True
    assert res["vecinos"][0]["registrado_como"] == "sector"
    assert res["vecinos"][1]["ya_registrado"] is False
    assert res["vecinos"][1]["es_mikrotik"] is True


@pytest.mark.asyncio
async def test_consultar_sector_en_vivo_excluye_cancelados():
    clientes = [
        SimpleNamespace(
            id=1,
            nombre_completo="Cliente Activo",
            ip_asignada="192.168.10.5",
            antena_mac=None,
            estado="activo",
            plan=SimpleNamespace(nombre="10M"),
        ),
        SimpleNamespace(
            id=2,
            nombre_completo="Cliente Cancelado",
            ip_asignada="192.168.10.6",
            antena_mac=None,
            estado="cancelado",
            plan=SimpleNamespace(nombre="10M"),
        ),
    ]
    sec = SimpleNamespace(
        id=1,
        nombre="Sector Prueba",
        ip_antena=None,
        activo=True,
        router_id=None,
        clientes=clientes,
    )

    mock_db = AsyncMock()
    res_sec = MagicMock()
    res_sec.scalar_one_or_none.return_value = sec
    mock_db.execute.return_value = res_sec

    user = SimpleNamespace(id=1, rol_id=1, nombre="Admin Test")
    with patch(
        "app.routers.routers_mikrotik.ping_ip_async",
        new=AsyncMock(return_value={"en_linea": True, "latencia_ms": 2.5}),
    ):
        res = await consultar_sector_en_vivo(sector_id=1, current_user=user, db=mock_db)

    assert res["total_clientes"] == 1
    assert res["clientes_online"] == 1
    assert res["clientes"][0]["nombre"] == "Cliente Activo"
