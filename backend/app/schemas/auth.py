"""Esquemas para inicio de sesión y token de acceso."""

from pydantic import BaseModel


class Token(BaseModel):
    """Respuesta con el token de acceso tras iniciar sesión."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
