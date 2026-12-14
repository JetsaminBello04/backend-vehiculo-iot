"""Esquemas Pydantic v2 para catálogo de modelos comerciales y capacidades físicas."""

from typing import Any, List, Literal, Optional

from pydantic import BaseModel, Field


CategoriaCapacidad = Literal["DESPLAZAMIENTO", "MECANISMO", "AUXILIAR", "EMERGENCIA"]


class CapacidadModeloCreateSchema(BaseModel):
    """Alta de una capacidad física en un modelo comercial."""

    codigo_fisico: int = Field(..., ge=1, le=99)
    nombre_base: str = Field(..., min_length=1, max_length=80)
    descripcion: str = Field(default="", max_length=255)
    categoria: CategoriaCapacidad = "DESPLAZAMIENTO"
    admite_pulso: bool = True
    habilitado_invitado_base: bool = False
    activo: bool = True


class CapacidadModeloUpdateSchema(BaseModel):
    """Actualización de capacidad física (código 12 protegido)."""

    codigo_fisico: int = Field(..., ge=1, le=99)
    nombre_base: str = Field(..., min_length=1, max_length=80)
    descripcion: str = Field(default="", max_length=255)
    categoria: CategoriaCapacidad = "DESPLAZAMIENTO"
    admite_pulso: bool = True
    habilitado_invitado_base: bool = False
    activo: bool = True


class ModeloCreateSchema(BaseModel):
    """Alta de modelo comercial de vehículo IoT."""

    clave_modelo: str = Field(..., min_length=2, max_length=40)
    nombre_comercial: str = Field(..., min_length=2, max_length=120)
    descripcion: str = Field(default="", max_length=255)
    url_ilustracion: Optional[str] = Field(default=None, max_length=512)
    especificaciones_json: Optional[Any] = None
    activo: bool = True


class ModeloUpdateSchema(ModeloCreateSchema):
    """Actualización de modelo comercial."""


class ModeloListResponseSchema(BaseModel):
    """Listado de modelos comerciales."""

    total: int
    items: List[dict]
