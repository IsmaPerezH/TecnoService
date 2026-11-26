from typing import List, Optional
import asyncio
import logging
from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.models.inventario import Venta, EstadoVentaEnum
from app.database import get_db
from app.models.clientes import Pago, Cliente, Plan, EstadoPagoEnum
from app.models.usuarios import Usuario, TipoCuentaEnum
from app.schemas.pagos import PagoRead, PagoCreate, PagoCancelarRequest
from app.core.dependencies import CurrentUser, CurrentAdmin, CobranzaUser, OptionalUser, RolIdEnum
from app.core.ratelimit import rate_limit
from app.core.security import verificar_firma_recibo
from app.services.pago_service import registrar_pago_transaccional, cancelar_pago_transaccional
from app.services.pdf_service import generar_html_recibo
from app.services.router_resolver import reactivar_cliente_mikrotik, suspender_cliente_mikrotik
from app.services.whatsapp_service import despachar_notificacion_por_id_background

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/pagos", tags=["Pagos y Recibos"])


@router.post("", response_model=PagoRead, status_code=status.HTTP_201_CREATED)
async def registrar_pago(
    data: PagoCreate,
    current_user: CobranzaUser,
    db: AsyncSession = Depends(get_db),
) -> PagoRead:
    pago = await registrar_pago_transaccional(
        db=db,
        cliente_id=data.cliente_id,
        monto=data.monto,
        metodo_pago=data.metodo_pago,
        referencia_bancaria=data.referencia_bancaria,
        notas=data.notas,
        registrado_por_usuario=current_user,
        meses=getattr(data, "meses", 1) or 1,
        ejecutar_mikrotik=False,
    )
    accion_mk = getattr(pago, "_accion_mikrotik_pendiente", None)
    notif_id = getattr(pago, "_notif_id_pendiente", None)
    # Liberar pg_advisory_xact_lock y fila de cliente antes de la E/S de red hacia MikroTik.
    await db.commit()

    if accion_mk:
        try:
            cli_mk = await db.get(Cliente, accion_mk["cliente_id"])
            plan_mk = await db.get(Plan, accion_mk["plan_id"]) if accion_mk.get("plan_id") else None
            if cli_mk:
                if accion_mk.get("debe_horario", True):
                    await reactivar_cliente_mikrotik(cli_mk, db, plan=plan_mk)
                else:
                    await suspender_cliente_mikrotik(
                        cli_mk,
                        db,
                        comentario=accion_mk.get("comentario"),
                    )
        except Exception as exc:
            logger.warning("Aviso al sincronizar MikroTik tras pago %s: %s", pago.folio, exc)

    if notif_id:
        asyncio.create_task(despachar_notificacion_por_id_background(notif_id))
    return pago


@router.get("", response_model=List[PagoRead])
async def listar_pagos(
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
    cliente_id: Optional[int] = Query(None),
    fecha_desde: Optional[date] = Query(None),
    fecha_hasta: Optional[date] = Query(None),
    estado: Optional[EstadoPagoEnum] = Query(None),
    limite: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> List[PagoRead]:
    query = select(Pago).options(selectinload(Pago.cliente)).order_by(Pago.id.desc())

    if current_user.rol_id == RolIdEnum.TECNICO and not cliente_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El listado general de cobranza está reservado para Administración y Caja.",
        )

    if cliente_id:
        query = query.where(Pago.cliente_id == cliente_id)
    if fecha_desde:
        query = query.where(Pago.fecha_pago >= fecha_desde)
    if fecha_hasta:
        query = query.where(Pago.fecha_pago <= fecha_hasta)
    if estado:
        query = query.where(Pago.estado == estado)

    res = await db.execute(query.limit(limite).offset(offset))
    salida = []
    for p in res.scalars().all():
        dto = PagoRead.model_validate(p)
        dto.cliente_nombre = p.cliente.nombre_completo if p.cliente else None
        salida.append(dto)
    return salida


MAX_DIAS_RANGO_CORTE = 370


