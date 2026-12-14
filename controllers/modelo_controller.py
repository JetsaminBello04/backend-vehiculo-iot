"""Controlador REST para modelos comerciales de vehículos y capacidades físicas (1..14)."""

from typing import Optional

from fastapi import Header

from controllers.base_controller import BaseController
from schemas.modelo_schema import (
    CapacidadModeloCreateSchema,
    CapacidadModeloUpdateSchema,
    ModeloCreateSchema,
    ModeloListResponseSchema,
    ModeloUpdateSchema,
)
from services.auth_service import AuthService
from services.modelo_service import ModeloService


class ModeloController(BaseController):
    """Expone `/api/modelos/*` y `/api/modelos/{id}/capacidades`."""

    def __init__(self, modelo_service: ModeloService, auth_service: AuthService) -> None:
        super().__init__(prefix="/api/modelos", tags=["Modelos y Capacidades"])
        self._modelo_service: ModeloService = modelo_service
        self._auth: AuthService = auth_service
        self.register_routes()

    def register_routes(self) -> None:
        self._router.add_api_route(
            "",
            self.listar,
            methods=["GET"],
            response_model=ModeloListResponseSchema,
            summary="Listado de modelos comerciales",
        )
        self._router.add_api_route(
            "/{modelo_id}",
            self.obtener,
            methods=["GET"],
            summary="Detalle de modelo con sus capacidades físicas",
        )
        self._router.add_api_route(
            "",
            self.crear,
            methods=["POST"],
            status_code=201,
            summary="Crear nuevo modelo comercial (ADMIN)",
        )
        self._router.add_api_route(
            "/{modelo_id}",
            self.actualizar,
            methods=["PATCH"],
            summary="Actualizar modelo comercial (ADMIN)",
        )
        self._router.add_api_route(
            "/{modelo_id}",
            self.eliminar,
            methods=["DELETE"],
            summary="Eliminar o dar de baja lógica un modelo (ADMIN)",
        )
        self._router.add_api_route(
            "/{modelo_id}/capacidades",
            self.listar_capacidades,
            methods=["GET"],
            summary="Listar capacidades físicas de un modelo",
        )
        self._router.add_api_route(
            "/{modelo_id}/capacidades",
            self.crear_capacidad,
            methods=["POST"],
            status_code=201,
            summary="Agregar capacidad física a un modelo (ADMIN)",
        )
        self._router.add_api_route(
            "/capacidades/{capacidad_id}",
            self.actualizar_capacidad,
            methods=["PATCH"],
            summary="Actualizar capacidad física protegiendo DETENER 12 (ADMIN)",
        )
        self._router.add_api_route(
            "/capacidades/{capacidad_id}",
            self.eliminar_capacidad,
            methods=["DELETE"],
            summary="Eliminar capacidad física protegiendo DETENER 12 (ADMIN)",
        )

    def listar(
        self,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization)
        items = self._modelo_service.listar_modelos(only_active=not usuario.es_admin())
        return {"total": len(items), "items": items}

    def obtener(
        self,
        modelo_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization)
        return self._modelo_service.obtener_modelo(modelo_id, only_active=not usuario.es_admin())

    def crear(
        self,
        payload: ModeloCreateSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return self._modelo_service.crear_modelo(
            clave_modelo=payload.clave_modelo,
            nombre_comercial=payload.nombre_comercial,
            descripcion=payload.descripcion,
            url_ilustracion=payload.url_ilustracion,
            especificaciones_json=payload.especificaciones_json,
            activo=payload.activo,
            actor=actor,
        )

    def actualizar(
        self,
        modelo_id: int,
        payload: ModeloUpdateSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return self._modelo_service.actualizar_modelo(
            modelo_id,
            clave_modelo=payload.clave_modelo,
            nombre_comercial=payload.nombre_comercial,
            descripcion=payload.descripcion,
            url_ilustracion=payload.url_ilustracion,
            especificaciones_json=payload.especificaciones_json,
            activo=payload.activo,
            actor=actor,
        )

    def eliminar(
        self,
        modelo_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return self._modelo_service.eliminar_modelo(modelo_id, actor=actor)

    def listar_capacidades(
        self,
        modelo_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization)
        items = self._modelo_service.listar_capacidades(modelo_id, only_active=not usuario.es_admin())
        return {"modelo_id": modelo_id, "total": len(items), "items": items}

    async def crear_capacidad(
        self,
        modelo_id: int,
        payload: CapacidadModeloCreateSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return await self._modelo_service.crear_capacidad(
            modelo_id,
            codigo_fisico=payload.codigo_fisico,
            nombre_base=payload.nombre_base,
            descripcion=payload.descripcion,
            categoria=payload.categoria,
            admite_pulso=payload.admite_pulso,
            habilitado_invitado_base=payload.habilitado_invitado_base,
            activo=payload.activo,
            actor=actor,
        )

    async def actualizar_capacidad(
        self,
        capacidad_id: int,
        payload: CapacidadModeloUpdateSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return await self._modelo_service.actualizar_capacidad(
            capacidad_id,
            codigo_fisico=payload.codigo_fisico,
            nombre_base=payload.nombre_base,
            descripcion=payload.descripcion,
            categoria=payload.categoria,
            admite_pulso=payload.admite_pulso,
            habilitado_invitado_base=payload.habilitado_invitado_base,
            activo=payload.activo,
            actor=actor,
        )

    async def eliminar_capacidad(
        self,
        capacidad_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return await self._modelo_service.eliminar_capacidad(capacidad_id, actor=actor)
