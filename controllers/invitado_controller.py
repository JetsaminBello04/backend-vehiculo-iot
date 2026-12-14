"""Controlador REST para catálogo público de exhibición y reservas exclusivas de invitado."""

from typing import Optional

from fastapi import Header, Request

from controllers.base_controller import BaseController
from core.exceptions import RateLimitExceededError
from core.rate_limiter import RateLimiter
from schemas.invitado_schema import (
    ExhibicionPublicaResponseSchema,
    ReservaInvitadoCreateSchema,
    ReservaInvitadoResponseSchema,
)
from services.auth_service import AuthService
from services.invitado_service import InvitadoService


class InvitadoController(BaseController):
    """Expone `/api/publico/*` y `/api/invitados/reservas*`."""

    def __init__(
        self,
        invitado_service: InvitadoService,
        auth_service: AuthService,
        rate_limiter: RateLimiter,
    ) -> None:
        super().__init__(prefix="/api", tags=["Exhibición e Invitados"])
        self._invitado_service: InvitadoService = invitado_service
        self._auth: AuthService = auth_service
        self._rate_limiter: RateLimiter = rate_limiter
        self.register_routes()

    def register_routes(self) -> None:
        self._router.add_api_route(
            "/publico/modelos",
            self.listar_modelos_publicos,
            methods=["GET"],
            summary="Catálogo público de modelos comerciales activos",
        )
        self._router.add_api_route(
            "/publico/exhibicion",
            self.listar_exhibicion,
            methods=["GET"],
            response_model=ExhibicionPublicaResponseSchema,
            summary="Unidades disponibles en modo EXHIBICION",
        )
        self._router.add_api_route(
            "/invitados/reservas",
            self.iniciar_reserva,
            methods=["POST"],
            status_code=201,
            response_model=ReservaInvitadoResponseSchema,
            summary="Reservar de forma exclusiva una unidad en exhibición",
        )
        self._router.add_api_route(
            "/invitados/reservas/actual",
            self.reserva_actual,
            methods=["GET"],
            summary="Consultar reserva temporal vigente del invitado",
        )
        self._router.add_api_route(
            "/invitados/reservas/cerrar",
            self.cerrar_reserva,
            methods=["POST"],
            summary="Finalizar reserva propia emitiendo DETENER",
        )
        self._router.add_api_route(
            "/invitados/reservas/{reserva_id}/cancelar",
            self.cancelar_reserva_admin,
            methods=["POST"],
            summary="Cancelar forzosamente una reserva activa (ADMIN)",
        )

    def listar_modelos_publicos(self) -> dict:
        items = self._invitado_service.listar_modelos_publicos()
        return {"total": len(items), "items": items}

    def listar_exhibicion(self) -> dict:
        items = self._invitado_service.listar_exhibicion_publica()
        return {"total": len(items), "items": items}

    def iniciar_reserva(self, payload: ReservaInvitadoCreateSchema, request: Request) -> dict:
        client_ip = request.client.host if request.client else "127.0.0.1"
        ok, retry = self._rate_limiter.check_and_record(f"guest_book:{client_ip}", limit=10)
        if not ok:
            raise RateLimitExceededError(
                "Demasiadas solicitudes de reserva. Intenta nuevamente en unos segundos.",
                retry_after=retry,
            )
        return self._invitado_service.iniciar_reserva(
            vehiculo_id=payload.vehiculo_id,
            duracion_seg=payload.duracion_seg,
            identificador_visitante=payload.identificador_visitante,
        )

    def reserva_actual(
        self,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization, allowed_roles=("INVITADO",))
        return self._invitado_service.obtener_reserva_actual(usuario)

    async def cerrar_reserva(
        self,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization, allowed_roles=("INVITADO",))
        return await self._invitado_service.cerrar_reserva_propia(usuario)

    async def cancelar_reserva_admin(
        self,
        reserva_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return await self._invitado_service.cancelar_reserva_admin(reserva_id, actor=actor)
