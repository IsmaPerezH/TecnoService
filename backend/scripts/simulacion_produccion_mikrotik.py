import asyncio
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import librouteros
from httpx import AsyncClient, ASGITransport
from main import app
from app.database import AsyncSessionLocal
from app.models.usuarios import Usuario
from app.core.security import create_access_token
from sqlalchemy import select

ROUTER_HOST = os.getenv("MIKROTIK_HOST", "192.168.10.1")
ROUTER_PORT = int(os.getenv("MIKROTIK_PORT", "8728"))
ROUTER_USER = os.getenv("MIKROTIK_USER", "admin")
ROUTER_PASS = os.getenv("MIKROTIK_PASSWORD", "")


def configurar_mikrotik_base():
    print(f"\nAplicando configuración base en MikroTik {ROUTER_HOST}")
    api = librouteros.connect(
        host=ROUTER_HOST,
        username=ROUTER_USER,
        password=ROUTER_PASS,
        port=ROUTER_PORT,
        timeout=5.0,
    )
    try:
        list(api("/system/identity/set", name="Admin-Tama"))
        list(api("/system/clock/set", **{"time-zone-name": "America/Mexico_City"}))
        list(api("/ip/dns/set", **{"servers": "1.1.1.1,8.8.8.8", "allow-remote-requests": "yes"}))

        bridges = list(api.path("interface", "bridge"))
        if not any(b.get("name") == "LAN" for b in bridges):
            api.path("interface", "bridge").add(name="LAN", arp="enabled", comment="Bridge LAN Clientes y Sectores")

        b_ports = list(api.path("interface", "bridge", "port"))
        for puerto in ("ether3", "ether4"):
            if not any(bp.get("interface") == puerto for bp in b_ports):
                api.path("interface", "bridge", "port").add(bridge="LAN", interface=puerto)

        ip_addrs = list(api.path("ip", "address"))
        subredes_lan = [
            ("192.168.30.1/24", "Red Suscriptores Segmento 30"),
            ("192.168.40.1/24", "Red Suscriptores Segmento 40"),
            ("192.168.25.1/24", "Red Antenas Sectoriales 25"),
            ("192.168.26.1/24", "Red Antenas Sectoriales 26"),
            ("10.9.8.1/24", "Red Gestion / Clientes 10.9.8"),
        ]
        for cidr, comentario in subredes_lan:
            if not any(a.get("address") == cidr for a in ip_addrs):
                api.path("ip", "address").add(address=cidr, interface="LAN", comment=comentario)

        pools = list(api.path("ip", "pool"))
        rango_pool = "10.9.8.2-10.9.8.254,192.168.30.2-192.168.30.254,192.168.40.2-192.168.40.254"
        if not any(p.get("name") == "dhcp_pool1" for p in pools):
            api.path("ip", "pool").add(name="dhcp_pool1", ranges=rango_pool)

        dhcp_nets = list(api.path("ip", "dhcp-server", "network"))
        for net_cidr, gw in [("10.9.8.0/24", "10.9.8.1"), ("192.168.30.0/24", "192.168.30.1"), ("192.168.40.0/24", "192.168.40.1")]:
            if not any(n.get("address") == net_cidr for n in dhcp_nets):
                api.path("ip", "dhcp-server", "network").add(
                    address=net_cidr,
                    gateway=gw,
                    **{"dns-server": "8.8.8.8,1.1.1.1"},
                )

        q_types = list(api.path("queue", "type"))
        pcq_defs = [
            {"name": "PCQ_Up", "kind": "pcq", "pcq-classifier": "src-address", "pcq-burst-time": "15s", "pcq-total-limit": "15000KiB"},
            {"name": "PCQ_Down", "kind": "pcq", "pcq-classifier": "dst-address", "pcq-burst-time": "15s", "pcq-total-limit": "15000KiB"},
            {"name": "PLAN_250_Down", "kind": "pcq", "pcq-classifier": "dst-address", "pcq-rate": "3M", "pcq-burst-rate": "5M", "pcq-burst-threshold": "2M"},
            {"name": "PLAN_250_Up", "kind": "pcq", "pcq-classifier": "src-address", "pcq-rate": "3M", "pcq-burst-rate": "5M", "pcq-burst-threshold": "2M"},
            {"name": "PLAN_500_DESCARGA", "kind": "pcq", "pcq-classifier": "dst-address", "pcq-rate": "5M", "pcq-burst-rate": "7M", "pcq-burst-threshold": "3500k"},
            {"name": "PLAN_500_SUBIDA", "kind": "pcq", "pcq-classifier": "src-address", "pcq-rate": "5M", "pcq-burst-rate": "7M", "pcq-burst-threshold": "3500k"},
            {"name": "PLAN_800_DESCARGA", "kind": "pcq", "pcq-classifier": "dst-address", "pcq-rate": "9M", "pcq-burst-rate": "11M", "pcq-burst-threshold": "5500k"},
            {"name": "PLAN_800_SUBIDA", "kind": "pcq", "pcq-classifier": "src-address", "pcq-rate": "9M", "pcq-burst-rate": "11M", "pcq-burst-threshold": "5500k"},
            {"name": "PLAN_1000_DESCARGA", "kind": "pcq", "pcq-classifier": "dst-address", "pcq-rate": "14M", "pcq-burst-rate": "16M", "pcq-burst-threshold": "8M"},
            {"name": "PLAN_1000_SUBIDA", "kind": "pcq", "pcq-classifier": "src-address", "pcq-rate": "14M", "pcq-burst-rate": "16M", "pcq-burst-threshold": "8M"},
        ]
        for qdef in pcq_defs:
            if not any(qt.get("name") == qdef["name"] for qt in q_types):
                api.path("queue", "type").add(**qdef)

        addr_lists = list(api.path("ip", "firewall", "address-list"))
        for rfc_subnet in ("192.168.0.0/16", "172.16.0.0/12"):
            if not any(al.get("list") == "RFC1918" and al.get("address") == rfc_subnet for al in addr_lists):
                api.path("ip", "firewall", "address-list").add(list="RFC1918", address=rfc_subnet)

        arps = list(api.path("ip", "arp"))
        sectores_arp = [
            ("192.168.25.148", "78:8A:20:70:C8:58", "SECTOR CHOCANI"),
            ("192.168.25.134", "24:5A:4C:34:CE:D4", "LAP120 YUYUZA-TEJUPAM"),
            ("192.168.25.175", "24:5A:4C:9E:D7:EE", "LITEAP BETO LA ROSA"),
        ]
        for s_ip, s_mac, s_comment in sectores_arp:
            if not any(a.get("address") == s_ip for a in arps):
                api.path("ip", "arp").add(
                    address=s_ip,
                    interface="LAN",
                    **{"mac-address": s_mac},
                    comment=s_comment,
                )
    finally:
        api.close()


