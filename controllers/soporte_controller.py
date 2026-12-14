"""Controlador REST para autorizaciones temporales de soporte técnico al ADMIN."""

from typing import Optional

from fastapi import Header

from controllers.base_controller import BaseController
from schemas.soporte_schema import SoporteListResponseSchema, SoporteOtorgarRequestSchema
from services.auth_service import AuthService
from services.soporte_service import SoporteService


class SoporteController(BaseController):
    """Expone listado, otorgamiento y revocación de pases temporales de soporte."""

    def __init__(self, soporte_service: SoporteService, auth_service: AuthService) -> None:
        super().__init__(prefix="/api", tags=["Soporte Temporal"])
        self._soporte_service: SoporteService = soporte_service
        self._auth: AuthService = auth_service
        self.register_routes()

    def register_routes(self) -> None:
        self._router.add_api_route(
            "/vehiculos/{vehiculo_id}/soporte",
            self.listar,
            methods=["GET"],
            response_model=SoporteListResponseSchema,
            summary="Listar pases de soporte de una unidad",
        )
        self._router.add_api_route(
            "/vehiculos/{vehiculo_id}/soporte/otorgar",
            self.otorgar,
            methods=["POST"],
            status_code=201,
            summary="Otorgar pase temporal de soporte al ADMIN (solo propietario en VENDIDO)",
        )
        self._router.add_api_route(
            "/soporte/{pase_id}/revocar",
            self.revocar,
            methods=["POST"],
            summary="Revocar pase de soporte y cerrar sesiones ADMIN en vivo",
        )

    def listar(
        self,
        vehiculo_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization, allowed_roles=("ADMIN", "OPERADOR"))
        items = self._soporte_service.listar_pases(vehiculo_id, usuario)
        return {"vehiculo_id": vehiculo_id, "total": len(items), "items": items}

    def otorgar(
        self,
        vehiculo_id: int,
        payload: SoporteOtorgarRequestSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("OPERADOR",))
        return self._soporte_service.otorgar_pase(
            vehiculo_id,
            motivo=payload.motivo,
            duracion_min=payload.duracion_min,
            admin_autorizado_id=payload.admin_autorizado_id,
            actor=actor,
        )

    async def revocar(
        self,
        pase_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("OPERADOR",))
        return await self._soporte_service.revocar_pase(pase_id, actor=actor)
