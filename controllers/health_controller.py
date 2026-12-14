"""Controlador REST de diagnóstico de salud de API y Amazon RDS MySQL 8."""

from datetime import datetime, timezone

from controllers.base_controller import BaseController
from core.database import DatabaseManager
from schemas.health_schema import DatabaseHealthSchema, HealthResponseSchema


class HealthController(BaseController):
    """Expone GET /api/health con estado sanitizado de la API y latencia de Amazon RDS."""

    _GENERIC_DEGRADED_MESSAGE = "Servicio de base de datos RDS no disponible temporalmente."

    def __init__(self, db_manager: DatabaseManager) -> None:
        super().__init__(prefix="/api", tags=["Salud"])
        self._db_manager: DatabaseManager = db_manager
        self.register_routes()

    def register_routes(self) -> None:
        self._router.add_api_route(
            "/health",
            self.get_health,
            methods=["GET"],
            response_model=HealthResponseSchema,
            summary="Estado de la API y diagnóstico real sanitizado de Amazon RDS MySQL 8",
        )

    def get_health(self) -> HealthResponseSchema:
        """Verifica la conexión real al pool de Amazon RDS mediante SELECT 1 sin exponer datos internos."""
        db_health = self._db_manager.check_health()
        is_ok = db_health.get("status") == "ok"
        overall_status = "ok" if is_ok else "degraded"
        sanitized_db = DatabaseHealthSchema(
            status="ok" if is_ok else "error",
            latency_ms=float(db_health.get("latency_ms", 0.0)),
            database="rds-mysql",
            detail=None if is_ok else self._GENERIC_DEGRADED_MESSAGE,
        )
        return HealthResponseSchema(
            status=overall_status,
            service="vehiculo-iot-backend",
            timestamp=datetime.now(timezone.utc).isoformat(),
            database=sanitized_db,
        )