@router.get("/corte-diario")
async def obtener_corte_diario(
    current_user: CobranzaUser,
    db: AsyncSession = Depends(get_db),
    fecha: Optional[date] = Query(None, description="Día único (por defecto hoy)"),
    fecha_desde: Optional[date] = Query(None, description="Inicio del rango (inclusive)"),
    fecha_hasta: Optional[date] = Query(None, description="Fin del rango (inclusive)"),
    modulo: Optional[str] = Query(None),
):
    """Corte de caja por día, mes o rango de fechas.

    - Sin parámetros: corte del día actual.
    - `fecha`: corte de un día.
    - `fecha_desde` / `fecha_hasta`: corte del rango (ambos inclusive). Si solo se envía
      uno de los dos, el rango se cierra en ese mismo día.
    """
    if fecha_desde or fecha_hasta:
        desde = fecha_desde or fecha_hasta
        hasta = fecha_hasta or fecha_desde
    else:
        desde = hasta = fecha or date.today()

    if desde > hasta:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La fecha inicial no puede ser posterior a la fecha final.",
        )
    if (hasta - desde).days + 1 > MAX_DIAS_RANGO_CORTE:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"El rango máximo permitido es de {MAX_DIAS_RANGO_CORTE} días.",
        )

    modulo_norm = (modulo or "").strip().lower()

    if modulo_norm in ("", "internet"):
        res_pagos = await db.execute(
            select(Pago, Cliente.nombre_completo)
            .join(Cliente, Pago.cliente_id == Cliente.id, isouter=True)
            .where(
                Pago.fecha_pago >= desde,
                Pago.fecha_pago <= hasta,
                Pago.estado == EstadoPagoEnum.activo,
            )
            .order_by(Pago.fecha_pago.desc(), Pago.id.desc())
        )
        pagos_dia = res_pagos.all()
    else:
        pagos_dia = []

    if modulo_norm in ("", "mostrador", "ventas"):
        res_ventas = await db.execute(
            select(Venta)
            .where(
                Venta.fecha_venta >= desde,
                Venta.fecha_venta <= hasta,
                Venta.estado == EstadoVentaEnum.activa,
            )
            .order_by(Venta.fecha_venta.desc(), Venta.id.desc())
        )
        ventas_dia = res_ventas.scalars().all()
    else:
        ventas_dia = []

    efectivo_internet = Decimal("0.00")
    spei_internet = Decimal("0.00")
    tarjeta_internet = Decimal("0.00")
    otros_internet = Decimal("0.00")
    movimientos = []
    por_dia: dict = {}

    def _acumular_dia(dia: Optional[date], monto: Decimal) -> None:
        clave = str(dia) if dia else "—"
        reg = por_dia.setdefault(clave, {"fecha": clave, "operaciones": 0, "total": Decimal("0.00")})
        reg["operaciones"] += 1
        reg["total"] += monto

    for p, nombre_cli in pagos_dia:
        monto = Decimal(str(p.monto or 0))
        metodo = (p.metodo_pago.value if hasattr(p.metodo_pago, "value") else str(p.metodo_pago)).lower()
        if "efectivo" in metodo:
            efectivo_internet += monto
        elif "transf" in metodo or "spei" in metodo:
            spei_internet += monto
        elif "tarjeta" in metodo:
            tarjeta_internet += monto
        else:
            otros_internet += monto

        _acumular_dia(p.fecha_pago, monto)
        movimientos.append({
            "id": f"PAG-{p.id}",
            "tipo": "Internet",
            "folio": p.folio,
            "fecha": str(p.fecha_pago) if p.fecha_pago else "—",
            "hora": p.creado_en.strftime("%H:%M") if p.creado_en else "—",
            "concepto": p.notas or f"Mensualidad internet ({p.folio})",
            "cliente": nombre_cli or f"Cliente #{p.cliente_id}",
            "metodo": metodo,
            "monto": float(monto),
        })

    efectivo_ventas = Decimal("0.00")
    spei_ventas = Decimal("0.00")
    tarjeta_ventas = Decimal("0.00")
    otros_ventas = Decimal("0.00")

    for v in ventas_dia:
        monto = Decimal(str(v.total or 0))
        metodo = (v.metodo_pago or "efectivo").lower()
        if "efectivo" in metodo:
            efectivo_ventas += monto
        elif "transf" in metodo:
            spei_ventas += monto
        elif "tarjeta" in metodo:
            tarjeta_ventas += monto
        else:
            otros_ventas += monto

        dia_venta = v.fecha_venta.date() if hasattr(v.fecha_venta, "date") else v.fecha_venta
        hora_venta = (
            v.creado_en.strftime("%H:%M")
            if getattr(v, "creado_en", None) and hasattr(v.creado_en, "strftime")
            else "—"
        )
        _acumular_dia(dia_venta, monto)
        movimientos.append({
            "id": f"VTA-{v.id}",
            "tipo": "Mostrador",
            "folio": f"TKT-{v.id}",
            "fecha": str(dia_venta) if dia_venta else "—",
            "hora": hora_venta,
            "concepto": v.notas or "Venta en mostrador",
            "cliente": v.nombre_comprador_snapshot or "Público en General",
            "metodo": metodo,
            "monto": float(monto),
        })

    movimientos.sort(key=lambda m: (m["fecha"], m["hora"]), reverse=True)

    total_efectivo = efectivo_internet + efectivo_ventas
    total_spei = spei_internet + spei_ventas
    total_tarjeta = tarjeta_internet + tarjeta_ventas
    total_otros = otros_internet + otros_ventas
    gran_total = total_efectivo + total_spei + total_tarjeta + total_otros

    totales_por_dia = [
        {"fecha": r["fecha"], "operaciones": r["operaciones"], "total": float(r["total"])}
        for r in sorted(por_dia.values(), key=lambda r: r["fecha"], reverse=True)
    ]

    return {
        "fecha": str(desde) if desde == hasta else f"{desde} al {hasta}",
        "fecha_desde": str(desde),
        "fecha_hasta": str(hasta),
        "dias": (hasta - desde).days + 1,
        "total_operaciones": len(movimientos),
        "gran_total": float(gran_total),
        "totales_por_metodo": {
            "efectivo_total": float(total_efectivo),
            "efectivo_internet": float(efectivo_internet),
            "efectivo_ventas": float(efectivo_ventas),
            "spei_total": float(total_spei),
            "tarjeta_total": float(total_tarjeta),
            "otros_total": float(total_otros),
        },
        "desglose_por_modulo": {
            "internet_total": float(efectivo_internet + spei_internet + tarjeta_internet + otros_internet),
            "ventas_total": float(efectivo_ventas + spei_ventas + tarjeta_ventas + otros_ventas),
            "pagos_count": len(pagos_dia),
            "ventas_count": len(ventas_dia),
        },
        "totales_por_dia": totales_por_dia,
        "movimientos": movimientos,
    }


