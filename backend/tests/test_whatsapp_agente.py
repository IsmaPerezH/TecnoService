import os
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from cryptography.fernet import Fernet

os.environ.setdefault("ENCRYPTION_KEY", Fernet.generate_key().decode())
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:x@localhost/x")
os.environ.setdefault("SECRET_KEY", "pytest_secret_key_for_unit_testing_tsee_2026")

from app.routers.agente import _validar_whatsapp_webhook_key  # noqa: E402
from app.services import whatsapp_service, whatsapp_agente_service, agente_service  # noqa: E402


@pytest.fixture(autouse=True)
def _limpiar_sesiones():
    whatsapp_agente_service.limpiar_sesiones_wa()
    yield
    whatsapp_agente_service.limpiar_sesiones_wa()


class TestWhatsappAdminAllowlistYWebhookAuth:
    def test_normalizar_clave_telefono_mx(self):
        assert whatsapp_service.normalizar_clave_telefono("5219531281949") == "9531281949"
        assert whatsapp_service.normalizar_clave_telefono("529531281949") == "9531281949"
        assert whatsapp_service.normalizar_clave_telefono("+52 953 128 1949") == "9531281949"
        assert whatsapp_service.normalizar_clave_telefono("9531281949") == "9531281949"

    def test_es_numero_admin_whatsapp(self, monkeypatch):
        monkeypatch.setattr(
            whatsapp_service,
            "obtener_configuracion",
            lambda: {"whatsapp_admin_numeros": "9531281949, +52 953 111 2222"},
        )
        assert whatsapp_service.es_numero_admin_whatsapp("5219531281949") is True
        assert whatsapp_service.es_numero_admin_whatsapp("529531112222") is True
        assert whatsapp_service.es_numero_admin_whatsapp("5219539998888") is False
        assert whatsapp_service.es_numero_admin_whatsapp("") is False

    def test_validar_webhook_key_rechaza_invalida_o_ausente(self, monkeypatch):
        monkeypatch.setattr(
            whatsapp_service,
            "obtener_configuracion",
            lambda: {"evolution_api_key": "secreto_wa_123456"},
        )
        _validar_whatsapp_webhook_key("secreto_wa_123456")

        with pytest.raises(HTTPException) as exc1:
            _validar_whatsapp_webhook_key(None)
        assert exc1.value.status_code == 401

        with pytest.raises(HTTPException) as exc2:
            _validar_whatsapp_webhook_key("clave_incorrecta")
        assert exc2.value.status_code == 401


