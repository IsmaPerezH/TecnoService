"""Administración de planes de internet, velocidades y tarifas."""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.database import get_db
from app.models.clientes import Plan, TecnologiaEnum
from app.schemas.planes import PlanRead, PlanCreate, PlanUpdate
from app.core.dependencies import AdminActual, UsuarioOpcional

router = APIRouter(prefix="/planes", tags=["Planes de Internet"])


@router.get("", response_model=List[PlanRead])
async def listar_planes(
    optional_user: UsuarioOpcional,
    db: AsyncSession = Depends(get_db),
    activo: Optional[str] = Query(default="true"),
    tecnologia: Optional[TecnologiaEnum] = Query(default=None),
) -> List[PlanRead]:
    """Lista los planes de internet; sin sesión solo muestra los planes activos."""
    consulta = select(Plan).order_by(Plan.tecnologia, Plan.precio)

    if optional_user is None:
        consulta = consulta.where(Plan.activo == True)
    elif activo is not None:
        act_str = str(activo).strip().lower()
        if act_str in ("true", "1", "yes"):
            consulta = consulta.where(Plan.activo == True)
        elif act_str in ("false", "0", "no"):
            consulta = consulta.where(Plan.activo == False)
        elif act_str != "all":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="El parámetro 'activo' debe ser 'true', 'false' o 'all'.",
            )
    if tecnologia is not None:
        consulta = consulta.where(Plan.tecnologia == tecnologia)

    result = await db.execute(consulta)
    return result.scalars().all()


@router.get("/{plan_id}", response_model=PlanRead)
async def obtener_plan(
    plan_id: int,
    optional_user: UsuarioOpcional,
    db: AsyncSession = Depends(get_db),
) -> PlanRead:
    """Obtiene el detalle de un plan de internet por su ID."""
    plan = await db.get(Plan, plan_id)
    if not plan or (optional_user is None and not plan.activo):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Plan con id={plan_id} no encontrado")
    return plan


@router.post("", response_model=PlanRead, status_code=status.HTTP_201_CREATED)
async def crear_plan(
    data: PlanCreate,
    _user: AdminActual,
    db: AsyncSession = Depends(get_db),
) -> PlanRead:
    """Crea un nuevo plan de internet verificando que no duplique nombre y tecnología."""
    plan = Plan(**data.model_dump())
    db.add(plan)
    try:
        await db.flush()
        await db.refresh(plan)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un plan con el nombre '{data.nombre}' y tecnología '{data.tecnologia.value}'. Elige otro nombre.",
        )
    return plan


@router.patch("/{plan_id}", response_model=PlanRead)
async def actualizar_plan(
    plan_id: int,
    data: PlanUpdate,
    _user: AdminActual,
    db: AsyncSession = Depends(get_db),
) -> PlanRead:
    """Actualiza tarifa, velocidad o estado de un plan existente."""
    plan = await db.get(Plan, plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail=f"Plan {plan_id} no encontrado")

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(plan, field, value)

    try:
        await db.flush()
        await db.refresh(plan)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un plan con el nombre '{plan.nombre}' y tecnología '{getattr(plan.tecnologia, 'value', plan.tecnologia)}'. Elige otro nombre.",
        )
    return plan
