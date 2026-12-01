"""Resumen financiero, clientes en gracia, últimos pagos y métricas de red."""

from datetime import date, datetime, timedelta, timezone
from typing import List, Optional
from decimal import Decimal
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, case, and_, or_
from pydantic import BaseModel

from app.database import get_db
from app.core.dependencies import UsuarioActual, RolIdEnum
from app.models.clientes import (
    Cliente, Pago, Plan, EstadoClienteEnum, EstadoPagoEnum, Sector, HistorialEstadoCliente, Titular,
)
from app.models.inventario import (
    Venta, DetalleVenta, EstadoVentaEnum, Producto, MovimientoInventario, TipoMovEnum, StockTecnico,
)
from app.models.ordenes import OrdenServicio, DetalleOrdenServicio, TipoOrdenEnum, EstadoOrdenEnum
from app.models.monitoreo import SectorIncidente
from app.models.tickets import Ticket, EstadoTicketEnum
from app.config import settings
from app.services.facturacion import tiene_promesa_activa_sql

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

DIAS_SERIE = 14
PRIORIDADES_ORDEN = ["critica", "alta", "media", "baja"]


class ClienteAtencionPrioritaria(BaseModel):
    """Resumen de un cliente vencido que sigue en período de gracia."""

    id: int
    nombre_completo: str
    telefono: Optional[str] = None
    direccion: Optional[str] = None
    ip_asignada: Optional[str] = None
    fecha_vencimiento: Optional[date] = None
    dia_pago: Optional[int] = None
    precio_contratado: Decimal
    dias_vencido: int
    dias_restantes_gracia: int
    estado: str


class ResumenDashboard(BaseModel):
    """Métricas principales de ingresos, clientes y estado de red del panel."""

    ingresos_mes_total: float
    ingresos_mes_internet: float
    ingresos_mes_ventas: float
    ingresos_hoy_total: float
    ingresos_hoy_internet: float
    ingresos_hoy_ventas: float
    total_pagos_mes: int
    total_ventas_mes: int
    metodos_pago_mes: dict
    total_clientes: int
    clientes_al_corriente: int
    clientes_en_gracia: int
    clientes_suspendidos: int
    porcentaje_al_corriente: int
    total_sectores: int
    sectores_operativos: int
    sectores_caidos: int
    disponibilidad_red: float
    clientes_en_gracia_lista: List[ClienteAtencionPrioritaria]


class PuntoIngreso(BaseModel):
    """Ingresos diarios separados entre internet y tienda."""

    fecha: date
    internet: float
    tienda: float
    total: float


class SectorCaidoDetalle(BaseModel):
    """Detalle de un sector con falla abierta y tiempo caído."""

    sector_id: int
    sector: str
    clientes_afectados: int
    minutos: int
    iniciado_en: datetime


class PrioridadConteo(BaseModel):
    """Cantidad de tickets abiertos por nivel de prioridad."""

    prioridad: str
    abiertos: int


class UltimoPagoItem(BaseModel):
    """Resumen de un pago reciente para el panel operativo."""

    id: int
    folio: str
    monto: float
    metodo_pago: str
    fecha_pago: date
    creado_en: datetime
    cliente_id: int
    cliente_nombre: str


class UltimoTicketItem(BaseModel):
    """Resumen de un ticket reciente para el panel operativo."""

    id: int
    asunto: str
    prioridad: str
    estado: str
    creado_en: datetime
    cliente_id: int
    cliente_nombre: str


class ResumenOperativo(BaseModel):
    """Indicadores diarios de ingresos, incidentes de red y tickets recientes."""

    ingresos_serie: List[PuntoIngreso]
    sectores_caidos_detalle: List[SectorCaidoDetalle]
    incidentes_abiertos: int
    incidentes_30d: int
    mttr_minutos_30d: Optional[float]
    tickets_abiertos_por_prioridad: List[PrioridadConteo]
    tickets_abiertos_total: int
    ultimos_pagos: List[UltimoPagoItem] = []
    ultimos_tickets: List[UltimoTicketItem] = []


