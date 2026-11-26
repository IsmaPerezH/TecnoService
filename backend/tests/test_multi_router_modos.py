import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

os.environ.setdefault("ENCRYPTION_KEY", Fernet.generate_key().decode())
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:x@localhost/x")
os.environ.setdefault("SECRET_KEY", "pytest_secret_key_for_unit_testing_tsee_2026")

from app.schemas.routers import RouterConexionDTO, RouterCreate, RouterUpdate  # noqa: E402
from app.schemas.clientes import ClienteCreate  # noqa: E402
from app.services import mikrotik_service, router_resolver  # noqa: E402


class FakeRouterOSPath:
    def __init__(self, store: list[dict], prefix: str):
        self._store = store
        self._prefix = prefix
        self._seq = len(store) + 1

    def __iter__(self):
        return iter(list(self._store))

    def add(self, **kwargs):
        row = {".id": f"*{self._prefix}{self._seq}", **kwargs}
        self._seq += 1
        self._store.append(row)
        return row[".id"]

    def update(self, **kwargs):
        target_id = kwargs.get(".id")
        for row in self._store:
            if row.get(".id") == target_id:
                for k, v in kwargs.items():
                    if k != ".id":
                        row[k] = v
                return
        raise KeyError(f"ID no encontrado: {target_id}")

    def remove(self, item_id):
        for i, row in enumerate(self._store):
            if row.get(".id") == item_id:
                self._store.pop(i)
                return
        raise KeyError(f"ID no encontrado: {item_id}")


class FakeRouterOSAPI:
    def __init__(self, initial: dict[tuple[str, ...], list[dict]] | None = None):
        self.tables: dict[tuple[str, ...], list[dict]] = {
            k: [dict(r) for r in v] for k, v in (initial or {}).items()
        }
        self.closed = False

    def path(self, *parts: str) -> FakeRouterOSPath:
        key = tuple(parts)
        if key not in self.tables:
            self.tables[key] = []
        return FakeRouterOSPath(self.tables[key], "_".join(parts))

    def __call__(self, cmd: str, **kwargs):
        return []

    def close(self):
        self.closed = True


def _dto(**overrides) -> RouterConexionDTO:
    base = dict(
        id=1,
        host="10.8.0.2",
        puerto=8728,
        puerto_ssh=22,
        usuario="admin",
        password="secret",
        modo_control="simple_queue",
        modo_corte="address_list",
        lista_morosos="morosos",
        queue_parent_down="Download",
        queue_parent_up="Upload",
        queue_type_down="default-small",
        queue_type_up="default-small",
        interfaz_lan=None,
        interfaz_wan=None,
        prefijo_address_list="TSEE_PLAN_",
        amarre_arp=False,
    )
    base.update(overrides)
    return RouterConexionDTO(**base)


class TestResolucionModosMultiRouter:
    def test_herencia_auto_y_override_hibrido(self):
        for modo in ("simple_queue", "pppoe", "pcq_address_list", "queue_tree_cliente", "solo_corte"):
            r = _dto(modo_control=modo)
            cli_auto = SimpleNamespace(tipo_conexion="auto", pppoe_usuario="u1")
            assert router_resolver.resolver_modo_control(cli_auto, r) == modo

        r_qt = _dto(modo_control="queue_tree_cliente")
        cli_sq = SimpleNamespace(tipo_conexion="simple_queue", pppoe_usuario=None)
        cli_ppp = SimpleNamespace(tipo_conexion="pppoe", pppoe_usuario="fibra01")
        assert router_resolver.resolver_modo_control(cli_sq, r_qt) == "simple_queue"
        assert router_resolver.resolver_modo_control(cli_ppp, r_qt) == "pppoe"

    def test_resolver_modo_corte(self):
        r_ppp_dis = _dto(modo_control="pppoe", modo_corte="pppoe_disable")
        r_ppp_al = _dto(modo_control="pppoe", modo_corte="pppoe_address_list")
        cli_ppp = SimpleNamespace(tipo_conexion="auto", pppoe_usuario="usr1")
        cli_ip = SimpleNamespace(tipo_conexion="simple_queue", pppoe_usuario=None)

        assert router_resolver.resolver_modo_corte(cli_ppp, r_ppp_dis) == "pppoe_disable"
        assert router_resolver.resolver_modo_corte(cli_ppp, r_ppp_al) == "pppoe_address_list"
        assert router_resolver.resolver_modo_corte(cli_ip, r_ppp_al) == "address_list"


