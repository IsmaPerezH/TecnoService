"""CRUD de clientes de internet y compradores, búsqueda rápida y catálogos."""

import asyncio
import logging
import math
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, cast, func, String as SAString
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models.clientes import (
    Cliente, EstadoClienteEnum, Plan, TipoCliente, Sector, TipoPrecio, Pago,
    HistorialEstadoCliente, Titular, InstalacionEquipoRed,
)
from app.models.promesas import PromesaPago, EstadoPromesaEnum
from app.models.usuarios import Usuario
from app.schemas.clientes import (
    ClienteRead, ClienteCreate, ClienteUpdate, ClientePaginadoRead, ClienteMapaItem,
    HistorialEstadoClienteRead, NuevoServicioTitularCreate, ServicioVinculadoItem, TitularServiciosResumenRead,
)
from app.core.dependencies import UsuarioActual, AdminActual, UsuarioCobranza, RolIdEnum
from app.core.ratelimit import rate_limit
from app.core.security import cifrar_clave_portal
from app.core.crypto import cifrar_opcional
from app.services.router_resolver import (
    aprovisionar_servicio_mikrotik,
    eliminar_arp_cliente_mikrotik,
    reactivar_cliente_mikrotik as _reactivar_cliente_mikrotik,
    suspender_cliente_mikrotik,
)
from app.services.facturacion import (
    establecer_contexto_historial_cliente,
    expresion_semaforo_sql,
    fin_mes_gratis,
    normalizar_dias_semana,
)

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

_CAMPOS_RED = {
    "ip_asignada",
    "tipo_conexion",
    "pppoe_usuario",
    "pppoe_password",
    "sector_id",
    "dias_semana",
    "router_modelo",
    "router_user_default",
    "router_pass_default",
    "router_user_custom",
    "router_pass_custom",
    "wifi_ssid",
    "wifi_password",
    "antena_modelo",
    "antena_ip",
    "antena_mac",
    "antena_user",
    "antena_pass",
}


async def _sincronizar_servicio_cliente(cliente: Cliente, db: AsyncSession) -> None:
    """Sincroniza el plan y acceso del cliente en su router MikroTik si tiene servicio."""
    if not cliente.plan_id:
        return
    try:
        await aprovisionar_servicio_mikrotik(cliente, db)
    except Exception as e:
        logger.warning("No se pudo sincronizar cliente %s en RouterOS: %s", cliente.id, e)


def _serializar_cliente(cliente: Cliente, usuario_actual: Usuario, es_listado: bool = False) -> ClienteRead:
    """Prepara los datos del cliente ocultando contraseñas según el rol y la vista."""
    dto = ClienteRead.model_validate(cliente)
    dto.tiene_portal_password = bool(cliente.portal_password and str(cliente.portal_password).strip())
    dto.portal_password = None
    if es_listado or usuario_actual.rol_id == RolIdEnum.COBRANZA_VENTAS:
        dto.wifi_password = None
        dto.router_pass_default = None
        dto.router_pass_custom = None
        dto.antena_pass = None
    return dto


_expresion_semaforo_sql = expresion_semaforo_sql


