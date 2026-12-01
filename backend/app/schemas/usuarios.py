"""Esquemas para crear, editar y listar usuarios del personal."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from app.models.usuarios import Usuario


class RolRead(BaseModel):
    """Datos básicos de un rol de usuario."""

    id: int
    nombre: str
    activo: bool = True

    model_config = ConfigDict(from_attributes=True)


class UsuarioRead(BaseModel):
    """Vista de lectura de un usuario del personal."""

    id: int
    nombre_usuario: str
    nombre: str
    apellido: str
    correo: str
    rol_id: int
    activo: bool
    ultimo_acceso_en: Optional[datetime] = None
    creado_en: datetime

    model_config = ConfigDict(from_attributes=True)


class UsuarioConRol(UsuarioRead):
    """Usuario con el nombre y los permisos de su rol asignado."""

    nombre_rol: Optional[str] = None
    permisos_json: Optional[dict] = None

    @classmethod
    def desde_modelo(cls, u: Usuario) -> "UsuarioConRol":
        """Construye la respuesta del usuario incluyendo los datos de su rol."""
        return cls(
            id=u.id,
            nombre_usuario=u.nombre_usuario,
            nombre=u.nombre,
            apellido=u.apellido,
            correo=u.correo,
            rol_id=u.rol_id,
            activo=u.activo,
            ultimo_acceso_en=u.ultimo_acceso_en,
            creado_en=u.creado_en,
            nombre_rol=u.rol.nombre if u.rol else None,
            permisos_json=u.rol.permisos_json if u.rol else None,
        )


class UsuarioCreate(BaseModel):
    """Datos requeridos para dar de alta un nuevo usuario."""

    nombre_usuario: str = Field(..., min_length=3, max_length=50)
    nombre: str = Field(..., min_length=2, max_length=100)
    apellido: str = Field(..., min_length=2, max_length=100)
    correo: EmailStr
    contrasena: str = Field(..., min_length=6, max_length=100)
    rol_id: int
    activo: bool = True


class UsuarioUpdate(BaseModel):
    """Campos editables para actualizar un usuario existente."""

    nombre: Optional[str] = Field(None, min_length=2, max_length=100)
    apellido: Optional[str] = Field(None, min_length=2, max_length=100)
    correo: Optional[EmailStr] = None
    rol_id: Optional[int] = None
    activo: Optional[bool] = None
    contrasena: Optional[str] = Field(None, min_length=6, max_length=100)


class PerfilUpdate(BaseModel):
    """Datos personales que un usuario puede actualizar en su propio perfil."""

    nombre: str = Field(..., min_length=2, max_length=100)
    apellido: str = Field(..., min_length=2, max_length=100)
    correo: EmailStr


class CambiarPassword(BaseModel):
    """Solicitud para cambiar la contraseña del usuario actual."""

    contrasena_actual: str = Field(..., min_length=1, max_length=128)
    nueva_contrasena: str = Field(..., min_length=6, max_length=100)
