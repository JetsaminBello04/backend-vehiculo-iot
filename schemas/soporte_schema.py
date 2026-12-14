"""Esquemas Pydantic v2 para autorizaciones temporales de soporte técnico."""

from typing import List, Optional

from pydantic import BaseModel, Field


class SoporteOtorgarRequestSchema(BaseModel):
    """Autorización temporal otorgada por propietario al ADMIN sobre unidad VENDIDO."""

    motivo: str = Field(..., min_length=3, max_length=255)
    duracion_min: int = Field(default=30, ge=1, le=1440)
    admin_autorizado_id: Optional[int] = Field(default=None, ge=1)


class SoporteListResponseSchema(BaseModel):
    """Listado de pases de soporte por unidad."""

    vehiculo_id: int
    total: int
    items: List[dict]
