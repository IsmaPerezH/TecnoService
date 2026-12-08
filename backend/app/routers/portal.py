"""Endpoints públicos para el portal de clientes y la pantalla de aviso de corte."""

import asyncio
import ipaddress
from datetime import date
from decimal import Decimal
from typing import Annotated, List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, desc, cast, func
from sqlalchemy.dialects.postgresql import INET

from app.database import get_db
from app.config import settings
from app.core.dependencies import UsuarioOpcional
from app.core.ratelimit import rate_limit, verificar_limite_clave
from app.core.client_ip import obtener_ip_cliente
from app.core.security import (
    generar_firma_recibo,
    crear_token_portal,
    verificar_token_portal,
    es_hash_bcrypt,
    cifrar_clave_portal,
    verificar_clave_portal,
)
from app.models.clientes import Cliente, Pago, Plan, Sector, EstadoClienteEnum, EstadoPagoEnum, Titular
from app.models.tickets import Ticket, EstadoTicketEnum, PrioridadEnum
from app.models.usuarios import Usuario
from app.schemas.portal import (
    PortalConsultaRequest,
    PortalCambiarPasswordRequest,
    PortalClienteResumen,
    PortalPagoItem,
    PortalTicketItem,
    PortalTicketCreate,
    PortalDatosBancarios,
    PortalAvisoCorteResumen,
)

router = APIRouter(prefix="/portal", tags=["Portal de Autoservicio"])

PortalToken = Annotated[Optional[str], Header(alias="X-Portal-Token")]


def _normalizar_telefono(valor: str) -> str:
    """Deja únicamente los dígitos de un número telefónico."""
    return "".join(ch for ch in (valor or "") if ch.isdigit())


def _enmascarar_nombre(nombre: Optional[str]) -> str:
    """Oculta parcialmente apellidos del cliente cuando no se identificó por IP."""
    if not nombre:
        return "Suscriptor"
    partes = nombre.strip().split()
    if len(partes) <= 1:
        return partes[0][:2] + "***"
    visibles = [partes[0]] + [f"{p[0]}***" for p in partes[1:] if p]
    return " ".join(visibles)


def _enmascarar_telefono(tel: Optional[str]) -> str:
    """Muestra solo los últimos 4 dígitos de un teléfono para proteger privacidad."""
    if not tel or len(tel) < 4:
        return "******"
    return "*" * (len(tel) - 4) + tel[-4:]


def _validar_titularidad_portal(
    cliente: Cliente,
    portal_token: Optional[str],
    optional_user: Optional[Usuario],
) -> None:
    """Verifica que quien consulta sea personal del sistema o el titular activo del portal."""
    if optional_user is not None and getattr(optional_user, "rol_id", None) is not None:
        return

    if cliente.estado == EstadoClienteEnum.cancelado:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta cuenta se encuentra cancelada.",
        )

    if verificar_token_portal(portal_token, expected_password_hash=cliente.portal_password) == cliente.id:
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Sesión del portal no válida o expirada. Vuelva a consultar su cuenta.",
    )


def _mapear_pagos_portal(pagos: list[Pago]) -> List[PortalPagoItem]:
    """Convierte pagos del cliente al formato del portal con enlace firmado al recibo."""
    return [
        PortalPagoItem(
            id=p.id,
            folio=p.folio,
            monto=p.monto,
            fecha_pago=p.fecha_pago,
            periodo_inicio=p.periodo_inicio,
            periodo_fin=p.periodo_fin,
            metodo_pago=p.metodo_pago.value if hasattr(p.metodo_pago, "value") else str(p.metodo_pago),
            recibo_url=f"/api/v1/pagos/{p.id}/imprimir?firma={generar_firma_recibo(p.id)}",
        )
        for p in pagos
    ]


