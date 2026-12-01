"""Obtiene la IP real del cliente HTTP respetando proxies confiables."""

import ipaddress
from functools import lru_cache
from typing import Optional, Union
from fastapi import Request
from app.config import settings

_Red = Union[ipaddress.IPv4Network, ipaddress.IPv6Network]


@lru_cache()
def _redes_confiables() -> tuple[_Red, ...]:
    """Convierte las redes de proxies confiables configuradas en objetos de red válidos."""
    redes = []
    for valor in settings.TRUSTED_PROXIES.split(","):
        valor = valor.strip()
        if not valor:
            continue
        try:
            redes.append(ipaddress.ip_network(valor, strict=False))
        except ValueError:
            continue
    return tuple(redes)


def _leer_ip(valor: Optional[str]) -> Optional[str]:
    """Valida y limpia una dirección IP, o devuelve None si no tiene formato válido."""
    if not valor:
        return None
    try:
        return str(ipaddress.ip_address(valor.strip()))
    except ValueError:
        return None


def _es_confiable(ip: Optional[str], redes: tuple[_Red, ...]) -> bool:
    """Comprueba si una IP pertenece a alguna de las redes confiables."""
    if not ip:
        return False
    direccion = ipaddress.ip_address(ip)
    return any(direccion in red for red in redes)


def obtener_ip_cliente(request: Request, redes: Optional[tuple[_Red, ...]] = None) -> str:
    """Devuelve la IP real del visitante, leyendo cabeceras solo si viene de un proxy confiable."""
    redes = _redes_confiables() if redes is None else redes
    cliente = getattr(request, "client", None)

    if cliente and getattr(cliente, "port", None) == 0:
        ip_directa: Optional[str] = "127.0.0.1"
    else:
        ip_directa = _leer_ip(cliente.host if cliente else None)

    if not ip_directa:
        return "desconocido"
    if not redes or not _es_confiable(ip_directa, redes):
        return ip_directa

    cadena = [_leer_ip(p) for p in (request.headers.get("x-forwarded-for") or "").split(",")]
    for ip in reversed([p for p in cadena if p]):
        if not _es_confiable(ip, redes):
            return ip

    return _leer_ip(request.headers.get("x-real-ip")) or ip_directa
