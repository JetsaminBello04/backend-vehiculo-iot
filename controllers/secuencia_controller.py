"""Controlador REST para rutinas autónomas (`FABRICA`/`PRIVADA`), pasos y ejecución en vivo."""

from typing import Optional

from fastapi import Header

from controllers.base_controller import BaseController
from schemas.secuencia_schema import (
    PasoRutinaCreateSchema,
    ReordenarPasosRequestSchema,
    RutinaCreateSchema,
    RutinaListResponseSchema,
    RutinaUpdateSchema,
)
from services.auth_service import AuthService
from services.secuencia_service import SecuenciaService


class SecuenciaController(BaseController):
    """Expone CRUD de rutinas, pasos, reordenamiento atómico, ejecución y cancelación."""

    def __init__(self, secuencia_service: SecuenciaService, auth_service: AuthService) -> None:
        super().__init__(prefix="/api/vehiculos", tags=["Rutinas Autónomas"])
        self._secuencia_service: SecuenciaService = secuencia_service
        self._auth: AuthService = auth_service
        self.register_routes()

    def register_routes(self) -> None:
        self._router.add_api_route(
            "/{vehiculo_id}/rutinas",
            self.listar,
            methods=["GET"],
            response_model=RutinaListResponseSchema,
            summary="Listar rutinas visibles según rol",
        )
        self._router.add_api_route(
            "/{vehiculo_id}/rutinas",
            self.crear,
            methods=["POST"],
            status_code=201,
            summary="Crear rutina FABRICA (ADMIN) o PRIVADA (OPERADOR)",
        )
        self._router.add_api_route(
            "/rutinas/{rutina_id}",
            self.actualizar,
            methods=["PATCH"],
            summary="Actualizar rutina respetando ámbito y autoría",
        )
        self._router.add_api_route(
            "/rutinas/{rutina_id}",
            self.eliminar,
            methods=["DELETE"],
            summary="Eliminar rutina respetando ámbito y autoría",
        )
        self._router.add_api_route(
            "/rutinas/{rutina_id}/pasos",
            self.listar_pasos,
            methods=["GET"],
            summary="Listar pasos ordenados de una rutina",
        )
        self._router.add_api_route(
            "/rutinas/{rutina_id}/pasos",
            self.agregar_paso,
            methods=["POST"],
            status_code=201,
            summary="Agregar paso con duracion_ms y pausa_ms a una rutina",
        )
        self._router.add_api_route(
            "/rutinas/{rutina_id}/pasos/reordenar",
            self.reordenar_pasos,
            methods=["POST"],
            summary="Reordenar atómicamente los pasos de una rutina",
        )
        self._router.add_api_route(
            "/rutinas/pasos/{paso_id}",
            self.actualizar_paso,
            methods=["PATCH"],
            summary="Actualizar paso individual de una rutina",
        )
        self._router.add_api_route(
            "/rutinas/pasos/{paso_id}",
            self.eliminar_paso,
            methods=["DELETE"],
            summary="Eliminar paso individual de una rutina",
        )
        self._router.add_api_route(
            "/{vehiculo_id}/rutinas/{rutina_id}/ejecutar",
            self.ejecutar,
            methods=["POST"],
            status_code=202,
            summary="Iniciar ejecución asíncrona de rutina por WebSocket",
        )
        self._router.add_api_route(
            "/{vehiculo_id}/rutinas/cancelar",
            self.cancelar,
            methods=["POST"],
            summary="Cancelar rutina activa y emitir paro DETENER",
        )

    def listar(
        self,
        vehiculo_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization)
        items = self._secuencia_service.listar_rutinas(vehiculo_id, usuario)
        return {"vehiculo_id": vehiculo_id, "total": len(items), "items": items}

    async def crear(
        self,
        vehiculo_id: int,
        payload: RutinaCreateSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN", "OPERADOR"))
        pasos = [(p.orden, p.comando_id, p.duracion_ms, p.pausa_ms) for p in payload.pasos]
        return await self._secuencia_service.crear_rutina(
            vehiculo_id,
            nombre=payload.nombre,
            descripcion=payload.descripcion,
            ambito_solicitado=payload.ambito,
            pasos=pasos,
            actor=actor,
        )

    async def actualizar(
        self,
        rutina_id: int,
        payload: RutinaUpdateSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN", "OPERADOR"))
        return await self._secuencia_service.actualizar_rutina(
            rutina_id,
            nombre=payload.nombre,
            descripcion=payload.descripcion,
            activo=payload.activo,
            actor=actor,
        )

    async def eliminar(
        self,
        rutina_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN", "OPERADOR"))
        return await self._secuencia_service.eliminar_rutina(rutina_id, actor=actor)

    def listar_pasos(
        self,
        rutina_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization, allowed_roles=("ADMIN", "OPERADOR"))
        items = self._secuencia_service.listar_pasos(rutina_id, usuario)
        return {"rutina_id": rutina_id, "total": len(items), "items": items}

    def agregar_paso(
        self,
        rutina_id: int,
        payload: PasoRutinaCreateSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN", "OPERADOR"))
        return self._secuencia_service.agregar_paso(
            rutina_id,
            comando_id=payload.comando_id,
            orden=payload.orden,
            duracion_ms=payload.duracion_ms,
            pausa_ms=payload.pausa_ms,
            actor=actor,
        )

    def actualizar_paso(
        self,
        paso_id: int,
        payload: PasoRutinaCreateSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN", "OPERADOR"))
        return self._secuencia_service.actualizar_paso(
            paso_id,
            comando_id=payload.comando_id,
            orden=payload.orden,
            duracion_ms=payload.duracion_ms,
            pausa_ms=payload.pausa_ms,
            actor=actor,
        )

    def eliminar_paso(
        self,
        paso_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN", "OPERADOR"))
        return self._secuencia_service.eliminar_paso(paso_id, actor=actor)

    def reordenar_pasos(
        self,
        rutina_id: int,
        payload: ReordenarPasosRequestSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN", "OPERADOR"))
        return self._secuencia_service.reordenar_pasos(rutina_id, payload.orden_ids, actor=actor)

    async def ejecutar(
        self,
        vehiculo_id: int,
        rutina_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization)
        return await self._secuencia_service.iniciar_rutina(vehiculo_id, rutina_id, actor=usuario)

    async def cancelar(
        self,
        vehiculo_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization)
        return await self._secuencia_service.cancelar_rutina(vehiculo_id, actor=usuario)
