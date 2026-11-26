import logging
import math
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, and_, cast, func, case, exists, String as SAString
from sqlalchemy.dialects.postgresql import INET
from app.config import settings
from app.database import get_db
from app.models.clientes import Cliente, EstadoClienteEnum, Plan, TipoCliente, Sector, TipoPrecio, Pago
from app.models.promesas import PromesaPago, EstadoPromesaEnum
from app.models.usuarios import Usuario
from app.schemas.clientes import ClienteRead, ClienteCreate, ClienteUpdate, ClientePaginadoRead, ClienteMapaItem
from app.core.dependencies import CurrentUser, CurrentAdmin, CobranzaUser, RolIdEnum
from app.core.crypto import cifrar_opcional
from app.services.router_resolver import (
    aprovisionar_servicio_mikrotik,
    reactivar_cliente_mikrotik as _reactivar_cliente_mikrotik,
    suspender_cliente_mikrotik,
)
from app.services.facturacion import fin_mes_gratis, normalizar_dias_semana

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/clientes", tags=["Clientes"])

_CAMPOS_COBRANZA = {
    "precio_contratado",
    "plan_id",
    "fecha_vencimiento",
    "dia_pago",
    "dia_ancla",
    "mes_gratis",
    "periodo_gratis_fin",
    "modalidad_cobro",
    "estado",
    "portal_password",
    "tipo_cliente_id",
    "clasificacion_cliente",
}


async def _sincronizar_servicio_cliente(cliente: Cliente, db: AsyncSession) -> None:
    if not cliente.plan_id:
        return
    try:
        await aprovisionar_servicio_mikrotik(cliente, db)
    except Exception as e:
        logger.warning("No se pudo sincronizar cliente %s en RouterOS: %s", cliente.id, e)


def _serializar_cliente(cliente: Cliente, current_user: Usuario, es_listado: bool = False) -> ClienteRead:
    dto = ClienteRead.model_validate(cliente)
    dto.portal_password = None
    if es_listado or current_user.rol_id == RolIdEnum.COBRANZA_VENTAS:
        dto.wifi_password = None
        dto.router_pass_default = None
        dto.router_pass_custom = None
        dto.antena_pass = None
    return dto


def _expresion_semaforo_sql(hoy: date, ahora_utc: datetime):
    fecha_corte_gracia = hoy - timedelta(days=settings.DIAS_GRACIA)
    tiene_promesa_sql = exists(
        select(PromesaPago.id).where(
            PromesaPago.cliente_id == Cliente.id,
            PromesaPago.estado == EstadoPromesaEnum.activa.value,
            PromesaPago.fecha_limite >= ahora_utc,
        )
    )
    es_bueno_sql = func.lower(func.coalesce(Cliente.clasificacion_cliente, "")) == "bueno"
    return case(
        (Cliente.estado.in_([EstadoClienteEnum.cancelado, EstadoClienteEnum.pendiente]), "sin_servicio"),
        (Cliente.estado == EstadoClienteEnum.suspendido, "rojo"),
        (Cliente.fecha_vencimiento.is_(None), "sin_servicio"),
        (Cliente.fecha_vencimiento >= hoy, "verde"),
        (tiene_promesa_sql, "ambar"),
        (es_bueno_sql, "ambar"),
        (func.coalesce(Cliente.modalidad_cobro, "mensual") == "diario", "rojo"),
        (Cliente.fecha_vencimiento >= fecha_corte_gracia, "ambar"),
        else_="rojo",
    )


