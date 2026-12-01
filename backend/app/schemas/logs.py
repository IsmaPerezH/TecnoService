"""Esquemas de respuesta paginada para la bitácora del sistema."""

from datetime import datetime
from typing import Any, List, Optional
from pydantic import BaseModel, ConfigDict


class LogAuditoriaRead(BaseModel):
    """Registro individual de la bitácora de auditoría."""

    id: int
    usuario_id: int
    usuario_nombre: Optional[str] = None
    usuario_username: Optional[str] = None
    accion: str
    modulo: str
    referencia_tabla: str
    referencia_id: int
    datos_anteriores: Optional[dict[str, Any]] = None
    datos_nuevos: Optional[dict[str, Any]] = None
    ip_origen: Optional[str] = None
    fecha: datetime

    model_config = ConfigDict(from_attributes=True)

    @classmethod
    def desde_modelo(cls, log: Any) -> "LogAuditoriaRead":
        """Construye la respuesta enriquecida con el nombre del usuario."""
        usuario = getattr(log, "usuario", None)
        nombre_completo = None
        username = None
        if usuario is not None:
            nombre_completo = f"{usuario.nombre or ''} {usuario.apellido or ''}".strip() or usuario.nombre_usuario
            username = usuario.nombre_usuario

        return cls(
            id=log.id,
            usuario_id=log.usuario_id,
            usuario_nombre=nombre_completo,
            usuario_username=username,
            accion=log.accion,
            modulo=log.modulo,
            referencia_tabla=log.referencia_tabla,
            referencia_id=log.referencia_id,
            datos_anteriores=log.datos_anteriores,
            datos_nuevos=log.datos_nuevos,
            ip_origen=str(log.ip_origen) if log.ip_origen is not None else None,
            fecha=log.fecha,
        )


class LogsPaginadosResponse(BaseModel):
    """Lista paginada de registros de auditoría y filtros disponibles."""

    items: List[LogAuditoriaRead]
    total: int
    limite: int
    offset: int
    modulos: List[str]
    acciones: List[str]
