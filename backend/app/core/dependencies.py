import re
from enum import IntEnum
from typing import Annotated, Optional
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.config import settings
from app.database import get_db
from app.core.security import decode_token, esta_token_revocado, firma_version_password
from app.models.usuarios import Usuario

COOKIE_TOKEN_NAME = "tsee_access_token"
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_DEV_ORIGIN_RE = re.compile(
    r"^https?://("
    r"localhost|127\.0\.0\.1"
    r"|192\.168\.\d{1,3}\.\d{1,3}"
    r"|10\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"|172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3}"
    r"|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}"
    r"|[a-zA-Z0-9-]+\.local"
    r")(:\d+)?$"
)


class RolIdEnum(IntEnum):
    ADMINISTRADOR = 1
    TECNICO = 2
    COBRANZA_VENTAS = 3


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)

DBSession = Annotated[AsyncSession, Depends(get_db)]


def _origen_csrf_valido(request: Request) -> bool:
    if request.headers.get("x-requested-with"):
        return True
    origin = (request.headers.get("origin") or "").strip().rstrip("/")
    if not origin:
        return False
    permitidos = {o.rstrip("/") for o in settings.cors_origins}
    if origin in permitidos:
        return True
    if settings.is_development and _DEV_ORIGIN_RE.match(origin):
        return True
    return False


def _extraer_token(request: Optional[Request], bearer_token: Optional[str]) -> Optional[str]:
    if bearer_token:
        return bearer_token
    if request is not None:
        cookie_tok = request.cookies.get(COOKIE_TOKEN_NAME)
        if cookie_tok:
            if request.method.upper() not in _SAFE_METHODS and not _origen_csrf_valido(request):
                return None
            return cookie_tok
    return None


async def get_current_user(
    request: Request,
    token: Annotated[Optional[str], Depends(oauth2_scheme)],
    db: DBSession,
) -> Usuario:
    err_auth = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="No se pudo validar las credenciales",
        headers={"WWW-Authenticate": "Bearer"},
    )
    raw_token = _extraer_token(request, token)
    if not raw_token:
        raise err_auth
    try:
        payload = decode_token(raw_token)
        username: str | None = payload.get("sub")
        if username is None or esta_token_revocado(payload.get("jti")):
            raise err_auth
    except JWTError:
        raise err_auth

    res = await db.execute(
        select(Usuario).options(selectinload(Usuario.rol)).where(Usuario.nombre_usuario == username)
    )
    user = res.scalar_one_or_none()
    if user is None or not user.activo:
        raise err_auth

    pwd_v = payload.get("pwd_v")
    if not pwd_v or pwd_v != firma_version_password(user.contrasena_hash):
        raise err_auth

    if user.rol_id is None:
        raise err_auth
    return user


async def get_optional_user(
    request: Request,
    token: Annotated[Optional[str], Depends(oauth2_scheme)],
    db: DBSession,
) -> Optional[Usuario]:
    raw_token = _extraer_token(request, token)
    if not raw_token:
        return None
    try:
        payload = decode_token(raw_token)
        username: str | None = payload.get("sub")
        if not username or esta_token_revocado(payload.get("jti")):
            return None
        res = await db.execute(select(Usuario).where(Usuario.nombre_usuario == username))
        user = res.scalar_one_or_none()
        if not user or not user.activo:
            return None
        if user.rol_id is None:
            return None
        pwd_v = payload.get("pwd_v")
        if not pwd_v or pwd_v != firma_version_password(user.contrasena_hash):
            return None
        return user
    except JWTError:
        return None


def require_roles(*allowed_roles: RolIdEnum):
    permitidos = {int(r) for r in allowed_roles}

    async def _checker(current_user: Annotated[Usuario, Depends(get_current_user)]) -> Usuario:
        if current_user.rol_id not in permitidos:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tienes permiso para realizar esta acción",
            )
        return current_user

    return _checker


async def get_current_admin(
    current_user: Annotated[Usuario, Depends(get_current_user)],
) -> Usuario:
    if current_user.rol_id != RolIdEnum.ADMINISTRADOR:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tienes permiso para realizar esta accion",
        )
    return current_user


CurrentUser = Annotated[Usuario, Depends(get_current_user)]
CurrentAdmin = Annotated[Usuario, Depends(get_current_admin)]
OptionalUser = Annotated[Optional[Usuario], Depends(get_optional_user)]
CobranzaUser = Annotated[Usuario, Depends(require_roles(RolIdEnum.ADMINISTRADOR, RolIdEnum.COBRANZA_VENTAS))]
TecnicoUser = Annotated[Usuario, Depends(require_roles(RolIdEnum.ADMINISTRADOR, RolIdEnum.TECNICO))]