def _aplicar_filtros_clientes(
    consulta,
    *,
    estado: Optional[EstadoClienteEnum] = None,
    incluir_cancelados: bool = False,
    sector_id: Optional[int] = None,
    tipo_cliente_id: Optional[int] = None,
    solo_internet: Optional[bool] = None,
    solo_compradores: Optional[bool] = None,
    semaforo: Optional[str] = None,
    buscar: Optional[str] = None,
    titular_ya_unido: bool = False,
):
    """Aplica los filtros de búsqueda, estado, sector y semáforo a la consulta de clientes."""
    if estado:
        consulta = consulta.where(Cliente.estado == estado)
    elif not incluir_cancelados:
        consulta = consulta.where(Cliente.estado != EstadoClienteEnum.cancelado)

    if sector_id:
        consulta = consulta.where(Cliente.sector_id == sector_id)
    if tipo_cliente_id is not None:
        consulta = consulta.where(Cliente.tipo_cliente_id == tipo_cliente_id)
    if solo_internet is True:
        consulta = consulta.where(Cliente.plan_id.isnot(None), Cliente.tipo_cliente_id != 3)
    elif solo_compradores is True:
        consulta = consulta.where(Cliente.tipo_cliente_id == 3)

    if semaforo and semaforo != "todos":
        sem_norm = semaforo.strip().lower()
        if sem_norm in ("verde", "ambar", "rojo", "sin_servicio"):
            hoy = date.today()
            ahora_utc = datetime.now(timezone.utc)
            consulta = consulta.where(_expresion_semaforo_sql(hoy, ahora_utc) == sem_norm)

    if buscar and buscar.strip():
        raw = buscar.strip()
        termino = f"%{raw}%"
        conds = [
            Titular.nombre_completo.ilike(termino),
            Titular.telefono.ilike(termino),
            cast(Cliente.ip_asignada, SAString).ilike(termino),
        ]
        if raw.isdigit():
            try:
                conds.append(Cliente.id == int(raw))
            except ValueError:
                pass
        else:
            conds.append(cast(Cliente.id, SAString).ilike(termino))
        if not titular_ya_unido:
            consulta = consulta.join(Titular, Cliente.titular_id == Titular.id)
        consulta = consulta.where(or_(*conds))

    return consulta


async def _adjuntar_promesas_activas(db: AsyncSession, clientes_lista: list[Cliente]) -> set[int]:
    """Marca en cada cliente si tiene una promesa de pago vigente."""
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
    usuario_actual: UsuarioActual,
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
    """Lista clientes aplicando filtros opcionales de estado, sector, semáforo y texto."""
    consulta = select(Cliente).order_by(Cliente.id.desc())
    consulta = _aplicar_filtros_clientes(
        consulta,
        estado=estado,
        incluir_cancelados=incluir_cancelados,
        sector_id=sector_id,
        tipo_cliente_id=tipo_cliente_id,
        solo_internet=solo_internet,
        solo_compradores=solo_compradores,
        semaforo=semaforo,
        buscar=buscar,
    )
    result = await db.execute(consulta.limit(limite).offset(offset))
    clientes_lista = result.scalars().all()
    await _adjuntar_promesas_activas(db, clientes_lista)
    return [_serializar_cliente(c, usuario_actual, es_listado=True) for c in clientes_lista]


