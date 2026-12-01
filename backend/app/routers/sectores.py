"""Administración de antenas principales, repetidores y enlaces PtP."""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.core.dependencies import UsuarioActual, AdminActual, RolIdEnum
from app.core.crypto import cifrar_opcional, descifrar_opcional
from app.models.clientes import Sector, Cliente, EstadoClienteEnum
from app.models.routers import Router
from app.schemas.sectores import SectorCreate, SectorUpdate, SectorResponse

router = APIRouter(prefix="/sectores", tags=["Sectores AP"])

_cifrar_secreto = cifrar_opcional
_descifrar_secreto = descifrar_opcional


def _mapear_sector_response(
    s: Sector,
    router_nombre: str = None,
    incluir_secretos: bool = True,
    total_clientes: Optional[int] = None,
) -> SectorResponse:
    """Convierte un sector a su respuesta, descifrando credenciales solo para administradores."""
    r_obj = s.__dict__.get("router")
    r_nombre = router_nombre if router_nombre is not None else (r_obj.nombre if r_obj else None)
    if total_clientes is not None:
        total = int(total_clientes)
    else:
        clientes_list = s.__dict__.get("clientes") or []
        total = len([c for c in clientes_list if getattr(c, "estado", "") != "cancelado"])
    return SectorResponse(
        id=s.id,
        nombre=s.nombre,
        tipo_antena=s.tipo_antena or "repetidor",
        usuario=s.usuario if incluir_secretos else None,
        password=_descifrar_secreto(s.password) if incluir_secretos else None,
        ip_antena=str(s.ip_antena) if s.ip_antena else None,
        mac=s.mac,
        ssid=s.ssid,
        canal=s.canal,
        frecuencia=s.frecuencia,
        clave_precompartida=_descifrar_secreto(s.clave_precompartida) if incluir_secretos else None,
        pais=s.pais or "México",
        router_id=s.router_id,
        router_nombre=r_nombre,
        ubicacion=s.ubicacion,
        latitud=float(s.latitud) if s.latitud is not None else None,
        longitud=float(s.longitud) if s.longitud is not None else None,
        descripcion=s.descripcion,
        activo=s.activo,
        umbral_caida_pct=s.umbral_caida_pct,
        total_clientes=total,
        creado_en=s.creado_en,
    )


@router.get("", response_model=List[SectorResponse])
async def listar_sectores(
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
) -> List[SectorResponse]:
    """Lista los sectores y antenas con su conteo de clientes activos."""
    res = await db.execute(
        select(Sector)
        .options(selectinload(Sector.router))
        .order_by(Sector.nombre)
    )
    res_conteos = await db.execute(
        select(Cliente.sector_id, func.count(Cliente.id))
        .where(Cliente.estado != EstadoClienteEnum.cancelado, Cliente.sector_id.isnot(None))
        .group_by(Cliente.sector_id)
    )
    conteos = {int(sid): int(cnt) for sid, cnt in res_conteos.all() if sid is not None}
    es_admin = usuario_actual.rol_id == RolIdEnum.ADMINISTRADOR
    return [
        _mapear_sector_response(s, incluir_secretos=es_admin, total_clientes=conteos.get(s.id, 0))
        for s in res.scalars().all()
    ]


_CAMPOS_STR_SECTOR = ("usuario", "mac", "ssid", "canal", "frecuencia", "ubicacion", "descripcion")


def _strip_opt(val: Optional[str]) -> Optional[str]:
    """Limpia espacios de un texto opcional o devuelve None si queda vacío."""
    return val.strip() if val and val.strip() else None


async def _validar_router_sector(db: AsyncSession, router_id: int) -> Router:
    """Comprueba que el router asignado al sector exista en la base de datos."""
    router_obj = (await db.execute(select(Router).where(Router.id == router_id))).scalar_one_or_none()
    if not router_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"El router con ID {router_id} no existe.")
    return router_obj