class TestPCQAddressList:
    def test_configurar_pcq_crea_recursos_y_cambia_de_plan_sin_tocar_morosos(self, monkeypatch):
        fake_api = FakeRouterOSAPI({
            ("queue", "tree"): [
                {".id": "*D0", "name": "Download", "parent": "LAN", "queue": "Cake-Mj", "max-limit": "800M"},
                {".id": "*U0", "name": "Upload", "parent": "ether1", "queue": "Cake-Mj", "max-limit": "200M"},
            ],
            ("ip", "firewall", "address-list"): [
                {".id": "*M1", "list": "morosos", "address": "192.168.30.50", "comment": "Corte"},
                {".id": "*A1", "list": "Acceso_VIP", "address": "192.168.30.50", "comment": "No tocar"},
            ],
        })
        monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda r, timeout=2.0: fake_api)

        router = _dto(modo_control="pcq_address_list")

        res1 = mikrotik_service.configurar_pcq_address_list_cliente(
            nombre_cliente="Juan Pérez",
            ip="192.168.30.50",
            bajada_mbps=10,
            subida_mbps=5,
            plan_id=2,
            nombre_plan="Basico 10M",
            router=router,
            cliente_id=77,
        )
        assert res1["resultado"] == "creada"
        assert res1["address_list"] == "TSEE_PLAN_10M_5M_P2"

        # Padres existentes intactos (Cake-Mj no alterado)
        download_padres = [q for q in fake_api.tables[("queue", "tree")] if q["name"] == "Download"]
        assert len(download_padres) == 1
        assert download_padres[0]["queue"] == "Cake-Mj"

        # Tipos PCQ creados
        qt_names = {t["name"]: t for t in fake_api.tables[("queue", "type")]}
        assert qt_names["TSEE_PLAN_10M_5M_P2_DOWN"]["pcq-rate"] == "10M"
        assert qt_names["TSEE_PLAN_10M_5M_P2_UP"]["pcq-rate"] == "5M"

        # Segunda ejecución idempotente (no duplica mangle, queue tree ni address-list)
        res2 = mikrotik_service.configurar_pcq_address_list_cliente(
            nombre_cliente="Juan Pérez",
            ip="192.168.30.50",
            bajada_mbps=10,
            subida_mbps=5,
            plan_id=2,
            nombre_plan="Basico 10M",
            router=router,
            cliente_id=77,
        )
        assert res2["resultado"] == "actualizada"
        assert len(fake_api.tables[("ip", "firewall", "mangle")]) == 2
        assert len(fake_api.tables[("queue", "tree")]) == 4  # 2 padres + 2 plan

        # Cambio a plan 3 de 20M: remueve IP de P2, agrega a P3, preserva morosos y Acceso_VIP
        res3 = mikrotik_service.configurar_pcq_address_list_cliente(
            nombre_cliente="Juan Pérez",
            ip="192.168.30.50",
            bajada_mbps=20,
            subida_mbps=10,
            plan_id=3,
            nombre_plan="Plus 20M",
            router=router,
            cliente_id=77,
        )
        assert res3["address_list"] == "TSEE_PLAN_20M_10M_P3"
        listas_ip = {a["list"] for a in fake_api.tables[("ip", "firewall", "address-list")] if a["address"] == "192.168.30.50"}
        assert listas_ip == {"morosos", "Acceso_VIP", "TSEE_PLAN_20M_10M_P3"}


