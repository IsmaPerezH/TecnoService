"""Revisa y cambia las contraseñas por defecto de las cuentas iniciales."""

import asyncio
import logging
import secrets
import string
from sqlalchemy import select
from app.core.security import verificar_clave, cifrar_clave
from app.models.usuarios import Usuario

logger = logging.getLogger(__name__)

CREDENCIALES_POR_DEFECTO = {
    "admin": "admin123",
    "sistema": "sistema123",
    "tecnico1": "tecnico123",
}

_ALFABETO = string.ascii_letters + string.digits + ".-_#*+"


def generar_password_fuerte(longitud: int = 18) -> str:
    """Genera una contraseña aleatoria segura con letras, números y símbolos."""
    return "".join(secrets.choice(_ALFABETO) for _ in range(longitud))


async def advertir_credenciales_por_defecto(db) -> list[str]:
    """Cambia la clave inicial de 'sistema' y avisa si otras cuentas aún usan su clave por defecto."""
    res = await db.execute(
        select(Usuario).where(Usuario.nombre_usuario.in_(list(CREDENCIALES_POR_DEFECTO)))
    )
    usuarios = res.scalars().all()

    inseguros = []
    rotado_sistema = False
    for usuario in usuarios:
        clave_inicial = CREDENCIALES_POR_DEFECTO.get(usuario.nombre_usuario)
        if clave_inicial and verificar_clave(clave_inicial, usuario.contrasena_hash):
            if usuario.nombre_usuario == "sistema":
                usuario.contrasena_hash = cifrar_clave(generar_password_fuerte(24))
                rotado_sistema = True
            else:
                inseguros.append(usuario.nombre_usuario)

    if rotado_sistema:
        await db.commit()
        logger.info("Contraseña inicial de la cuenta 'sistema' rotada.")

    if inseguros:
        logger.warning(
            "Usuarios con contraseña por defecto activa (ejecutar python -m app.core.bootstrap): %s",
            ", ".join(inseguros),
        )
    return inseguros


async def rotar_credenciales_iniciales(db) -> dict[str, str]:
    """Reemplaza por contraseñas nuevas todas las cuentas que aún tengan la clave inicial."""
    res = await db.execute(
        select(Usuario).where(Usuario.nombre_usuario.in_(list(CREDENCIALES_POR_DEFECTO)))
    )
    usuarios = res.scalars().all()

    nuevas: dict[str, str] = {}
    for usuario in usuarios:
        clave_inicial = CREDENCIALES_POR_DEFECTO.get(usuario.nombre_usuario)
        if clave_inicial and verificar_clave(clave_inicial, usuario.contrasena_hash):
            nueva = generar_password_fuerte()
            usuario.contrasena_hash = cifrar_clave(nueva)
            nuevas[usuario.nombre_usuario] = nueva

    await db.commit()
    return nuevas


async def _main() -> None:
    """Ejecuta el cambio de contraseñas iniciales desde la consola y las muestra en pantalla."""
    from app.database import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        nuevas = await rotar_credenciales_iniciales(db)

    if not nuevas:
        print("No hay usuarios con contraseña por defecto.")
        return

    print("Credenciales rotadas:")
    for usuario, password in nuevas.items():
        print(f"  {usuario} -> {password}")


if __name__ == "__main__":
    asyncio.run(_main())