@router.get("/paginado", response_model=ClientePaginadoRead)
async def listar_clientes_paginado(
    usuario_actual: UsuarioActual,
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
    """Devuelve clientes paginados con el total de registros y páginas."""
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

    consulta = _aplicar_filtros_clientes(select(Cliente), **filtros).order_by(Cliente.id.desc())
    clientes_lista = (await db.execute(consulta.limit(por_pagina).offset(offset))).scalars().all()
    await _adjuntar_promesas_activas(db, clientes_lista)

    return ClientePaginadoRead(
        items=[_serializar_cliente(c, usuario_actual, es_listado=True) for c in clientes_lista],
        total=total,
        pagina=pagina_segura,
        por_pagina=por_pagina,
        total_paginas=total_paginas,
    )


@router.get("/mapa", response_model=List[ClienteMapaItem])
async def listar_clientes_mapa(
    usuario_actual: UsuarioActual,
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
    """Devuelve clientes con coordenadas GPS válidas para mostrarlos en el mapa."""
    hoy = date.today()
    ahora_utc = datetime.now(timezone.utc)
    semaforo_sql = _expresion_semaforo_sql(hoy, ahora_utc).label("semaforo")
    consulta = select(
        Cliente.id,
        Titular.nombre_completo,
        Titular.telefono,
        Cliente.ip_asignada,
        Cliente.latitud,
        Cliente.longitud,
        Cliente.estado,
        Cliente.tipo_cliente_id,
        Cliente.sector_id,
        semaforo_sql,
    ).join(Titular, Cliente.titular_id == Titular.id).where(Cliente.latitud.isnot(None), Cliente.longitud.isnot(None))
    consulta = _aplicar_filtros_clientes(
        consulta,
        estado=estado,
        incluir_cancelados=incluir_cancelados,
        sector_id=sector_id,
        tipo_cliente_id=tipo_cliente_id,
        solo_internet=solo_internet,
        solo_compradores=solo_compradores,
        semaforo=semaforo,
        buscar=buscar,
        titular_ya_unido=True,
    ).order_by(Cliente.id.desc()).limit(limite)

    filas = (await db.execute(consulta)).all()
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
    usuario_actual: UsuarioActual,
    sector_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """Devuelve catálogos de tipos, sectores, planes, precios y la siguiente IP libre."""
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
    """Valida que las coordenadas estén completas y que el sector y tipo de precio existan."""
    if (latitud is None) != (longitud is None):
        raise HTTPException(
            status_code=400,
            detail="Las coordenadas GPS deben incluir tanto latitud como longitud válidas, o dejar ambos campos vacíos.",
        )
    if sector_id is not None and not await db.get(Sector, sector_id):
        raise HTTPException(status_code=400, detail="El sector_id proporcionado no existe.")
    if tipo_precio_pred_id is not None and not await db.get(TipoPrecio, tipo_precio_pred_id):
        raise HTTPException(status_code=400, detail="El tipo_precio_pred_id proporcionado no existe.")


async def _validar_ip_disponible(
    db: AsyncSession, ip_raw, excluir_id: Optional[int], detalle: str
) -> Optional[str]:
    """Comprueba que la dirección IP no esté asignada a otro cliente activo."""
    if not ip_raw:
        return None
    ip_str = str(ip_raw).strip()
    q = select(Cliente).where(Cliente.ip_asignada == cast(ip_str, INET), Cliente.estado != EstadoClienteEnum.cancelado)
    if excluir_id is not None:
        q = q.where(Cliente.id != excluir_id)
    if (await db.execute(q)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail=detalle.format(ip=ip_str))
    return ip_str


async def _validar_pppoe_disponible(
    db: AsyncSession, pppoe_raw: Optional[str], excluir_id: Optional[int], detalle: str
) -> Optional[str]:
    """Comprueba que el usuario PPPoE no esté asignado a otro cliente activo."""
    if not pppoe_raw or not pppoe_raw.strip():
        return None
    user_ppp = pppoe_raw.strip()
    q = select(Cliente).where(Cliente.pppoe_usuario == user_ppp, Cliente.estado != EstadoClienteEnum.cancelado)
    if excluir_id is not None:
        q = q.where(Cliente.id != excluir_id)
    if (await db.execute(q)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail=detalle.format(user=user_ppp))
    return user_ppp


def _mapear_integrity_error_cliente(exc: IntegrityError) -> HTTPException:
    """Convierte errores de duplicado o restricción de base de datos en mensajes claros."""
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
    usuario_actual: UsuarioCobranza,
    db: AsyncSession = Depends(get_db),
) -> ClienteRead:
    """Da de alta un cliente de internet o comprador y sincroniza su servicio en MikroTik."""
    tipo = await db.get(TipoCliente, data.tipo_cliente_id)
    if not tipo:
        raise HTTPException(status_code=400, detail="El tipo_cliente_id proporcionado no existe.")

    es_admin = usuario_actual.rol_id == RolIdEnum.ADMINISTRADOR
    es_internet = tipo.codigo in ("inter01", "inter02")
    if es_internet:
        if not data.plan_id:
            raise HTTPException(status_code=400, detail=f"Para clientes de internet ({tipo.codigo}) el plan_id es obligatorio.")
        plan = await db.get(Plan, data.plan_id)
        if not plan:
            raise HTTPException(status_code=400, detail="El plan_id no existe.")
        if es_admin and data.precio_contratado is not None:
            precio = data.precio_contratado
        else:
            precio = plan.precio
    else:
        precio = None

    cliente_dict = data.model_dump()
    if not es_admin and (cliente_dict.get("clasificacion_cliente") or "").lower() == "bueno":
        cliente_dict["clasificacion_cliente"] = None

    await _validar_integridad_cliente(
        db,
        sector_id=data.sector_id,
        tipo_precio_pred_id=data.tipo_precio_pred_id,
        latitud=cliente_dict.get("latitud"),
        longitud=cliente_dict.get("longitud"),
    )

    if es_internet:
        fecha_instalacion = (data.fecha_instalacion if es_admin else None) or date.today()
        modalidad = "diario" if (tipo.codigo == "inter02" or data.modalidad_cobro == "diario") else "mensual"
        dias_semana = normalizar_dias_semana(data.dias_semana)

        if modalidad == "mensual":
            dia_ancla = fecha_instalacion.day
            mes_gratis = True if data.mes_gratis is None else bool(data.mes_gratis)
            periodo_gratis_fin = fin_mes_gratis(fecha_instalacion) if mes_gratis else None
            venc_auto = periodo_gratis_fin if mes_gratis else (fecha_instalacion - timedelta(days=1))
            fecha_vencimiento = (data.fecha_vencimiento if es_admin and data.fecha_vencimiento else None) or venc_auto
        else:
            mes_gratis = False
            periodo_gratis_fin = None
            venc_auto = fecha_instalacion - timedelta(days=1)
            fecha_vencimiento = (data.fecha_vencimiento if es_admin and data.fecha_vencimiento else None) or venc_auto
            dia_ancla = None

        cliente_dict.update({
            "modalidad_cobro": modalidad,
            "fecha_instalacion": fecha_instalacion,
            "dia_ancla": dia_ancla,
            "dias_semana": dias_semana,
            "mes_gratis": mes_gratis,
            "periodo_gratis_fin": periodo_gratis_fin,
            "fecha_vencimiento": fecha_vencimiento,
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
        cliente_dict["ip_asignada"] = await _validar_ip_disponible(
            db, data.ip_asignada, None, "La direccion IP {ip} ya esta asignada a otro cliente."
        )
    cliente_dict["pppoe_usuario"] = await _validar_pppoe_disponible(
        db, data.pppoe_usuario, None, "El usuario PPPoE '{user}' ya esta asignado a otro suscriptor."
    )

    if cliente_dict.get("pppoe_password"):
        cliente_dict["pppoe_password"] = cifrar_opcional(cliente_dict["pppoe_password"].strip())

    if precio is not None:
        cliente_dict["precio_contratado"] = precio

    titular_id = cliente_dict.pop("titular_id", None)
    raw_portal_pwd = cliente_dict.pop("portal_password", None)
    portal_pwd_hashed = (
        await asyncio.to_thread(cifrar_clave_portal, raw_portal_pwd)
        if raw_portal_pwd and str(raw_portal_pwd).strip()
        else None
    )
    datos_titular = {
        "nombre_completo": cliente_dict.pop("nombre_completo"),
        "telefono": cliente_dict.pop("telefono"),
        "telefono_alternativo": cliente_dict.pop("telefono_alternativo", None),
        "correo": cliente_dict.pop("correo", None),
        "portal_password": portal_pwd_hashed,
        "clasificacion_cliente": cliente_dict.pop("clasificacion_cliente", None),
        "tipo_precio_pred_id": cliente_dict.pop("tipo_precio_pred_id", None),
    }
    cliente_dict.pop("dia_pago", None)
    campos_equipo = (
        "router_modelo", "router_user_default", "router_pass_default",
        "router_user_custom", "router_pass_custom", "wifi_ssid", "wifi_password",
        "antena_modelo", "antena_ip", "antena_mac", "antena_user", "antena_pass",
    )
    datos_equipo = {k: cliente_dict.pop(k) for k in campos_equipo if k in cliente_dict}

    titular_obj: Optional[Titular] = None
    if titular_id:
        titular_obj = await db.get(Titular, titular_id)
        if not titular_obj:
            raise HTTPException(status_code=400, detail=f"El titular_id {titular_id} no existe.")
    else:
        tel_norm = "".join(ch for ch in (datos_titular["telefono"] or "") if ch.isdigit())
        res_tit = await db.execute(
            select(Titular).where(
                func.lower(func.trim(Titular.nombre_completo)) == datos_titular["nombre_completo"].strip().lower(),
                func.regexp_replace(Titular.telefono, "[^0-9]", "", "g") == tel_norm,
            ).limit(1)
        )
        titular_obj = res_tit.scalar_one_or_none()
        if not titular_obj:
            titular_obj = Titular(
                nombre_completo=datos_titular["nombre_completo"].strip(),
                telefono=datos_titular["telefono"],
                telefono_alternativo=datos_titular["telefono_alternativo"],
                correo=datos_titular["correo"],
                portal_password=datos_titular["portal_password"],
                clasificacion_cliente=datos_titular["clasificacion_cliente"],
                tipo_precio_pred_id=datos_titular["tipo_precio_pred_id"],
                direccion_fiscal=cliente_dict.get("direccion"),
            )
            db.add(titular_obj)
            await db.flush()

    cliente_dict["titular_id"] = titular_obj.id
    cliente = Cliente(**cliente_dict)
    cliente.titular = titular_obj
    if any(v not in (None, False, "") for v in datos_equipo.values()):
        cliente.equipo_red = InstalacionEquipoRed(**datos_equipo)

    if es_internet:
        cubierto = bool(cliente.fecha_vencimiento and cliente.fecha_vencimiento >= date.today())
        if es_admin and data.estado is not None:
            cliente.estado = data.estado
        elif data.estado == EstadoClienteEnum.pendiente:
            cliente.estado = EstadoClienteEnum.pendiente
        else:
            cliente.estado = EstadoClienteEnum.activo if cubierto else EstadoClienteEnum.pendiente
    else:
        cliente.estado = EstadoClienteEnum.activo

    await establecer_contexto_historial_cliente(
        db,
        origen="clientes_api",
        usuario_id=usuario_actual.id,
        motivo=f"Alta de cliente ({tipo.codigo})",
    )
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
    return _serializar_cliente(cliente, usuario_actual, es_listado=False)


@router.get("/{cliente_id}", response_model=ClienteRead)
async def obtener_cliente(
    cliente_id: int,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
    _rl: None = Depends(rate_limit(60, 60, "cliente_detalle")),
) -> ClienteRead:
    """Obtiene la ficha completa de un cliente por su ID."""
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
    return _serializar_cliente(cliente, usuario_actual, es_listado=False)


@router.patch("/{cliente_id}", response_model=ClienteRead)
async def actualizar_cliente(
    cliente_id: int,
    data: ClienteUpdate,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
) -> ClienteRead:
    """Actualiza datos del cliente respetando permisos por rol y sincroniza MikroTik."""
    cliente = await db.get(Cliente, cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail=f"Cliente con ID {cliente_id} no encontrado.")

    update_data = data.model_dump(exclude_unset=True)

    if usuario_actual.rol_id != RolIdEnum.ADMINISTRADOR:
        for campo in list(update_data.keys()):
            if campo in _CAMPOS_COBRANZA:
                if campo == "portal_password":
                    if update_data[campo] and str(update_data[campo]).strip():
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Solo Administración puede modificar condiciones de cobranza, plan o estado del suscriptor.",
                        )
                    update_data.pop(campo, None)
                    continue
                if update_data[campo] != getattr(cliente, campo, None):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Solo Administración puede modificar condiciones de cobranza, plan o estado del suscriptor.",
                    )
                update_data.pop(campo, None)

    if usuario_actual.rol_id == RolIdEnum.COBRANZA_VENTAS:
        for campo in list(update_data.keys()):
            if campo in _CAMPOS_RED:
                actual_val = getattr(cliente, campo, None)
                nuevo_val = update_data[campo]
                if campo == "pppoe_password":
                    if nuevo_val and str(nuevo_val).strip():
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Solo Administración o Soporte Técnico pueden modificar parámetros de red o equipos del suscriptor.",
                        )
                    update_data.pop(campo, None)
                    continue
                if (nuevo_val or None) != (str(actual_val) if campo == "ip_asignada" and actual_val else (actual_val or None)):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Solo Administración o Soporte Técnico pueden modificar parámetros de red o equipos del suscriptor.",
                    )
                update_data.pop(campo, None)

    if "portal_password" in update_data:
        if update_data["portal_password"] and str(update_data["portal_password"]).strip():
            update_data["portal_password"] = await asyncio.to_thread(
                cifrar_clave_portal,
                update_data["portal_password"],
            )
        else:
            update_data.pop("portal_password", None)

    if "tipo_cliente_id" in update_data and update_data["tipo_cliente_id"] is not None:
        tipo = await db.get(TipoCliente, update_data["tipo_cliente_id"])
        if not tipo:
            raise HTTPException(status_code=400, detail="El tipo de cliente especificado no existe.")
        if tipo.codigo == "inter02" and "modalidad_cobro" not in update_data:
            update_data["modalidad_cobro"] = "diario"
        elif tipo.codigo == "inter01" and "modalidad_cobro" not in update_data:
            update_data["modalidad_cobro"] = "mensual"

    if "ip_asignada" in update_data:
        update_data["ip_asignada"] = await _validar_ip_disponible(
            db, update_data["ip_asignada"], cliente_id, "La dirección IP {ip} ya está asignada a otro cliente."
        )

    if "pppoe_usuario" in update_data:
        update_data["pppoe_usuario"] = await _validar_pppoe_disponible(
            db, update_data["pppoe_usuario"], cliente_id, "El usuario PPPoE '{user}' ya pertenece a otro suscriptor."
        )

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

    recalcular_periodo = (
        ("fecha_instalacion" in update_data and update_data["fecha_instalacion"] != cliente.fecha_instalacion)
        or ("mes_gratis" in update_data and update_data["mes_gratis"] != cliente.mes_gratis)
        or ("modalidad_cobro" in update_data and update_data["modalidad_cobro"] != cliente.modalidad_cobro)
    )
    if "fecha_vencimiento" in update_data and update_data["fecha_vencimiento"] is None:
        update_data.pop("fecha_vencimiento", None)
    fecha_vencimiento_explicita = "fecha_vencimiento" in update_data and update_data["fecha_vencimiento"] is not None

    ip_anterior = str(cliente.ip_asignada).split("/")[0].strip() if cliente.ip_asignada else None

    await establecer_contexto_historial_cliente(
        db,
        origen="clientes_api",
        usuario_id=usuario_actual.id,
        motivo="Actualización de ficha/condiciones de cliente",
    )
    for field, value in update_data.items():
        setattr(cliente, field, value)

    if recalcular_periodo and cliente.plan_id and not fecha_vencimiento_explicita:
        pagos_res = await db.execute(select(func.count(Pago.id)).where(Pago.cliente_id == cliente_id))
        if (pagos_res.scalar() or 0) == 0:
            fi = cliente.fecha_instalacion or date.today()
            if (cliente.modalidad_cobro or "mensual") == "mensual":
                cliente.dia_ancla = fi.day
                if cliente.mes_gratis:
                    cliente.periodo_gratis_fin = fin_mes_gratis(fi)
                    cliente.fecha_vencimiento = cliente.periodo_gratis_fin
                else:
                    cliente.periodo_gratis_fin = None
                    cliente.fecha_vencimiento = fi - timedelta(days=1)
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
    ip_actual = str(cliente.ip_asignada).split("/")[0].strip() if cliente.ip_asignada else None
    if ip_anterior and ip_anterior != ip_actual:
        await eliminar_arp_cliente_mikrotik(ip_anterior, cliente, db)

    if cliente.estado == EstadoClienteEnum.activo:
        if cliente.fuera_de_horario:
            await suspender_cliente_mikrotik(
                cliente,
                db,
                comentario=f"Fuera de horario: {cliente.nombre_completo}",
            )
        else:
            await _reactivar_cliente_mikrotik(cliente, db)
    elif cliente.estado in (EstadoClienteEnum.suspendido, EstadoClienteEnum.cancelado) and (
        cliente.ip_asignada or cliente.pppoe_usuario
    ):
        await suspender_cliente_mikrotik(
            cliente,
            db,
            comentario=f"Estado {cliente.estado.value}: {cliente.nombre_completo}",
        )

    await db.refresh(cliente)
    return _serializar_cliente(cliente, usuario_actual, es_listado=False)