class TestQueueTreeCliente:
    def test_reutiliza_mangles_y_colas_estilo_confg_rsc_sin_duplicar(self, monkeypatch):
        fake_api = FakeRouterOSAPI({
            ("queue", "type"): [
                {".id": "*T1", "name": "PCQ_Down", "kind": "pcq"},
                {".id": "*T2", "name": "PCQ_Up", "kind": "pcq"},
                {".id": "*T3", "name": "Cake-Mj", "kind": "cake"},
            ],
            ("ip", "firewall", "mangle"): [
                {
                    ".id": "*MG1",
                    "chain": "prerouting",
                    "src-address": "192.168.30.2",
                    "action": "mark-connection",
                    "new-connection-mark": "conn_MARTIN_STC",
                    "passthrough": "yes",
                    "comment": "MARTIN_STC",
                },
                {
                    ".id": "*MG2",
                    "chain": "prerouting",
                    "connection-mark": "conn_MARTIN_STC",
                    "action": "mark-packet",
                    "new-packet-mark": "pack_MARTIN_STC",
                    "passthrough": "no",
                },
            ],
            ("queue", "tree"): [
                {".id": "*P1", "name": "Download", "parent": "LAN", "queue": "Cake-Mj"},
                {".id": "*P2", "name": "Upload", "parent": "ether1", "queue": "Cake-Mj"},
                {
                    ".id": "*Q1",
                    "name": "MARTIN_STC_Down",
                    "parent": "Download",
                    "packet-mark": "pack_MARTIN_STC",
                    "queue": "PCQ_Down",
                    "max-limit": "3M",
                },
                {
                    ".id": "*Q2",
                    "name": "MARTIN_STC_UP",
                    "parent": "Upload",
                    "packet-mark": "pack_MARTIN_STC",
                    "queue": "PCQ_Up",
                    "max-limit": "3M",
                },
            ],
        })
        monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda r, timeout=2.0: fake_api)

        router = _dto(modo_control="queue_tree_cliente", queue_parent_down="Download", queue_parent_up="Upload")
        res = mikrotik_service.configurar_queue_tree_cliente(
            nombre_cliente="Martin STC",
            ip="192.168.30.2",
            bajada_mbps=15,
            subida_mbps=5,
            router=router,
        )

        assert res["resultado"] == "actualizada"
        assert res["packet_mark"] == "pack_MARTIN_STC"
        assert len(fake_api.tables[("ip", "firewall", "mangle")]) == 2
        assert len(fake_api.tables[("queue", "tree")]) == 4
        q_down = next(q for q in fake_api.tables[("queue", "tree")] if q["name"] == "MARTIN_STC_Down")
        q_up = next(q for q in fake_api.tables[("queue", "tree")] if q["name"] == "MARTIN_STC_UP")
        assert q_down["max-limit"] == "15M"
        assert q_up["max-limit"] == "5M"
        # Conserva tipo de cola PCQ_Down/PCQ_Up existente cuando router tiene default-small
        assert q_down["queue"] == "PCQ_Down"
        assert q_up["queue"] == "PCQ_Up"

    def test_cliente_nuevo_crea_mangles_y_colas_tree(self, monkeypatch):
        fake_api = FakeRouterOSAPI({
            ("queue", "type"): [{".id": "*T1", "name": "default-small"}],
        })
        monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda r, timeout=2.0: fake_api)

        router = _dto(modo_control="queue_tree_cliente", interfaz_lan="LAN", interfaz_wan="ether1")
        res = mikrotik_service.configurar_queue_tree_cliente(
            nombre_cliente="Lucia Lopez",
            ip="192.168.30.99",
            bajada_mbps=10,
            subida_mbps=4,
            router=router,
        )
        assert res["resultado"] == "creada"
        mangles = fake_api.tables[("ip", "firewall", "mangle")]
        assert len(mangles) == 2
        assert mangles[0]["action"] == "mark-connection"
        assert mangles[0]["passthrough"] == "yes"
        assert mangles[1]["action"] == "mark-packet"
        assert mangles[1]["passthrough"] == "no"

        padres = [q for q in fake_api.tables[("queue", "tree")] if not q.get("packet-mark")]
        hijas = [q for q in fake_api.tables[("queue", "tree")] if q.get("packet-mark")]
        assert len(padres) == 2
        assert {p["name"]: p["parent"] for p in padres} == {"Download": "LAN", "Upload": "ether1"}
        assert len(hijas) == 2
        assert {h["max-limit"] for h in hijas} == {"10M", "4M"}


