"""Alta, edición, activación y baja de usuarios del personal."""

import asyncio
from decimal import Decimal
from typing import List
from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select, func, text, delete
from sqlalchemy.orm import selectinload

from app.models.usuarios import Usuario, Rol
from app.models.inventario import (
    Producto,
    StockTecnico,
    MovimientoInventario,
    TipoMovEnum,
    ValeSalidaCampo,
    EstadoValeEnum,
)
from app.services.inventario_service import registrar_movimiento_almacen
from app.core.security import cifrar_clave
from app.core.dependencies import AdminActual, DBSession
from app.schemas.usuarios import RolRead, UsuarioConRol, UsuarioCreate, UsuarioUpdate

router = APIRouter(prefix="/usuarios", tags=["Usuarios"])


@router.get("", response_model=List[UsuarioConRol])
async def listar_usuarios(
    _admin: AdminActual,
    db: DBSession,
) -> List[UsuarioConRol]:
    """Lista todos los usuarios del personal con su rol asignado."""
    result = await db.execute(
        select(Usuario)
        .options(selectinload(Usuario.rol))
        .order_by(Usuario.id.asc())
    )
    return [UsuarioConRol.desde_modelo(u) for u in result.scalars().all()]


@router.get("/roles", response_model=List[RolRead])
async def listar_roles(
    _admin: AdminActual,
    db: DBSession,
) -> List[RolRead]:
    """Lista los roles activos disponibles para asignar a usuarios."""
    result = await db.execute(select(Rol).where(Rol.activo == True).order_by(Rol.id.asc()))
    return result.scalars().all()


@router.post("", response_model=UsuarioConRol, status_code=status.HTTP_201_CREATED)
async def crear_usuario(
    datos: UsuarioCreate,
    _admin: AdminActual,
    db: DBSession,
) -> UsuarioConRol:
    """Crea una cuenta nueva de personal validando usuario, correo y rol."""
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
        contrasena_hash=await asyncio.to_thread(cifrar_clave, datos.contrasena),
        rol_id=datos.rol_id,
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
    current_admin: AdminActual,
    db: DBSession,
) -> UsuarioConRol:
    """Actualiza datos, rol, estado o contraseña de un usuario del personal."""
    result = await db.execute(
        select(Usuario)
        .options(selectinload(Usuario.rol))
        .where(Usuario.id == usuario_id)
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
        usuario.contrasena_hash = await asyncio.to_thread(cifrar_clave, datos.contrasena)

    await db.commit()

    result = await db.execute(select(Usuario).options(selectinload(Usuario.rol)).where(Usuario.id == usuario.id))
    return UsuarioConRol.desde_modelo(result.scalar_one())


@router.delete("/{usuario_id}")
async def desactivar_usuario(
    usuario_id: int,
    current_admin: AdminActual,
    db: DBSession,
    permanente: bool = Query(default=False),
):
    """Desactiva un usuario o lo elimina devolviendo su stock a bodega y reasignando historial."""
    if current_admin.id == usuario_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No puedes desactivar ni eliminar tu propia cuenta de usuario",
        )

    result = await db.execute(
        select(Usuario).where(Usuario.id == usuario_id)
    )
    usuario = result.scalar_one_or_none()
    if not usuario:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    if not permanente:
        usuario.activo = False
        await db.commit()
        return {"mensaje": f"Usuario '{usuario.nombre_usuario}' desactivado exitosamente"}

    if usuario.nombre_usuario.lower() == "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La cuenta principal 'admin' no puede eliminarse permanentemente.",
        )

    vales_pend = (
        await db.execute(
            select(func.count(ValeSalidaCampo.id)).where(
                ValeSalidaCampo.tecnico_id == usuario_id,
                ValeSalidaCampo.estado == EstadoValeEnum.pendiente.value,
            )
        )
    ).scalar() or 0
    if vales_pend > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El usuario tiene vales de salida pendientes por liquidar. Liquídalos antes de eliminarlo.",
        )

    stocks = (
        await db.execute(
            select(StockTecnico).where(StockTecnico.tecnico_id == usuario_id).with_for_update()
        )
    ).scalars().all()
    nombre_usr = usuario.nombre_usuario
    for st in stocks:
        cant = Decimal(str(st.cantidad or 0))
        if cant > Decimal("0"):
            prod = await db.get(Producto, st.producto_id)
            st.cantidad = Decimal("0")
            db.add(MovimientoInventario(
                producto_id=st.producto_id,
                tipo=TipoMovEnum.ajuste_salida,
                ubicacion="camioneta",
                tecnico_id=usuario_id,
                cantidad=cant,
                stock_antes=cant,
                stock_despues=Decimal("0"),
                costo_unitario=Decimal(str(prod.precio_costo or 0)) if prod else Decimal("0"),
                motivo=f"Reintegro automático a bodega por baja de usuario @{nombre_usr}",
                usuario_id=current_admin.id,
            ))
            await registrar_movimiento_almacen(
                db=db,
                producto_id=st.producto_id,
                tipo=TipoMovEnum.devolucion,
                cantidad=cant,
                motivo=f"Reintegro desde camioneta por eliminación de usuario @{nombre_usr}",
                usuario=current_admin,
            )
    await db.execute(delete(StockTecnico).where(StockTecnico.tecnico_id == usuario_id))

    params = {"uid": usuario_id, "aid": current_admin.id}
    for sql in (
        "UPDATE ordenes_servicio SET tecnico_id = NULL WHERE tecnico_id = :uid",
        "UPDATE movimientos_inventario SET tecnico_id = NULL WHERE tecnico_id = :uid",
        "UPDATE tickets SET asignado_a_usuario_id = NULL WHERE asignado_a_usuario_id = :uid",
        "UPDATE historial_estado_cliente SET usuario_id = NULL WHERE usuario_id = :uid",
        "UPDATE respaldos_bd SET creado_por_usuario_id = NULL WHERE creado_por_usuario_id = :uid",
        "UPDATE respaldos_mikrotik SET creado_por_usuario_id = NULL WHERE creado_por_usuario_id = :uid",
        "UPDATE promesas_pago SET otorgado_por_usuario_id = NULL WHERE otorgado_por_usuario_id = :uid",
        "UPDATE movimientos_inventario SET usuario_id = :aid WHERE usuario_id = :uid",
        "UPDATE ordenes_servicio SET registrado_por_usuario_id = :aid WHERE registrado_por_usuario_id = :uid",
        "UPDATE vales_salida_campo SET tecnico_id = :aid WHERE tecnico_id = :uid",
        "UPDATE vales_salida_campo SET registrado_por_usuario_id = :aid WHERE registrado_por_usuario_id = :uid",
        "UPDATE pagos SET registrado_por_usuario_id = :aid WHERE registrado_por_usuario_id = :uid",
        "UPDATE ventas SET registrado_por_usuario_id = :aid WHERE registrado_por_usuario_id = :uid",
        "UPDATE tickets SET creado_por_usuario_id = :aid WHERE creado_por_usuario_id = :uid",
        "UPDATE comentarios_ticket SET usuario_id = :aid WHERE usuario_id = :uid",
        "UPDATE logs_auditoria SET usuario_id = :aid WHERE usuario_id = :uid",
    ):
        await db.execute(text(sql), params)

    await db.execute(delete(Usuario).where(Usuario.id == usuario_id))
    await db.commit()
    return {"mensaje": f"Usuario '{nombre_usr}' eliminado permanentemente"}
