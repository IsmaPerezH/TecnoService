from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.core.dependencies import CurrentUser, CurrentAdmin, RolIdEnum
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
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> List[SectorResponse]:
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
    es_admin = current_user.rol_id == RolIdEnum.ADMINISTRADOR
    return [
        _mapear_sector_response(s, incluir_secretos=es_admin, total_clientes=conteos.get(s.id, 0))
        for s in res.scalars().all()
    ]


@router.post("", response_model=SectorResponse, status_code=status.HTTP_201_CREATED)
async def crear_sector(
    data: SectorCreate,
    current_admin: CurrentAdmin,
    db: AsyncSession = Depends(get_db),
) -> SectorResponse:
    nombre_limpio = data.nombre.strip()
    res_dup = await db.execute(select(Sector).where(func.lower(Sector.nombre) == nombre_limpio.lower()))
    if res_dup.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe una antena o sector con el nombre '{nombre_limpio}'.",
        )

    router_obj = None
    if data.router_id:
        router_obj = (await db.execute(select(Router).where(Router.id == data.router_id))).scalar_one_or_none()
        if not router_obj:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"El router con ID {data.router_id} no existe.",
            )

    ip_val = data.ip_antena.strip() if data.ip_antena and data.ip_antena.strip() else None

    nuevo = Sector(
        nombre=nombre_limpio,
        tipo_antena=(data.tipo_antena or "repetidor").strip().lower(),
        usuario=data.usuario.strip() if data.usuario else None,
        password=_cifrar_secreto(data.password),
        ip_antena=ip_val,
        mac=data.mac.strip() if data.mac else None,
        ssid=data.ssid.strip() if data.ssid else None,
        canal=data.canal.strip() if data.canal else None,
        frecuencia=data.frecuencia.strip() if data.frecuencia else None,
        clave_precompartida=_cifrar_secreto(data.clave_precompartida.strip() if data.clave_precompartida else None),
        pais=data.pais.strip() if data.pais else "México",
        router_id=data.router_id,
        ubicacion=data.ubicacion.strip() if data.ubicacion else None,
        latitud=data.latitud,
        longitud=data.longitud,
        descripcion=data.descripcion.strip() if data.descripcion else None,
        activo=data.activo,
        umbral_caida_pct=data.umbral_caida_pct,
    )

    db.add(nuevo)
    await db.commit()
    await db.refresh(nuevo)

    return _mapear_sector_response(nuevo, router_nombre=router_obj.nombre if router_obj else None)


@router.put("/{sector_id}", response_model=SectorResponse)
async def actualizar_sector(
    sector_id: int,
    data: SectorUpdate,
    current_admin: CurrentAdmin,
    db: AsyncSession = Depends(get_db),
) -> SectorResponse:
    query = (
        select(Sector)
        .options(selectinload(Sector.router), selectinload(Sector.clientes))
        .where(Sector.id == sector_id)
    )
    sector = (await db.execute(query)).scalar_one_or_none()
    if not sector:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Antena o sector #{sector_id} no encontrado.",
        )

    if data.nombre is not None:
        nombre_limpio = data.nombre.strip()
        res_dup = await db.execute(select(Sector).where(func.lower(Sector.nombre) == nombre_limpio.lower(), Sector.id != sector_id))
        if res_dup.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Ya existe otra antena con el nombre '{nombre_limpio}'.",
            )
        sector.nombre = nombre_limpio

    if data.router_id is not None:
        if data.router_id > 0:
            router_obj = (await db.execute(select(Router).where(Router.id == data.router_id))).scalar_one_or_none()
            if not router_obj:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"El router con ID {data.router_id} no existe.",
                )
            sector.router_id = data.router_id
        else:
            sector.router_id = None

    if data.tipo_antena is not None:
        sector.tipo_antena = data.tipo_antena.strip().lower()
    if data.usuario is not None:
        sector.usuario = data.usuario.strip() if data.usuario else None
    if data.password is not None:
        sector.password = _cifrar_secreto(data.password)
    if data.ip_antena is not None:
        sector.ip_antena = data.ip_antena.strip() if data.ip_antena and data.ip_antena.strip() else None
    if data.mac is not None:
        sector.mac = data.mac.strip() if data.mac else None
    if data.ssid is not None:
        sector.ssid = data.ssid.strip() if data.ssid else None
    if data.canal is not None:
        sector.canal = data.canal.strip() if data.canal else None
    if data.frecuencia is not None:
        sector.frecuencia = data.frecuencia.strip() if data.frecuencia else None
    if data.clave_precompartida is not None:
        sector.clave_precompartida = _cifrar_secreto(data.clave_precompartida.strip() if data.clave_precompartida else None)
    if data.pais is not None:
        sector.pais = data.pais.strip() if data.pais else "México"
    if data.ubicacion is not None:
        sector.ubicacion = data.ubicacion.strip() if data.ubicacion else None
    if "latitud" in data.model_fields_set:
        sector.latitud = data.latitud
    if "longitud" in data.model_fields_set:
        sector.longitud = data.longitud
    if data.descripcion is not None:
        sector.descripcion = data.descripcion.strip() if data.descripcion else None
    if data.activo is not None:
        sector.activo = data.activo
    if data.umbral_caida_pct is not None:
        sector.umbral_caida_pct = data.umbral_caida_pct

    await db.commit()
    sector_actualizado = (await db.execute(query)).scalar_one()
    return _mapear_sector_response(sector_actualizado)


@router.delete("/{sector_id}")
async def eliminar_sector(
    sector_id: int,
    current_admin: CurrentAdmin,
    db: AsyncSession = Depends(get_db),
):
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
