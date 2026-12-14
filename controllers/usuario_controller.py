"""Controlador REST administrativo para gestión de cuentas de usuario (ADMIN)."""

from typing import Optional

from fastapi import Header

from controllers.base_controller import BaseController
from schemas.usuario_schema import (
    UsuarioAdminCreateSchema,
    UsuarioAdminUpdateSchema,
    UsuarioListResponseSchema,
)
from services.auth_service import AuthService
from services.usuario_service import UsuarioService


class UsuarioController(BaseController):
    """Expone CRUD de cuentas en `/api/usuarios/*` exclusivamente para ADMIN."""

    def __init__(self, usuario_service: UsuarioService, auth_service: AuthService) -> None:
        super().__init__(prefix="/api/usuarios", tags=["Usuarios (ADMIN)"])
        self._usuario_service: UsuarioService = usuario_service
        self._auth: AuthService = auth_service
        self.register_routes()

    def register_routes(self) -> None:
        self._router.add_api_route(
            "",
            self.listar,
            methods=["GET"],
            response_model=UsuarioListResponseSchema,
            summary="Listado de cuentas de usuario",
        )
        self._router.add_api_route(
            "/{usuario_id}",
            self.obtener,
            methods=["GET"],
            summary="Detalle de cuenta de usuario",
        )
        self._router.add_api_route(
            "",
            self.crear,
            methods=["POST"],
            status_code=201,
            summary="Crear cuenta ADMIN u OPERADOR",
        )
        self._router.add_api_route(
            "/{usuario_id}",
            self.actualizar,
            methods=["PATCH"],
            summary="Actualizar cuenta (rota version_token en cambios sensibles)",
        )
        self._router.add_api_route(
            "/{usuario_id}/desactivar",
            self.desactivar,
            methods=["POST"],
            summary="Desactivar cuenta y cerrar sesiones WS activas",
        )

    def listar(
        self,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        items = self._usuario_service.listar_usuarios()
        return {"total": len(items), "items": items}

    def obtener(
        self,
        usuario_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return self._usuario_service.obtener_usuario(usuario_id)

    def crear(
        self,
        payload: UsuarioAdminCreateSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return self._usuario_service.crear_usuario(
            nombre=payload.nombre,
            email=payload.email,
            password=payload.password,
            rol=payload.rol,
            activo=payload.activo,
            actor=actor,
        )

    async def actualizar(
        self,
        usuario_id: int,
        payload: UsuarioAdminUpdateSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return await self._usuario_service.actualizar_usuario(
            usuario_id,
            nombre=payload.nombre,
            rol=payload.rol,
            activo=payload.activo,
            password=payload.password,
            actor=actor,
        )

    async def desactivar(
        self,
        usuario_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return await self._usuario_service.desactivar_usuario(usuario_id, actor=actor)
