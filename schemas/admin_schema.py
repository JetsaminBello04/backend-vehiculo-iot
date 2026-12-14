"""Esquemas Pydantic v2 para dashboard de métricas KPI y bitácora paginada (ADMIN)."""

from typing import Any, Dict, List

from pydantic import BaseModel


class AdminDashboardResponseSchema(BaseModel):
    """Métricas agregadas reales del sistema y conexiones en vivo."""

    modelos: Dict[str, int]
    vehiculos_por_estado: Dict[str, int]
    usuarios_por_rol: List[Dict[str, Any]]
    reservas_invitado_activas: List[Dict[str, Any]]
    pases_soporte_activos: List[Dict[str, Any]]
    hardware_conectado_ids: List[int]
    comandos_registrados: int
    ultimos_eventos: List[Dict[str, Any]]


class BitacoraPaginadaResponseSchema(BaseModel):
    """Respuesta paginada y filtrable de auditoría."""

    total: int
    limit: int
    offset: int
    items: List[Dict[str, Any]]
