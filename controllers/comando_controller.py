"""Controlador REST para catálogo de comandos, presets temporizados, ejecución e historial."""

from typing import Optional

from fastapi import Header, Query, Request

from controllers.base_controller import BaseController
from schemas.comando_schema import (
    CatalogoComandosResponseSchema,
    ComandoCreateSchema,
    ComandoEjecutadoResponseSchema,
    ComandoUpdateSchema,
    EjecutarComandoRequestSchema,
    HistorialComandosResponseSchema,
)
from services.auth_service import AuthService
from services.comando_service import ComandoService


class ComandoController(BaseController):
    """Expone despacho multimodal POST, catálogo de comandos/presets e historial."""

    def __init__(self, comando_service: ComandoService, auth_service: AuthService) -> None:
        super().__init__(prefix="/api/vehiculos", tags=["Comandos e Historial"])
        self._comando_service: ComandoService = comando_service
        self._auth: AuthService = auth_service
        self.register_routes()

    def register_routes(self) -> None:
        self._router.add_api_route(
            "/{vehiculo_id}/comandos",
            self.listar_catalogo,
            methods=["GET"],
            response_model=CatalogoComandosResponseSchema,
            summary="Catálogo real de comandos y presets de la unidad",
        )
        self._router.add_api_route(
            "/{vehiculo_id}/comandos/catalogo",
            self.crear_comando,
            methods=["POST"],
            status_code=201,
            summary="Crear comando base (ADMIN) o preset temporizado (OPERADOR/ADMIN)",
        )
        self._router.add_api_route(
            "/comandos/{comando_id}",
            self.actualizar_comando,
            methods=["PATCH"],
            summary="Actualizar comando base o preset protegiendo DETENER (12)",
        )
        self._router.add_api_route(
            "/comandos/{comando_id}",
            self.eliminar_comando,
            methods=["DELETE"],
            summary="Eliminar comando base o preset protegiendo DETENER (12)",
        )
        self._router.add_api_route(
            "/{vehiculo_id}/comandos",
            self.ejecutar_comando,
            methods=["POST"],
            response_model=ComandoEjecutadoResponseSchema,
            summary="Despachar comando por POST (WEB, CV, VOZ, SENSOR, SECUENCIA)",
        )
        self._router.add_api_route(
            "/{vehiculo_id}/historial",
            self.listar_historial,
            methods=["GET"],
            response_model=HistorialComandosResponseSchema,
            summary="Historial reciente de órdenes filtrable por origen",
        )

    def listar_catalogo(
        self,
        vehiculo_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization)
        items = self._comando_service.listar_catalogo(vehiculo_id, usuario)
        return {"vehiculo_id": vehiculo_id, "total": len(items), "items": items}

    async def crear_comando(
        self,
        vehiculo_id: int,
        payload: ComandoCreateSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN", "OPERADOR"))
        return await self._comando_service.crear_comando(
            vehiculo_id,
            nombre=payload.nombre,
            codigo_logico=payload.codigo_logico,
            codigo_fisico=payload.codigo_fisico,
            descripcion=payload.descripcion,
            categoria=payload.categoria,
            duracion_ms=payload.duracion_ms,
            permitido_invitado=payload.permitido_invitado,
            actor=actor,
        )

    async def actualizar_comando(
        self,
        comando_id: int,
        payload: ComandoUpdateSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN", "OPERADOR"))
        return await self._comando_service.actualizar_comando(
            comando_id,
            nombre=payload.nombre,
            codigo_fisico=payload.codigo_fisico,
            descripcion=payload.descripcion,
            duracion_ms=payload.duracion_ms,
            permitido_invitado=payload.permitido_invitado,
            activo=payload.activo,
            actor=actor,
        )

    async def eliminar_comando(
        self,
        comando_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN", "OPERADOR"))
        return await self._comando_service.eliminar_comando(comando_id, actor=actor)

    async def ejecutar_comando(
        self,
        vehiculo_id: int,
        payload: EjecutarComandoRequestSchema,
        request: Request,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization)
        client_ip = request.client.host if request.client else "127.0.0.1"
        return await self._comando_service.ejecutar_comando(
            vehiculo_id,
            usuario=usuario,
            comando_id=payload.comando_id,
            codigo=payload.codigo,
            origen=payload.origen,
            duracion_ms=payload.duracion_ms,
            es_emergencia=payload.es_emergencia,
            client_ip=client_ip,
        )

    def listar_historial(
        self,
        vehiculo_id: int,
        limit: int = Query(default=25, ge=1, le=100),
        origen: Optional[str] = Query(default=None),
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization, allowed_roles=("ADMIN", "OPERADOR"))
        items = self._comando_service.listar_historial(
            vehiculo_id,
            usuario,
            limit=limit,
            origen=origen,
        )
        return {"vehiculo_id": vehiculo_id, "total": len(items), "items": items}