class TestCortesYArpMultiRouter:
    @pytest.mark.asyncio
    async def test_corte_lista_personalizada_y_pppoe_address_list(self, monkeypatch):
        fake_api = FakeRouterOSAPI({
            ("ppp", "profile"): [
                {".id": "*P1", "name": "TSEE_Fibra_20M_10M", "local-address": "10.50.0.1", "remote-address": "pool_pppoe"},
            ],
            ("ppp", "secret"): [
                {".id": "*S1", "name": "fibra_01", "profile": "TSEE_Fibra_20M_10M", "disabled": "false"},
            ],
            ("ppp", "active"): [
                {".id": "*AC1", "name": "fibra_01", "address": "10.50.0.44"},
            ],
        })
        monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda r, timeout=2.0: fake_api)

        r_ppp = _dto(modo_control="pppoe", modo_corte="pppoe_address_list", lista_morosos="morosos_ftth")
        cli = SimpleNamespace(
            id=5,
            nombre_completo="Pedro Fibra",
            tipo_conexion="auto",
            pppoe_usuario="fibra_01",
            ip_asignada=None,
        )

        modo_susp = await router_resolver.ejecutar_suspension_mikrotik(cli, r_ppp)
        assert modo_susp == "pppoe_address_list"
        sec = fake_api.tables[("ppp", "secret")][0]
        assert sec["profile"] == "TSEE_MOROSOS_morosos_ftth"
        assert sec["disabled"] == "false"
        assert len(fake_api.tables[("ppp", "active")]) == 0
        perf_mor = next(p for p in fake_api.tables[("ppp", "profile")] if p["name"] == "TSEE_MOROSOS_morosos_ftth")
        assert perf_mor["address-list"] == "morosos_ftth"
        assert perf_mor["local-address"] == "10.50.0.1"
        assert any(a["list"] == "morosos_ftth" and a["address"] == "10.50.0.44" for a in fake_api.tables[("ip", "firewall", "address-list")])

        # Reactivar restaura perfil del plan y retira IP de morosos_ftth
        plan_ftth = SimpleNamespace(nombre="Fibra", velocidad_bajada_mbps=20, velocidad_subida_mbps=10)
        modo_react = await router_resolver.ejecutar_reactivacion_mikrotik(cli, r_ppp, plan_obj=plan_ftth)
        assert modo_react == "pppoe_address_list"
        assert sec["profile"] == "TSEE_Fibra_20M_10M"
        assert not any(a["list"] == "morosos_ftth" for a in fake_api.tables[("ip", "firewall", "address-list")])

    @pytest.mark.asyncio
    async def test_corte_lista_personalizada_ip_y_pppoe_disable(self, monkeypatch):
        fake_api = FakeRouterOSAPI({
            ("ppp", "secret"): [
                {".id": "*S1", "name": "ppp_disable_01", "profile": "default", "disabled": "false", "comment": "Cliente PPP"},
            ],
            ("ppp", "active"): [
                {".id": "*AC1", "name": "ppp_disable_01", "address": "10.50.0.88"},
            ],
            ("ip", "firewall", "address-list"): [],
        })
        monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda r, timeout=2.0: fake_api)

        r_ip = _dto(modo_control="queue_tree_cliente", modo_corte="address_list", lista_morosos="suspendidos_tepos")
        cli_ip = SimpleNamespace(id=6, nombre_completo="Luis IP", tipo_conexion="auto", ip_asignada="192.168.30.88", pppoe_usuario=None)
        assert await router_resolver.ejecutar_suspension_mikrotik(cli_ip, r_ip) == "address_list"
        assert any(a["list"] == "suspendidos_tepos" and a["address"] == "192.168.30.88" for a in fake_api.tables[("ip", "firewall", "address-list")])
        assert await router_resolver.ejecutar_reactivacion_mikrotik(cli_ip, r_ip) == "address_list"
        assert not any(a["list"] == "suspendidos_tepos" for a in fake_api.tables[("ip", "firewall", "address-list")])

        r_dis = _dto(modo_control="pppoe", modo_corte="pppoe_disable")
        cli_ppp = SimpleNamespace(id=7, nombre_completo="Ana PPP", tipo_conexion="auto", pppoe_usuario="ppp_disable_01", ip_asignada=None)
        assert await router_resolver.ejecutar_suspension_mikrotik(cli_ppp, r_dis) == "pppoe_disable"
        assert fake_api.tables[("ppp", "secret")][0]["disabled"] == "true"
        assert len(fake_api.tables[("ppp", "active")]) == 0
        assert await router_resolver.ejecutar_reactivacion_mikrotik(cli_ppp, r_dis) == "pppoe_disable"
        assert fake_api.tables[("ppp", "secret")][0]["disabled"] == "false"

    @pytest.mark.asyncio
    async def test_aprovisionar_ejecuta_amarre_arp_automatico(self, monkeypatch):
        fake_api = FakeRouterOSAPI({
            ("queue", "simple"): [],
            ("ip", "arp"): [],
        })
        monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda r, timeout=2.0: fake_api)

        r_sq = _dto(modo_control="simple_queue", amarre_arp=True, interfaz_lan="bridgeLAN")
        cli = SimpleNamespace(
            id=9,
            nombre_completo="Rosa Ruiz",
            plan_id=1,
            tipo_conexion="auto",
            ip_asignada="192.168.30.77",
            pppoe_usuario=None,
            antena_mac="aa:bb:cc:11:22:33",
            fuera_de_horario=False,
        )
        plan = SimpleNamespace(
            id=1,
            nombre="Hogar",
            velocidad_bajada_mbps=10,
            velocidad_subida_mbps=5,
            limit_at_bajada_mbps=2,
            limit_at_subida_mbps=1,
            burst_limit_bajada_mbps=None,
            burst_limit_subida_mbps=None,
            burst_threshold_mbps=None,
            burst_time_segundos=None,
            prioridad=8,
        )
        mock_db = AsyncMock()
        modo, _ = await router_resolver.aprovisionar_servicio_mikrotik(cli, mock_db, plan=plan, router_dto=r_sq)
        assert modo == "simple_queue"
        assert len(fake_api.tables[("queue", "simple")]) == 1
        assert len(fake_api.tables[("ip", "arp")]) == 1
        assert fake_api.tables[("ip", "arp")][0]["interface"] == "bridgeLAN"
        assert fake_api.tables[("ip", "arp")][0]["mac-address"] == "AA:BB:CC:11:22:33"


