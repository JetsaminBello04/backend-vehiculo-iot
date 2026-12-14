"""Esquemas Pydantic v2 para interpretación multimodal de voz IA."""

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class VozSaludResponseSchema(BaseModel):
    """Diagnóstico sanitizado de proveedores de voz IA configurados."""

    status: Literal["ok"] = "ok"
    service: str = "orchid-iot-voice-ai"
    providers: Dict[str, Dict[str, Any]]
    limits: Dict[str, int]
    timestamp: str


class VozInterpretacionResponseSchema(BaseModel):
    """Propuesta JSON doblemente validada (nunca ejecuta movimiento automáticamente)."""

    model_config = ConfigDict(extra="forbid")

    valido: bool
    transcripcion: str
    codigo: Optional[int] = None
    nombre_comando: Optional[str] = None
    duracion_ms: int = Field(..., ge=0)
    motivo_rechazo: Optional[str] = None
    proveedor: str
    latencia_ms: int = Field(..., ge=0)
