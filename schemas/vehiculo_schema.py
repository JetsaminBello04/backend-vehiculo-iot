"""Esquemas Pydantic v2 para unidades IoT, propietarios y modo exhibición."""

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


EstadoComercial = Literal["DISPONIBLE", "EXHIBICION", "VENDIDO", "INACTIVO"]


class VehiculoCreateSchema(BaseModel):
    """Alta de nueva unidad IoT con clonación automática de capacidades del modelo."""

    nombre: str = Field(..., min_length=2, max_length=120)
    modelo_id: Optional[int] = Field(default=1, ge=1)
    modelo_texto: str = Field(default="", max_length=120)
    numero_serie: Optional[str] = Field(default=None, max_length=64)
    controlador_hw: str = Field(default="ESP32", max_length=60)
    descripcion: str = Field(default="", max_length=255)
    estado_comercial: EstadoComercial = "DISPONIBLE"
    propietario_id: Optional[int] = Field(default=None, ge=1)


class VehiculoUpdateSchema(BaseModel):
    """Actualización administrativa de unidad IoT."""

    nombre: Optional[str] = Field(default=None, min_length=2, max_length=120)
    modelo_id: Optional[int] = Field(default=None, ge=1)
    modelo_texto: Optional[str] = Field(default=None, max_length=120)
    numero_serie: Optional[str] = Field(default=None, max_length=64)
    controlador_hw: Optional[str] = Field(default=None, max_length=60)
    descripcion: Optional[str] = Field(default=None, max_length=255)
    estado_comercial: Optional[EstadoComercial] = None
    activo: Optional[bool] = None


class AsignarPropietarioRequestSchema(BaseModel):
    """Asignación o reasignación administrativa de propietario sobre una unidad."""

    propietario_id: Optional[int] = Field(default=None, ge=1)
    nuevo_estado_comercial: Optional[EstadoComercial] = None
    motivo: str = Field(default="Asignación administrativa", max_length=255)


class ModoExhibicionRequestSchema(BaseModel):
    """Alternancia de una unidad propia entre VENDIDO y EXHIBICION."""

    habilitar: bool
    motivo: str = Field(default="", max_length=255)


class VehiculoEstadoPatchSchema(BaseModel):
    """Cambio rápido de estado comercial."""

    estado: EstadoComercial


class VehiculoListResponseSchema(BaseModel):
    """Listado de unidades."""

    total: int
    items: List[Dict[str, Any]]
