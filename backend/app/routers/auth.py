import asyncio
from typing import Annotated, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models.usuarios import Usuario, TipoCuentaEnum
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    verify_password,
    hash_password,
    create_access_token,
    decode_token,
    firma_version_password,
    revocar_token_jti,
)
from app.core.dependencies import (
    COOKIE_TOKEN_NAME,
    CurrentUser,
    DBSession,
    oauth2_scheme,
    _extraer_token,
)
from app.core.ratelimit import rate_limit, verificar_limite_clave
from app.schemas.auth import Token
from app.schemas.usuarios import UsuarioConRol, PerfilUpdate, CambiarPassword
from app.config import settings

router = APIRouter(prefix="/auth", tags=["Autenticacion"])


@router.post("/login", response_model=Token)
async def login(
    response: Response,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: AsyncSession = Depends(get_db),
    _rl: None = Depends(rate_limit(10, 60, "login")),
) -> Token:
    username_norm = (form_data.username or "").strip().lower()
    if username_norm:
        await verificar_limite_clave(f"login_user:{username_norm}", 6, 60)

    result = await db.execute(select(Usuario).where(Usuario.nombre_usuario == form_data.username))
    usuario = result.scalar_one_or_none()

    hash_objetivo = usuario.contrasena_hash if usuario else DUMMY_PASSWORD_HASH
    password_valida = await asyncio.to_thread(verify_password, form_data.password, hash_objetivo)
    if not usuario or not password_valida:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario o contrasena incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if usuario.tipo_cuenta != TipoCuentaEnum.personal or usuario.rol_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta cuenta no tiene acceso al panel administrativo.",
        )

    if not usuario.activo:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cuenta desactivada. Contacta al administrador.",
        )

    max_age_sec = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    token = create_access_token(data={
        "sub": usuario.nombre_usuario,
        "rol_id": usuario.rol_id,
        "tipo": usuario.tipo_cuenta.value,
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

    return Token(
        access_token=token,
        token_type="bearer",
        expires_in=max_age_sec,
    )


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    token: Annotated[Optional[str], Depends(oauth2_scheme)],
):
    raw_token = _extraer_token(request, token)
    if raw_token:
        try:
            payload = decode_token(raw_token)
            revocar_token_jti(payload.get("jti"), payload.get("exp"))
        except Exception:
            pass
    response.delete_cookie(key=COOKIE_TOKEN_NAME, path="/", samesite="lax")
    return {"mensaje": "Sesión cerrada correctamente"}


@router.get("/me", response_model=UsuarioConRol)
async def mi_perfil(current_user: CurrentUser) -> UsuarioConRol:
    return UsuarioConRol.desde_modelo(current_user)


@router.put("/me", response_model=UsuarioConRol)
async def actualizar_mi_perfil(
    datos: PerfilUpdate,
    current_user: CurrentUser,
    db: DBSession,
) -> UsuarioConRol:
    if datos.correo.lower() != current_user.correo.lower():
        existe_correo = await db.execute(
            select(Usuario).where(
                func.lower(Usuario.correo) == datos.correo.strip().lower(),
                Usuario.id != current_user.id,
            )
        )
        if existe_correo.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El correo electrónico ya está registrado por otro usuario",
            )

    current_user.nombre = datos.nombre.strip()
    current_user.apellido = datos.apellido.strip()
    current_user.correo = datos.correo.strip().lower()

    await db.commit()
    res = await db.execute(select(Usuario).options(selectinload(Usuario.rol)).where(Usuario.id == current_user.id))
    return UsuarioConRol.desde_modelo(res.scalar_one())


@router.put("/me/password")
async def cambiar_mi_password(
    response: Response,
    datos: CambiarPassword,
    current_user: CurrentUser,
    db: DBSession,
    _rl: None = Depends(rate_limit(5, 60, "cambiar_password")),
):
    if not await asyncio.to_thread(verify_password, datos.contrasena_actual, current_user.contrasena_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La contraseña actual no es correcta",
        )
    if datos.contrasena_actual == datos.nueva_contrasena:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La nueva contraseña debe ser diferente a la actual",
        )

    current_user.contrasena_hash = await asyncio.to_thread(hash_password, datos.nueva_contrasena)
    await db.commit()

    max_age_sec = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    nuevo_token = create_access_token(data={
        "sub": current_user.nombre_usuario,
        "rol_id": current_user.rol_id,
        "tipo": current_user.tipo_cuenta.value,
        "pwd_v": firma_version_password(current_user.contrasena_hash),
    })
    response.set_cookie(
        key=COOKIE_TOKEN_NAME,
        value=nuevo_token,
        max_age=max_age_sec,
        httponly=True,
        secure=not settings.is_development,
        samesite="lax",
        path="/",
    )
    return {"mensaje": "Contraseña actualizada exitosamente", "access_token": nuevo_token, "token_type": "bearer"}