@router.delete("/{cliente_id}")
async def dar_baja_cliente(
    cliente_id: int,
    usuario_actual: AdminActual,
    db: AsyncSession = Depends(get_db),
    permanente: bool = Query(default=False),
):
    """Da de baja un cliente o lo elimina permanentemente si no tiene historial."""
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
    if cliente.ip_asignada:
        await eliminar_arp_cliente_mikrotik(str(cliente.ip_asignada), cliente, db)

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
        await establecer_contexto_historial_cliente(
            db,
            origen="clientes_api",
            usuario_id=usuario_actual.id,
            motivo="Baja administrativa de servicio",
        )
        cliente.estado = EstadoClienteEnum.cancelado
        await db.flush()
        return {"mensaje": f"Cliente {cliente.nombre_completo} (ID: {cliente_id}) ha sido dado de baja exitosamente."}


@router.get("/{cliente_id}/historial", response_model=List[HistorialEstadoClienteRead])
async def listar_historial_estado_cliente(
    cliente_id: int,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
    limite: int = Query(default=100, ge=1, le=500),
) -> List[HistorialEstadoClienteRead]:
    """Devuelve el historial de altas, cortes, reactivaciones y cambios de plan."""
    cliente = await db.get(Cliente, cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail=f"Cliente con ID {cliente_id} no encontrado.")

    res = await db.execute(
        select(HistorialEstadoCliente)
        .options(
            selectinload(HistorialEstadoCliente.plan_anterior),
            selectinload(HistorialEstadoCliente.plan_nuevo),
            selectinload(HistorialEstadoCliente.usuario),
        )
        .where(HistorialEstadoCliente.cliente_id == cliente_id)
        .order_by(HistorialEstadoCliente.fecha.desc(), HistorialEstadoCliente.id.desc())
        .limit(limite)
    )
    salida: List[HistorialEstadoClienteRead] = []
    for h in res.scalars().all():
        dto = HistorialEstadoClienteRead.model_validate(h)
        dto.nombre_plan_anterior = h.plan_anterior.nombre if h.plan_anterior else None
        dto.nombre_plan_nuevo = h.plan_nuevo.nombre if h.plan_nuevo else None
        dto.nombre_usuario = h.usuario.nombre_usuario if h.usuario else None
        salida.append(dto)
    return salida


