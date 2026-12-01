"""Endpoints de inicio de sesión, perfil del usuario actual y cambio de contraseña."""

import asyncio
from typing import Annotated, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models.usuarios import Usuario
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    verificar_clave,
    cifrar_clave,
    crear_token,
    decodificar_token,
    firma_version_password,
    revocar_token_jti,
)
from app.core.dependencies import (
    COOKIE_TOKEN_NAME,
    UsuarioActual,
    DBSession,
    oauth2_scheme,
    _extraer_token,
)
from app.core.ratelimit import rate_limit, verificar_limite_clave
from app.schemas.auth import Token
from app.schemas.usuarios import UsuarioConRol, PerfilUpdate, CambiarPassword
from app.config import settings

router = APIRouter(prefix="/auth", tags=["Autenticacion"])


def _emitir_token_y_cookie(response: Response, usuario: Usuario) -> tuple[str, int]:
    """Genera el token de sesión del usuario y lo guarda en la cookie."""
    max_age_sec = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    token = crear_token(data={
        "sub": usuario.nombre_usuario,
        "rol_id": usuario.rol_id,
        "pwd_v": firma_version_password(usuario.contrasena_hash),
    })
    response.set_cookie(
        key=COOKIE_TOKEN_NAME,
        value=token,
        max_age=max_age_sec,
        httponly=True,
        secure=not settings.is_development,
        samesite="lax",
        path="/",
    )
    return token, max_age_sec


@router.post("/login", response_model=Token)
async def login(
    response: Response,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: AsyncSession = Depends(get_db),
    _rl: None = Depends(rate_limit(40, 60, "login")),
) -> Token:
    """Inicia sesión con usuario y contraseña y emite el token de acceso."""
    username_norm = (form_data.username or "").strip().lower()
    if username_norm:
        await verificar_limite_clave(f"login_user:{username_norm}", 6, 60)

    result = await db.execute(select(Usuario).where(Usuario.nombre_usuario == form_data.username))
    usuario = result.scalar_one_or_none()

    # Verifica contra una clave ficticia si el usuario no existe para no revelar usuarios válidos
    hash_objetivo = usuario.contrasena_hash if usuario else DUMMY_PASSWORD_HASH
    password_valida = await asyncio.to_thread(verificar_clave, form_data.password, hash_objetivo)
    if not usuario or not password_valida:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario o contrasena incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if usuario.rol_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta cuenta no tiene acceso al panel administrativo.",
        )

    if not usuario.activo:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cuenta desactivada. Contacta al administrador.",
        )

    token, max_age_sec = _emitir_token_y_cookie(response, usuario)
    return Token(access_token=token, token_type="bearer", expires_in=max_age_sec)


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    token: Annotated[Optional[str], Depends(oauth2_scheme)],
):
    """Cierra la sesión actual, invalida el token y borra la cookie."""
    raw_token = _extraer_token(request, token)
    if raw_token:
        try:
            payload = decodificar_token(raw_token)
            revocar_token_jti(payload.get("jti"), payload.get("exp"))
        except Exception:
            pass
    response.delete_cookie(key=COOKIE_TOKEN_NAME, path="/", samesite="lax")
    return {"mensaje": "Sesión cerrada correctamente"}


@router.get("/me", response_model=UsuarioConRol)
async def mi_perfil(usuario_actual: UsuarioActual) -> UsuarioConRol:
    """Devuelve los datos y el rol del usuario autenticado."""
    return UsuarioConRol.desde_modelo(usuario_actual)


@router.put("/me", response_model=UsuarioConRol)
async def actualizar_mi_perfil(
    datos: PerfilUpdate,
    usuario_actual: UsuarioActual,
    db: DBSession,
) -> UsuarioConRol:
    """Actualiza el nombre, apellido y correo del usuario autenticado."""
    if datos.correo.lower() != usuario_actual.correo.lower():
        existe_correo = await db.execute(
            select(Usuario).where(
                func.lower(Usuario.correo) == datos.correo.strip().lower(),
                Usuario.id != usuario_actual.id,
            )
        )
        if existe_correo.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El correo electrónico ya está registrado por otro usuario",
            )

    usuario_actual.nombre = datos.nombre.strip()
    usuario_actual.apellido = datos.apellido.strip()
    usuario_actual.correo = datos.correo.strip().lower()

    await db.commit()
    res = await db.execute(select(Usuario).options(selectinload(Usuario.rol)).where(Usuario.id == usuario_actual.id))
    return UsuarioConRol.desde_modelo(res.scalar_one())


@router.put("/me/password")
async def cambiar_mi_password(
    response: Response,
    datos: CambiarPassword,
    usuario_actual: UsuarioActual,
    db: DBSession,
    _rl: None = Depends(rate_limit(5, 60, "cambiar_password")),
):
    """Cambia la contraseña del usuario actual y renueva su sesión."""
    if not await asyncio.to_thread(verificar_clave, datos.contrasena_actual, usuario_actual.contrasena_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La contraseña actual no es correcta",
        )
    if datos.contrasena_actual == datos.nueva_contrasena:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La nueva contraseña debe ser diferente a la actual",
        )

    usuario_actual.contrasena_hash = await asyncio.to_thread(cifrar_clave, datos.nueva_contrasena)
    await db.commit()

    nuevo_token, _ = _emitir_token_y_cookie(response, usuario_actual)
    return {"mensaje": "Contraseña actualizada exitosamente", "access_token": nuevo_token, "token_type": "bearer"}