class TestTraficoEscaneoYDeteccion:
    def _api_hibrida(self):
        return FakeRouterOSAPI({
            ("interface", "bridge"): [{".id": "*B1", "name": "LAN", "arp": "reply-only"}],
            ("interface",): [{".id": "*I1", "name": "ether1", "arp": "enabled"}],
            ("queue", "type"): [
                {".id": "*T1", "name": "PCQ_Down", "kind": "pcq"},
                {".id": "*T2", "name": "PCQ_Up", "kind": "pcq"},
                {".id": "*T3", "name": "Cake-Mj", "kind": "cake"},
            ],
            ("queue", "simple"): [
                {".id": "*SQ1", "name": "Vieja", "target": "192.168.30.99/32", "max-limit": "3M/5M", "disabled": "true"},
            ],
            ("ip", "firewall", "mangle"): [
                {
                    ".id": "*M1",
                    "chain": "prerouting",
                    "src-address": "192.168.30.2",
                    "action": "mark-connection",
                    "new-connection-mark": "conn_MARTIN",
                    "comment": "MARTIN STC",
                },
                {
                    ".id": "*M2",
                    "chain": "prerouting",
                    "connection-mark": "conn_MARTIN",
                    "action": "mark-packet",
                    "new-packet-mark": "pack_MARTIN",
                },
                {
                    ".id": "*M3",
                    "chain": "postrouting",
                    "dst-address": "192.168.40.252",
                    "action": "mark-packet",
                    "new-packet-mark": "CASA_ELIAS_DOWN",
                    "comment": "CASA ELIAS",
                },
                {
                    ".id": "*M4",
                    "chain": "prerouting",
                    "src-address": "192.168.40.252",
                    "action": "mark-packet",
                    "new-packet-mark": "CASA_ELIAS_UP",
                },
            ],
            ("queue", "tree"): [
                {".id": "*QT0", "name": "Download", "parent": "LAN", "queue": "Cake-Mj", "max-limit": "800M"},
                {".id": "*QT1", "name": "Upload", "parent": "ether1", "queue": "Cake-Mj", "max-limit": "200M"},
                {
                    ".id": "*QT2",
                    "name": "MARTIN_Down",
                    "parent": "Download",
                    "packet-mark": "pack_MARTIN",
                    "queue": "PCQ_Down",
                    "max-limit": "10M",
                    "rate": "4500000",
                    "bytes": "2000000",
                },
                {
                    ".id": "*QT3",
                    "name": "MARTIN_UP",
                    "parent": "Upload",
                    "packet-mark": "pack_MARTIN",
                    "queue": "PCQ_Up",
                    "max-limit": "5M",
                    "rate": "1200000",
                    "bytes": "500000",
                },
                {
                    ".id": "*QT4",
                    "name": "ELIAS_DOWN",
                    "parent": "Download",
                    "packet-mark": "CASA_ELIAS_DOWN",
                    "queue": "PCQ_Down",
                    "max-limit": "20M",
                    "rate": "8000000",
                    "bytes": "9000000",
                },
                {
                    ".id": "*QT5",
                    "name": "ELIAS_UP",
                    "parent": "Upload",
                    "packet-mark": "CASA_ELIAS_UP",
                    "queue": "PCQ_Up",
                    "max-limit": "10M",
                    "rate": "2000000",
                    "bytes": "1000000",
                },
            ],
            ("ip", "firewall", "address-list"): [
                {".id": "*AL1", "list": "morosos", "address": "192.168.30.62"},
            ],
        })

    def test_trafico_individual_y_lote_en_queue_tree(self, monkeypatch):
        fake_api = self._api_hibrida()
        monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda r, timeout=2.0: fake_api)
        router = _dto(modo_control="queue_tree_cliente")

        t1 = mikrotik_service.obtener_trafico_cola_cliente(target_ip="192.168.30.2", router=router)
        assert t1["bajada_mbps"] == 4.5
        assert t1["subida_mbps"] == 1.2
        assert t1["limite_max"] == "5M/10M"

        lote = mikrotik_service.obtener_trafico_lote_queues(
            [
                {"cliente_id": 1, "ip": "192.168.30.2", "bajada_mbps": 10, "subida_mbps": 5},
                {"cliente_id": 2, "ip": "192.168.40.252", "bajada_mbps": 20, "subida_mbps": 10},
            ],
            router=router,
        )
        assert lote[1]["bajada_mbps"] == 4.5
        assert lote[1]["online"] is True
        assert lote[2]["bajada_mbps"] == 8.0
        assert lote[2]["subida_mbps"] == 2.0

    def test_escanear_y_detectar_configuracion_ccr(self, monkeypatch):
        fake_api = self._api_hibrida()
        monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda r, timeout=4.0: fake_api)
        router = _dto(modo_control="queue_tree_cliente")

        escaneo = mikrotik_service.escanear_clientes_en_router(router=router)
        assert escaneo["total_queue_tree"] == 2
        por_ip = {item["ip"]: item for item in escaneo["queue_tree"]}
        assert por_ip["192.168.30.2"]["bajada_mbps"] == 10
        assert por_ip["192.168.30.2"]["subida_mbps"] == 5
        assert por_ip["192.168.40.252"]["bajada_mbps"] == 20

        det = mikrotik_service.detectar_configuracion_router(router=router)
        sug = det["sugerencia"]
        assert sug["modo_control"] == "queue_tree_cliente"
        assert sug["modo_corte"] == "address_list"
        assert sug["lista_morosos"] == "morosos"
        assert sug["queue_parent_down"] == "Download"
        assert sug["queue_parent_up"] == "Upload"
        assert sug["queue_type_down"] == "PCQ_Down"
        assert sug["queue_type_up"] == "PCQ_Up"
        assert sug["interfaz_lan"] == "LAN"
        assert sug["interfaz_wan"] == "ether1"
        assert sug["amarre_arp"] is True

    def test_detectar_router_pppoe_y_simple_queue(self, monkeypatch):
        api_ppp = FakeRouterOSAPI({
            ("ppp", "secret"): [
                {".id": "*S1", "name": "f01", "disabled": "false"},
                {".id": "*S2", "name": "f02", "disabled": "false"},
            ],
            ("ip", "firewall", "address-list"): [
                {".id": "*AL1", "list": "morosos", "address": "10.0.0.5"},
            ],
        })
        monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda r, timeout=4.0: api_ppp)
        det_ppp = mikrotik_service.detectar_configuracion_router(router=_dto())
        assert det_ppp["sugerencia"]["modo_control"] == "pppoe"
        assert det_ppp["sugerencia"]["modo_corte"] == "pppoe_address_list"

        api_sq = FakeRouterOSAPI({
            ("queue", "simple"): [
                {".id": "*Q1", "name": "C1", "target": "192.168.10.2/32", "queue": "default-small/default-small"},
                {".id": "*Q2", "name": "C2", "target": "192.168.10.3/32", "queue": "default-small/default-small"},
            ],
            ("ip", "firewall", "address-list"): [
                {".id": "*AL1", "list": "corte_mora", "address": "192.168.10.9"},
            ],
        })
        monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda r, timeout=4.0: api_sq)
        det_sq = mikrotik_service.detectar_configuracion_router(router=_dto())
        assert det_sq["sugerencia"]["modo_control"] == "simple_queue"
        assert det_sq["sugerencia"]["modo_corte"] == "address_list"
        assert det_sq["sugerencia"]["lista_morosos"] == "corte_mora"