@router.post("", response_model=SectorResponse, status_code=status.HTTP_201_CREATED)
async def crear_sector(
    data: SectorCreate,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
) -> SectorResponse:
    """Crea un nuevo sector o antena cifrando sus credenciales de acceso."""
    nombre_limpio = data.nombre.strip()
    if (await db.execute(select(Sector).where(func.lower(Sector.nombre) == nombre_limpio.lower()))).scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe una antena o sector con el nombre '{nombre_limpio}'.",
        )

    router_obj = await _validar_router_sector(db, data.router_id) if data.router_id else None

    nuevo = Sector(
        nombre=nombre_limpio,
        tipo_antena=(data.tipo_antena or "repetidor").strip().lower(),
        password=_cifrar_secreto(data.password),
        ip_antena=_strip_opt(data.ip_antena),
        clave_precompartida=_cifrar_secreto(_strip_opt(data.clave_precompartida)),
        pais=_strip_opt(data.pais) or "México",
        router_id=data.router_id,
        latitud=data.latitud,
        longitud=data.longitud,
        activo=data.activo,
        umbral_caida_pct=data.umbral_caida_pct,
        **{c: _strip_opt(getattr(data, c)) for c in _CAMPOS_STR_SECTOR},
    )

    db.add(nuevo)
    await db.commit()
    await db.refresh(nuevo)
    return _mapear_sector_response(nuevo, router_nombre=router_obj.nombre if router_obj else None)


@router.put("/{sector_id}", response_model=SectorResponse)
async def actualizar_sector(
    sector_id: int,
    data: SectorUpdate,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
) -> SectorResponse:
    """Actualiza los datos, router asignado y credenciales de un sector."""
    query = (
        select(Sector)
        .options(selectinload(Sector.router), selectinload(Sector.clientes))
        .where(Sector.id == sector_id)
    )
    sector = (await db.execute(query)).scalar_one_or_none()
    if not sector:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Antena o sector #{sector_id} no encontrado.")

    if data.nombre is not None:
        nombre_limpio = data.nombre.strip()
        res_dup = await db.execute(
            select(Sector).where(func.lower(Sector.nombre) == nombre_limpio.lower(), Sector.id != sector_id)
        )
        if res_dup.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Ya existe otra antena con el nombre '{nombre_limpio}'.",
            )
        sector.nombre = nombre_limpio

    if data.router_id is not None:
        if data.router_id > 0:
            await _validar_router_sector(db, data.router_id)
            sector.router_id = data.router_id
        else:
            sector.router_id = None

    if data.tipo_antena is not None:
        sector.tipo_antena = data.tipo_antena.strip().lower()
    if data.password is not None:
        sector.password = _cifrar_secreto(data.password)
    if data.ip_antena is not None:
        sector.ip_antena = _strip_opt(data.ip_antena)
    if data.clave_precompartida is not None:
        sector.clave_precompartida = _cifrar_secreto(_strip_opt(data.clave_precompartida))
    if data.pais is not None:
        sector.pais = _strip_opt(data.pais) or "México"

    for campo in _CAMPOS_STR_SECTOR:
        val = getattr(data, campo)
        if val is not None:
            setattr(sector, campo, _strip_opt(val))
    for coord in ("latitud", "longitud"):
        if coord in data.model_fields_set:
            setattr(sector, coord, getattr(data, coord))
    for passthrough in ("activo", "umbral_caida_pct"):
        val = getattr(data, passthrough)
        if val is not None:
            setattr(sector, passthrough, val)

    await db.commit()
    return _mapear_sector_response((await db.execute(query)).scalar_one())


@router.delete("/{sector_id}")
async def eliminar_sector(
    sector_id: int,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Elimina un sector siempre que no tenga clientes vinculados."""
    sector = (
        await db.execute(select(Sector).options(selectinload(Sector.clientes)).where(Sector.id == sector_id))
    ).scalar_one_or_none()
    if not sector:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Antena o sector #{sector_id} no encontrado.",
        )

    clientes_asociados = len(sector.clientes)
    if clientes_asociados > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se puede eliminar la antena porque tiene {clientes_asociados} clientes vinculados. Reasigna los clientes a otra antena o desactívala.",
        )

    await db.delete(sector)
    await db.commit()
    return {"mensaje": f"Antena '{sector.nombre}' eliminada correctamente."}
