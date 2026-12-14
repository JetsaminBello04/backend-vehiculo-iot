"""Esquemas Pydantic v2 para diagnóstico sanitizado de salud de API y Amazon RDS MySQL 8."""

from typing import Optional

from pydantic import BaseModel


class DatabaseHealthSchema(BaseModel):
    """Estado sanitizado de conectividad y latencia del pool Amazon RDS."""

    status: str
    latency_ms: float
    database: str
    detail: Optional[str] = None


class HealthResponseSchema(BaseModel):
    """Respuesta completa de GET /api/health."""

    status: str
    service: str
    timestamp: str
    database: DatabaseHealthSchema