def _aplicar_filtros_clientes(
    query,
    *,
    estado: Optional[EstadoClienteEnum] = None,
    incluir_cancelados: bool = False,
    sector_id: Optional[int] = None,
    tipo_cliente_id: Optional[int] = None,
    solo_internet: Optional[bool] = None,
    solo_compradores: Optional[bool] = None,
    semaforo: Optional[str] = None,
    buscar: Optional[str] = None,
):
    if estado:
        query = query.where(Cliente.estado == estado)
    elif not incluir_cancelados:
        query = query.where(Cliente.estado != EstadoClienteEnum.cancelado)

    if sector_id:
        query = query.where(Cliente.sector_id == sector_id)
    if tipo_cliente_id is not None:
        query = query.where(Cliente.tipo_cliente_id == tipo_cliente_id)
    if solo_internet is True:
        query = query.where(Cliente.plan_id.isnot(None), Cliente.tipo_cliente_id != 3)
    elif solo_compradores is True:
        query = query.where(Cliente.tipo_cliente_id == 3)

    if semaforo and semaforo != "todos":
        sem_norm = semaforo.strip().lower()
        if sem_norm in ("verde", "ambar", "rojo", "sin_servicio"):
            hoy = date.today()
            ahora_utc = datetime.now(timezone.utc)
            query = query.where(_expresion_semaforo_sql(hoy, ahora_utc) == sem_norm)

    if buscar and buscar.strip():
        raw = buscar.strip()
        termino = f"%{raw}%"
        conds = [
            Cliente.nombre_completo.ilike(termino),
            Cliente.telefono.ilike(termino),
            cast(Cliente.ip_asignada, SAString).ilike(termino),
        ]
        if raw.isdigit():
            try:
                conds.append(Cliente.id == int(raw))
            except ValueError:
                pass
        else:
            conds.append(cast(Cliente.id, SAString).ilike(termino))
        query = query.where(or_(*conds))

    return query


async def _adjuntar_promesas_activas(db: AsyncSession, clientes_lista: list[Cliente]) -> set[int]:
    if not clientes_lista:
        return set()
    ahora_utc = datetime.now(timezone.utc)
    res_prom = await db.execute(
        select(PromesaPago.cliente_id).where(
            PromesaPago.cliente_id.in_([c.id for c in clientes_lista]),
            PromesaPago.estado == EstadoPromesaEnum.activa.value,
            PromesaPago.fecha_limite >= ahora_utc,
        )
    )
    ids_con_promesa = set(res_prom.scalars().all())
    for c in clientes_lista:
        setattr(c, "_tiene_promesa_activa", c.id in ids_con_promesa)
    return ids_con_promesa