async def _construir_resumen_cliente(cliente: Cliente, db: AsyncSession) -> PortalClienteResumen:
    """Arma el resumen de cuenta del cliente con plan, adeudo, pagos y tickets."""
    hoy = date.today()
    plan = await db.get(Plan, cliente.plan_id) if cliente.plan_id else None
    sector = await db.get(Sector, cliente.sector_id) if cliente.sector_id else None

    dias_vencido = 0
    dias_restantes_gracia = 0
    if cliente.fecha_vencimiento and hoy > cliente.fecha_vencimiento:
        dias_vencido = (hoy - cliente.fecha_vencimiento).days
        if dias_vencido <= settings.DIAS_GRACIA:
            dias_restantes_gracia = settings.DIAS_GRACIA - dias_vencido

    res_pagos = await db.execute(
        select(Pago)
        .where(Pago.cliente_id == cliente.id, Pago.estado == EstadoPagoEnum.activo)
        .order_by(desc(Pago.fecha_pago), desc(Pago.id))
        .limit(12)
    )
    pagos_items = _mapear_pagos_portal(res_pagos.scalars().all())

    res_tickets = await db.execute(
        select(Ticket).where(Ticket.cliente_id == cliente.id).order_by(desc(Ticket.creado_en)).limit(6)
    )
    tickets_items = [
        PortalTicketItem(
            id=t.id,
            asunto=t.asunto,
            tipo=t.tipo.value if hasattr(t.tipo, "value") else str(t.tipo),
            estado=t.estado.value if hasattr(t.estado, "value") else str(t.estado),
            prioridad=t.prioridad.value if hasattr(t.prioridad, "value") else str(t.prioridad),
            creado_en=t.creado_en,
            resuelto_en=t.resuelto_en,
        )
        for t in res_tickets.scalars().all()
    ]

    precio_mensual = cliente.precio_contratado or (plan.precio if plan else Decimal("350.00"))

    return PortalClienteResumen(
        id=cliente.id,
        nombre_completo=cliente.nombre_completo,
        telefono=cliente.telefono,
        telefono_alternativo=cliente.telefono_alternativo,
        direccion=cliente.direccion,
        ip_asignada=str(cliente.ip_asignada) if cliente.ip_asignada else None,
        sector_nombre=sector.nombre if sector else "No asignado",
        plan_nombre=plan.nombre if plan else "Plan Especial",
        folio_ift="N/A",
        velocidad_bajada_mbps=plan.velocidad_bajada_mbps if plan else 0,
        velocidad_subida_mbps=plan.velocidad_subida_mbps if plan else 0,
        precio_mensual=precio_mensual,
        fecha_vencimiento=cliente.fecha_vencimiento,
        dia_pago=cliente.dia_pago,
        modalidad_cobro=cliente.modalidad_cobro or "mensual",
        dia_ancla=cliente.dia_ancla,
        estado=cliente.estado.value if hasattr(cliente.estado, "value") else str(cliente.estado),
        semaforo=cliente.semaforo,
        dias_vencido=dias_vencido,
        dias_restantes_gracia=dias_restantes_gracia,
        ultimos_pagos=pagos_items,
        tickets_recientes=tickets_items,
        datos_bancarios=PortalDatosBancarios(),
        whatsapp_soporte=settings.WHATSAPP_SOPORTE,
        tiene_password=bool(cliente.portal_password),
    )


