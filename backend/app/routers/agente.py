"""Endpoints del asistente IA, configuración de WhatsApp y cola de notificaciones."""

import hmac
import ipaddress
import socket
from typing import Optional, List
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.database import get_db
from app.core.dependencies import AdminActual
from app.core.ratelimit import rate_limit
from app.models.clientes import (
    Cliente,
    Notificacion,
    TipoNotifEnum,
    EstadoNotifEnum,
    Plan,
)
from app.services import agente_service, whatsapp_agente_service, whatsapp_service

router = APIRouter(prefix="/agente", tags=["Agente IA & WhatsApp"])


class ChatMensajeRequest(BaseModel):
    """Datos para enviar un mensaje al asistente del panel."""

    mensaje: str = Field(..., min_length=1, max_length=1000)
    historial: Optional[List[dict]] = Field(default=None, max_length=30)
    confirmado: bool = False


class ConfiguracionUpdateRequest(BaseModel):
    """Campos editables para configurar WhatsApp y el asistente IA."""

    whatsapp_provider: Optional[str] = Field(default=None, max_length=32)
    evolution_url: Optional[str] = Field(default=None, max_length=255)
    evolution_api_key: Optional[str] = Field(default=None, max_length=255)
    evolution_instance: Optional[str] = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$")
    whatsapp_soporte: Optional[str] = Field(default=None, max_length=32)
    whatsapp_admin_numeros: Optional[str] = Field(default=None, max_length=500)
    ai_provider: Optional[str] = Field(default=None, max_length=32)
    gemini_api_key: Optional[str] = Field(default=None, max_length=1000)
    gemini_model: Optional[str] = Field(default=None, max_length=80)
    sintesis_ia: Optional[str] = Field(default=None, pattern=r"^(auto|siempre|nunca)$")

    @field_validator("evolution_url")
    @classmethod
    def validar_evolution_url(cls, v: Optional[str]) -> Optional[str]:
        """Valida que la URL de Evolution sea segura y no apunte a servicios internos."""
        if v is None or not v.strip():
            return v
        parsed = urlparse(v.strip())
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("evolution_url debe ser una URL http:// o https:// válida.")
        host_lower = parsed.hostname.lower()
        if host_lower in ("169.254.169.254", "metadata.google.internal"):
            raise ValueError("Host no permitido en evolution_url.")
        if parsed.port in (22, 2375, 2376, 5432, 6379, 8728, 8729):
            raise ValueError("Puerto reservado no permitido para evolution_url.")

        host_configurado = (urlparse(settings.WHATSAPP_API_URL or "").hostname or "").lower()
        hosts_locales_permitidos = {"localhost", "host.docker.internal"}
        if host_configurado:
            hosts_locales_permitidos.add(host_configurado)

        def _validar_ip_ssrf(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
            if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped:
                ip_obj = ip_obj.ipv4_mapped
            if ip_obj.is_link_local or ip_obj.is_multicast or ip_obj.is_unspecified:
                raise ValueError("Dirección IP no permitida en evolution_url.")
            if host_lower not in hosts_locales_permitidos and (
                ip_obj.is_loopback or ip_obj.is_private
            ):
                raise ValueError("La dirección o dominio de evolution_url no puede apuntar a una red interna.")

        try:
            ip_literal = ipaddress.ip_address(host_lower)
            _validar_ip_ssrf(ip_literal)
        except ValueError as exc:
            if "no permitida" in str(exc) or "no puede apuntar" in str(exc):
                raise
            if host_lower not in hosts_locales_permitidos:
                try:
                    infos = socket.getaddrinfo(host_lower, parsed.port or 80, proto=socket.IPPROTO_TCP)
                    for info in infos:
                        ip_resuelta = ipaddress.ip_address(info[4][0])
                        _validar_ip_ssrf(ip_resuelta)
                except socket.gaierror as exc_dns:
                    raise ValueError("No se pudo resolver el dominio indicado en evolution_url.") from exc_dns
        return v.strip().rstrip("/")


class PruebaWhatsAppRequest(BaseModel):
    """Datos para enviar un mensaje de prueba por WhatsApp."""

    telefono: str = Field(..., min_length=10, max_length=20)
    mensaje: Optional[str] = Field(
        default="Mensaje de prueba desde Tecno Service Eben-Ezer (TSEE). Conexión de WhatsApp operativa.",
    )


class WhatsAppEntranteRequest(BaseModel):
    """Datos de un mensaje entrante recibido desde el conector de WhatsApp."""

    remitente: str = Field(..., min_length=5, max_length=80)
    mensaje: str = Field(..., min_length=1, max_length=1000)
    jid: Optional[str] = Field(default=None, max_length=120)
    message_id: Optional[str] = Field(default=None, max_length=120)


def _validar_whatsapp_webhook_key(x_whatsapp_key: Optional[str]) -> None:
    """Comprueba que la clave enviada por el conector de WhatsApp sea válida."""
    candidata = (x_whatsapp_key or "").strip()
    cfg = whatsapp_service.obtener_configuracion()
    claves_validas = [
        k for k in (cfg.get("evolution_api_key"), settings.WHATSAPP_API_KEY)
        if k and k != "test_key"
    ]
    if not candidata or not claves_validas:
        raise HTTPException(status_code=401, detail="No autorizado: clave de conector WhatsApp inválida.")
    if not any(hmac.compare_digest(candidata.encode("utf-8"), k.encode("utf-8")) for k in claves_validas):
        raise HTTPException(status_code=401, detail="No autorizado: clave de conector WhatsApp inválida.")


class EnviarNotificacionClienteRequest(BaseModel):
    """Datos para enviar un aviso manual por WhatsApp a un cliente."""

    cliente_id: int
    tipo: TipoNotifEnum = TipoNotifEnum.recordatorio_3d
    mensaje: Optional[str] = None


@router.post("/chat")
async def chat_agente_operativo(
    data: ChatMensajeRequest,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
    _rl: None = Depends(rate_limit(30, 60, "agente_chat")),
):
    """Procesa una consulta o acción enviada al asistente desde el panel."""
    return await agente_service.procesar_mensaje_agente(
        db=db,
        usuario_admin=current_admin,
        mensaje=data.mensaje,
        historial=data.historial,
        confirmado=data.confirmado,
    )


@router.get("/configuracion")
async def leer_configuracion(current_admin: AdminActual):
    """Devuelve la configuración actual de WhatsApp e IA sin exponer claves."""
    return whatsapp_service.obtener_configuracion_publica()


@router.put("/configuracion")
async def actualizar_configuracion(
    data: ConfiguracionUpdateRequest,
    current_admin: AdminActual,
):
    """Guarda los cambios en la configuración de WhatsApp y el asistente IA."""
    actualizado = whatsapp_service.guardar_configuracion(data.model_dump(exclude_unset=True))
    return {
        "mensaje": "Configuración actualizada correctamente.",
        "configuracion": actualizado,
    }


@router.get("/whatsapp/estado")
async def estado_whatsapp(current_admin: AdminActual):
    """Consulta si el conector de WhatsApp está conectado y listo."""
    return await whatsapp_service.consultar_estado_conector_whatsapp()


@router.post("/whatsapp/qr")
async def generar_qr_whatsapp(
    current_admin: AdminActual,
    forzar: bool = False,
):
    """Obtiene o regenera el código QR para vincular WhatsApp."""
    return await whatsapp_service.obtener_qr_evolution(forzar=forzar)


@router.post("/whatsapp/probar")
async def probar_envio_whatsapp(
    data: PruebaWhatsAppRequest,
    current_admin: AdminActual,
):
    """Envía un mensaje de prueba al teléfono indicado para verificar WhatsApp."""
    return await whatsapp_service.enviar_mensaje_whatsapp(data.telefono, data.mensaje or "Prueba TSEE")


@router.post("/whatsapp/entrante")
async def recibir_mensaje_whatsapp(
    data: WhatsAppEntranteRequest,
    x_whatsapp_key: Optional[str] = Header(default=None, alias="X-WhatsApp-Key"),
    db: AsyncSession = Depends(get_db),
    _rl: None = Depends(rate_limit(60, 60, "wa_webhook")),
):
    """Recibe y procesa mensajes entrantes de WhatsApp enviados por el conector."""
    _validar_whatsapp_webhook_key(x_whatsapp_key)
    return await whatsapp_agente_service.procesar_mensaje_whatsapp_entrante(
        db=db,
        remitente=data.remitente,
        mensaje=data.mensaje,
        message_id=data.message_id,
    )


@router.get("/notificaciones")
async def listar_notificaciones(
    current_admin: AdminActual,
    estado: Optional[EstadoNotifEnum] = Query(None),
    limite: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    """Lista las notificaciones de WhatsApp registradas, con filtro opcional por estado."""
    query = (
        select(Notificacion)
        .options(selectinload(Notificacion.cliente))
        .order_by(Notificacion.id.desc())
        .limit(limite)
    )
    if estado:
        query = query.where(Notificacion.estado == estado)

    res = await db.execute(query)
    salida = []
    for n in res.scalars().all():
        cli = n.__dict__.get("cliente")
        salida.append({
            "id": n.id,
            "cliente_id": n.cliente_id,
            "cliente_nombre": cli.nombre_completo if cli else f"Cliente #{n.cliente_id}",
            "cliente_telefono": cli.telefono if cli else "N/A",
            "tipo": n.tipo.value if hasattr(n.tipo, "value") else str(n.tipo),
            "canal": n.canal.value if hasattr(n.canal, "value") else str(n.canal),
            "mensaje": n.mensaje,
            "estado": n.estado.value if hasattr(n.estado, "value") else str(n.estado),
            "intentos": n.intentos,
            "error_mensaje": n.error_mensaje,
            "programado_en": n.programado_en.isoformat() if n.programado_en else None,
            "enviado_en": n.enviado_en.isoformat() if n.enviado_en else None,
        })
    return salida


@router.post("/notificaciones/enviar")
async def enviar_notificacion_manual(
    data: EnviarNotificacionClienteRequest,
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Registra y envía una notificación manual por WhatsApp a un cliente."""
    cliente = await db.get(Cliente, data.cliente_id)
    if not cliente:
        raise HTTPException(status_code=404, detail="Suscriptor no encontrado.")

    plan = await db.get(Plan, cliente.plan_id) if cliente.plan_id else None
    monto = float(cliente.precio_contratado or (plan.precio if plan else 0))
    venc_str = cliente.fecha_vencimiento.strftime("%d/%m/%Y") if cliente.fecha_vencimiento else "N/A"
    soporte = whatsapp_service.obtener_telefono_soporte()

    if data.mensaje and data.mensaje.strip():
        texto = data.mensaje.strip()
    elif data.tipo == TipoNotifEnum.suspension:
        texto = (
            f"Estimado(a) {cliente.nombre_completo}, le informamos que su servicio de internet "
            f"se encuentra suspendido por falta de pago (${monto:.2f} MXN). "
            f"Al registrar su pago el servicio se reactiva de inmediato. Soporte: {soporte}."
        )
    elif data.tipo == TipoNotifEnum.vencimiento:
        texto = (
            f"Aviso de Tecno Service Eben-Ezer: Estimado(a) {cliente.nombre_completo}, "
            f"su mensualidad (${monto:.2f} MXN) venció el {venc_str}. "
            f"Cuenta con 5 días de tolerancia de gracia antes del corte automático. Soporte: {soporte}."
        )
    elif data.tipo == TipoNotifEnum.pago:
        texto = (
            f"Hola {cliente.nombre_completo}, confirmamos que su servicio de internet "
            f"({plan.nombre if plan else 'Plan contratado'}) se encuentra al corriente. Próximo vencimiento: {venc_str}."
        )
    else:
        texto = (
            f"Recordatorio de Tecno Service Eben-Ezer: Estimado(a) {cliente.nombre_completo}, "
            f"su fecha de pago de internet (${monto:.2f} MXN) es el {venc_str}. "
            f"Agradecemos su preferencia. Atención: {soporte}."
        )

    notif = await whatsapp_service.registrar_y_enviar_notificacion(
        db=db,
        cliente=cliente,
        tipo=data.tipo,
        mensaje=texto,
    )
    await db.commit()
    return {
        "id": notif.id,
        "estado": notif.estado.value,
        "mensaje": notif.mensaje,
        "error_mensaje": notif.error_mensaje,
    }


@router.post("/notificaciones/despachar")
async def despachar_cola_notificaciones(
    current_admin: AdminActual,
    db: AsyncSession = Depends(get_db),
):
    """Intenta enviar todas las notificaciones pendientes en cola."""
    return await whatsapp_service.despachar_notificaciones_pendientes(db)
