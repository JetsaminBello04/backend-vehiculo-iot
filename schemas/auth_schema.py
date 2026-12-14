"""Esquemas Pydantic v2 para autenticación JWT, registro, Google OAuth y perfil."""

from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict, Field


class AuthProvidersResponseSchema(BaseModel):
    """Proveedores de autenticación disponibles en el servidor."""

    google_enabled: bool
    google_client_id: Optional[str] = None


class LoginRequestSchema(BaseModel):
    """Credenciales de inicio de sesión."""

    email: str = Field(..., min_length=3, max_length=150)
    password: str = Field(..., min_length=1, max_length=72)


class RegisterRequestSchema(BaseModel):
    """Alta de cuenta de operador propietario (ignora intentos de inyectar rol)."""

    model_config = ConfigDict(extra="ignore")

    nombre: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=150)
    password: str = Field(..., min_length=8, max_length=72)


class GoogleLoginRequestSchema(BaseModel):
    """ID Token emitido por Google Identity Services."""

    credential: str = Field(..., min_length=20)


class RefreshRequestSchema(BaseModel):
    """Solicitud de renovación de access_token mediante refresh_token."""

    refresh_token: str = Field(..., min_length=10)


class LogoutRequestSchema(BaseModel):
    """Cierre de sesión con revocación opcional de refresh_token."""

    refresh_token: Optional[str] = None


class UsuarioPublicoSchema(BaseModel):
    """Perfil público sanitizado de usuario."""

    id: int
    nombre: str
    email: str
    rol: str
    activo: bool
    creado_en: str


class TokenResponseSchema(BaseModel):
    """Respuesta de login, registro o autenticación externa."""

    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    expires_in: int
    usuario: UsuarioPublicoSchema


class RefreshResponseSchema(BaseModel):
    """Respuesta de renovación de access_token."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int


class PerfilActualResponseSchema(UsuarioPublicoSchema):
    """Perfil autenticado actual incluyendo reserva activa si es INVITADO."""

    reserva_invitado: Optional[Dict[str, Any]] = None