@router.get("", response_model=List[ClienteRead])
async def listar_clientes(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    estado: Optional[EstadoClienteEnum] = Query(None),
    incluir_cancelados: bool = Query(False),
    sector_id: Optional[int] = Query(None),
    tipo_cliente_id: Optional[int] = Query(None),
    solo_internet: Optional[bool] = Query(None),
    solo_compradores: Optional[bool] = Query(None),
    semaforo: Optional[str] = Query(None),
    buscar: Optional[str] = Query(None),
    limite: int = Query(default=500, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
) -> List[ClienteRead]:
    query = select(Cliente).order_by(Cliente.id.desc())
    query = _aplicar_filtros_clientes(
        query,
        estado=estado,
        incluir_cancelados=incluir_cancelados,
        sector_id=sector_id,
        tipo_cliente_id=tipo_cliente_id,
        solo_internet=solo_internet,
        solo_compradores=solo_compradores,
        semaforo=semaforo,
        buscar=buscar,
    )
    result = await db.execute(query.limit(limite).offset(offset))
    clientes_lista = result.scalars().all()
    await _adjuntar_promesas_activas(db, clientes_lista)
    return [_serializar_cliente(c, current_user, es_listado=True) for c in clientes_lista]


@router.get("/paginado", response_model=ClientePaginadoRead)
async def listar_clientes_paginado(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    pagina: int = Query(default=1, ge=1),
    por_pagina: int = Query(default=15, ge=1, le=200),
    estado: Optional[EstadoClienteEnum] = Query(None),
    incluir_cancelados: bool = Query(False),
    sector_id: Optional[int] = Query(None),
    tipo_cliente_id: Optional[int] = Query(None),
    solo_internet: Optional[bool] = Query(None),
    solo_compradores: Optional[bool] = Query(None),
    semaforo: Optional[str] = Query(None),
    buscar: Optional[str] = Query(None),
) -> ClientePaginadoRead:
    filtros = dict(
        estado=estado,
        incluir_cancelados=incluir_cancelados,
        sector_id=sector_id,
        tipo_cliente_id=tipo_cliente_id,
        solo_internet=solo_internet,
        solo_compradores=solo_compradores,
        semaforo=semaforo,
        buscar=buscar,
    )
    total = int(
        (await db.execute(_aplicar_filtros_clientes(select(func.count(Cliente.id)), **filtros))).scalar() or 0
    )
    total_paginas = max(1, math.ceil(total / por_pagina))
    pagina_segura = min(pagina, total_paginas)
    offset = (pagina_segura - 1) * por_pagina

    query = _aplicar_filtros_clientes(select(Cliente), **filtros).order_by(Cliente.id.desc())
    clientes_lista = (await db.execute(query.limit(por_pagina).offset(offset))).scalars().all()
    await _adjuntar_promesas_activas(db, clientes_lista)

    return ClientePaginadoRead(
        items=[_serializar_cliente(c, current_user, es_listado=True) for c in clientes_lista],
        total=total,
        pagina=pagina_segura,
        por_pagina=por_pagina,
        total_paginas=total_paginas,
    )


@router.get("/mapa", response_model=List[ClienteMapaItem])
async def listar_clientes_mapa(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    estado: Optional[EstadoClienteEnum] = Query(None),
    incluir_cancelados: bool = Query(False),
    sector_id: Optional[int] = Query(None),
    tipo_cliente_id: Optional[int] = Query(None),
    solo_internet: Optional[bool] = Query(None),
    solo_compradores: Optional[bool] = Query(None),
    semaforo: Optional[str] = Query(None),
    buscar: Optional[str] = Query(None),
    limite: int = Query(default=2500, ge=1, le=5000),
) -> List[ClienteMapaItem]:
    hoy = date.today()
    ahora_utc = datetime.now(timezone.utc)
    semaforo_sql = _expresion_semaforo_sql(hoy, ahora_utc).label("semaforo")
    query = select(
        Cliente.id,
        Cliente.nombre_completo,
        Cliente.telefono,
        Cliente.ip_asignada,
        Cliente.latitud,
        Cliente.longitud,
        Cliente.estado,
        Cliente.tipo_cliente_id,
        Cliente.sector_id,
        semaforo_sql,
    ).where(Cliente.latitud.isnot(None), Cliente.longitud.isnot(None))
    query = _aplicar_filtros_clientes(
        query,
        estado=estado,
        incluir_cancelados=incluir_cancelados,
        sector_id=sector_id,
        tipo_cliente_id=tipo_cliente_id,
        solo_internet=solo_internet,
        solo_compradores=solo_compradores,
        semaforo=semaforo,
        buscar=buscar,
    ).order_by(Cliente.id.desc()).limit(limite)

    filas = (await db.execute(query)).all()
    return [
        ClienteMapaItem(
            id=f.id,
            nombre_completo=f.nombre_completo,
            telefono=f.telefono,
            ip_asignada=str(f.ip_asignada) if f.ip_asignada else None,
            latitud=f.latitud,
            longitud=f.longitud,
            estado=f.estado,
            semaforo=f.semaforo,
            tipo_cliente_id=f.tipo_cliente_id,
            sector_id=f.sector_id,
        )
        for f in filas
    ]


@router.get("/aux/catalogos")
async def obtener_catalogos_cliente(
    current_user: CurrentUser,
    sector_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    tipos = (await db.execute(select(TipoCliente).order_by(TipoCliente.id))).scalars().all()
    sectores = (await db.execute(select(Sector).where(Sector.activo == True).order_by(Sector.nombre))).scalars().all()
    planes = (await db.execute(select(Plan).where(Plan.activo == True).order_by(Plan.precio))).scalars().all()

    res_ips = await db.execute(
        select(Cliente.ip_asignada, Cliente.sector_id).where(
            Cliente.ip_asignada.isnot(None),
            Cliente.estado != EstadoClienteEnum.cancelado,
        )
    )
    filas_ips = res_ips.all()
    ips_usadas = {str(ip).split("/")[0] for ip, _ in filas_ips if ip}

    prefijo_counts: Counter[str] = Counter()
    sector_counts: Counter[str] = Counter()
    for ip, sec_id in filas_ips:
        if not ip:
            continue
        partes = str(ip).split("/")[0].split(".")
        if len(partes) == 4:
            pref = ".".join(partes[:3])
            prefijo_counts[pref] += 1
            if sector_id is not None and sec_id == sector_id:
                sector_counts[pref] += 1

    prefijo_base = "192.168.30"
    if sector_counts:
        prefijo_base = sector_counts.most_common(1)[0][0]
    elif prefijo_counts:
        prefijo_base = prefijo_counts.most_common(1)[0][0]

    partes_base = prefijo_base.split(".")
    oct1, oct2, oct3 = int(partes_base[0]), int(partes_base[1]), int(partes_base[2])
    siguiente_ip = f"{prefijo_base}.10"
    encontrada = False
    for offset_c in range(0, min(33, 255 - oct3)):
        tercer_oct = oct3 + offset_c
        for host in range(10, 254):
            candidata = f"{oct1}.{oct2}.{tercer_oct}.{host}"
            if candidata not in ips_usadas:
                siguiente_ip = candidata
                encontrada = True
                break
        if encontrada:
            break

    tipos_precio = (await db.execute(select(TipoPrecio).where(TipoPrecio.activo == True).order_by(TipoPrecio.orden))).scalars().all()

    return {
        "tipos_cliente": [{"id": t.id, "codigo": t.codigo, "nombre": t.nombre} for t in tipos],
        "sectores": [{"id": s.id, "nombre": s.nombre, "router_id": s.router_id} for s in sectores],
        "planes": [
            {
                "id": p.id,
                "nombre": p.nombre,
                "precio": float(p.precio),
                "bajada": p.velocidad_bajada_mbps,
                "subida": p.velocidad_subida_mbps,
                "velocidad_bajada_mbps": p.velocidad_bajada_mbps,
                "velocidad_subida_mbps": p.velocidad_subida_mbps,
                "tecnologia": p.tecnologia.value,
            }
            for p in planes
        ],
        "tipos_precio": [{"id": tp.id, "nombre": tp.nombre, "descripcion": tp.descripcion} for tp in tipos_precio],
        "siguiente_ip": siguiente_ip,
    }


async def _validar_integridad_cliente(
    db: AsyncSession,
    *,
    sector_id: Optional[int],
    tipo_precio_pred_id: Optional[int],
    latitud,
    longitud,
) -> None:
    if (latitud is None) != (longitud is None):
        raise HTTPException(
            status_code=400,
            detail="Las coordenadas GPS deben incluir tanto latitud como longitud válidas, o dejar ambos campos vacíos.",
        )
    if sector_id is not None and not await db.get(Sector, sector_id):
        raise HTTPException(status_code=400, detail="El sector_id proporcionado no existe.")
    if tipo_precio_pred_id is not None and not await db.get(TipoPrecio, tipo_precio_pred_id):
        raise HTTPException(status_code=400, detail="El tipo_precio_pred_id proporcionado no existe.")


def _mapear_integrity_error_cliente(exc: IntegrityError) -> HTTPException:
    detalle_err = str(getattr(exc, "orig", exc)).lower()
    if "uq_clientes_ip_asignada_activa" in detalle_err or "ip_asignada" in detalle_err:
        return HTTPException(
            status_code=409,
            detail="La dirección IP ya está asignada a otro cliente activo.",
        )
    if "uq_clientes_pppoe_usuario" in detalle_err or "pppoe_usuario" in detalle_err:
        return HTTPException(
            status_code=409,
            detail="El usuario PPPoE ya pertenece a otro suscriptor.",
        )
    if "chk_clientes_coords" in detalle_err:
        return HTTPException(
            status_code=400,
            detail="Las coordenadas GPS deben incluir latitud (-90..90) y longitud (-180..180) válidas.",
        )
    return HTTPException(status_code=400, detail="Los datos del cliente violan una restricción de integridad.")


@router.post("", response_model=ClienteRead, status_code=status.HTTP_201_CREATED)
async def crear_cliente(
    data: ClienteCreate,
    current_user: CobranzaUser,
    db: AsyncSession = Depends(get_db),
) -> ClienteRead:
    tipo = await db.get(TipoCliente, data.tipo_cliente_id)
    if not tipo:
        raise HTTPException(status_code=400, detail="El tipo_cliente_id proporcionado no existe.")

    es_internet = tipo.codigo in ("inter01", "inter02")
    if es_internet:
        if not data.plan_id:
            raise HTTPException(status_code=400, detail=f"Para clientes de internet ({tipo.codigo}) el plan_id es obligatorio.")
        plan = await db.get(Plan, data.plan_id)
        if not plan:
            raise HTTPException(status_code=400, detail="El plan_id no existe.")
        precio = data.precio_contratado if data.precio_contratado is not None else plan.precio
    else:
        precio = None

    cliente_dict = data.model_dump()
    await _validar_integridad_cliente(
        db,
        sector_id=data.sector_id,
        tipo_precio_pred_id=data.tipo_precio_pred_id,
        latitud=cliente_dict.get("latitud"),
        longitud=cliente_dict.get("longitud"),
    )

    if es_internet:
        fecha_instalacion = data.fecha_instalacion or date.today()
        modalidad = "diario" if (tipo.codigo == "inter02" or data.modalidad_cobro == "diario") else "mensual"
        dias_semana = normalizar_dias_semana(data.dias_semana)

        if modalidad == "mensual":
            dia_ancla = fecha_instalacion.day
            mes_gratis = True if data.mes_gratis is None else bool(data.mes_gratis)
            periodo_gratis_fin = fin_mes_gratis(fecha_instalacion) if mes_gratis else None
            fecha_vencimiento = data.fecha_vencimiento or periodo_gratis_fin or fin_mes_gratis(fecha_instalacion)
            dia_pago = min(dia_ancla, 28)
        else:
            mes_gratis = False
            periodo_gratis_fin = None
            fecha_vencimiento = data.fecha_vencimiento or (fecha_instalacion - timedelta(days=1))
            dia_ancla = None
            dia_pago = None

        cliente_dict.update({
            "modalidad_cobro": modalidad,
            "fecha_instalacion": fecha_instalacion,
            "dia_ancla": dia_ancla,
            "dias_semana": dias_semana,
            "mes_gratis": mes_gratis,
            "periodo_gratis_fin": periodo_gratis_fin,
            "fecha_vencimiento": fecha_vencimiento,
            "dia_pago": dia_pago,
            "fuera_de_horario": bool(dias_semana and date.today().isoweekday() not in dias_semana),
        })
    else:
        cliente_dict.update({
            "modalidad_cobro": "mensual",
            "fecha_instalacion": None,
            "dia_ancla": None,
            "dias_semana": None,
            "mes_gratis": False,
            "periodo_gratis_fin": None,
            "fuera_de_horario": False,
        })

    if data.ip_asignada:
        ip_str = str(data.ip_asignada)
        res = await db.execute(
            select(Cliente).where(
                Cliente.ip_asignada == cast(ip_str, INET),
                Cliente.estado != EstadoClienteEnum.cancelado,
            )
        )
        if res.scalar_one_or_none():
            raise HTTPException(status_code=409, detail=f"La direccion IP {ip_str} ya esta asignada a otro cliente.")
        cliente_dict["ip_asignada"] = ip_str

    if data.pppoe_usuario and data.pppoe_usuario.strip():
        user_ppp = data.pppoe_usuario.strip()
        res_ppp = await db.execute(
            select(Cliente).where(
                Cliente.pppoe_usuario == user_ppp,
                Cliente.estado != EstadoClienteEnum.cancelado,
            )
        )
        if res_ppp.scalar_one_or_none():
            raise HTTPException(status_code=409, detail=f"El usuario PPPoE '{user_ppp}' ya esta asignado a otro suscriptor.")
        cliente_dict["pppoe_usuario"] = user_ppp
    else:
        cliente_dict["pppoe_usuario"] = None

    if cliente_dict.get("pppoe_password"):
        cliente_dict["pppoe_password"] = cifrar_opcional(cliente_dict["pppoe_password"].strip())

    if precio is not None:
        cliente_dict["precio_contratado"] = precio

    cliente = Cliente(**cliente_dict)
    if es_internet:
        if data.estado is not None:
            cliente.estado = data.estado
        else:
            cubierto = cliente.fecha_vencimiento and cliente.fecha_vencimiento >= date.today()
            cliente.estado = EstadoClienteEnum.activo if cubierto else EstadoClienteEnum.pendiente
    else:
        cliente.estado = EstadoClienteEnum.activo

    db.add(cliente)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise _mapear_integrity_error_cliente(exc)

    await _sincronizar_servicio_cliente(cliente, db)

    if es_internet and (cliente.estado != EstadoClienteEnum.activo or cliente.fuera_de_horario):
        await suspender_cliente_mikrotik(
            cliente,
            db,
            comentario=f"Fuera de horario: {cliente.nombre_completo}" if cliente.fuera_de_horario else None,
        )

    await db.refresh(cliente)
    return _serializar_cliente(cliente, current_user, es_listado=False)


@router.get("/{cliente_id}", response_model=ClienteRead)
async def obtener_cliente(
    cliente_id: int,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> ClienteRead:
    cliente = await db.get(Cliente, cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail=f"Cliente con ID {cliente_id} no encontrado.")
    ahora_utc = datetime.now(timezone.utc)
    res_prom = await db.execute(
        select(PromesaPago.id)
        .where(
            PromesaPago.cliente_id == cliente.id,
            PromesaPago.estado == EstadoPromesaEnum.activa.value,
            PromesaPago.fecha_limite >= ahora_utc,
        )
        .limit(1)
    )
    setattr(cliente, "_tiene_promesa_activa", res_prom.scalar_one_or_none() is not None)
    return _serializar_cliente(cliente, current_user, es_listado=False)


@router.patch("/{cliente_id}", response_model=ClienteRead)
async def actualizar_cliente(
    cliente_id: int,
    data: ClienteUpdate,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
) -> ClienteRead:
    cliente = await db.get(Cliente, cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail=f"Cliente con ID {cliente_id} no encontrado.")

    update_data = data.model_dump(exclude_unset=True)

    if current_user.rol_id != RolIdEnum.ADMINISTRADOR:
        for campo in list(update_data.keys()):
            if campo in _CAMPOS_COBRANZA:
                if update_data[campo] != getattr(cliente, campo, None):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Solo Administración puede modificar condiciones de cobranza, plan o estado del suscriptor.",
                    )
                update_data.pop(campo, None)

    if "tipo_cliente_id" in update_data and update_data["tipo_cliente_id"] is not None:
        tipo = await db.get(TipoCliente, update_data["tipo_cliente_id"])
        if not tipo:
            raise HTTPException(status_code=400, detail="El tipo de cliente especificado no existe.")
        if tipo.codigo == "inter02" and "modalidad_cobro" not in update_data:
            update_data["modalidad_cobro"] = "diario"
        elif tipo.codigo == "inter01" and "modalidad_cobro" not in update_data:
            update_data["modalidad_cobro"] = "mensual"

    if "ip_asignada" in update_data:
        if update_data["ip_asignada"]:
            ip_str = str(update_data["ip_asignada"]).strip()
            res_ip = await db.execute(
                select(Cliente).where(
                    Cliente.ip_asignada == cast(ip_str, INET),
                    Cliente.id != cliente_id,
                    Cliente.estado != EstadoClienteEnum.cancelado,
                )
            )
            if res_ip.scalar_one_or_none():
                raise HTTPException(status_code=409, detail=f"La dirección IP {ip_str} ya está asignada a otro cliente.")
            update_data["ip_asignada"] = ip_str
        else:
            update_data["ip_asignada"] = None

    if "pppoe_usuario" in update_data:
        if update_data["pppoe_usuario"]:
            user_ppp = update_data["pppoe_usuario"].strip()
            res_ppp = await db.execute(
                select(Cliente).where(
                    Cliente.pppoe_usuario == user_ppp,
                    Cliente.id != cliente_id,
                    Cliente.estado != EstadoClienteEnum.cancelado,
                )
            )
            if res_ppp.scalar_one_or_none():
                raise HTTPException(status_code=409, detail=f"El usuario PPPoE '{user_ppp}' ya pertenece a otro suscriptor.")
            update_data["pppoe_usuario"] = user_ppp
        else:
            update_data["pppoe_usuario"] = None

    if "plan_id" in update_data and update_data["plan_id"]:
        plan = await db.get(Plan, update_data["plan_id"])
        if not plan:
            raise HTTPException(status_code=400, detail="El plan de internet especificado no existe.")
        plan_cambio = int(update_data["plan_id"]) != (cliente.plan_id or 0)
        if plan_cambio and cliente.plan_id:
            plan_anterior = await db.get(Plan, cliente.plan_id)
            if (
                "precio_contratado" not in update_data
                or update_data["precio_contratado"] is None
                or (plan_anterior and Decimal(str(update_data["precio_contratado"])) == plan_anterior.precio)
            ):
                update_data["precio_contratado"] = plan.precio
        elif "precio_contratado" not in update_data or update_data["precio_contratado"] is None:
            update_data["precio_contratado"] = plan.precio

    if "pppoe_password" in update_data:
        if update_data["pppoe_password"] and update_data["pppoe_password"].strip():
            update_data["pppoe_password"] = cifrar_opcional(update_data["pppoe_password"].strip())
        else:
            update_data.pop("pppoe_password", None)

    if "dias_semana" in update_data:
        update_data["dias_semana"] = normalizar_dias_semana(update_data["dias_semana"])

    modalidad_efectiva = update_data.get("modalidad_cobro") or cliente.modalidad_cobro or "mensual"
    if modalidad_efectiva == "mensual" and "fecha_instalacion" in update_data and update_data["fecha_instalacion"]:
        update_data["dia_ancla"] = update_data["fecha_instalacion"].day
        update_data["dia_pago"] = min(update_data["fecha_instalacion"].day, 28)
    elif "dia_ancla" in update_data and update_data["dia_ancla"]:
        update_data["dia_pago"] = min(int(update_data["dia_ancla"]), 28)

    recalcular_periodo = (
        ("fecha_instalacion" in update_data and update_data["fecha_instalacion"] != cliente.fecha_instalacion)
        or ("mes_gratis" in update_data and update_data["mes_gratis"] != cliente.mes_gratis)
        or ("modalidad_cobro" in update_data and update_data["modalidad_cobro"] != cliente.modalidad_cobro)
    )
    if "fecha_vencimiento" in update_data and update_data["fecha_vencimiento"] is None:
        update_data.pop("fecha_vencimiento", None)
    fecha_vencimiento_explicita = "fecha_vencimiento" in update_data and update_data["fecha_vencimiento"] is not None

    for field, value in update_data.items():
        setattr(cliente, field, value)

    if recalcular_periodo and cliente.plan_id and not fecha_vencimiento_explicita:
        pagos_res = await db.execute(select(func.count(Pago.id)).where(Pago.cliente_id == cliente_id))
        if (pagos_res.scalar() or 0) == 0:
            fi = cliente.fecha_instalacion or date.today()
            if (cliente.modalidad_cobro or "mensual") == "mensual":
                cliente.dia_ancla = fi.day
                cliente.dia_pago = min(fi.day, 28)
                if cliente.mes_gratis:
                    cliente.periodo_gratis_fin = fin_mes_gratis(fi)
                    cliente.fecha_vencimiento = cliente.periodo_gratis_fin
                else:
                    cliente.periodo_gratis_fin = None
                    cliente.fecha_vencimiento = fin_mes_gratis(fi)
            else:
                cliente.mes_gratis = False
                cliente.periodo_gratis_fin = None
                cliente.fecha_vencimiento = fi - timedelta(days=1)

    if cliente.estado == EstadoClienteEnum.activo:
        cliente.fuera_de_horario = bool(
            cliente.dias_semana and date.today().isoweekday() not in cliente.dias_semana
        )

    await _validar_integridad_cliente(
        db,
        sector_id=update_data.get("sector_id"),
        tipo_precio_pred_id=update_data.get("tipo_precio_pred_id"),
        latitud=cliente.latitud,
        longitud=cliente.longitud,
    )

    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise _mapear_integrity_error_cliente(exc)

    await _sincronizar_servicio_cliente(cliente, db)
    if cliente.estado == EstadoClienteEnum.activo:
        if cliente.fuera_de_horario:
            await suspender_cliente_mikrotik(
                cliente,
                db,
                comentario=f"Fuera de horario: {cliente.nombre_completo}",
            )
        else:
            await _reactivar_cliente_mikrotik(cliente, db)

    await db.refresh(cliente)
    return _serializar_cliente(cliente, current_user, es_listado=False)


@router.delete("/{cliente_id}")
async def dar_baja_cliente(
    cliente_id: int,
    current_user: CurrentAdmin,
    db: AsyncSession = Depends(get_db),
    permanente: bool = Query(default=False),
):
    cliente = await db.get(Cliente, cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail=f"Cliente con ID {cliente_id} no encontrado.")

    if cliente.ip_asignada or cliente.pppoe_usuario:
        try:
            await suspender_cliente_mikrotik(
                cliente,
                db,
                comentario=f"Baja de servicio: {cliente.nombre_completo}",
            )
        except Exception as exc:
            logger.warning("No se pudo suspender en MikroTik al dar de baja cliente %s: %s", cliente_id, exc)

    if permanente:
        nombre = cliente.nombre_completo
        try:
            await db.delete(cliente)
            await db.flush()
            return {"mensaje": f"Cliente {nombre} (ID: {cliente_id}) eliminado permanentemente."}
        except Exception:
            await db.rollback()
            raise HTTPException(
                status_code=400,
                detail=f"No se puede eliminar permanentemente a '{nombre}' porque cuenta con registros históricos vinculados (cobros, ventas o tickets). En su lugar, utilice la opción 'Dar de Baja'.",
            )
    else:
        cliente.estado = EstadoClienteEnum.cancelado
        await db.flush()
        return {"mensaje": f"Cliente {cliente.nombre_completo} (ID: {cliente_id}) ha sido dado de baja exitosamente."}
