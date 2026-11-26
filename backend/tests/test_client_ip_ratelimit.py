import asyncio
import ipaddress
import os
from types import SimpleNamespace
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException

os.environ.setdefault("ENCRYPTION_KEY", Fernet.generate_key().decode())
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:x@localhost/x")
os.environ.setdefault("SECRET_KEY", "pytest_secret_key_for_unit_testing_tsee_2026")

from app.core import ratelimit  # noqa: E402
from app.core.client_ip import obtener_ip_cliente  # noqa: E402

PROXY = (ipaddress.ip_network("10.0.0.5/32"),)


def _req(ip_directa, xff=None, real_ip=None):
    headers = {}
    if xff:
        headers["x-forwarded-for"] = xff
    if real_ip:
        headers["x-real-ip"] = real_ip
    return SimpleNamespace(client=SimpleNamespace(host=ip_directa), headers=headers)


class TestObtenerIpCliente:
    def test_sin_proxies_ignora_cabeceras_falsificadas(self):
        r = _req("200.1.1.1", xff="1.2.3.4", real_ip="5.6.7.8")
        assert obtener_ip_cliente(r, redes=()) == "200.1.1.1"

    def test_cliente_no_confiable_no_puede_falsificar(self):
        r = _req("200.1.1.1", xff="1.2.3.4")
        assert obtener_ip_cliente(r, redes=PROXY) == "200.1.1.1"

    def test_proxy_confiable_usa_ip_real(self):
        r = _req("10.0.0.5", xff="190.10.10.10")
        assert obtener_ip_cliente(r, redes=PROXY) == "190.10.10.10"

    def test_proxy_confiable_ignora_saltos_inyectados_por_el_cliente(self):
        r = _req("10.0.0.5", xff="1.1.1.1, 190.10.10.10")
        assert obtener_ip_cliente(r, redes=PROXY) == "190.10.10.10"

    def test_valores_basura_no_rompen(self):
        r = _req("10.0.0.5", xff="no-es-ip, <script>")
        assert obtener_ip_cliente(r, redes=PROXY) == "10.0.0.5"
        assert obtener_ip_cliente(SimpleNamespace(client=None, headers={}), redes=()) == "desconocido"

    def test_revierte_reescritura_de_uvicorn_en_localhost_si_no_es_proxy_confiable(self):
        r = SimpleNamespace(
            client=SimpleNamespace(host="9.9.9.9", port=0),
            headers={"x-forwarded-for": "9.9.9.9"},
        )
        assert obtener_ip_cliente(r, redes=()) == "127.0.0.1"
        proxy_local = (ipaddress.ip_network("127.0.0.1/32"),)
        assert obtener_ip_cliente(r, redes=proxy_local) == "9.9.9.9"


class TestRateLimit:
    def setup_method(self):
        ratelimit._registros.clear()

    def test_bloquea_tras_el_limite_aunque_cambie_x_forwarded_for(self):
        dep = ratelimit.rate_limit(3, 60, "prueba")

        async def correr():
            for i in range(3):
                await dep(_req("200.1.1.1", xff=f"9.9.9.{i}"))
            with pytest.raises(HTTPException) as exc:
                await dep(_req("200.1.1.1", xff="9.9.9.250"))
            assert exc.value.status_code == 429

        asyncio.run(correr())

    def test_ips_distintas_tienen_contadores_separados(self):
        dep = ratelimit.rate_limit(1, 60, "prueba2")

        async def correr():
            await dep(_req("200.1.1.1"))
            await dep(_req("200.1.1.2"))

        asyncio.run(correr())

    def test_purga_claves_inactivas(self):
        ratelimit._registros["viejo:1.1.1.1"].append(0.0)
        ratelimit._purgar_inactivos(ahora=ratelimit._VENTANA_MAX_SEGUNDOS + 10)
        assert "viejo:1.1.1.1" not in ratelimit._registros