def construir_serie_diaria(
    hoy: date,
    dias: int,
    ingresos_internet: dict,
    ingresos_tienda: dict,
) -> List[dict]:
    """Arma la lista diaria de ingresos rellenando con cero los días sin cobros."""
    serie: List[dict] = []
    for i in range(dias - 1, -1, -1):
        dia = hoy - timedelta(days=i)
        internet = float(ingresos_internet.get(dia, 0.0))
        tienda = float(ingresos_tienda.get(dia, 0.0))
        serie.append({
            "fecha": dia,
            "internet": round(internet, 2),
            "tienda": round(tienda, 2),
            "total": round(internet + tienda, 2),
        })
    return serie


@router.get("/resumen", response_model=ResumenDashboard)
async def obtener_resumen_dashboard(
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
) -> ResumenDashboard:
    """Devuelve ingresos del día y mes, estado de clientes y disponibilidad de sectores."""
    hoy = date.today()
    inicio_mes = hoy.replace(day=1)

    res_pagos_mes = await db.execute(
        select(func.coalesce(func.sum(Pago.monto), 0), func.count(Pago.id)).where(
            Pago.fecha_pago >= inicio_mes, Pago.estado == EstadoPagoEnum.activo
        )
    )
    ingresos_mes_internet_val, total_pagos_mes_val = res_pagos_mes.first()

    res_ventas_mes = await db.execute(
        select(func.coalesce(func.sum(Venta.total), 0), func.count(Venta.id)).where(
            Venta.fecha_venta >= inicio_mes, Venta.estado == EstadoVentaEnum.activa
        )
    )
    ingresos_mes_ventas_val, total_ventas_mes_val = res_ventas_mes.first()

    ingresos_hoy_internet_val = (await db.execute(
        select(func.coalesce(func.sum(Pago.monto), 0)).where(
            Pago.fecha_pago == hoy, Pago.estado == EstadoPagoEnum.activo
        )
    )).scalar() or 0

    ingresos_hoy_ventas_val = (await db.execute(
        select(func.coalesce(func.sum(Venta.total), 0)).where(
            Venta.fecha_venta == hoy, Venta.estado == EstadoVentaEnum.activa
        )
    )).scalar() or 0

    metodos_map = {"efectivo": 0.0, "transferencia": 0.0, "deposito": 0.0, "tarjeta": 0.0}
    for q_met in (
        select(Pago.metodo_pago, func.coalesce(func.sum(Pago.monto), 0))
        .where(Pago.fecha_pago >= inicio_mes, Pago.estado == EstadoPagoEnum.activo)
        .group_by(Pago.metodo_pago),
        select(Venta.metodo_pago, func.coalesce(func.sum(Venta.total), 0))
        .where(Venta.fecha_venta >= inicio_mes, Venta.estado == EstadoVentaEnum.activa)
        .group_by(Venta.metodo_pago),
    ):
        for m, monto in (await db.execute(q_met)).all():
            met_str = m.value if hasattr(m, "value") else str(m)
            metodos_map[met_str] = metodos_map.get(met_str, 0.0) + float(monto)

    dias_gracia = settings.DIAS_GRACIA
    fecha_corte_gracia = hoy - timedelta(days=dias_gracia)
    ahora_utc = datetime.now(timezone.utc)

    base_clientes = and_(
        Cliente.estado != EstadoClienteEnum.cancelado,
        Cliente.tipo_cliente_id != 3,
        Cliente.plan_id.isnot(None),
    )
    es_bueno_sql = func.lower(func.coalesce(Titular.clasificacion_cliente, "")) == "bueno"
    tiene_promesa_sql = tiene_promesa_activa_sql(ahora_utc)
    cond_al_corriente = and_(
        Cliente.estado != EstadoClienteEnum.suspendido,
        or_(Cliente.fecha_vencimiento.is_(None), Cliente.fecha_vencimiento >= hoy),
    )
    cond_en_gracia = and_(
        Cliente.estado != EstadoClienteEnum.suspendido,
        Cliente.fecha_vencimiento.isnot(None),
        Cliente.fecha_vencimiento < hoy,
        or_(
            es_bueno_sql,
            tiene_promesa_sql,
            and_(
                func.coalesce(Cliente.modalidad_cobro, "mensual") != "diario",
                Cliente.fecha_vencimiento >= fecha_corte_gracia,
            ),
        ),
    )

    res_conteos = await db.execute(
        select(
            func.count(Cliente.id).label("total"),
            func.coalesce(func.sum(case((cond_al_corriente, 1), else_=0)), 0).label("al_corriente"),
            func.coalesce(func.sum(case((cond_en_gracia, 1), else_=0)), 0).label("en_gracia"),
        )
        .select_from(Cliente)
        .join(Titular, Titular.id == Cliente.titular_id)
        .where(base_clientes)
    )
    fila_conteo = res_conteos.first()
    total_clientes_val = int(fila_conteo.total or 0) if fila_conteo else 0
    al_corriente_val = int(fila_conteo.al_corriente or 0) if fila_conteo else 0
    en_gracia_val = int(fila_conteo.en_gracia or 0) if fila_conteo else 0
    suspendidos_val = max(0, total_clientes_val - al_corriente_val - en_gracia_val)

    res_gracia_cli = await db.execute(
        select(Cliente)
        .join(Titular, Titular.id == Cliente.titular_id)
        .where(base_clientes, cond_en_gracia)
        .order_by(Cliente.fecha_vencimiento.asc(), Cliente.id.asc())
        .limit(50)
    )
    lista_prioritaria = []
    for c in res_gracia_cli.scalars().all():
        dias_v = (hoy - c.fecha_vencimiento).days if c.fecha_vencimiento else 0
        es_bueno = (getattr(c, "clasificacion_cliente", None) or "").lower() == "bueno"
        restantes = max(0, dias_gracia - dias_v) if not es_bueno else 0
        lista_prioritaria.append(
            ClienteAtencionPrioritaria(
                id=c.id,
                nombre_completo=c.nombre_completo,
                telefono=c.telefono,
                direccion=c.direccion,
                ip_asignada=str(c.ip_asignada) if c.ip_asignada else None,
                fecha_vencimiento=c.fecha_vencimiento,
                dia_pago=c.dia_pago,
                precio_contratado=c.precio_contratado or Decimal("350.00"),
                dias_vencido=dias_v,
                dias_restantes_gracia=restantes,
                estado=c.estado.value if hasattr(c.estado, "value") else str(c.estado),
            )
        )

    lista_prioritaria.sort(key=lambda x: x.dias_restantes_gracia)
    pct_corriente = round((al_corriente_val / total_clientes_val) * 100) if total_clientes_val > 0 else 0

    total_sectores = 0
    sectores_operativos = 0
    sectores_caidos = 0
    disponibilidad = 100.0

    try:
        total_sectores = (await db.execute(select(func.count(Sector.id)).where(Sector.activo == True))).scalar() or 0
        res_inc = await db.execute(
            select(func.count(func.distinct(SectorIncidente.sector_id))).where(SectorIncidente.estado_falla == "abierto")
        )
        sectores_caidos = min(res_inc.scalar() or 0, total_sectores)
        sectores_operativos = max(total_sectores - sectores_caidos, 0)
        disponibilidad = round((1 - (sectores_caidos / total_sectores)) * 100, 1) if total_sectores > 0 else 100.0
    except Exception:
        pass

    ver_finanzas = usuario_actual.rol_id != RolIdEnum.TECNICO

    return ResumenDashboard(
        ingresos_mes_total=round(float(ingresos_mes_internet_val) + float(ingresos_mes_ventas_val), 2) if ver_finanzas else 0.0,
        ingresos_mes_internet=round(float(ingresos_mes_internet_val), 2) if ver_finanzas else 0.0,
        ingresos_mes_ventas=round(float(ingresos_mes_ventas_val), 2) if ver_finanzas else 0.0,
        ingresos_hoy_total=round(float(ingresos_hoy_internet_val) + float(ingresos_hoy_ventas_val), 2) if ver_finanzas else 0.0,
        ingresos_hoy_internet=round(float(ingresos_hoy_internet_val), 2) if ver_finanzas else 0.0,
        ingresos_hoy_ventas=round(float(ingresos_hoy_ventas_val), 2) if ver_finanzas else 0.0,
        total_pagos_mes=int(total_pagos_mes_val) if ver_finanzas else 0,
        total_ventas_mes=int(total_ventas_mes_val) if ver_finanzas else 0,
        metodos_pago_mes=metodos_map if ver_finanzas else {"efectivo": 0.0, "transferencia": 0.0, "deposito": 0.0, "tarjeta": 0.0},
        total_clientes=total_clientes_val,
        clientes_al_corriente=al_corriente_val,
        clientes_en_gracia=en_gracia_val,
        clientes_suspendidos=suspendidos_val,
        porcentaje_al_corriente=pct_corriente,
        total_sectores=total_sectores,
        sectores_operativos=sectores_operativos,
        sectores_caidos=sectores_caidos,
        disponibilidad_red=disponibilidad,
        clientes_en_gracia_lista=lista_prioritaria[:15],
    )


