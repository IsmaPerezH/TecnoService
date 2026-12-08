"""Cobro de mensualidades, cancelación, recibos imprimibles y corte de caja (JSON/Excel)."""

import asyncio
from typing import List, Optional
import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status, Query
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.config import settings
from app.models.inventario import Venta, EstadoVentaEnum
from app.database import get_db, AsyncSessionLocal
from app.models.clientes import Pago, Cliente, Plan, EstadoPagoEnum, Titular
from app.models.usuarios import Usuario
from app.schemas.pagos import PagoRead, PagoCreate, PagoCancelarRequest
from app.core.dependencies import UsuarioActual, AdminActual, UsuarioCobranza, UsuarioOpcional, RolIdEnum
from app.core.ratelimit import rate_limit
from app.core.security import verificar_firma_recibo
from app.services.pago_service import registrar_pago_transaccional, cancelar_pago_transaccional
from app.services.pdf_service import generar_html_recibo
from app.services.excel_service import generar_excel_corte
from app.services.router_resolver import reactivar_cliente_mikrotik, suspender_cliente_mikrotik
from app.services.whatsapp_service import despachar_notificacion_por_id_background

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/pagos", tags=["Pagos y Recibos"])
_TZ_MX = ZoneInfo("America/Mexico_City")


def _a_hora_mx(dt: Optional[datetime]) -> Optional[datetime]:
    """Convierte un timestamp con zona horaria a America/Mexico_City."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=_TZ_MX)
    return dt.astimezone(_TZ_MX)


async def _sincronizar_mikrotik_pos_pago_bg(accion_mk: dict, folio: str) -> None:
    """Reactiva o ajusta al cliente en MikroTik en segundo plano tras registrar su pago."""
    try:
        async with AsyncSessionLocal() as session:
            cli_mk = await session.get(Cliente, accion_mk["cliente_id"])
            plan_mk = await session.get(Plan, accion_mk["plan_id"]) if accion_mk.get("plan_id") else None
            if cli_mk:
                if accion_mk.get("debe_horario", True):
                    await reactivar_cliente_mikrotik(cli_mk, session, plan=plan_mk)
                else:
                    await suspender_cliente_mikrotik(
                        cli_mk,
                        session,
                        comentario=accion_mk.get("comentario"),
                    )
    except Exception as exc:
        logger.warning("Aviso al sincronizar MikroTik tras pago %s: %s", folio, exc)


async def _suspender_mikrotik_pos_cancelacion_bg(accion_mk: dict, folio: str) -> None:
    """Suspende al cliente en MikroTik en segundo plano si al cancelar un pago queda vencido."""
    try:
        async with AsyncSessionLocal() as session:
            cli_mk = await session.get(Cliente, accion_mk["cliente_id"])
            if cli_mk:
                await suspender_cliente_mikrotik(
                    cli_mk,
                    session,
                    comentario=accion_mk.get("comentario"),
                )
    except Exception as exc:
        logger.warning("Aviso al suspender en MikroTik tras cancelar pago %s: %s", folio, exc)


@router.post("", response_model=PagoRead, status_code=status.HTTP_201_CREATED)
async def registrar_pago(
    data: PagoCreate,
    background_tasks: BackgroundTasks,
    usuario_actual: UsuarioCobranza,
    db: AsyncSession = Depends(get_db),
) -> PagoRead:
    """Registra el pago de internet, actualiza vigencia y programa reactivación y aviso."""
    pago = await registrar_pago_transaccional(
        db=db,
        cliente_id=data.cliente_id,
        monto=data.monto,
        metodo_pago=data.metodo_pago,
        referencia_bancaria=data.referencia_bancaria,
        notas=data.notas,
        registrado_por_usuario=usuario_actual,
        meses=getattr(data, "meses", 1) or 1,
        ejecutar_mikrotik=False,
    )
    accion_mk = getattr(pago, "_accion_mikrotik_pendiente", None)
    notif_id = getattr(pago, "_notif_id_pendiente", None)
    await db.commit()

    if accion_mk:
        background_tasks.add_task(_sincronizar_mikrotik_pos_pago_bg, accion_mk, pago.folio)

    if notif_id:
        background_tasks.add_task(despachar_notificacion_por_id_background, notif_id)
    return pago


@router.get("", response_model=List[PagoRead])
async def listar_pagos(
    usuario_actual: UsuarioActual,
    db: AsyncSession = Depends(get_db),
    cliente_id: Optional[int] = Query(None),
    fecha_desde: Optional[date] = Query(None),
    fecha_hasta: Optional[date] = Query(None),
    estado: Optional[EstadoPagoEnum] = Query(None),
    limite: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> List[PagoRead]:
    """Lista pagos filtrando por cliente, rango de fechas o estado."""
    consulta = select(Pago).options(selectinload(Pago.cliente)).order_by(Pago.id.desc())

    if usuario_actual.rol_id == RolIdEnum.TECNICO and not cliente_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El listado general de cobranza está reservado para Administración y Caja.",
        )

    if cliente_id:
        consulta = consulta.where(Pago.cliente_id == cliente_id)
    if fecha_desde:
        consulta = consulta.where(Pago.fecha_pago >= fecha_desde)
    if fecha_hasta:
        consulta = consulta.where(Pago.fecha_pago <= fecha_hasta)
    if estado:
        consulta = consulta.where(Pago.estado == estado)

    res = await db.execute(consulta.limit(limite).offset(offset))
    salida = []
    for p in res.scalars().all():
        dto = PagoRead.model_validate(p)
        dto.cliente_nombre = p.cliente.nombre_completo if p.cliente else None
        dto.cliente_telefono = p.cliente.telefono if p.cliente else None
        salida.append(dto)
    return salida


MAX_DIAS_RANGO_CORTE = 370


def _clasificar_metodo_corte(metodo: str) -> str:
    """Agrupa un método de pago en efectivo, spei, tarjeta u otros para el corte."""
    if "efectivo" in metodo:
        return "efectivo"
    if "transf" in metodo or "spei" in metodo:
        return "spei"
    if "tarjeta" in metodo:
        return "tarjeta"
    return "otros"


async def _construir_datos_corte(
    db: AsyncSession,
    fecha: Optional[date],
    fecha_desde: Optional[date],
    fecha_hasta: Optional[date],
    modulo: Optional[str],
) -> dict:
    """Construye los totales y movimientos del corte de caja para JSON o Excel."""
    if fecha_desde or fecha_hasta:
        desde, hasta = fecha_desde or fecha_hasta, fecha_hasta or fecha_desde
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
    pagos_dia = []
    if modulo_norm in ("", "internet"):
        pagos_dia = (
            await db.execute(
                select(Pago, Titular.nombre_completo)
                .join(Cliente, Pago.cliente_id == Cliente.id, isouter=True)
                .join(Titular, Cliente.titular_id == Titular.id, isouter=True)
                .where(Pago.fecha_pago >= desde, Pago.fecha_pago <= hasta, Pago.estado == EstadoPagoEnum.activo)
                .order_by(Pago.fecha_pago.desc(), Pago.id.desc())
            )
        ).all()

    ventas_dia = []
    if modulo_norm in ("", "mostrador", "ventas"):
        ventas_dia = (
            await db.execute(
                select(Venta)
                .where(Venta.fecha_venta >= desde, Venta.fecha_venta <= hasta, Venta.estado == EstadoVentaEnum.activa)
                .order_by(Venta.fecha_venta.desc(), Venta.id.desc())
            )
        ).scalars().all()

    ceros = lambda: {"efectivo": Decimal("0.00"), "spei": Decimal("0.00"), "tarjeta": Decimal("0.00"), "otros": Decimal("0.00")}
    tot_int, tot_vta = ceros(), ceros()
    movimientos = []
    por_dia: dict = {}

    def _registrar_mov(bucket: dict, dia: Optional[date], hora: str, monto: Decimal, metodo: str, **item) -> None:
        bucket[_clasificar_metodo_corte(metodo)] += monto
        clave = str(dia) if dia else "—"
        reg = por_dia.setdefault(clave, {"fecha": clave, "operaciones": 0, "total": Decimal("0.00")})
        reg["operaciones"] += 1
        reg["total"] += monto
        movimientos.append({"fecha": clave, "hora": hora, "metodo": metodo, "monto": float(monto), **item})

    for p, nombre_cli in pagos_dia:
        monto = Decimal(str(p.monto or 0))
        metodo = (p.metodo_pago.value if hasattr(p.metodo_pago, "value") else str(p.metodo_pago)).lower()
        ts_pago_mx = _a_hora_mx(p.creado_en)
        _registrar_mov(
            tot_int,
            p.fecha_pago,
            ts_pago_mx.strftime("%H:%M") if ts_pago_mx else "—",
            monto,
            metodo,
            id=f"PAG-{p.id}",
            tipo="Internet",
            folio=p.folio,
            concepto=p.notas or f"Mensualidad internet ({p.folio})",
            cliente=nombre_cli or f"Cliente #{p.cliente_id}",
        )

    for v in ventas_dia:
        monto = Decimal(str(v.total or 0))
        metodo = (v.metodo_pago or "efectivo").lower()
        dia_venta = v.fecha_venta.date() if hasattr(v.fecha_venta, "date") else v.fecha_venta
        ts_venta_mx = _a_hora_mx(getattr(v, "creado_en", None))
        hora_venta = ts_venta_mx.strftime("%H:%M") if ts_venta_mx and hasattr(ts_venta_mx, "strftime") else "—"
        _registrar_mov(
            tot_vta,
            dia_venta,
            hora_venta,
            monto,
            metodo,
            id=f"VTA-{v.id}",
            tipo="Mostrador",
            folio=f"TKT-{v.id}",
            concepto=v.notas or "Venta en mostrador",
            cliente=v.nombre_comprador_snapshot or "Público en General",
        )

    movimientos.sort(key=lambda m: (m["fecha"], m["hora"]), reverse=True)
    totales = {k: tot_int[k] + tot_vta[k] for k in tot_int}
    gran_total = sum(totales.values(), Decimal("0.00"))

    return {
        "fecha": str(desde) if desde == hasta else f"{desde} al {hasta}",
        "fecha_desde": str(desde),
        "fecha_hasta": str(hasta),
        "dias": (hasta - desde).days + 1,
        "total_operaciones": len(movimientos),
        "gran_total": float(gran_total),
        "totales_por_metodo": {
            "efectivo_total": float(totales["efectivo"]),
            "efectivo_internet": float(tot_int["efectivo"]),
            "efectivo_ventas": float(tot_vta["efectivo"]),
            "spei_total": float(totales["spei"]),
            "tarjeta_total": float(totales["tarjeta"]),
            "otros_total": float(totales["otros"]),
        },
        "desglose_por_modulo": {
            "internet_total": float(sum(tot_int.values(), Decimal("0.00"))),
            "ventas_total": float(sum(tot_vta.values(), Decimal("0.00"))),
            "pagos_count": len(pagos_dia),
            "ventas_count": len(ventas_dia),
        },
        "totales_por_dia": [
            {"fecha": r["fecha"], "operaciones": r["operaciones"], "total": float(r["total"])}
            for r in sorted(por_dia.values(), key=lambda r: r["fecha"], reverse=True)
        ],
        "movimientos": movimientos,
    }


@router.get("/corte-diario")
async def obtener_corte_diario(
    usuario_actual: UsuarioCobranza,
    db: AsyncSession = Depends(get_db),
    fecha: Optional[date] = Query(None, description="Día único (por defecto hoy)"),
    fecha_desde: Optional[date] = Query(None, description="Inicio del rango (inclusive)"),
    fecha_hasta: Optional[date] = Query(None, description="Fin del rango (inclusive)"),
    modulo: Optional[str] = Query(None),
):
    """Corte de caja por día, mes o rango de fechas."""
    return await _construir_datos_corte(db, fecha, fecha_desde, fecha_hasta, modulo)


@router.get("/corte-diario/excel")
async def exportar_corte_excel(
    usuario_actual: UsuarioCobranza,
    db: AsyncSession = Depends(get_db),
    fecha: Optional[date] = Query(None, description="Día único (por defecto hoy)"),
    fecha_desde: Optional[date] = Query(None, description="Inicio del rango (inclusive)"),
    fecha_hasta: Optional[date] = Query(None, description="Fin del rango (inclusive)"),
    modulo: Optional[str] = Query(None),
    titulo: Optional[str] = Query(default="Corte de Caja"),
    columna_persona: Optional[str] = Query(default="Cliente"),
    periodo_texto: Optional[str] = Query(default=None),
):
    """Exporta el corte de caja en formato Excel (.xlsx)."""
    corte = await _construir_datos_corte(db, fecha, fecha_desde, fecha_hasta, modulo)
    contenido = await asyncio.to_thread(
        generar_excel_corte,
        corte,
        titulo_documento=titulo or "Corte de Caja",
        columna_persona=columna_persona or "Cliente",
        periodo_texto=periodo_texto,
    )
    sufijo_mod = (modulo or "general").strip().lower() or "general"
    rango_nombre = corte["fecha_desde"] if corte["fecha_desde"] == corte["fecha_hasta"] else f"{corte['fecha_desde']}_al_{corte['fecha_hasta']}"
    filename = f"corte_{sufijo_mod}_{rango_nombre}.xlsx"
    return Response(
        content=contenido,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/{pago_id}/cancelar", response_model=PagoRead)
async def cancelar_pago(
    pago_id: int,
    background_tasks: BackgroundTasks,
    current_admin: AdminActual,
    payload: Optional[PagoCancelarRequest] = None,
    db: AsyncSession = Depends(get_db),
) -> PagoRead:
    """Cancela un pago, revierte la fecha de vencimiento y suspende el servicio si aplica."""
    pago = await cancelar_pago_transaccional(
        db=db,
        pago_id=pago_id,
        usuario=current_admin,
        motivo=payload.motivo if payload else None,
    )
    accion_mk = getattr(pago, "_accion_mikrotik_cancelacion", None)
    await db.commit()

    cliente = await db.get(Cliente, pago.cliente_id)
    if accion_mk and cliente:
        background_tasks.add_task(_suspender_mikrotik_pos_cancelacion_bg, accion_mk, pago.folio)

    dto = PagoRead.model_validate(pago)
    dto.cliente_nombre = cliente.nombre_completo if cliente else None
    return dto


@router.get("/{pago_id}", response_model=PagoRead)
async def obtener_pago(
    pago_id: int,
    usuario_actual: UsuarioCobranza,
    db: AsyncSession = Depends(get_db),
) -> PagoRead:
    """Obtiene el detalle de un pago por su ID."""
    pago = await db.get(Pago, pago_id)
    if not pago:
        raise HTTPException(status_code=404, detail=f"Pago con ID {pago_id} no encontrado.")
    return pago


@router.get("/{pago_id}/imprimir", response_class=HTMLResponse)
async def imprimir_recibo(
    pago_id: int,
    optional_user: UsuarioOpcional,
    firma: Optional[str] = Query(None),
    copias: int = Query(1, ge=1, le=2),
    autoprint: bool = Query(False),
    barra: bool = Query(True),
    db: AsyncSession = Depends(get_db),
    _rl: None = Depends(rate_limit(30, 60, "imprimir_recibo")),
):
    """Genera el recibo de pago en HTML para personal o clientes con firma válida."""
    es_personal = optional_user is not None and getattr(optional_user, "rol_id", None) is not None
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

    metodos_etiqueta = {
        "efectivo": "Efectivo Oficina/Sucursal",
        "transferencia": "Transferencia SPEI",
        "tarjeta": "Tarjeta de Débito / Crédito",
        "deposito": "Depósito Bancario",
    }
    dias_gracia_recibo = (
        0 if (cliente and (cliente.modalidad_cobro or "mensual") == "diario") else settings.DIAS_GRACIA
    )
    fecha_suspension = pago.periodo_fin + timedelta(days=dias_gracia_recibo)
    ts_pago = _a_hora_mx(pago.creado_en) or datetime.now(_TZ_MX)
    ahora = datetime.now(_TZ_MX)

    datos = {
        "folio": pago.folio,
        "fecha_pago": pago.fecha_pago.strftime("%d/%m/%Y"),
        "fecha_emision": pago.fecha_pago.strftime("%d/%m/%Y"),
        "fecha_vencimiento": pago.periodo_fin.strftime("%d/%m/%Y"),
        "fecha_suspension": fecha_suspension.strftime("%d/%m/%Y"),
        "fecha_transaccion": ts_pago.strftime("%d/%m/%Y %I:%M:%S %p"),
        "fecha_generado": ahora.strftime("%d/%m/%Y %I:%M %p").lower(),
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
        "forma_pago_texto": metodos_etiqueta.get(pago.metodo_pago.value, pago.metodo_pago.value),
        "referencia": pago.referencia_bancaria or "",
        "monto": float(pago.monto),
        "cajero_nombre": cajero_nombre,
        "copias": copias,
        "autoprint": autoprint,
        "mostrar_barra": barra,
    }

    return HTMLResponse(content=generar_html_recibo(datos))
