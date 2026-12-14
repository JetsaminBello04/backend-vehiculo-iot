"""Esquemas Pydantic v2 para comandos base, presets temporizados y ejecución multimodal."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


OrigenComando = Literal["WEB", "CV", "VOZ", "SENSOR", "SECUENCIA", "INVITADO", "SISTEMA"]
CategoriaComando = Literal["DESPLAZAMIENTO", "MECANISMO", "AUXILIAR", "EMERGENCIA"]


class EjecutarComandoRequestSchema(BaseModel):
    """Solicitud POST de ejecución de movimiento (por comando_id o codigo)."""

    comando_id: Optional[int] = Field(default=None, ge=1)
    codigo: Optional[int] = Field(default=None, ge=1)
    origen: OrigenComando = "WEB"
    duracion_ms: Optional[int] = Field(default=None, ge=1, le=10000)
    es_emergencia: bool = False


class ComandoCreateSchema(BaseModel):
    """Alta de comando base (ADMIN) o preset temporizado (OPERADOR/ADMIN)."""

    nombre: str = Field(..., min_length=2, max_length=80)
    codigo_logico: Optional[int] = Field(default=None, ge=1)
    codigo_fisico: int = Field(..., ge=1, le=99)
    descripcion: str = Field(default="", max_length=255)
    categoria: CategoriaComando = "DESPLAZAMIENTO"
    duracion_ms: Optional[int] = Field(default=None, ge=1, le=10000)
    permitido_invitado: bool = False


class ComandoUpdateSchema(BaseModel):
    """Actualización de comando base o preset temporizado."""

    nombre: Optional[str] = Field(default=None, min_length=2, max_length=80)
    codigo_fisico: Optional[int] = Field(default=None, ge=1, le=99)
    descripcion: Optional[str] = Field(default=None, max_length=255)
    duracion_ms: Optional[int] = Field(default=None, ge=0, le=10000)
    permitido_invitado: Optional[bool] = None
    activo: Optional[bool] = None


class ComandoEjecutadoResponseSchema(BaseModel):
    """Confirmación REST de comando aceptado y difundido por WSS."""

    evento_id: int
    vehiculo_id: int
    comando_id: int
    codigo: int
    codigo_logico: int
    codigo_fisico: int
    nombre: str
    categoria: str
    origen: str
    duracion_ms: Optional[int] = None
    aceptado_en: str
    ws_notificados: int
    hardware_notificados: int


class CatalogoComandosResponseSchema(BaseModel):
    """Catálogo completo de comandos y presets de una unidad."""

    vehiculo_id: int
    total: int
    items: List[dict]


class HistorialComandosResponseSchema(BaseModel):
    """Historial reciente de órdenes ejecutadas."""

    vehiculo_id: int
    total: int
    items: List[dict]
