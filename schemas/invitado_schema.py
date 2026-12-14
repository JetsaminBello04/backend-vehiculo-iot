"""Esquemas Pydantic v2 para exhibición pública y reservas exclusivas de invitado."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ReservaInvitadoCreateSchema(BaseModel):
    """Solicitud de reserva temporal exclusiva sobre una unidad en EXHIBICION."""

    vehiculo_id: int = Field(..., ge=1)
    duracion_seg: int = Field(default=180, ge=30, le=3600)
    identificador_visitante: Optional[str] = Field(default=None, max_length=80)


class ReservaInvitadoResponseSchema(BaseModel):
    """Respuesta con reserva creada y JWT temporal de rol INVITADO."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    reserva: Dict[str, Any]
    usuario: Dict[str, Any]


class ExhibicionPublicaResponseSchema(BaseModel):
    """Listado público de unidades en modo EXHIBICION."""

    total: int
    items: List[Dict[str, Any]]