@router.get("/{cliente_id}/servicios-vinculados", response_model=TitularServiciosResumenRead)
async def obtener_servicios_vinculados_titular(
    cliente_id: int,
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
) -> TitularServiciosResumenRead:
    """Devuelve todos los contratos/ubicaciones de servicio pertenecientes al mismo titular."""
    cliente = await db.get(Cliente, cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail=f"Cliente con ID {cliente_id} no encontrado.")

    titular = await db.get(Titular, cliente.titular_id) if cliente.titular_id else None
    if titular:
        res_serv = await db.execute(
            select(Cliente)
            .options(selectinload(Cliente.plan), selectinload(Cliente.sector))
            .where(Cliente.titular_id == titular.id)
            .order_by(Cliente.id.asc())
        )
        servicios_bd = list(res_serv.scalars().all())
    else:
        res_serv = await db.execute(
            select(Cliente)
            .options(selectinload(Cliente.plan), selectinload(Cliente.sector))
            .where(Cliente.id == cliente.id)
        )
        servicios_bd = list(res_serv.scalars().all())

    await _adjuntar_promesas_activas(db, servicios_bd)

    items: List[ServicioVinculadoItem] = []
    activos = 0
    mensualidad_acum = Decimal("0.00")
    for srv in servicios_bd:
        precio_ef = Decimal(str(srv.precio_contratado if srv.precio_contratado is not None else (srv.plan.precio if srv.plan else 0)))
        if srv.estado == EstadoClienteEnum.activo and srv.tipo_cliente_id != 3 and srv.plan_id is not None:
            activos += 1
            mensualidad_acum += precio_ef
        items.append(
            ServicioVinculadoItem(
                id=srv.id,
                etiqueta_servicio=srv.etiqueta_servicio or "Domicilio principal",
                direccion=srv.direccion,
                ip_asignada=str(srv.ip_asignada) if srv.ip_asignada else None,
                pppoe_usuario=srv.pppoe_usuario,
                plan_id=srv.plan_id,
                plan_nombre=srv.plan.nombre if srv.plan else None,
                sector_id=srv.sector_id,
                sector_nombre=srv.sector.nombre if srv.sector else None,
                precio_efectivo=precio_ef.quantize(Decimal("0.01")),
                fecha_vencimiento=srv.fecha_vencimiento,
                estado=srv.estado,
                semaforo=srv.semaforo,
                es_actual=(srv.id == cliente.id),
            )
        )

    return TitularServiciosResumenRead(
        titular_id=titular.id if titular else cliente.id,
        nombre_completo=titular.nombre_completo if titular else cliente.nombre_completo,
        telefono=titular.telefono if titular else cliente.telefono,
        correo=titular.correo if titular else cliente.correo,
        rfc=titular.rfc if titular else None,
        total_servicios=len(items),
        servicios_activos=activos,
        mensualidad_acumulada=mensualidad_acum.quantize(Decimal("0.01")),
        servicios=items,
    )


