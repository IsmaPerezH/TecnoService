"""Limitador de peticiones por IP en memoria para proteger rutas sensibles."""

import asyncio
import time
from collections import defaultdict, deque
from typing import Callable
from fastapi import HTTPException, Request, status
from app.core.client_ip import obtener_ip_cliente

_registros: dict[str, deque] = defaultdict(deque)
_lock = asyncio.Lock()

_UMBRAL_PURGA = 5000
_VENTANA_MAX_SEGUNDOS = 3600


def _purgar_inactivos(ahora: float) -> None:
    """Borra registros viejos para evitar que el contador crezca sin límite en memoria."""
    limite = ahora - _VENTANA_MAX_SEGUNDOS
    for clave in [c for c, cola in _registros.items() if not cola or cola[-1] < limite]:
        del _registros[clave]
    while len(_registros) > _UMBRAL_PURGA:
        _registros.pop(next(iter(_registros)), None)


async def verificar_limite_clave(clave: str, max_peticiones: int, ventana_segundos: int) -> None:
    """Bloquea con error 429 si una clave supera el máximo de peticiones en la ventana."""
    ahora = time.monotonic()
    limite = ahora - ventana_segundos
    async with _lock:
        if len(_registros) > _UMBRAL_PURGA:
            _purgar_inactivos(ahora)
        cola = _registros[clave]
        while cola and cola[0] < limite:
            cola.popleft()
        if len(cola) >= max_peticiones:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Demasiadas solicitudes. Intente de nuevo más tarde.",
            )
        cola.append(ahora)


def rate_limit(max_peticiones: int, ventana_segundos: int, prefijo: str = "general") -> Callable:
    """Devuelve una dependencia de FastAPI que limita peticiones por IP para una ruta."""
    async def _dependencia(request: Request) -> None:
        clave = f"{prefijo}:{obtener_ip_cliente(request)}"
        await verificar_limite_clave(clave, max_peticiones, ventana_segundos)

    return _dependencia
