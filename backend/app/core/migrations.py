"""Ejecuta las migraciones de Alembic al iniciar la aplicación."""

import asyncio
from pathlib import Path

from alembic import command
from alembic.config import Config

_BACKEND_DIR = Path(__file__).resolve().parents[2]


def _ejecutar_upgrade() -> None:
    """Configura Alembic con rutas absolutas y aplica la última revisión."""
    config = Config(str(_BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(_BACKEND_DIR / "migrations"))
    config.set_main_option("prepend_sys_path", str(_BACKEND_DIR))
    command.upgrade(config, "head")


async def aplicar_migraciones() -> None:
    """Aplica las migraciones pendientes sin bloquear el bucle de eventos."""
    await asyncio.to_thread(_ejecutar_upgrade)
