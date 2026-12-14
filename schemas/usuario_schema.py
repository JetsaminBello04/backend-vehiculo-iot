"""Esquemas Pydantic v2 para administración de cuentas de usuario (ADMIN)."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


RolAdministrable = Literal["ADMIN", "OPERADOR"]


class UsuarioAdminCreateSchema(BaseModel):
    """Creación administrativa de cuenta ADMIN u OPERADOR."""

    nombre: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=150)
    password: str = Field(..., min_length=8, max_length=72)
    rol: RolAdministrable = "OPERADOR"
    activo: bool = True


class UsuarioAdminUpdateSchema(BaseModel):
    """Actualización administrativa de cuenta (incrementa version_token ante cambio sensible)."""

    nombre: Optional[str] = Field(default=None, min_length=2, max_length=120)
    rol: Optional[RolAdministrable] = None
    activo: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=8, max_length=72)


class UsuarioListResponseSchema(BaseModel):
    """Listado de cuentas de usuario."""

    total: int
    items: List[dict]
