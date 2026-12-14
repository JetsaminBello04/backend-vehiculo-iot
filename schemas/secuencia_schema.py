"""Esquemas Pydantic v2 para rutinas autónomas (`FABRICA`/`PRIVADA`) y sus pasos."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


AmbitoRutina = Literal["FABRICA", "PRIVADA"]


class PasoRutinaCreateSchema(BaseModel):
    """Paso individual dentro de una rutina autónoma."""

    comando_id: int = Field(..., ge=1)
    orden: int = Field(..., ge=1)
    duracion_ms: int = Field(..., ge=1, le=10000)
    pausa_ms: int = Field(default=0, ge=0, le=10000)


class RutinaCreateSchema(BaseModel):
    """Creación de rutina autónoma con pasos iniciales opcionales."""

    nombre: str = Field(..., min_length=2, max_length=100)
    descripcion: str = Field(default="", max_length=255)
    ambito: Optional[AmbitoRutina] = None
    pasos: List[PasoRutinaCreateSchema] = Field(default_factory=list)


class RutinaUpdateSchema(BaseModel):
    """Actualización de metadatos o estado de una rutina."""

    nombre: str = Field(..., min_length=2, max_length=100)
    descripcion: str = Field(default="", max_length=255)
    activo: bool = True


class ReordenarPasosRequestSchema(BaseModel):
    """Lista ordenada con todos los IDs de pasos existentes en la rutina."""

    orden_ids: List[int] = Field(..., min_length=1)


class RutinaListResponseSchema(BaseModel):
    """Listado de rutinas visibles para el actor actual."""

    vehiculo_id: int
    total: int
    items: List[dict]