class TestWhatsappAgenteConversacional:
    @pytest.mark.asyncio
    async def test_rechaza_numero_no_autorizado_sin_responder(self, monkeypatch):
        monkeypatch.setattr(whatsapp_agente_service, "es_numero_admin_whatsapp", lambda tel: False)

        llamado = False

        async def _fake_agente(**kwargs):
            nonlocal llamado
            llamado = True
            return {"intencion": "saludo", "respuesta": "Hola"}

        monkeypatch.setattr(agente_service, "procesar_mensaje_agente", _fake_agente)

        res = await whatsapp_agente_service.procesar_mensaje_whatsapp_entrante(
            db=None,
            remitente="5219530000000",
            mensaje="suspende a Juan",
        )
        assert res["autorizado"] is False
        assert res["respuesta"] is None
        assert llamado is False

    @pytest.mark.asyncio
    async def test_flujo_confirmacion_si_y_cancelacion_no(self, monkeypatch):
        monkeypatch.setattr(whatsapp_agente_service, "es_numero_admin_whatsapp", lambda tel: True)
        admin_fake = SimpleNamespace(id=1, nombre_usuario="admin")

        async def _fake_admin(db):
            return admin_fake

        monkeypatch.setattr(whatsapp_agente_service, "_obtener_admin_por_defecto", _fake_admin)

        llamadas = []

        async def _fake_agente(db, usuario_admin, mensaje, historial=None, confirmado=False):
            llamadas.append((mensaje, confirmado))
            if not confirmado:
                return {
                    "intencion": "suspender_servicio",
                    "respuesta": "¿Confirmas suspender el servicio de **LENOVO-SR**?",
                    "requiere_confirmacion": True,
                    "tarjetas": [{
                        "tipo": "confirmacion_requerida",
                        "accion_titulo": "Confirmar suspensión",
                        "comando_confirmado": "Suspende el servicio del cliente #5",
                        "cliente": {"id": 5, "nombre_completo": "LENOVO-SR", "ip_asignada": "192.168.10.5"},
                    }],
                }
            return {
                "intencion": "suspender_servicio",
                "respuesta": "El servicio de **LENOVO-SR** fue cambiado a **suspendido**.",
                "tarjetas": [],
            }

        monkeypatch.setattr(agente_service, "procesar_mensaje_agente", _fake_agente)

        # Paso 1: solicita suspensión -> responde pidiendo SI / NO
        r1 = await whatsapp_agente_service.procesar_mensaje_whatsapp_entrante(
            db=None,
            remitente="5219531281949",
            mensaje="suspende a lenovo",
        )
        assert r1["autorizado"] is True
        assert "*LENOVO-SR*" in r1["respuesta"]
        assert "192.168.10.5" in r1["respuesta"]
        assert "Responde *SI*" in r1["respuesta"]

        # Paso 2: confirma con SI -> ejecuta confirmado=True
        r2 = await whatsapp_agente_service.procesar_mensaje_whatsapp_entrante(
            db=None,
            remitente="9531281949",
            mensaje="si",
        )
        assert r2["autorizado"] is True
        assert "*LENOVO-SR*" in r2["respuesta"]
        assert "*suspendido*" in r2["respuesta"]
        assert llamadas == [
            ("suspende a lenovo", False),
            ("Suspende el servicio del cliente #5", True),
        ]

        # Nuevo intento y cancelación con NO
        await whatsapp_agente_service.procesar_mensaje_whatsapp_entrante(
            db=None,
            remitente="5219531281949",
            mensaje="suspende a lenovo",
        )
        r_cancel = await whatsapp_agente_service.procesar_mensaje_whatsapp_entrante(
            db=None,
            remitente="5219531281949",
            mensaje="no",
        )
        assert r_cancel["respuesta"] == "Operación cancelada."

    @pytest.mark.asyncio
    async def test_flujo_desambiguacion_por_numero_o_ip(self, monkeypatch):
        monkeypatch.setattr(whatsapp_agente_service, "es_numero_admin_whatsapp", lambda tel: True)
        admin_fake = SimpleNamespace(id=1, nombre_usuario="admin")

        async def _fake_admin(db):
            return admin_fake

        monkeypatch.setattr(whatsapp_agente_service, "_obtener_admin_por_defecto", _fake_admin)

        async def _fake_agente(db, usuario_admin, mensaje, historial=None, confirmado=False):
            if "Juan" in mensaje:
                return {
                    "intencion": "desambiguacion",
                    "respuesta": "Encontré 2 suscriptores.",
                    "tarjetas": [{
                        "tipo": "desambiguacion_clientes",
                        "accion_label": "suspender servicio",
                        "candidatos": [
                            {"id": 12, "nombre_completo": "Juan Pérez", "ip_asignada": "192.168.10.5", "sector": "Centro", "comando": "Suspende el servicio del cliente #12"},
                            {"id": 45, "nombre_completo": "Juan Pérez", "ip_asignada": "192.168.10.18", "sector": "Norte", "comando": "Suspende el servicio del cliente #45"},
                        ],
                    }],
                }
            if "#45" in mensaje and not confirmado:
                return {
                    "intencion": "suspender_servicio",
                    "respuesta": "¿Confirmas suspender el servicio de **Juan Pérez**?",
                    "requiere_confirmacion": True,
                    "tarjetas": [{
                        "tipo": "confirmacion_requerida",
                        "comando_confirmado": "Suspende el servicio del cliente #45",
                        "cliente": {"id": 45, "nombre_completo": "Juan Pérez", "ip_asignada": "192.168.10.18"},
                    }],
                }
            return {
                "intencion": "suspender_servicio",
                "respuesta": "Cliente **#45** suspendido.",
                "tarjetas": [],
            }

        monkeypatch.setattr(agente_service, "procesar_mensaje_agente", _fake_agente)

        r1 = await whatsapp_agente_service.procesar_mensaje_whatsapp_entrante(
            db=None,
            remitente="5219531281949",
            mensaje="suspende a Juan",
        )
        assert "1. *Juan Pérez* (#12) — IP `192.168.10.5`" in r1["respuesta"]
        assert "2. *Juan Pérez* (#45) — IP `192.168.10.18`" in r1["respuesta"]

        # Selecciona por IP directamente
        r2 = await whatsapp_agente_service.procesar_mensaje_whatsapp_entrante(
            db=None,
            remitente="5219531281949",
            mensaje="192.168.10.18",
        )
        assert "192.168.10.18" in r2["respuesta"]
        assert "Responde *SI*" in r2["respuesta"]

        r3 = await whatsapp_agente_service.procesar_mensaje_whatsapp_entrante(
            db=None,
            remitente="5219531281949",
            mensaje="SI",
        )
        assert "#45" in r3["respuesta"]
