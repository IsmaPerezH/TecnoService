"""Esquemas para registro, edición, diagnóstico y respaldos de routers MikroTik."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict, field_validator


MODOS_CONTROL_ROUTER = (
    "simple_queue",
    "pppoe",
    "pcq_address_list",
    "queue_tree_cliente",
    "solo_corte",
)
MODOS_CORTE_ROUTER = ("address_list", "pppoe_disable", "pppoe_address_list")

_REGEX_MODO_CONTROL = r"^(simple_queue|pppoe|pcq_address_list|queue_tree_cliente|solo_corte)$"
_REGEX_MODO_CORTE = r"^(address_list|pppoe_disable|pppoe_address_list)$"

_DEFAULTS_IDENTIFICADOR_ROS = {
    "lista_morosos": "morosos",
    "queue_parent_down": "Download",
    "queue_parent_up": "Upload",
    "queue_type_down": "default-small",
    "queue_type_up": "default-small",
    "prefijo_address_list": "TSEE_PLAN_",
}


def _limpiar_identificador_ros(valor: Optional[str], campo: str, requerido: bool = False) -> Optional[str]:
    """Limpia nombres de colas, listas o interfaces de MikroTik y evita saltos de línea."""
    if valor is None:
        return _DEFAULTS_IDENTIFICADOR_ROS.get(campo) if requerido else None
    limpio = str(valor).strip()
    if any(c in limpio for c in ("\r", "\n", "\x00")):
        raise ValueError(f"El campo '{campo}' contiene caracteres de control no permitidos.")
    if not limpio:
        return _DEFAULTS_IDENTIFICADOR_ROS.get(campo) if requerido else None
    return limpio


class _HostStrMixin(BaseModel):
    """Convierte el campo host a texto antes de validarlo."""

    @field_validator("host", mode="before", check_fields=False)
    @classmethod
    def convert_ip_to_str(cls, v):
        """Asegura que la dirección IP del router se maneje como cadena."""
        return str(v) if v is not None else v


class _RouterConfigMixin(BaseModel):
    """Validadores compartidos para nombres de colas, listas e interfaces del router."""

    @field_validator(
        "lista_morosos",
        "queue_parent_down",
        "queue_parent_up",
        "queue_type_down",
        "queue_type_up",
        "prefijo_address_list",
        mode="before",
        check_fields=False,
    )
    @classmethod
    def validar_identificador_requerido(cls, v, info):
        """Limpia campos obligatorios del router y aplica su valor por defecto si viene vacío."""
        return _limpiar_identificador_ros(v, info.field_name, requerido=True)

    @field_validator("interfaz_lan", "interfaz_wan", mode="before", check_fields=False)
    @classmethod
    def validar_identificador_opcional(cls, v, info):
        """Limpia los nombres de interfaces opcionales del router."""
        return _limpiar_identificador_ros(v, info.field_name, requerido=False)


class RouterConexionDTO(_HostStrMixin, _RouterConfigMixin):
    """Credenciales y parámetros internos usados para conectarse a un router."""

    id: Optional[int] = None
    host: str
    puerto: int = 8728
    puerto_ssh: int = 22
    usuario: str
    password: str
    modo_control: str = Field(default="simple_queue", pattern=_REGEX_MODO_CONTROL)
    modo_corte: str = Field(default="address_list", pattern=_REGEX_MODO_CORTE)
    lista_morosos: str = Field(default="morosos", max_length=60)
    queue_parent_down: str = Field(default="Download", max_length=80)
    queue_parent_up: str = Field(default="Upload", max_length=80)
    queue_type_down: str = Field(default="default-small", max_length=80)
    queue_type_up: str = Field(default="default-small", max_length=80)
    interfaz_lan: Optional[str] = Field(None, max_length=80)
    interfaz_wan: Optional[str] = Field(None, max_length=80)
    prefijo_address_list: str = Field(default="TSEE_PLAN_", max_length=40)
    amarre_arp: bool = False


class RouterBase(_HostStrMixin, _RouterConfigMixin):
    """Campos base de configuración de un router MikroTik."""

    nombre: str = Field(..., min_length=2, max_length=100)
    descripcion: Optional[str] = None
    host: str
    puerto: int = Field(default=8728, ge=1, le=65535)
    puerto_ssh: int = Field(default=22, ge=1, le=65535)
    usuario: str = Field(default="admin", max_length=100)
    ubicacion: Optional[str] = None
    modelo_hardware: Optional[str] = Field(None, max_length=100)
    modo_control: str = Field(default="simple_queue", pattern=_REGEX_MODO_CONTROL)
    modo_corte: str = Field(default="address_list", pattern=_REGEX_MODO_CORTE)
    lista_morosos: str = Field(default="morosos", min_length=1, max_length=60)
    queue_parent_down: str = Field(default="Download", min_length=1, max_length=80)
    queue_parent_up: str = Field(default="Upload", min_length=1, max_length=80)
    queue_type_down: str = Field(default="default-small", min_length=1, max_length=80)
    queue_type_up: str = Field(default="default-small", min_length=1, max_length=80)
    interfaz_lan: Optional[str] = Field(None, max_length=80)
    interfaz_wan: Optional[str] = Field(None, max_length=80)
    prefijo_address_list: str = Field(default="TSEE_PLAN_", min_length=1, max_length=40)
    amarre_arp: bool = False
    notas: Optional[str] = None


class RouterCreate(RouterBase):
    """Datos para registrar un nuevo router con su contraseña de acceso."""

    password: str = Field(..., min_length=0, max_length=255)


class RouterUpdate(_RouterConfigMixin):
    """Campos opcionales para editar un router existente."""

    nombre: Optional[str] = Field(None, min_length=2, max_length=100)
    descripcion: Optional[str] = None
    host: Optional[str] = None
    puerto: Optional[int] = Field(None, ge=1, le=65535)
    puerto_ssh: Optional[int] = Field(None, ge=1, le=65535)
    usuario: Optional[str] = Field(None, max_length=100)
    password: Optional[str] = Field(None, max_length=255)
    ubicacion: Optional[str] = None
    modelo_hardware: Optional[str] = None
    modo_control: Optional[str] = Field(None, pattern=_REGEX_MODO_CONTROL)
    modo_corte: Optional[str] = Field(None, pattern=_REGEX_MODO_CORTE)
    lista_morosos: Optional[str] = Field(None, min_length=1, max_length=60)
    queue_parent_down: Optional[str] = Field(None, min_length=1, max_length=80)
    queue_parent_up: Optional[str] = Field(None, min_length=1, max_length=80)
    queue_type_down: Optional[str] = Field(None, min_length=1, max_length=80)
    queue_type_up: Optional[str] = Field(None, min_length=1, max_length=80)
    interfaz_lan: Optional[str] = Field(None, max_length=80)
    interfaz_wan: Optional[str] = Field(None, max_length=80)
    prefijo_address_list: Optional[str] = Field(None, min_length=1, max_length=40)
    amarre_arp: Optional[bool] = None
    activo: Optional[bool] = None
    notas: Optional[str] = None


class RouterRead(RouterBase):
    """Información de lectura de un router registrado."""

    id: int
    activo: bool
    creado_en: datetime
    actualizado_en: datetime

    model_config = ConfigDict(from_attributes=True)


class RouterEstado(_HostStrMixin):
    """Resultado de diagnóstico de conexión y recursos de un router."""

    router_id: int
    router_nombre: str
    host: str
    puerto: int
    estado: str
    recursos: Optional[dict] = None
    error: Optional[str] = None


class RespaldoMikrotikConfigSchema(BaseModel):
    """Parámetros de programación y retención para respaldos de routers."""

    habilitado: bool = True
    frecuencia: str = Field(default="diario", pattern="^(diario|cada_12h|semanal)$")
    hora_ejecucion: str = Field(default="02:30", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    dia_semana: int = Field(default=6, ge=0, le=6)
    incluir_binario: bool = True
    incluir_sensibles: bool = True
    retencion_dias: int = Field(default=30, ge=1, le=365)
    drive_habilitado: bool = False
    rclone_remote: str = Field(default="gdrive", max_length=64)
    rclone_carpeta: str = Field(default="Respaldos-MikroTik", max_length=200)


class RespaldoMikrotikRead(BaseModel):
    """Registro de lectura de un respaldo generado para un router."""

    id: int
    router_id: Optional[int] = None
    router_nombre: str
    router_host: str
    origen: str
    estado: str
    subcarpeta: Optional[str] = None
    archivo_rsc: Optional[str] = None
    tamano_rsc_bytes: Optional[int] = None
    archivo_backup: Optional[str] = None
    tamano_backup_bytes: Optional[int] = None
    sha256_rsc: Optional[str] = None
    drive_estado: str
    drive_destino: Optional[str] = None
    drive_subido_en: Optional[datetime] = None
    drive_error: Optional[str] = None
    error_detalle: Optional[str] = None
    creado_por_usuario_id: Optional[int] = None
    creado_en: datetime

    model_config = ConfigDict(from_attributes=True)
