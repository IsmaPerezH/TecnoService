"""Pruebas de las funciones puras del cliente MikroTik."""

from types import SimpleNamespace

from app.services.mikrotik_helpers import (
    _aplicar_metricas_trafico,
    _buscar_packet_marks_por_ip,
    _buscar_simple_queue,
    _encontrar_colas_tree_por_marcas,
    _es_disabled_ros,
    _es_ipv4_host,
    _formatear_limites_unidireccional,
    _limpiar_ascii,
    _limpiar_ip,
    _limpiar_tag_ros,
    _lista_morosos,
    _parsear_bps_unico,
    _parsear_limite_mbps,
    _parsear_rate_bps,
    _slug_plan_pcq,
)


def test_limpiar_ascii_y_tag_ros():
    assert _limpiar_ascii("México Ñ") == "Mexico N"
    assert _limpiar_ascii(None) == ""
    assert _limpiar_tag_ros("Cliente / Norte") == "Cliente_Norte"
    assert _limpiar_tag_ros("!!!") == "TSEE"
    assert _limpiar_tag_ros("", "LISTA") == "LISTA"


def test_limpiar_ip_y_lista_morosos():
    assert _limpiar_ip("192.168.1.5/32") == "192.168.1.5"
    assert _limpiar_ip(" 10.0.0.1 ") == "10.0.0.1"
    assert _limpiar_ip(None) == ""
    assert _lista_morosos() == "morosos"
    assert _lista_morosos(None, "cortados") == "cortados"
    assert _lista_morosos(SimpleNamespace(lista_morosos="suspendidos")) == "suspendidos"


def test_es_disabled_ros():
    assert _es_disabled_ros(True) is True
    assert _es_disabled_ros("true") is True
    assert _es_disabled_ros("yes") is True
    assert _es_disabled_ros(False) is False
    assert _es_disabled_ros("false") is False
    assert _es_disabled_ros(None) is False


def test_es_ipv4_host():
    assert _es_ipv4_host("192.168.1.5") is True
    assert _es_ipv4_host("192.168.1.5/32") is True
    assert _es_ipv4_host("192.168.1.0/24") is False
    assert _es_ipv4_host("no-es-ip") is False
    assert _es_ipv4_host("") is False


def test_slug_plan_pcq():
    prefijo, nombre = _slug_plan_pcq("TSEE Plan/", 7, 20, 5)
    assert prefijo == "TSEE_Plan_"
    assert nombre == "TSEE_Plan_20M_5M_P7"


def test_formatear_limites_unidireccional():
    assert _formatear_limites_unidireccional(10) == {
        "max-limit": "10M",
        "priority": "8",
    }
    datos = _formatear_limites_unidireccional(
        10,
        limit_at_mbps=5,
        burst_limit_mbps=20,
        burst_threshold_mbps=30,
        burst_time_segundos=8,
        prioridad=3,
    )
    assert datos == {
        "max-limit": "10M",
        "limit-at": "5M",
        "burst-limit": "20M",
        "burst-threshold": "10M",
        "burst-time": "8s",
        "priority": "3",
    }


def test_parsear_bps_y_rate():
    assert _parsear_bps_unico("1500000/2000000") == 1500000
    assert _parsear_bps_unico("12.5") == 12
    assert _parsear_bps_unico(None) == 0
    assert _parsear_bps_unico("abc") == 0
    assert _parsear_rate_bps("1000000/2000000") == (1000000, 2000000)
    assert _parsear_rate_bps("bad") == (0, 0)
    assert _parsear_rate_bps(None) == (0, 0)


def test_aplicar_metricas_trafico():
    resultado = _aplicar_metricas_trafico({}, 2_000_000, 1_000_000, "1/2", "10M")
    assert resultado["limite_max"] == "10M"
    assert resultado["bytes_total"] == "1/2"
    assert resultado["bajada_bps"] == 2_000_000
    assert resultado["subida_bps"] == 1_000_000
    assert resultado["bajada_mbps"] == 2.0
    assert resultado["subida_mbps"] == 1.0


