"""Cifra y descifra claves sensibles (routers y accesos) de forma reversible."""

from functools import lru_cache
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import String
from sqlalchemy.types import TypeDecorator
from app.config import settings


@lru_cache()
def _fernet() -> Fernet:
    """Prepara el cifrador usando la clave configurada en el entorno."""
    return Fernet(settings.ENCRYPTION_KEY.encode())


def encrypt_secret(plaintext: str) -> str:
    """Cifra un texto para guardarlo protegido en la base de datos."""
    if not plaintext:
        return plaintext
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt_secret(token: str) -> str:
    """Recupera el texto original a partir de un valor cifrado."""
    if not token:
        return token
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("No se pudo descifrar la credencial con ENCRYPTION_KEY.") from exc


def is_encrypted(value: str) -> bool:
    """Indica si el texto ya parece estar cifrado con Fernet."""
    return bool(value and value.startswith("gAAAAA"))


def cifrar_opcional(texto: str | None) -> str | None:
    """Cifra un texto opcional solo si tiene contenido y aún no está cifrado."""
    if not texto:
        return None
    limpio = texto.strip()
    if not limpio:
        return None
    return limpio if is_encrypted(limpio) else encrypt_secret(limpio)


def descifrar_opcional(valor: str | None) -> str | None:
    """Descifra un valor opcional y devuelve None si está vacío o no se puede leer."""
    if not valor:
        return None
    if not is_encrypted(valor):
        return valor
    try:
        return decrypt_secret(valor)
    except ValueError:
        return None


class EncryptedString(TypeDecorator):
    """Tipo de columna de SQLAlchemy que cifra al guardar y descifra al leer automáticamente."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        """Cifra el valor antes de enviarlo a la base de datos."""
        if value is None or value == "":
            return value
        return value if is_encrypted(value) else encrypt_secret(value)

    def process_result_value(self, value, dialect):
        """Descifra el valor cuando se consulta desde la base de datos."""
        if value is None or value == "" or not is_encrypted(value):
            return value
        try:
            return decrypt_secret(value)
        except ValueError:
            return None