@router.post("/{pago_id}/cancelar", response_model=PagoRead)
async def cancelar_pago(
    pago_id: int,
    current_admin: CurrentAdmin,
    payload: Optional[PagoCancelarRequest] = None,
    db: AsyncSession = Depends(get_db),
) -> PagoRead:
    pago = await cancelar_pago_transaccional(
        db=db,
        pago_id=pago_id,
        usuario=current_admin,
        motivo=payload.motivo if payload else None,
    )
    await db.commit()
    cliente = await db.get(Cliente, pago.cliente_id)
    dto = PagoRead.model_validate(pago)
    dto.cliente_nombre = cliente.nombre_completo if cliente else None
    return dto


@router.get("/{pago_id}", response_model=PagoRead)
async def obtener_pago(
    pago_id: int,
    current_user: CobranzaUser,
    db: AsyncSession = Depends(get_db),
) -> PagoRead:
    pago = await db.get(Pago, pago_id)
    if not pago:
        raise HTTPException(status_code=404, detail=f"Pago con ID {pago_id} no encontrado.")
    return pago


@router.get("/{pago_id}/imprimir", response_class=HTMLResponse)
async def imprimir_recibo(
    pago_id: int,
    optional_user: OptionalUser,
    firma: Optional[str] = Query(None),
    copias: int = Query(1, ge=1, le=2),
    autoprint: bool = Query(False),
    barra: bool = Query(True),
    db: AsyncSession = Depends(get_db),
    _rl: None = Depends(rate_limit(30, 60, "imprimir_recibo")),
):
    es_personal = (
        optional_user is not None
        and getattr(optional_user, "tipo_cuenta", TipoCuentaEnum.personal) == TipoCuentaEnum.personal
    )
    if not es_personal and not verificar_firma_recibo(pago_id, firma):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No autorizado para visualizar este recibo.",
        )

    pago = await db.get(Pago, pago_id)
    if not pago:
        raise HTTPException(status_code=404, detail="Pago no encontrado.")
    if pago.estado == EstadoPagoEnum.cancelado:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Este recibo corresponde a un pago cancelado.")

    cliente = await db.get(Cliente, pago.cliente_id)
    plan = await db.get(Plan, pago.plan_id_snapshot)
    cajero = await db.get(Usuario, pago.registrado_por_usuario_id)
    cajero_nombre = f"{cajero.nombre} {cajero.apellido}" if cajero else "Cajero Responsable"

    datos = {
        "folio": pago.folio,
        "fecha_pago": pago.fecha_pago.strftime("%d/%m/%Y"),
        "cliente_id": cliente.id if cliente else 0,
        "cliente_nombre": cliente.nombre_completo if cliente else "Cliente General",
        "cliente_telefono": cliente.telefono if cliente else "N/A",
        "cliente_direccion": cliente.direccion if cliente else "N/A",
        "ip_asignada": str(cliente.ip_asignada or "Pendiente de asignación") if cliente else "N/A",
        "plan_nombre": plan.nombre if plan else "Plan Especial",
        "folio_ift": "N/A",
        "velocidad_bajada": plan.velocidad_bajada_mbps if plan else 0,
        "velocidad_subida": plan.velocidad_subida_mbps if plan else 0,
        "periodo_inicio": pago.periodo_inicio.strftime("%d/%m/%Y"),
        "periodo_fin": pago.periodo_fin.strftime("%d/%m/%Y"),
        "metodo_pago": pago.metodo_pago.value,
        "referencia": pago.referencia_bancaria,
        "monto": float(pago.monto),
        "cajero_nombre": cajero_nombre,
        "copias": copias,
        "autoprint": autoprint,
        "mostrar_barra": barra,
    }

    return HTMLResponse(content=generar_html_recibo(datos))