def test_buscar_simple_queue_por_ip_nombre_y_pppoe():
    queues = [
        {"name": "cliente-1", "target": "10.0.0.5/32"},
        {"name": "cliente-2", "target": "10.0.0.6/32"},
    ]
    assert _buscar_simple_queue(queues, "10.0.0.5", None, None)["name"] == "cliente-1"
    assert _buscar_simple_queue(queues, None, "cliente-2", None)["name"] == "cliente-2"
    assert _buscar_simple_queue(queues, None, None, "juan") is None
    assert _buscar_simple_queue([{"name": "juan-perez"}], None, None, "juan")["name"] == "juan-perez"
    assert _buscar_simple_queue(queues, "10.9.9.9", None, None) is None


def test_parsear_limite_mbps():
    assert _parsear_limite_mbps("10M") == 10
    assert _parsear_limite_mbps("512K") == 1
    assert _parsear_limite_mbps("1G") == 1000
    assert _parsear_limite_mbps("0", 7) == 7
    assert _parsear_limite_mbps("", 7) == 7
    assert _parsear_limite_mbps("1000000") == 1
    assert _parsear_limite_mbps("abc", 7) == 7


def test_buscar_packet_marks_directos():
    mangles = [
        {
            "action": "mark-packet",
            "dst-address": "10.0.0.5",
            "new-packet-mark": "down",
            "comment": "bajada",
        },
        {
            "action": "mark-packet",
            "src-address": "10.0.0.5/32",
            "new-packet-mark": "up",
        },
    ]
    res = _buscar_packet_marks_por_ip(mangles, "10.0.0.5")
    assert res["down"] == "down"
    assert res["up"] == "up"
    assert res["shared"] is None
    assert res["comment"] == "bajada"
    assert res["disabled"] is False


def test_buscar_packet_marks_compartidos_y_deshabilitados():
    mangles = [
        {
            "action": "mark-connection",
            "src-address": "10.0.0.5",
            "new-connection-mark": "conn1",
            "comment": "cliente",
        },
        {
            "action": "mark-packet",
            "connection-mark": "conn1",
            "new-packet-mark": "shared",
            "disabled": "true",
        },
    ]
    res = _buscar_packet_marks_por_ip(mangles, "10.0.0.5")
    assert res["down"] == "shared"
    assert res["up"] == "shared"
    assert res["shared"] == "shared"
    assert res["comment"] == "cliente"
    assert res["disabled"] is False
    mangles[0]["disabled"] = "true"
    assert _buscar_packet_marks_por_ip(mangles, "10.0.0.5")["disabled"] is True
    assert _buscar_packet_marks_por_ip(mangles, "") == {
        "down": None,
        "up": None,
        "shared": None,
        "comment": "",
        "disabled": False,
    }


def test_encontrar_colas_tree_por_marcas():
    queues = [
        {"name": "q-down", "parent": "global", "packet-mark": "pm"},
        {"name": "q-up", "parent": "global", "packet-mark": "pm"},
    ]
    q_down, q_up = _encontrar_colas_tree_por_marcas(queues, "pm", "pm")
    assert q_down["name"] == "q-down"
    assert q_up["name"] == "q-up"

    queues_por_parent = [
        {"name": "q1", "parent": "global-down", "packet-mark": "pm"},
        {"name": "q2", "parent": "global-up", "packet-mark": "pm"},
    ]
    q_down, q_up = _encontrar_colas_tree_por_marcas(
        queues_por_parent, "pm", "pm", parent_down="global-down", parent_up="global-up"
    )
    assert q_down["name"] == "q1"
    assert q_up["name"] == "q2"

    assert _encontrar_colas_tree_por_marcas([], "pm", "pm") == (None, None)
