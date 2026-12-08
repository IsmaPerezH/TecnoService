"""Funciones para contraseñas, sesiones de usuarios, recibos y acceso al portal."""

from datetime import datetime, timedelta, timezone
from typing import Optional
import hashlib
import hmac
import time
import uuid
import bcrypt
from jose import jwt
from app.config import settings

# Contraseña de prueba para que el login tarde lo mismo si el usuario no existe
DUMMY_PASSWORD_HASH: str = bcrypt.hashpw(b"tsee_dummy_timing_protection", bcrypt.gensalt()).decode("utf-8")

# Guarda las sesiones que se cerraron antes de vencer para no volver a aceptarlas
_revoked_jtis: dict[str, float] = {}

PORTAL_TOKEN_MINUTOS = 120
_TIPO_TOKEN_PORTAL = "portal_cliente"


def _normalizar_password_bytes(plain_password: str) -> bytes:
    """Acorta la contraseña si pasa de 72 bytes para que bcrypt no la corte."""
    pwd_bytes = plain_password.encode("utf-8")
    if len(pwd_bytes) > 72:
        pwd_bytes = hashlib.sha256(pwd_bytes).hexdigest().encode("ascii")
    return pwd_bytes


def cifrar_clave(plain_password: str) -> str:
    """Convierte una contraseña en texto seguro para guardarla en la base de datos."""
    pwd_bytes = _normalizar_password_bytes(plain_password)
    return bcrypt.hashpw(pwd_bytes, bcrypt.gensalt()).decode("utf-8")


def verificar_clave(plain_password: str, hashed_password: str) -> bool:
    """Comprueba si la contraseña escrita coincide con la guardada."""
    try:
        pwd_bytes = _normalizar_password_bytes(plain_password)
        return bcrypt.checkpw(pwd_bytes, hashed_password.encode("utf-8"))
    except Exception:
        return False


def firma_version_password(hashed_password: Optional[str]) -> str:
    """Crea un código corto de la contraseña actual para cerrar sesiones viejas si se cambia."""
    if not hashed_password:
        return ""
    return hashlib.sha256(hashed_password.encode("utf-8")).hexdigest()[:12]


def revocar_token_jti(jti: Optional[str], exp_timestamp: Optional[float] = None) -> None:
    """Guarda una sesión como cerrada y limpia las vencidas si se acumulan más de 2000."""
    if not jti:
        return
    ahora = time.time()
    if len(_revoked_jtis) > 2000:
        for k in [k for k, v in _revoked_jtis.items() if v < ahora]:
            del _revoked_jtis[k]
    _revoked_jtis[jti] = exp_timestamp or (ahora + settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60)


def esta_token_revocado(jti: Optional[str]) -> bool:
    """Revisa si una sesión ya fue cerrada y borra el registro si ya venció."""
    if not jti:
        return False
    exp = _revoked_jtis.get(jti)
    if exp is None:
        return False
    if exp < time.time():
        _revoked_jtis.pop(jti, None)
        return False
    return True


def crear_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Crea un token de sesión con identificador único y fecha de vencimiento."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.setdefault("jti", uuid.uuid4().hex)
    to_encode["exp"] = expire
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decodificar_token(token: str) -> dict:
    """Valida un token de sesión y devuelve los datos guardados dentro."""
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])


def _clave_recibo() -> bytes:
    """Genera una clave aparte solo para firmar recibos de pago."""
    return hashlib.sha256(b"tsee-recibo-hmac-v1:" + settings.SECRET_KEY.encode("utf-8")).digest()


def generar_firma_recibo(pago_id: int) -> str:
    """Crea un código de verificación para confirmar que un recibo es auténtico."""
    msg = f"tsee-recibo-v1:{pago_id}".encode("utf-8")
    return hmac.new(_clave_recibo(), msg, hashlib.sha256).hexdigest()[:24]


def verificar_firma_recibo(pago_id: int, firma: Optional[str]) -> bool:
    """Revisa que el código de verificación de un recibo sea válido."""
    if not firma:
        return False
    return hmac.compare_digest(generar_firma_recibo(pago_id), firma.strip())


def _clave_portal() -> str:
    """Genera una clave aparte para que los tokens del portal no sirvan en el panel interno."""
    return hashlib.sha256(b"tsee-portal-jwt-v1:" + settings.SECRET_KEY.encode("utf-8")).hexdigest()


def crear_token_portal(cliente_id: int, portal_password_hash: Optional[str] = None) -> str:
    """Crea un token temporal de 2 horas para que un cliente consulte su portal."""
    expira = datetime.now(timezone.utc) + timedelta(minutes=PORTAL_TOKEN_MINUTOS)
    claims = {
        "sub": str(cliente_id),
        "tipo": _TIPO_TOKEN_PORTAL,
        "pwd_v": firma_version_password(portal_password_hash),
        "exp": expira,
    }
    return jwt.encode(claims, _clave_portal(), algorithm=settings.ALGORITHM)


def verificar_token_portal(
    token: Optional[str], expected_password_hash: Optional[str] = None
) -> Optional[int]:
    """Valida el token del portal y devuelve el ID del cliente, o None si no sirve."""
    if not token:
        return None
    try:
        payload = jwt.decode(token.strip(), _clave_portal(), algorithms=[settings.ALGORITHM])
    except Exception:
        return None
    if payload.get("tipo") != _TIPO_TOKEN_PORTAL:
        return None
    if expected_password_hash is not None:
        if payload.get("pwd_v") != firma_version_password(expected_password_hash):
            return None
    try:
        return int(payload.get("sub"))
    except (TypeError, ValueError):
        return None


def comparar_secreto(proporcionado: Optional[str], esperado: Optional[str]) -> bool:
    """Compara dos claves de forma segura ignorando espacios al inicio y al final."""
    if not proporcionado or not esperado:
        return False
    return hmac.compare_digest(proporcionado.strip().encode("utf-8"), esperado.strip().encode("utf-8"))


def es_hash_bcrypt(valor: Optional[str]) -> bool:
    """Revisa si el texto ya está cifrado como contraseña guardada."""
    return bool(valor and valor.startswith(("$2b$", "$2a$", "$2y$")) and len(valor) >= 59)


def cifrar_clave_portal(plain_password: Optional[str]) -> Optional[str]:
    """Cifra la clave del portal solo si aún está en texto normal."""
    if plain_password is None:
        return None
    limpio = plain_password.strip()
    if not limpio:
        return None
    if es_hash_bcrypt(limpio):
        return limpio
    return cifrar_clave(limpio)


def verificar_clave_portal(plain_password: Optional[str], stored_password: Optional[str]) -> bool:
    """Valida la clave del portal, tanto si está cifrada como si es antigua sin cifrar."""
    candidato = (plain_password or "").strip()
    if not candidato or not stored_password:
        verificar_clave(candidato or "dummy", DUMMY_PASSWORD_HASH)
        return False
    if es_hash_bcrypt(stored_password):
        return verificar_clave(candidato, stored_password)
    # Si la clave vieja está sin cifrar, iguala el tiempo de respuesta antes de comparar
    verificar_clave(candidato, DUMMY_PASSWORD_HASH)
    return comparar_secreto(candidato, stored_password)