@router.post("/consultar", response_model=PortalClienteResumen)
async def consultar_suscriptor(
    payload: PortalConsultaRequest,
    db: AsyncSession = Depends(get_db),
    _rl: None = Depends(rate_limit(20, 60, "portal_consulta")),
) -> PortalClienteResumen:
    """Inicia sesión en el portal de clientes con teléfono o ID y contraseña."""
    raw_id = payload.identificador.strip()
    digits = "".join(ch for ch in raw_id if ch.isdigit())
    if not digits:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ingrese su número de teléfono registrado o su número de cliente (#ID).",
        )

    candidatos: list[Cliente] = []
    if len(digits) >= 10:
        termino = digits[-10:]
        await verificar_limite_clave(f"portal_login_tel:{termino}", 6, 60)
        res = await db.execute(
            select(Cliente)
            .join(Titular, Cliente.titular_id == Titular.id)
            .where(
                Cliente.estado != EstadoClienteEnum.cancelado,
                Cliente.tipo_cliente_id != 3,
                or_(
                    func.right(func.regexp_replace(func.coalesce(Titular.telefono, ""), "[^0-9]", "", "g"), 10) == termino,
                    func.right(func.regexp_replace(func.coalesce(Titular.telefono_alternativo, ""), "[^0-9]", "", "g"), 10) == termino,
                ),
            )
            .order_by(Cliente.id.asc())
            .limit(20)
        )
        candidatos = list(res.scalars().all())
    else:
        cliente_id = int(digits)
        await verificar_limite_clave(f"portal_login_id:{cliente_id}", 6, 60)
        res = await db.execute(
            select(Cliente).where(
                Cliente.estado != EstadoClienteEnum.cancelado,
                Cliente.tipo_cliente_id != 3,
                Cliente.id == cliente_id,
            )
        )
        candidatos = list(res.scalars().all())

    cliente: Optional[Cliente] = None
    for cand in candidatos:
        if not cand.portal_password:
            continue
        if await asyncio.to_thread(verificar_clave_portal, payload.password, cand.portal_password):
            cliente = cand
            break

    if not cliente:
        await asyncio.to_thread(verificar_clave_portal, payload.password, None)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas. Verifica tus datos o solicita acceso a soporte.",
        )

    if not es_hash_bcrypt(cliente.portal_password):
        cliente.portal_password = await asyncio.to_thread(cifrar_clave_portal, payload.password)
        await db.commit()

    resumen = await _construir_resumen_cliente(cliente, db)
    resumen.portal_token = crear_token_portal(cliente.id, cliente.portal_password)
    return resumen


@router.post("/cambiar-password")
async def cambiar_password_portal(
    payload: PortalCambiarPasswordRequest,
    optional_user: UsuarioOpcional,
    portal_token: PortalToken = None,
    db: AsyncSession = Depends(get_db),
    _rl: None = Depends(rate_limit(10, 60, "portal_password")),
):
    """Permite al cliente o al personal cambiar la contraseña de acceso al portal."""
    cliente = await db.get(Cliente, payload.cliente_id)
    if not cliente:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Suscriptor no encontrado.")

    _validar_titularidad_portal(cliente, portal_token, optional_user)

    es_personal = optional_user is not None and getattr(optional_user, "rol_id", None) is not None
    if not es_personal:
        if not cliente.portal_password:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="La contraseña inicial debe ser asignada por un administrador.",
            )
        actual_ok = await asyncio.to_thread(
            verificar_clave_portal,
            payload.password_actual,
            cliente.portal_password,
        )
        if not payload.password_actual or not actual_ok:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="La contraseña actual es incorrecta.",
            )

    cliente.portal_password = await asyncio.to_thread(cifrar_clave_portal, payload.nueva_password)
    await db.commit()
    nuevo_token = crear_token_portal(cliente.id, cliente.portal_password)
    return {
        "ok": True,
        "mensaje": "Contraseña de acceso actualizada correctamente.",
        "portal_token": nuevo_token,
    }


@router.get("/cliente/{cliente_id}/resumen", response_model=PortalClienteResumen)
async def obtener_resumen_cliente(
    cliente_id: int,
    optional_user: UsuarioOpcional,
    portal_token: PortalToken = None,
    db: AsyncSession = Depends(get_db),
    _rl: None = Depends(rate_limit(30, 60, "portal_resumen")),
) -> PortalClienteResumen:
    """Devuelve el estado de cuenta actualizado de un cliente autenticado en el portal."""
    cliente = await db.get(Cliente, cliente_id)
    if not cliente:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Cliente con ID {cliente_id} no encontrado.")
    _validar_titularidad_portal(cliente, portal_token, optional_user)
    return await _construir_resumen_cliente(cliente, db)


