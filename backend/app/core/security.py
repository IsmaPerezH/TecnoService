from datetime import datetime, timedelta, timezone
from typing import Optional
import hashlib
import hmac
import time
import uuid
import bcrypt
from jose import jwt
from app.config import settings

# Hash señuelo para igualar tiempos de respuesta en login cuando el usuario no existe
DUMMY_PASSWORD_HASH: str = bcrypt.hashpw(b"tsee_dummy_timing_protection", bcrypt.gensalt()).decode("utf-8")

_revoked_jtis: dict[str, float] = {}

PORTAL_TOKEN_MINUTOS = 120
_TIPO_TOKEN_PORTAL = "portal_cliente"


def _normalizar_password_bytes(plain_password: str) -> bytes:
    pwd_bytes = plain_password.encode("utf-8")
    if len(pwd_bytes) > 72:
        pwd_bytes = hashlib.sha256(pwd_bytes).hexdigest().encode("ascii")
    return pwd_bytes


def hash_password(plain_password: str) -> str:
    pwd_bytes = _normalizar_password_bytes(plain_password)
    return bcrypt.hashpw(pwd_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        pwd_bytes = _normalizar_password_bytes(plain_password)
        return bcrypt.checkpw(pwd_bytes, hashed_password.encode("utf-8"))
    except Exception:
        return False


def firma_version_password(hashed_password: Optional[str]) -> str:
    if not hashed_password:
        return ""
    return hashlib.sha256(hashed_password.encode("utf-8")).hexdigest()[:12]


def revocar_token_jti(jti: Optional[str], exp_timestamp: Optional[float] = None) -> None:
    if not jti:
        return
    ahora = time.time()
    if len(_revoked_jtis) > 2000:
        for k in [k for k, v in _revoked_jtis.items() if v < ahora]:
            del _revoked_jtis[k]
    _revoked_jtis[jti] = exp_timestamp or (ahora + settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60)


def esta_token_revocado(jti: Optional[str]) -> bool:
    if not jti:
        return False
    exp = _revoked_jtis.get(jti)
    if exp is None:
        return False
    if exp < time.time():
        _revoked_jtis.pop(jti, None)
        return False
    return True


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.setdefault("jti", uuid.uuid4().hex)
    to_encode["exp"] = expire
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])


def _clave_recibo() -> bytes:
    return hashlib.sha256(b"tsee-recibo-hmac-v1:" + settings.SECRET_KEY.encode("utf-8")).digest()


def generar_firma_recibo(pago_id: int) -> str:
    msg = f"tsee-recibo-v1:{pago_id}".encode("utf-8")
    return hmac.new(_clave_recibo(), msg, hashlib.sha256).hexdigest()[:24]


def verificar_firma_recibo(pago_id: int, firma: Optional[str]) -> bool:
    if not firma:
        return False
    return hmac.compare_digest(generar_firma_recibo(pago_id), firma.strip())


def _clave_portal() -> str:
    return hashlib.sha256(b"tsee-portal-jwt-v1:" + settings.SECRET_KEY.encode("utf-8")).hexdigest()


def crear_token_portal(cliente_id: int) -> str:
    expira = datetime.now(timezone.utc) + timedelta(minutes=PORTAL_TOKEN_MINUTOS)
    claims = {"sub": str(cliente_id), "tipo": _TIPO_TOKEN_PORTAL, "exp": expira}
    return jwt.encode(claims, _clave_portal(), algorithm=settings.ALGORITHM)


def verificar_token_portal(token: Optional[str]) -> Optional[int]:
    if not token:
        return None
    try:
        payload = jwt.decode(token.strip(), _clave_portal(), algorithms=[settings.ALGORITHM])
    except Exception:
        return None
    if payload.get("tipo") != _TIPO_TOKEN_PORTAL:
        return None
    try:
        return int(payload.get("sub"))
    except (TypeError, ValueError):
        return None


def comparar_secreto(proporcionado: Optional[str], esperado: Optional[str]) -> bool:
    if not proporcionado or not esperado:
        return False
    return hmac.compare_digest(proporcionado.strip().encode("utf-8"), esperado.strip().encode("utf-8"))


def es_hash_bcrypt(valor: Optional[str]) -> bool:
    return bool(valor and valor.startswith(("$2b$", "$2a$", "$2y$")) and len(valor) >= 59)


def hash_portal_password(plain_password: Optional[str]) -> Optional[str]:
    if plain_password is None:
        return None
    limpio = plain_password.strip()
    if not limpio:
        return None
    if es_hash_bcrypt(limpio):
        return limpio
    return hash_password(limpio)


def verify_portal_password(plain_password: Optional[str], stored_password: Optional[str]) -> bool:
    candidato = (plain_password or "").strip()
    if not candidato or not stored_password:
        verify_password(candidato or "dummy", DUMMY_PASSWORD_HASH)
        return False
    if es_hash_bcrypt(stored_password):
        return verify_password(candidato, stored_password)
    verify_password(candidato, DUMMY_PASSWORD_HASH)
    return comparar_secreto(candidato, stored_password)