@router.get("/operativo", response_model=ResumenOperativo)
async def obtener_resumen_operativo(
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
) -> ResumenOperativo:
    """Devuelve la serie de ingresos de 14 días, sectores caídos y actividad reciente."""
    hoy = date.today()
    desde = hoy - timedelta(days=DIAS_SERIE - 1)

    q_pagos = (
        select(Pago.fecha_pago, func.coalesce(func.sum(Pago.monto), 0))
        .where(Pago.fecha_pago >= desde, Pago.estado == EstadoPagoEnum.activo)
        .group_by(Pago.fecha_pago)
    )
    ingresos_internet = {f: float(m) for f, m in (await db.execute(q_pagos)).all()}

    q_ventas = (
        select(Venta.fecha_venta, func.coalesce(func.sum(Venta.total), 0))
        .where(Venta.fecha_venta >= desde, Venta.estado == EstadoVentaEnum.activa)
        .group_by(Venta.fecha_venta)
    )
    ingresos_tienda = {f: float(m) for f, m in (await db.execute(q_ventas)).all()}

    ver_finanzas = usuario_actual.rol_id != RolIdEnum.TECNICO
    serie = (
        construir_serie_diaria(hoy, DIAS_SERIE, ingresos_internet, ingresos_tienda)
        if ver_finanzas
        else construir_serie_diaria(hoy, DIAS_SERIE, {}, {})
    )

    ahora = datetime.now(timezone.utc)
    q_incid = (
        select(SectorIncidente, Sector.nombre)
        .join(Sector, Sector.id == SectorIncidente.sector_id)
        .where(SectorIncidente.estado_falla == "abierto")
        .order_by(SectorIncidente.iniciado_en.desc())
    )
    detalle: List[SectorCaidoDetalle] = []
    for inc, nombre_sector in (await db.execute(q_incid)).all():
        inicio = inc.iniciado_en
        if inicio is not None and inicio.tzinfo is None:
            inicio = inicio.replace(tzinfo=timezone.utc)
        minutos = int((ahora - inicio).total_seconds() // 60) if inicio else 0
        detalle.append(
            SectorCaidoDetalle(
                sector_id=inc.sector_id,
                sector=nombre_sector,
                clientes_afectados=inc.clientes_afectados,
                minutos=max(minutos, 0),
                iniciado_en=inicio or ahora,
            )
        )

    hace_30d = ahora - timedelta(days=30)
    incidentes_30d = (await db.execute(
        select(func.count(SectorIncidente.id)).where(SectorIncidente.iniciado_en >= hace_30d)
    )).scalar() or 0

    mttr = (await db.execute(
        select(func.avg(SectorIncidente.duracion_minutos)).where(
            SectorIncidente.estado_falla == "resuelto",
            SectorIncidente.resuelto_en >= hace_30d,
            SectorIncidente.duracion_minutos.isnot(None),
        )
    )).scalar()

    estados_abiertos = [
        EstadoTicketEnum.abierto,
        EstadoTicketEnum.en_proceso,
        EstadoTicketEnum.esperando_cliente,
    ]
    q_tk = (
        select(Ticket.prioridad, func.count(Ticket.id))
        .where(Ticket.estado.in_(estados_abiertos))
        .group_by(Ticket.prioridad)
    )
    conteo: dict = {}
    for prioridad, cantidad in (await db.execute(q_tk)).all():
        clave = prioridad.value if hasattr(prioridad, "value") else str(prioridad)
        conteo[clave] = int(cantidad)

    ultimos_pagos_lista: List[UltimoPagoItem] = []
    if ver_finanzas:
        q_ultimos_pagos = (
            select(Pago, Titular.nombre_completo)
            .join(Cliente, Pago.cliente_id == Cliente.id)
            .join(Titular, Cliente.titular_id == Titular.id)
            .where(Pago.estado == EstadoPagoEnum.activo)
            .order_by(Pago.id.desc())
            .limit(6)
        )
        res_pagos = await db.execute(q_ultimos_pagos)
        for p, nombre_cli in res_pagos.all():
            met_str = p.metodo_pago.value if hasattr(p.metodo_pago, "value") else str(p.metodo_pago)
            ultimos_pagos_lista.append(
                UltimoPagoItem(
                    id=p.id,
                    folio=p.folio,
                    monto=float(p.monto),
                    metodo_pago=met_str,
                    fecha_pago=p.fecha_pago,
                    creado_en=p.creado_en,
                    cliente_id=p.cliente_id,
                    cliente_nombre=nombre_cli,
                )
            )

    q_ultimos_tickets = (
        select(Ticket, Titular.nombre_completo)
        .join(Cliente, Ticket.cliente_id == Cliente.id)
        .join(Titular, Cliente.titular_id == Titular.id)
        .order_by(Ticket.id.desc())
        .limit(6)
    )
    res_tickets = await db.execute(q_ultimos_tickets)
    ultimos_tickets_lista: List[UltimoTicketItem] = []
    for t, nombre_cli in res_tickets.all():
        prio_str = t.prioridad.value if hasattr(t.prioridad, "value") else str(t.prioridad)
        est_str = t.estado.value if hasattr(t.estado, "value") else str(t.estado)
        ultimos_tickets_lista.append(
            UltimoTicketItem(
                id=t.id,
                asunto=t.asunto,
                prioridad=prio_str,
                estado=est_str,
                creado_en=t.creado_en,
                cliente_id=t.cliente_id,
                cliente_nombre=nombre_cli,
            )
        )

    return ResumenOperativo(
        ingresos_serie=[PuntoIngreso(**punto) for punto in serie],
        sectores_caidos_detalle=detalle,
        incidentes_abiertos=len(detalle),
        incidentes_30d=int(incidentes_30d),
        mttr_minutos_30d=round(float(mttr), 1) if mttr is not None else None,
        tickets_abiertos_por_prioridad=[
            PrioridadConteo(prioridad=p, abiertos=conteo.get(p, 0)) for p in PRIORIDADES_ORDEN
        ],
        tickets_abiertos_total=sum(conteo.values()),
        ultimos_pagos=ultimos_pagos_lista,
        ultimos_tickets=ultimos_tickets_lista,
    )


@router.get("/analitica")
async def obtener_analitica_negocio(
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
):
    """Calcula indicadores de negocio: ingresos mensuales, margen en tienda, instalaciones y bajas."""
    ver_finanzas = usuario_actual.rol_id != RolIdEnum.TECNICO
    hoy = date.today()
    inicio_mes = hoy.replace(day=1)
    if hoy.month == 12:
        inicio_prox_mes = date(hoy.year + 1, 1, 1)
    else:
        inicio_prox_mes = date(hoy.year, hoy.month + 1, 1)
    ahora_utc = datetime.now(timezone.utc)
    hace_30d = ahora_utc - timedelta(days=30)

    precio_efectivo_expr = func.coalesce(Cliente.precio_contratado, Plan.precio, 0)

    # 1. MRR y ARPU de suscriptores activos de internet
    res_mrr = (
        await db.execute(
            select(
                func.count(Cliente.id).label("activos"),
                func.coalesce(func.sum(precio_efectivo_expr), 0).label("mrr"),
            )
            .join(Plan, Plan.id == Cliente.plan_id)
            .where(
                Cliente.estado == EstadoClienteEnum.activo,
                Cliente.tipo_cliente_id != 3,
                Cliente.plan_id.isnot(None),
            )
        )
    ).first()
    activos_internet = int(res_mrr.activos or 0) if res_mrr else 0
    mrr_activo = float(res_mrr.mrr or 0) if (res_mrr and ver_finanzas) else 0.0
    arpu_activo = round(mrr_activo / activos_internet, 2) if (activos_internet > 0 and ver_finanzas) else 0.0

    # Ingresos cobrados en el mes actual vs ingreso diferido (períodos futuros adelantados)
    cobrado_mes = float(
        (
            await db.execute(
                select(func.coalesce(func.sum(Pago.monto), 0)).where(
                    Pago.fecha_pago >= inicio_mes,
                    Pago.estado == EstadoPagoEnum.activo,
                )
            )
        ).scalar()
        or 0
    )
    ingreso_diferido = float(
        (
            await db.execute(
                select(func.coalesce(func.sum(Pago.monto), 0)).where(
                    Pago.periodo_inicio >= inicio_prox_mes,
                    Pago.estado == EstadoPagoEnum.activo,
                )
            )
        ).scalar()
        or 0
    )
    eficiencia_cobranza = (
        round((cobrado_mes / mrr_activo) * 100, 1) if (mrr_activo > 0 and ver_finanzas) else 0.0
    )

    # Desglose por Sector (Torre)
    res_sectores = (
        await db.execute(
            select(
                Sector.id,
                Sector.nombre,
                func.count(Cliente.id).filter(Cliente.estado == EstadoClienteEnum.activo).label("activos"),
                func.count(Cliente.id).filter(Cliente.estado == EstadoClienteEnum.suspendido).label("suspendidos"),
                func.coalesce(
                    func.sum(precio_efectivo_expr).filter(Cliente.estado == EstadoClienteEnum.activo),
                    0,
                ).label("mrr"),
            )
            .outerjoin(
                Cliente,
                and_(
                    Cliente.sector_id == Sector.id,
                    Cliente.estado != EstadoClienteEnum.cancelado,
                    Cliente.tipo_cliente_id != 3,
                    Cliente.plan_id.isnot(None),
                ),
            )
            .outerjoin(Plan, Plan.id == Cliente.plan_id)
            .where(Sector.activo == True)
            .group_by(Sector.id, Sector.nombre)
            .order_by(func.coalesce(func.sum(precio_efectivo_expr).filter(Cliente.estado == EstadoClienteEnum.activo), 0).desc())
        )
    ).all()
    por_sector = [
        {
            "sector_id": sid,
            "sector": nom,
            "clientes_activos": int(act or 0),
            "clientes_suspendidos": int(susp or 0),
            "mrr": round(float(mrr or 0), 2) if ver_finanzas else 0.0,
            "arpu": round(float(mrr or 0) / int(act), 2) if (int(act or 0) > 0 and ver_finanzas) else 0.0,
        }
        for sid, nom, act, susp, mrr in res_sectores
    ]

    # Desglose por Tecnología (Inalámbrico vs Fibra Óptica)
    res_tec = (
        await db.execute(
            select(
                Plan.tecnologia,
                func.count(Cliente.id).label("activos"),
                func.coalesce(func.sum(precio_efectivo_expr), 0).label("mrr"),
            )
            .join(Plan, Plan.id == Cliente.plan_id)
            .where(
                Cliente.estado == EstadoClienteEnum.activo,
                Cliente.tipo_cliente_id != 3,
            )
            .group_by(Plan.tecnologia)
        )
    ).all()
    por_tecnologia = [
        {
            "tecnologia": tec.value if hasattr(tec, "value") else str(tec),
            "clientes_activos": int(act or 0),
            "mrr": round(float(mrr or 0), 2) if ver_finanzas else 0.0,
            "arpu": round(float(mrr or 0) / int(act), 2) if (int(act or 0) > 0 and ver_finanzas) else 0.0,
        }
        for tec, act, mrr in res_tec
    ]

    # 2. Margen Bruto Real en Tienda (POS) usando costo_unitario_snapshot
    res_vta_mes = (
        await db.execute(
            select(
                func.coalesce(func.sum(DetalleVenta.subtotal), 0).label("subtotal_bruto"),
                func.coalesce(
                    func.sum(DetalleVenta.cantidad * DetalleVenta.costo_unitario_snapshot),
                    0,
                ).label("costo_ mercancia"),
            )
            .join(Venta, Venta.id == DetalleVenta.venta_id)
            .where(Venta.fecha_venta >= inicio_mes, Venta.estado == EstadoVentaEnum.activa)
        )
    ).first()
    desc_ventas_mes = float(
        (
            await db.execute(
                select(func.coalesce(func.sum(Venta.descuento), 0)).where(
                    Venta.fecha_venta >= inicio_mes, Venta.estado == EstadoVentaEnum.activa
                )
            )
        ).scalar()
        or 0
    )
    ventas_ingresos_mes = max(0.0, float((res_vta_mes[0] if res_vta_mes else 0) or 0) - desc_ventas_mes)
    ventas_costo_mes = float((res_vta_mes[1] if res_vta_mes else 0) or 0)
    ventas_utilidad_mes = round(ventas_ingresos_mes - ventas_costo_mes, 2)
    ventas_margen_pct = (
        round((ventas_utilidad_mes / ventas_ingresos_mes) * 100, 1) if ventas_ingresos_mes > 0 else 0.0
    )

    # 3. Costo Real de Instalación (CAC Técnico) y Retorno (Payback en meses)
    res_inst = (
        await db.execute(
            select(
                func.count(func.distinct(OrdenServicio.id)),
                func.coalesce(func.sum(DetalleOrdenServicio.cantidad * DetalleOrdenServicio.costo_unitario_snapshot), 0),
            )
            .outerjoin(DetalleOrdenServicio, DetalleOrdenServicio.orden_servicio_id == OrdenServicio.id)
            .where(
                OrdenServicio.tipo == TipoOrdenEnum.instalacion,
                OrdenServicio.estado == EstadoOrdenEnum.completada,
            )
        )
    ).first()
    total_instalaciones = int((res_inst[0] if res_inst else 0) or 0)
    costo_mat_inst = float((res_inst[1] if res_inst else 0) or 0)
    mano_obra_inst = float(
        (
            await db.execute(
                select(func.coalesce(func.sum(OrdenServicio.costo_mano_obra), 0)).where(
                    OrdenServicio.tipo == TipoOrdenEnum.instalacion,
                    OrdenServicio.estado == EstadoOrdenEnum.completada,
                )
            )
        ).scalar()
        or 0
    )
    inversion_neta_total = max(0.0, costo_mat_inst - mano_obra_inst)
    subsidio_prom_inst = round(inversion_neta_total / total_instalaciones, 2) if total_instalaciones > 0 else 0.0
    payback_meses = (
        round(subsidio_prom_inst / arpu_activo, 1)
        if (arpu_activo > 0 and subsidio_prom_inst > 0 and ver_finanzas)
        else 0.0
    )

    # 4. Salud del Kardex y Valuación de Inventario
    val_bodega = float(
        (
            await db.execute(
                select(func.coalesce(func.sum(Producto.stock_actual * Producto.precio_costo), 0)).where(
                    Producto.activo == True
                )
            )
        ).scalar()
        or 0
    )
    val_camionetas = float(
        (
            await db.execute(
                select(func.coalesce(func.sum(StockTecnico.cantidad * Producto.precio_costo), 0)).join(
                    Producto, Producto.id == StockTecnico.producto_id
                )
            )
        ).scalar()
        or 0
    )
    delta_kx = case(
        (
            MovimientoInventario.tipo.in_([
                TipoMovEnum.entrada,
                TipoMovEnum.devolucion,
                TipoMovEnum.ajuste_entrada,
            ]),
            MovimientoInventario.cantidad,
        ),
        else_=-MovimientoInventario.cantidad,
    )
    filas_kx = (
        await db.execute(
            select(MovimientoInventario.producto_id, func.coalesce(func.sum(delta_kx), 0))
            .where(MovimientoInventario.ubicacion == "bodega")
            .group_by(MovimientoInventario.producto_id)
        )
    ).all()
    kx_bodega_map = {int(pid): Decimal(str(s)) for pid, s in filas_kx}
    prods_bodega = (await db.execute(select(Producto.id, Producto.stock_actual))).all()
    kardex_cuadrado = all(
        Decimal(str(st or 0)) == kx_bodega_map.get(int(pid), Decimal("0.00"))
        for pid, st in prods_bodega
    )

    # 5. Ciclo de vida de suscriptores y Churn (últimos 30 días)
    res_ev = (
        await db.execute(
            select(HistorialEstadoCliente.tipo_evento, func.count(HistorialEstadoCliente.id))
            .where(HistorialEstadoCliente.fecha >= hace_30d)
            .group_by(HistorialEstadoCliente.tipo_evento)
        )
    ).all()
    ev_map = {str(ev): int(cnt) for ev, cnt in res_ev}
    bajas_30d = ev_map.get("cancelacion", 0)
    base_churn = activos_internet + bajas_30d
    churn_pct = round((bajas_30d / base_churn) * 100, 2) if base_churn > 0 else 0.0

    return {
        "recurrencia_isp": {
            "clientes_activos": activos_internet,
            "mrr_contratado": round(mrr_activo, 2) if ver_finanzas else 0.0,
            "arpu": arpu_activo,
            "cobrado_mes_caja": round(cobrado_mes, 2) if ver_finanzas else 0.0,
            "ingreso_diferido_adelantado": round(ingreso_diferido, 2) if ver_finanzas else 0.0,
            "eficiencia_cobranza_pct": eficiencia_cobranza,
            "por_sector": por_sector,
            "por_tecnologia": por_tecnologia,
        },
        "tienda_pos_mes": {
            "ingresos_netos": round(ventas_ingresos_mes, 2) if ver_finanzas else 0.0,
            "costo_mercancia_vendida": round(ventas_costo_mes, 2) if ver_finanzas else 0.0,
            "utilidad_bruta": ventas_utilidad_mes if ver_finanzas else 0.0,
            "margen_bruto_pct": ventas_margen_pct if ver_finanzas else 0.0,
        },
        "economia_instalaciones": {
            "total_instalaciones": total_instalaciones,
            "costo_materiales_instalados": round(costo_mat_inst, 2) if ver_finanzas else 0.0,
            "mano_obra_cobrada": round(mano_obra_inst, 2) if ver_finanzas else 0.0,
            "inversion_neta_subsidiada": round(inversion_neta_total, 2) if ver_finanzas else 0.0,
            "subsidio_promedio_por_cliente": subsidio_prom_inst if ver_finanzas else 0.0,
            "payback_promedio_meses": payback_meses,
        },
        "inventario_salud": {
            "valor_bodega_costo": round(val_bodega, 2) if ver_finanzas else 0.0,
            "valor_camionetas_costo": round(val_camionetas, 2) if ver_finanzas else 0.0,
            "kardex_bodega_cuadrado": kardex_cuadrado,
        },
        "ciclo_vida_30d": {
            "altas": ev_map.get("alta", 0),
            "suspensiones": ev_map.get("suspension", 0),
            "reactivaciones": ev_map.get("reactivacion", 0),
            "cancelaciones": bajas_30d,
            "cambios_plan": ev_map.get("cambio_plan", 0),
            "tasa_churn_30d_pct": churn_pct,
        },
    }
