from functools import lru_cache
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import String
from sqlalchemy.types import TypeDecorator
from app.config import settings


@lru_cache()
def _fernet() -> Fernet:
    return Fernet(settings.ENCRYPTION_KEY.encode())


def encrypt_secret(plaintext: str) -> str:
    if not plaintext:
        return plaintext
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt_secret(token: str) -> str:
    if not token:
        return token
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise ValueError("No se pudo descifrar la credencial con ENCRYPTION_KEY.") from exc


def is_encrypted(value: str) -> bool:
    return bool(value and value.startswith("gAAAAA"))


def cifrar_opcional(texto: str | None) -> str | None:
    if not texto:
        return None
    limpio = texto.strip()
    if not limpio:
        return None
    return limpio if is_encrypted(limpio) else encrypt_secret(limpio)


def descifrar_opcional(valor: str | None) -> str | None:
    if not valor:
        return None
    if not is_encrypted(valor):
        return valor
    try:
        return decrypt_secret(valor)
    except ValueError:
        return None


class EncryptedString(TypeDecorator):
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None or value == "":
            return value
        return value if is_encrypted(value) else encrypt_secret(value)

    def process_result_value(self, value, dialect):
        if value is None or value == "" or not is_encrypted(value):
            return value
        try:
            return decrypt_secret(value)
        except ValueError:
            return None