class TestValidacionSchemasMultiRouter:
    def test_router_y_cliente_validan_modos_e_identificadores(self):
        r_ok = RouterCreate(
            nombre="CCR Core",
            host="10.8.0.1",
            password="123",
            modo_control="pcq_address_list",
            modo_corte="address_list",
            lista_morosos="  corte_mora  ",
        )
        assert r_ok.lista_morosos == "corte_mora"

        with pytest.raises(ValidationError):
            RouterCreate(nombre="Mal", host="10.8.0.1", password="123", modo_control="inventado")

        with pytest.raises(ValidationError):
            RouterUpdate(modo_corte="corte_falso")

        with pytest.raises(ValidationError):
            RouterCreate(nombre="Mal2", host="10.8.0.1", password="123", lista_morosos="morosos\nmalo")

        c_ok = ClienteCreate(nombre_completo="Ana Test", telefono="9511234567", tipo_cliente_id=1, tipo_conexion="auto")
        assert c_ok.tipo_conexion == "auto"

        with pytest.raises(ValidationError):
            ClienteCreate(nombre_completo="Ana Test", telefono="9511234567", tipo_cliente_id=1, tipo_conexion="invalido")

    def test_diagnostico_arp_sin_mac_no_imprime_none(self, monkeypatch):
        api_arp = FakeRouterOSAPI({
            ("ip", "arp"): [
                {".id": "*A1", "address": "192.168.10.4", "interface": "bridge-lan", "disabled": False},
            ],
        })
        monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda r, timeout=2.5: api_arp)
        diag = mikrotik_service.diagnosticar_conexion_cliente(ip="192.168.10.4", router=_dto())
        assert diag["en_linea"] is True
        assert diag["mac_detectada"] is None
        assert "None" not in diag["detalle"]
        assert diag["detalle"] == "En línea en bridge-lan"

        api_arp2 = FakeRouterOSAPI({
            ("ip", "arp"): [
                {".id": "*A2", "address": "192.168.10.9", "disabled": False},
            ],
        })
        monkeypatch.setattr(mikrotik_service, "obtener_conexion_mikrotik", lambda r, timeout=2.5: api_arp2)
        diag2 = mikrotik_service.diagnosticar_conexion_cliente(ip="192.168.10.9", router=_dto())
        assert diag2["detalle"] == "En línea"
