from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from app.models.usuarios import TipoCuentaEnum, Usuario


class RolRead(BaseModel):
    id: int
    nombre: str
    activo: bool = True

    model_config = ConfigDict(from_attributes=True)


class UsuarioRead(BaseModel):
    id: int
    nombre_usuario: str
    nombre: str
    apellido: str
    correo: str
    rol_id: Optional[int]
    tipo_cuenta: TipoCuentaEnum
    activo: bool
    ultimo_acceso_en: Optional[datetime] = None
    creado_en: datetime

    model_config = ConfigDict(from_attributes=True)


class UsuarioConRol(UsuarioRead):
    nombre_rol: Optional[str] = None
    permisos_json: Optional[dict] = None

    @classmethod
    def desde_modelo(cls, u: Usuario) -> "UsuarioConRol":
        return cls(
            id=u.id,
            nombre_usuario=u.nombre_usuario,
            nombre=u.nombre,
            apellido=u.apellido,
            correo=u.correo,
            rol_id=u.rol_id,
            tipo_cuenta=u.tipo_cuenta,
            activo=u.activo,
            ultimo_acceso_en=u.ultimo_acceso_en,
            creado_en=u.creado_en,
            nombre_rol=u.rol.nombre if u.rol else None,
            permisos_json=u.rol.permisos_json if u.rol else None,
        )


class UsuarioCreate(BaseModel):
    nombre_usuario: str = Field(..., min_length=3, max_length=50)
    nombre: str = Field(..., min_length=2, max_length=100)
    apellido: str = Field(..., min_length=2, max_length=100)
    correo: EmailStr
    contrasena: str = Field(..., min_length=6, max_length=100)
    rol_id: int
    activo: bool = True


class UsuarioUpdate(BaseModel):
    nombre: Optional[str] = Field(None, min_length=2, max_length=100)
    apellido: Optional[str] = Field(None, min_length=2, max_length=100)
    correo: Optional[EmailStr] = None
    rol_id: Optional[int] = None
    activo: Optional[bool] = None
    contrasena: Optional[str] = Field(None, min_length=6, max_length=100)


class PerfilUpdate(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=100)
    apellido: str = Field(..., min_length=2, max_length=100)
    correo: EmailStr


class CambiarPassword(BaseModel):
    contrasena_actual: str = Field(..., min_length=1, max_length=128)
    nueva_contrasena: str = Field(..., min_length=6, max_length=100)