@router.post("/tickets", response_model=PortalTicketItem, status_code=status.HTTP_201_CREATED)
async def crear_ticket_portal(
    payload: PortalTicketCreate,
    optional_user: UsuarioOpcional,
    portal_token: PortalToken = None,
    db: AsyncSession = Depends(get_db),
    _rl: None = Depends(rate_limit(10, 60, "portal_ticket")),
) -> PortalTicketItem:
    """Registra un reporte de soporte enviado por el cliente desde su portal."""
    cliente = await db.get(Cliente, payload.cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Suscriptor no encontrado.")

    _validar_titularidad_portal(cliente, portal_token, optional_user)

    usuario_creador_id = (
        optional_user.id
        if (optional_user is not None and getattr(optional_user, "rol_id", None) is not None)
        else None
    )
    if not usuario_creador_id:
        usuario_creador_id = (await db.execute(select(Usuario.id).where(Usuario.nombre_usuario == "sistema").limit(1))).scalar()
    if not usuario_creador_id:
        usuario_creador_id = (await db.execute(select(Usuario.id).where(Usuario.activo == True).order_by(Usuario.id).limit(1))).scalar()
    if not usuario_creador_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No hay una cuenta administrativa activa para registrar el reporte.",
        )

    nuevo_ticket = Ticket(
        cliente_id=cliente.id,
        creado_por_usuario_id=usuario_creador_id,
        tipo=payload.tipo,
        asunto=payload.asunto,
        descripcion=payload.descripcion,
        prioridad=PrioridadEnum.media,
        estado=EstadoTicketEnum.abierto,
    )
    db.add(nuevo_ticket)
    await db.commit()
    await db.refresh(nuevo_ticket)

    return PortalTicketItem(
        id=nuevo_ticket.id,
        asunto=nuevo_ticket.asunto,
        tipo=nuevo_ticket.tipo.value if hasattr(nuevo_ticket.tipo, "value") else str(nuevo_ticket.tipo),
        estado=nuevo_ticket.estado.value if hasattr(nuevo_ticket.estado, "value") else str(nuevo_ticket.estado),
        prioridad=nuevo_ticket.prioridad.value if hasattr(nuevo_ticket.prioridad, "value") else str(nuevo_ticket.prioridad),
        creado_en=nuevo_ticket.creado_en,
        resuelto_en=nuevo_ticket.resuelto_en,
    )