async def obtener_headers_admin() -> dict:
    from sqlalchemy.orm import selectinload
    async with AsyncSessionLocal() as db:
        res = await db.execute(
            select(Usuario).options(selectinload(Usuario.rol)).where(Usuario.nombre_usuario == "admin")
        )
        admin = res.scalar_one()
        token = create_access_token(
            data={
                "sub": admin.nombre_usuario,
                "rol_id": admin.rol_id,
                "rol": admin.rol.nombre,
            }
        )
        return {"Authorization": f"Bearer {token}"}


async def ejecutar_simulacion():
    configurar_mikrotik_base()

    headers = await obtener_headers_admin()
    out_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "FILE", "recibos_generados"))
    os.makedirs(out_dir, exist_ok=True)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        print("\nRegistrando router MikroTik y Walled Garden...")
        r_router = await client.post(
            "/api/v1/routers",
            headers=headers,
            json={
                "nombre": "Admin-Tama",
                "host": ROUTER_HOST,
                "puerto": ROUTER_PORT,
                "usuario": ROUTER_USER,
                "password": ROUTER_PASS,
                "ubicacion": "Nodo Central Tamazulápam",
                "modelo_hardware": "MikroTik hAP lite",
                "notas": "Router principal de borde y control de ancho de banda",
                "activo": True,
            },
        )
        assert r_router.status_code == 201, f"Error creando router: {r_router.text}"
        router_data = r_router.json()
        router_id = router_data["id"]

        r_estado = await client.get(f"/api/v1/routers/{router_id}/estado", headers=headers)
        assert r_estado.status_code == 200, f"Error consultando estado router: {r_estado.text}"

        r_wg = await client.post(
            f"/api/v1/routers/{router_id}/aprovisionar-walled-garden?ip_servidor_aviso=192.168.10.2&puerto_servidor_aviso=8000",
            headers=headers,
        )
        assert r_wg.status_code == 200, f"Error aprovisionando Walled Garden: {r_wg.text}"

        print("Registrando antenas sectoriales...")
        sectores_payload = [
            {
                "nombre": "SECTOR CHOCANI",
                "tipo_antena": "repetidor",
                "ubicacion": "Cerro Chocaní - Torre Norte",
                "ip_antena": "192.168.25.148",
                "mac": "78:8A:20:70:C8:58",
                "usuario": "admin",
                "password": "123",
                "frecuencia": "5.8 GHz",
                "canal": "40 MHz",
                "ssid": "TSEE-CHOCANI-5G",
                "router_id": router_id,
                "activo": True,
            },
            {
                "nombre": "LAP120 YUYUZA-TEJUPAM",
                "tipo_antena": "repetidor",
                "ubicacion": "Torre Central Yuyuza",
                "ip_antena": "192.168.25.134",
                "mac": "24:5A:4C:34:CE:D4",
                "usuario": "admin",
                "password": "123",
                "frecuencia": "5.8 GHz",
                "canal": "40 MHz",
                "ssid": "TSEE-YUYUZA-5G",
                "router_id": router_id,
                "activo": True,
            },
            {
                "nombre": "LITEAP BETO LA ROSA",
                "tipo_antena": "repetidor",
                "ubicacion": "Barrio La Rosa - Mástil Principal",
                "ip_antena": "192.168.25.175",
                "mac": "24:5A:4C:9E:D7:EE",
                "usuario": "admin",
                "password": "123",
                "frecuencia": "5.8 GHz",
                "canal": "40 MHz",
                "ssid": "TSEE-LAROSA-5G",
                "router_id": router_id,
                "activo": True,
            },
        ]
        sectores_ids = []
        for sp in sectores_payload:
            r_sec = await client.post("/api/v1/sectores", headers=headers, json=sp)
            assert r_sec.status_code == 201, f"Error creando sector {sp['nombre']}: {r_sec.text}"
            sectores_ids.append(r_sec.json()["id"])

        print("Registrando planes de internet...")
        planes_payload = [
            {
                "nombre": "Plan Básico 250",
                "velocidad_bajada_mbps": 3,
                "velocidad_subida_mbps": 2,
                "limit_at_bajada_mbps": 2,
                "limit_at_subida_mbps": 1,
                "burst_limit_bajada_mbps": 5,
                "burst_limit_subida_mbps": 3,
                "burst_threshold_mbps": 2,
                "burst_time_segundos": 15,
                "prioridad": 8,
                "precio": 250.00,
                "tecnologia": "inalambrico",
                "descripcion": "Plan residencial básico inalámbrico WISP con ráfaga a 5 Mbps",
                "activo": True,
            },
            {
                "nombre": "Plan Hogar 350",
                "velocidad_bajada_mbps": 5,
                "velocidad_subida_mbps": 4,
                "limit_at_bajada_mbps": 3,
                "limit_at_subida_mbps": 2,
                "burst_limit_bajada_mbps": 7,
                "burst_limit_subida_mbps": 5,
                "burst_threshold_mbps": 4,
                "burst_time_segundos": 15,
                "prioridad": 8,
                "precio": 350.00,
                "tecnologia": "inalambrico",
                "descripcion": "Plan familiar inalámbrico WISP con ráfaga a 7 Mbps",
                "activo": True,
            },
            {
                "nombre": "Plan Plus 500",
                "velocidad_bajada_mbps": 10,
                "velocidad_subida_mbps": 6,
                "limit_at_bajada_mbps": 5,
                "limit_at_subida_mbps": 3,
                "burst_limit_bajada_mbps": 13,
                "burst_limit_subida_mbps": 8,
                "burst_threshold_mbps": 8,
                "burst_time_segundos": 15,
                "prioridad": 6,
                "precio": 500.00,
                "tecnologia": "inalambrico",
                "descripcion": "Plan alto desempeño para streaming y home office",
                "activo": True,
            },
            {
                "nombre": "Plan Negocio 800",
                "velocidad_bajada_mbps": 15,
                "velocidad_subida_mbps": 10,
                "limit_at_bajada_mbps": 10,
                "limit_at_subida_mbps": 6,
                "burst_limit_bajada_mbps": 18,
                "burst_limit_subida_mbps": 12,
                "burst_threshold_mbps": 12,
                "burst_time_segundos": 15,
                "prioridad": 4,
                "precio": 800.00,
                "tecnologia": "fibra_optica",
                "descripcion": "Plan comercial prioritario de alta disponibilidad",
                "activo": True,
            },
        ]
        planes_ids = []
        for pp in planes_payload:
            r_pl = await client.post("/api/v1/planes", headers=headers, json=pp)
            assert r_pl.status_code == 201, f"Error creando plan {pp['nombre']}: {r_pl.text}"
            planes_ids.append(r_pl.json()["id"])

        print("Registrando inventario inicial...")
        productos_setup = [
            {
                "producto": {
                    "nombre": "Antena Ubiquiti LiteBeam 5AC Gen2",
                    "codigo_barras": "ANT-LBE-5AC-G2",
                    "marca": "Ubiquiti",
                    "modelo": "LBE-5AC-Gen2",
                    "descripcion": "Antena CPE AirMAX AC 5 GHz 23 dBi para suscriptor inalámbrico",
                    "categoria": "antena",
                    "unidad_medida": "pieza",
                    "es_serializable": True,
                    "stock_minimo": 3,
                    "precio_costo": 1050.00,
                    "precios": [
                        {"tipo_precio_id": 1, "precio": 1450.00},
                        {"tipo_precio_id": 2, "precio": 1280.00},
                    ],
                },
                "entrada_inicial": 10,
            },
            {
                "producto": {
                    "nombre": "Router Inalámbrico TP-Link Archer C20",
                    "codigo_barras": "RTR-TPL-C20",
                    "marca": "TP-Link",
                    "modelo": "Archer C20 AC750",
                    "descripcion": "Router WiFi Dual Band AC750 para interior de domicilio",
                    "categoria": "router",
                    "unidad_medida": "pieza",
                    "es_serializable": True,
                    "stock_minimo": 3,
                    "precio_costo": 420.00,
                    "precios": [
                        {"tipo_precio_id": 1, "precio": 650.00},
                        {"tipo_precio_id": 2, "precio": 550.00},
                    ],
                },
                "entrada_inicial": 10,
            },
            {
                "producto": {
                    "nombre": "Cable UTP Exterior Cat5e 100% Cobre",
                    "codigo_barras": "CAB-UTP-C5E-EXT",
                    "marca": "LinkedPro",
                    "modelo": "PRO-CAT5E-EXT",
                    "descripcion": "Cable UTP doble forro para intemperie",
                    "categoria": "cable",
                    "unidad_medida": "metro",
                    "es_serializable": False,
                    "stock_minimo": 50,
                    "precio_costo": 6.50,
                    "precios": [
                        {"tipo_precio_id": 1, "precio": 12.00},
                        {"tipo_precio_id": 2, "precio": 9.50},
                    ],
                },
                "entrada_inicial": 305,
            },
            {
                "producto": {
                    "nombre": "Conector RJ45 Blindado Cat5e",
                    "codigo_barras": "CON-RJ45-BLI",
                    "marca": "Ubiquiti",
                    "modelo": "ToughCable Connector",
                    "descripcion": "Conector RJ45 metálico blindado",
                    "categoria": "conector",
                    "unidad_medida": "pieza",
                    "es_serializable": False,
                    "stock_minimo": 20,
                    "precio_costo": 3.00,
                    "precios": [
                        {"tipo_precio_id": 1, "precio": 8.00},
                        {"tipo_precio_id": 2, "precio": 5.50},
                    ],
                },
                "entrada_inicial": 100,
            },
        ]

        prod_ids = {}
        for item in productos_setup:
            r_pr = await client.post("/api/v1/inventario/productos", headers=headers, json=item["producto"])
            assert r_pr.status_code == 201, f"Error creando producto: {r_pr.text}"
            pr_data = r_pr.json()
            pid = pr_data["id"]
            prod_ids[item["producto"]["categoria"]] = pid

            r_mov = await client.post(
                "/api/v1/inventario/movimientos",
                headers=headers,
                json={
                    "producto_id": pid,
                    "tipo": "entrada",
                    "cantidad": item["entrada_inicial"],
                    "motivo": "Inventario inicial de apertura",
                },
            )
            assert r_mov.status_code == 201, f"Error ingresando stock inicial: {r_mov.text}"

        print("Registrando técnico y vale de salida...")
        r_tec = await client.post(
            "/api/v1/usuarios",
            headers=headers,
            json={
                "nombre_usuario": "carlos.tec",
                "nombre": "Carlos",
                "apellido": "Mendoza",
                "correo": "carlos.tec@tecnoservice.mx",
                "contrasena": "TecPassword123!",
                "rol_id": 2,
                "activo": True,
            },
        )
        assert r_tec.status_code == 201, f"Error creando técnico: {r_tec.text}"
        tecnico_id = r_tec.json()["id"]

        r_vale = await client.post(
            "/api/v1/inventario/vales",
            headers=headers,
            json={
                "tecnico_id": tecnico_id,
                "motivo": "Ruta de instalaciones nuevas en Sector Chocaní y Sector Yuyuza",
                "detalles": [
                    {"producto_id": prod_ids["antena"], "cantidad": 2},
                    {"producto_id": prod_ids["router"], "cantidad": 2},
                    {"producto_id": prod_ids["cable"], "cantidad": 60},
                    {"producto_id": prod_ids["conector"], "cantidad": 8},
                ],
            },
        )
        assert r_vale.status_code == 201, f"Error creando vale de salida: {r_vale.text}"
        vale_data = r_vale.json()
        vale_id = vale_data["id"]

        r_vale_html = await client.get(f"/api/v1/inventario/vales/{vale_id}/imprimir", headers=headers)
        assert r_vale_html.status_code == 200
        with open(os.path.join(out_dir, f"{vale_data['folio']}.html"), "w", encoding="utf-8") as f:
            f.write(r_vale_html.text)

        print("Registrando clientes e instalaciones...")
        ayer = (date.today() - timedelta(days=1)).isoformat()

        r_cli1 = await client.post(
            "/api/v1/clientes",
            headers=headers,
            json={
                "tipo_cliente_id": 1,
                "nombre_completo": "Juan Pérez Hernández",
                "telefono": "9531123456",
                "telefono_alt": "9531998877",
                "direccion": "Calle Hidalgo #14, Barrio Arriba",
                "comunidad": "Villa de Tamazulápam del Progreso",
                "referencias": "Casa de dos pisos portón gris frente a la miscelánea",
                "coordenadas_gps": "17.6745,-97.5712",
                "plan_id": planes_ids[0],
                "sector_id": sectores_ids[0],
                "ip_asignada": "192.168.30.10",
                "tipo_conexion": "simple_queue",
                "modalidad_cobro": "mensual",
                "mes_gratis": False,
            },
        )
        assert r_cli1.status_code == 201, f"Error creando cliente 1: {r_cli1.text}"
        cli1 = r_cli1.json()

        r_inst1 = await client.post(
            "/api/v1/ordenes/instalacion",
            headers=headers,
            json={
                "cliente_id": cli1["id"],
                "tecnico_id": tecnico_id,
                "concepto": "Instalación de Servicio de Internet Inalámbrico",
                "costo_mano_obra": 350.00,
                "observaciones": "Enlace limpio a Sector Chocaní (-54 dBm), mástil de 3m instalado en azotea.",
                "plan_id": planes_ids[0],
                "sector_id": sectores_ids[0],
                "ip_asignada": "192.168.30.10",
                "tipo_conexion": "simple_queue",
                "antena_producto_id": prod_ids["antena"],
                "antena_serie": "U7LTB5AC001",
                "antena_mac": "78:8A:20:AA:11:01",
                "router_producto_id": prod_ids["router"],
                "router_serie": "TPLC2099001",
                "router_mac": "50:C7:BF:BB:11:01",
                "cable_producto_id": prod_ids["cable"],
                "cable_metros": 25,
                "conectores_producto_id": prod_ids["conector"],
                "conectores_cant": 4,
            },
        )
        assert r_inst1.status_code == 201, f"Error en instalación 1: {r_inst1.text}"
        ord1 = r_inst1.json()

        r_cli2 = await client.post(
            "/api/v1/clientes",
            headers=headers,
            json={
                "tipo_cliente_id": 1,
                "nombre_completo": "María Elena Gómez Morales",
                "telefono": "9531456789",
                "direccion": "Av. Independencia #42, Centro",
                "comunidad": "Villa de Tamazulápam del Progreso",
                "referencias": "Junto a la farmacia San Jorge, fachada color crema",
                "coordenadas_gps": "17.6761,-97.5689",
                "plan_id": planes_ids[1],
                "sector_id": sectores_ids[1],
                "ip_asignada": "192.168.30.11",
                "tipo_conexion": "simple_queue",
                "modalidad_cobro": "mensual",
                "mes_gratis": False,
            },
        )
        assert r_cli2.status_code == 201, f"Error creando cliente 2: {r_cli2.text}"
        cli2 = r_cli2.json()

        r_inst2 = await client.post(
            "/api/v1/ordenes/instalacion",
            headers=headers,
            json={
                "cliente_id": cli2["id"],
                "tecnico_id": tecnico_id,
                "concepto": "Instalación de Servicio de Internet Inalámbrico",
                "costo_mano_obra": 350.00,
                "observaciones": "Conectada a sectorial LAP120 Yuyuza (-51 dBm), router en sala principal.",
                "plan_id": planes_ids[1],
                "sector_id": sectores_ids[1],
                "ip_asignada": "192.168.30.11",
                "tipo_conexion": "simple_queue",
                "antena_producto_id": prod_ids["antena"],
                "antena_serie": "U7LTB5AC002",
                "antena_mac": "78:8A:20:AA:11:02",
                "router_producto_id": prod_ids["router"],
                "router_serie": "TPLC2099002",
                "router_mac": "50:C7:BF:BB:11:02",
                "cable_producto_id": prod_ids["cable"],
                "cable_metros": 30,
                "conectores_producto_id": prod_ids["conector"],
                "conectores_cant": 4,
            },
        )
        assert r_inst2.status_code == 201, f"Error en instalación 2: {r_inst2.text}"
        ord2 = r_inst2.json()

        for ord_obj, cli_obj in ((ord1, cli1), (ord2, cli2)):
            r_odet = await client.get(f"/api/v1/ordenes/{ord_obj['id']}", headers=headers)
            assert r_odet.status_code == 200
            r_eqs = await client.get(f"/api/v1/ordenes/equipos-cliente/{cli_obj['id']}", headers=headers)
            assert r_eqs.status_code == 200

        print("Liquidando vale del técnico...")
        r_vale_check = await client.get(f"/api/v1/inventario/vales/{vale_id}", headers=headers)
        vale_actual = r_vale_check.json()
        detalles_liq = []
        for d in vale_actual["detalles"]:
            ent = float(d["cantidad_entregada"])
            usa = float(d["cantidad_utilizada"])
            dev = max(0.0, ent - usa)
            detalles_liq.append({
                "detalle_id": d["id"],
                "cantidad_utilizada": usa,
                "cantidad_devuelta": dev,
            })

        r_liq = await client.post(
            f"/api/v1/inventario/vales/{vale_id}/liquidar",
            headers=headers,
            json={
                "notas_liquidacion": "Liquidación al cierre de ruta: 2 instalaciones completadas, se reingresan 5 metros sobrantes de cable UTP.",
                "detalles": detalles_liq,
            },
        )
        assert r_liq.status_code == 200, f"Error liquidando vale: {r_liq.text}"

        print("Registrando pagos y recibos...")
        await client.patch(f"/api/v1/clientes/{cli1['id']}", headers=headers, json={"mes_gratis": False, "fecha_vencimiento": ayer})
        await client.patch(f"/api/v1/clientes/{cli2['id']}", headers=headers, json={"mes_gratis": False, "fecha_vencimiento": ayer})

        r_pago1 = await client.post(
            "/api/v1/pagos",
            headers=headers,
            json={
                "cliente_id": cli1["id"],
                "monto": 250.00,
                "meses": 1,
                "metodo_pago": "efectivo",
                "notas": "Pago de primera mensualidad Plan Básico 250",
            },
        )
        assert r_pago1.status_code == 201, f"Error registrando pago 1: {r_pago1.text}"
        pago1 = r_pago1.json()

        r_pago2 = await client.post(
            "/api/v1/pagos",
            headers=headers,
            json={
                "cliente_id": cli2["id"],
                "monto": 350.00,
                "meses": 1,
                "metodo_pago": "transferencia",
                "referencia_bancaria": "SPEI-BBVA-994812",
                "notas": "Pago de primera mensualidad Plan Hogar 350",
            },
        )
        assert r_pago2.status_code == 201, f"Error registrando pago 2: {r_pago2.text}"
        pago2 = r_pago2.json()

        for p_obj in (pago1, pago2):
            r_html1 = await client.get(f"/api/v1/pagos/{p_obj['id']}/imprimir?copias=1", headers=headers)
            assert r_html1.status_code == 200
            with open(os.path.join(out_dir, f"{p_obj['folio']}_recibo.html"), "w", encoding="utf-8") as f:
                f.write(r_html1.text)

            r_html2 = await client.get(f"/api/v1/pagos/{p_obj['id']}/imprimir?copias=2", headers=headers)
            assert r_html2.status_code == 200
            with open(os.path.join(out_dir, f"{p_obj['folio']}_doble_carta.html"), "w", encoding="utf-8") as f:
                f.write(r_html2.text)

        print("Probando corte y reactivación en MikroTik...")
        r_queues = await client.get(f"/api/v1/mikrotik/queues?router_id={router_id}", headers=headers)
        assert r_queues.status_code == 200

        r_susp = await client.post(
            "/api/v1/mikrotik/suspender",
            headers=headers,
            json={"ip": "192.168.30.11", "motivo": "Prueba operativa de corte por mora", "router_id": router_id},
        )
        assert r_susp.status_code == 200, f"Error suspendiendo IP: {r_susp.text}"

        r_diag_mora = await client.get(f"/api/v1/mikrotik/clientes/{cli2['id']}/diagnostico", headers=headers)
        assert r_diag_mora.status_code == 200
        assert r_diag_mora.json()["moroso"] is True

        r_reac = await client.post(
            "/api/v1/mikrotik/reactivar",
            headers=headers,
            json={"ip": "192.168.30.11", "router_id": router_id},
        )
        assert r_reac.status_code == 200, f"Error reactivando IP: {r_reac.text}"

        r_diag_ok = await client.get(f"/api/v1/mikrotik/clientes/{cli2['id']}/diagnostico", headers=headers)
        assert r_diag_ok.status_code == 200
        assert r_diag_ok.json()["moroso"] is False

        print("\nSimulación completada sin errores.")


if __name__ == "__main__":
    asyncio.run(ejecutar_simulacion())