@router.post("/{cliente_id}/servicios", response_model=ClienteRead, status_code=status.HTTP_201_CREATED)
async def agregar_servicio_adicional_titular(
    cliente_id: int,
    data: NuevoServicioTitularCreate,
    usuario_actual: UsuarioCobranza,
    db: AsyncSession = Depends(get_db),
) -> ClienteRead:
    """Crea un nuevo contrato/domicilio de internet vinculado al mismo Titular sin duplicar su identidad."""
    base_cli = await db.get(Cliente, cliente_id)
    if not base_cli:
        raise HTTPException(status_code=404, detail=f"Cliente base con ID {cliente_id} no encontrado.")

    titular_id = base_cli.titular_id
    if not titular_id:
        tit = Titular(
            nombre_completo=base_cli.nombre_completo,
            telefono=base_cli.telefono,
            telefono_alternativo=base_cli.telefono_alternativo,
            correo=base_cli.correo,
            direccion_fiscal=base_cli.direccion,
        )
        db.add(tit)
        await db.flush()
        base_cli.titular_id = tit.id
        titular_id = tit.id

    nuevo_payload = ClienteCreate(
        titular_id=titular_id,
        etiqueta_servicio=data.etiqueta_servicio.strip(),
        nombre_completo=base_cli.nombre_completo,
        telefono=base_cli.telefono,
        telefono_alternativo=base_cli.telefono_alternativo,
        correo=base_cli.correo,
        direccion=data.direccion.strip(),
        latitud=data.latitud,
        longitud=data.longitud,
        tipo_cliente_id=data.tipo_cliente_id,
        clasificacion_cliente=base_cli.clasificacion_cliente,
        plan_id=data.plan_id,
        sector_id=data.sector_id,
        precio_contratado=data.precio_contratado,
        ip_asignada=data.ip_asignada,
        tipo_conexion=data.tipo_conexion,
        pppoe_usuario=data.pppoe_usuario,
        pppoe_password=data.pppoe_password,
        modalidad_cobro=data.modalidad_cobro,
        fecha_instalacion=data.fecha_instalacion,
        mes_gratis=data.mes_gratis,
        portal_password=base_cli.portal_password,
    )
    return await crear_cliente(data=nuevo_payload, usuario_actual=usuario_actual, db=db)