@router.get("/mis-recibos/{cliente_id}", response_model=List[PortalPagoItem])
async def obtener_recibos_cliente_portal(
    cliente_id: int,
    optional_user: UsuarioOpcional,
    portal_token: PortalToken = None,
    db: AsyncSession = Depends(get_db),
    _rl: None = Depends(rate_limit(30, 60, "portal_recibos")),
) -> List[PortalPagoItem]:
    """Devuelve los últimos 12 recibos de pago del cliente para su portal."""
    cliente = await db.get(Cliente, cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Suscriptor no encontrado.")

    _validar_titularidad_portal(cliente, portal_token, optional_user)

    res = await db.execute(
        select(Pago)
        .where(Pago.cliente_id == cliente.id, Pago.estado == EstadoPagoEnum.activo)
        .order_by(desc(Pago.fecha_pago), desc(Pago.id))
        .limit(12)
    )
    return _mapear_pagos_portal(res.scalars().all())


@router.get("/aviso-corte/identificar", response_model=PortalAvisoCorteResumen)
async def identificar_cliente_aviso_corte(
    request: Request,
    optional_user: UsuarioOpcional,
    ip_manual: Optional[str] = Query(None),
    identificador: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    _rl: None = Depends(rate_limit(60, 60, "portal_aviso")),
) -> PortalAvisoCorteResumen:
    """Identifica al cliente por su IP o teléfono para mostrarle su aviso de corte y datos de pago."""
    es_personal = optional_user is not None and getattr(optional_user, "rol_id", None) is not None
    ip_candidata = (ip_manual if settings.is_development and es_personal and ip_manual else None) or obtener_ip_cliente(request)
    cliente: Optional[Cliente] = None

    identificado_por_ip_real = False
    ip_valida = None
    if ip_candidata and ip_candidata not in ("127.0.0.1", "localhost", "::1"):
        try:
            ip_valida = str(ipaddress.ip_address(ip_candidata))
        except ValueError:
            ip_valida = None

    if ip_valida:
        res = await db.execute(
            select(Cliente)
            .where(
                Cliente.ip_asignada == cast(ip_valida, INET),
                Cliente.estado != EstadoClienteEnum.cancelado,
            )
            .order_by(Cliente.id.asc())
        )
        cliente = res.scalars().first()
        if cliente is not None:
            identificado_por_ip_real = True

    if not cliente and identificador:
        termino = _normalizar_telefono(identificador)[-10:]
        if len(termino) >= 10:
            await verificar_limite_clave(f"portal_aviso_tel:{termino}", 6, 60)
            res_alt = await db.execute(
                select(Cliente)
                .join(Titular, Cliente.titular_id == Titular.id)
                .where(
                    Cliente.estado != EstadoClienteEnum.cancelado,
                    Cliente.tipo_cliente_id != 3,
                    or_(
                        func.right(func.regexp_replace(func.coalesce(Titular.telefono, ""), "[^0-9]", "", "g"), 10) == termino,
                        func.right(func.regexp_replace(func.coalesce(Titular.telefono_alternativo, ""), "[^0-9]", "", "g"), 10) == termino,
                    ),
                )
                .order_by(Cliente.id.asc())
            )
            cliente = res_alt.scalars().first()

    if not cliente:
        return PortalAvisoCorteResumen(
            identificado_por_ip=False,
            ip_detectada=ip_candidata,
            datos_bancarios=PortalDatosBancarios(),
            whatsapp_soporte=settings.WHATSAPP_SOPORTE,
        )

    plan = await db.get(Plan, cliente.plan_id) if cliente.plan_id else None
    hoy = date.today()
    dias_vencido = (hoy - cliente.fecha_vencimiento).days if cliente.fecha_vencimiento and hoy > cliente.fecha_vencimiento else 0

    precio_mensual = cliente.precio_contratado or (plan.precio if plan else Decimal("350.00"))
    es_bueno = (getattr(cliente, "clasificacion_cliente", None) or "").lower() == "bueno"
    esta_suspendido = (cliente.estado == EstadoClienteEnum.suspendido) or (
        dias_vencido > settings.DIAS_GRACIA and not es_bueno
    )

    nombre_mostrar = cliente.nombre_completo if identificado_por_ip_real else _enmascarar_nombre(cliente.nombre_completo)
    telefono_mostrar = cliente.telefono if identificado_por_ip_real else _enmascarar_telefono(cliente.telefono)

    folio_txt = f"Cliente #{cliente.id} - {nombre_mostrar}"
    msg_wa = (
        f"Hola Tecno Service Eben-Ezer, reporto mi pago de internet para {folio_txt}. "
        f"Adjunto mi comprobante de transferencia por ${precio_mensual:.2f}."
    )

    return PortalAvisoCorteResumen(
        identificado_por_ip=identificado_por_ip_real,
        cliente_id=cliente.id,
        nombre_completo=nombre_mostrar,
        telefono=telefono_mostrar,
        ip_detectada=ip_candidata,
        plan_nombre=plan.nombre if plan else "Plan Residencial",
        velocidad_bajada_mbps=plan.velocidad_bajada_mbps if plan else 0,
        precio_mensual=precio_mensual,
        monto_a_pagar=precio_mensual,
        fecha_vencimiento=cliente.fecha_vencimiento,
        dias_vencido=dias_vencido,
        esta_suspendido=esta_suspendido,
        datos_bancarios=PortalDatosBancarios(),
        whatsapp_soporte=settings.WHATSAPP_SOPORTE,
        mensaje_whatsapp=msg_wa,
    )
