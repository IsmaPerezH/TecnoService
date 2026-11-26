from typing import List
from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from app.models.usuarios import Usuario, Rol, TipoCuentaEnum
from app.core.security import hash_password
from app.core.dependencies import CurrentAdmin, DBSession
from app.schemas.usuarios import RolRead, UsuarioConRol, UsuarioCreate, UsuarioUpdate

router = APIRouter(prefix="/usuarios", tags=["Usuarios"])


@router.get("", response_model=List[UsuarioConRol])
async def listar_usuarios(
    _admin: CurrentAdmin,
    db: DBSession,
) -> List[UsuarioConRol]:
    result = await db.execute(
        select(Usuario)
        .options(selectinload(Usuario.rol))
        .where(Usuario.tipo_cuenta == TipoCuentaEnum.personal)
        .order_by(Usuario.id.asc())
    )
    return [UsuarioConRol.desde_modelo(u) for u in result.scalars().all()]


@router.get("/roles", response_model=List[RolRead])
async def listar_roles(
    _admin: CurrentAdmin,
    db: DBSession,
) -> List[RolRead]:
    result = await db.execute(select(Rol).where(Rol.activo == True).order_by(Rol.id.asc()))
    return result.scalars().all()


@router.post("", response_model=UsuarioConRol, status_code=status.HTTP_201_CREATED)
async def crear_usuario(
    datos: UsuarioCreate,
    _admin: CurrentAdmin,
    db: DBSession,
) -> UsuarioConRol:
    nombre_user_limpio = datos.nombre_usuario.strip().lower()
    correo_limpio = datos.correo.strip().lower()

    existe_user = await db.execute(select(Usuario).where(func.lower(Usuario.nombre_usuario) == nombre_user_limpio))
    if existe_user.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El nombre de usuario '{nombre_user_limpio}' ya está registrado",
        )

    existe_correo = await db.execute(select(Usuario).where(func.lower(Usuario.correo) == correo_limpio))
    if existe_correo.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El correo electrónico '{correo_limpio}' ya está registrado",
        )

    rol = await db.get(Rol, datos.rol_id)
    if not rol or not rol.activo:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El rol seleccionado no es válido o está inactivo",
        )

    nuevo_usuario = Usuario(
        nombre_usuario=nombre_user_limpio,
        nombre=datos.nombre.strip(),
        apellido=datos.apellido.strip(),
        correo=correo_limpio,
        contrasena_hash=hash_password(datos.contrasena),
        rol_id=datos.rol_id,
        tipo_cuenta=TipoCuentaEnum.personal,
        activo=datos.activo,
    )

    db.add(nuevo_usuario)
    await db.commit()
    await db.refresh(nuevo_usuario)

    result = await db.execute(select(Usuario).options(selectinload(Usuario.rol)).where(Usuario.id == nuevo_usuario.id))
    return UsuarioConRol.desde_modelo(result.scalar_one())


@router.put("/{usuario_id}", response_model=UsuarioConRol)
async def actualizar_usuario(
    usuario_id: int,
    datos: UsuarioUpdate,
    current_admin: CurrentAdmin,
    db: DBSession,
) -> UsuarioConRol:
    result = await db.execute(
        select(Usuario)
        .options(selectinload(Usuario.rol))
        .where(Usuario.id == usuario_id, Usuario.tipo_cuenta == TipoCuentaEnum.personal)
    )
    usuario = result.scalar_one_or_none()
    if not usuario:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    if datos.correo is not None:
        correo_limpio = datos.correo.strip().lower()
        if correo_limpio != usuario.correo.lower():
            existe_correo = await db.execute(
                select(Usuario).where(func.lower(Usuario.correo) == correo_limpio, Usuario.id != usuario_id)
            )
            if existe_correo.scalar_one_or_none():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"El correo '{correo_limpio}' ya está en uso por otro usuario",
                )
            usuario.correo = correo_limpio

    if datos.rol_id is not None and datos.rol_id != usuario.rol_id:
        if current_admin.id == usuario.id and datos.rol_id != 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No puedes quitarte el rol de Administrador a ti mismo",
            )
        rol = await db.get(Rol, datos.rol_id)
        if not rol or not rol.activo:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El rol seleccionado no es válido")
        usuario.rol_id = datos.rol_id

    if datos.activo is not None:
        if datos.activo is False and current_admin.id == usuario.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No puedes desactivar tu propia cuenta de usuario",
            )
        usuario.activo = datos.activo

    if datos.nombre is not None:
        usuario.nombre = datos.nombre.strip()
    if datos.apellido is not None:
        usuario.apellido = datos.apellido.strip()
    if datos.contrasena:
        usuario.contrasena_hash = hash_password(datos.contrasena)

    await db.commit()

    result = await db.execute(select(Usuario).options(selectinload(Usuario.rol)).where(Usuario.id == usuario.id))
    return UsuarioConRol.desde_modelo(result.scalar_one())


@router.delete("/{usuario_id}")
async def desactivar_usuario(
    usuario_id: int,
    current_admin: CurrentAdmin,
    db: DBSession,
):
    if current_admin.id == usuario_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No puedes desactivar tu propia cuenta de usuario",
        )

    result = await db.execute(
        select(Usuario).where(Usuario.id == usuario_id, Usuario.tipo_cuenta == TipoCuentaEnum.personal)
    )
    usuario = result.scalar_one_or_none()
    if not usuario:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    usuario.activo = False
    await db.commit()
    return {"mensaje": f"Usuario '{usuario.nombre_usuario}' desactivado exitosamente"}
