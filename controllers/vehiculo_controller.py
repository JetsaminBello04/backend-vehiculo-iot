"""Controlador REST para unidades IoT, propietarios, estado vivo y modo exhibición."""

from typing import Optional

from fastapi import Header, Query

from controllers.base_controller import BaseController
from schemas.vehiculo_schema import (
    AsignarPropietarioRequestSchema,
    ModoExhibicionRequestSchema,
    VehiculoCreateSchema,
    VehiculoEstadoPatchSchema,
    VehiculoListResponseSchema,
    VehiculoUpdateSchema,
)
from services.auth_service import AuthService
from services.vehiculo_service import VehiculoService


class VehiculoController(BaseController):
    """Expone `/api/vehiculos/*` con aislamiento RBAC y BOLA por unidad."""

    def __init__(self, vehiculo_service: VehiculoService, auth_service: AuthService) -> None:
        super().__init__(prefix="/api/vehiculos", tags=["Vehículos"])
        self._vehiculo_service: VehiculoService = vehiculo_service
        self._auth: AuthService = auth_service
        self.register_routes()

    def register_routes(self) -> None:
        self._router.add_api_route(
            "",
            self.listar,
            methods=["GET"],
            response_model=VehiculoListResponseSchema,
            summary="Listar unidades visibles según rol (ADMIN flota / OPERADOR propias)",
        )
        self._router.add_api_route(
            "",
            self.crear,
            methods=["POST"],
            status_code=201,
            summary="Crear nueva unidad IoT clonando capacidades del modelo (ADMIN)",
        )
        self._router.add_api_route(
            "/{vehiculo_id}",
            self.detalle,
            methods=["GET"],
            summary="Detalle de unidad con verificación BOLA",
        )
        self._router.add_api_route(
            "/{vehiculo_id}",
            self.actualizar,
            methods=["PATCH"],
            summary="Actualizar metadatos o estado de unidad (ADMIN)",
        )
        self._router.add_api_route(
            "/{vehiculo_id}",
            self.eliminar,
            methods=["DELETE"],
            summary="Baja híbrida (lógica/física) de unidad (ADMIN)",
        )
        self._router.add_api_route(
            "/{vehiculo_id}/estado",
            self.estado_vivo,
            methods=["GET"],
            summary="Estado en tiempo real de unidad, hardware, reserva y rutina activa",
        )
        self._router.add_api_route(
            "/{vehiculo_id}/estado",
            self.cambiar_estado,
            methods=["PATCH"],
            summary="Actualizar estado comercial de unidad (ADMIN)",
        )
        self._router.add_api_route(
            "/{vehiculo_id}/propietario",
            self.asignar_propietario,
            methods=["POST"],
            summary="Asignar o reasignar propietario revocando soportes previos (ADMIN)",
        )
        self._router.add_api_route(
            "/{vehiculo_id}/propietarios-historial",
            self.historial_propietarios,
            methods=["GET"],
            summary="Historial de propietarios asignados a la unidad (ADMIN)",
        )
        self._router.add_api_route(
            "/{vehiculo_id}/modo-exhibicion",
            self.modo_exhibicion,
            methods=["POST"],
            summary="Alternar unidad propia entre VENDIDO y EXHIBICION (OPERADOR)",
        )

    def listar(
        self,
        estado_comercial: Optional[str] = Query(default=None),
        modelo_id: Optional[int] = Query(default=None, ge=1),
        solo_activos: Optional[bool] = Query(default=None),
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization, allowed_roles=("ADMIN", "OPERADOR"))
        items = self._vehiculo_service.listar_para_usuario(
            usuario,
            estado_comercial=estado_comercial,
            modelo_id=modelo_id,
            solo_activos=solo_activos,
        )
        return {"total": len(items), "items": items}

    def crear(
        self,
        payload: VehiculoCreateSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return self._vehiculo_service.crear_unidad(
            nombre=payload.nombre,
            modelo_id=payload.modelo_id,
            modelo_texto=payload.modelo_texto,
            numero_serie=payload.numero_serie,
            controlador_hw=payload.controlador_hw,
            descripcion=payload.descripcion,
            estado_comercial=payload.estado_comercial,
            propietario_id=payload.propietario_id,
            actor=actor,
        )

    def detalle(
        self,
        vehiculo_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization)
        return self._vehiculo_service.obtener_detalle(vehiculo_id, usuario)

    async def actualizar(
        self,
        vehiculo_id: int,
        payload: VehiculoUpdateSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return await self._vehiculo_service.actualizar_unidad(
            vehiculo_id,
            nombre=payload.nombre,
            modelo_id=payload.modelo_id,
            modelo_texto=payload.modelo_texto,
            numero_serie=payload.numero_serie,
            controlador_hw=payload.controlador_hw,
            descripcion=payload.descripcion,
            estado_comercial=payload.estado_comercial,
            activo=payload.activo,
            actor=actor,
        )

    async def eliminar(
        self,
        vehiculo_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return await self._vehiculo_service.eliminar_unidad(vehiculo_id, actor=actor)

    def estado_vivo(
        self,
        vehiculo_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization)
        return self._vehiculo_service.obtener_estado_vivo(vehiculo_id, usuario)

    async def cambiar_estado(
        self,
        vehiculo_id: int,
        payload: VehiculoEstadoPatchSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return await self._vehiculo_service.actualizar_unidad(
            vehiculo_id,
            nombre=None,
            modelo_id=None,
            modelo_texto=None,
            numero_serie=None,
            controlador_hw=None,
            descripcion=None,
            estado_comercial=payload.estado,
            activo=None,
            actor=actor,
        )

    async def asignar_propietario(
        self,
        vehiculo_id: int,
        payload: AsignarPropietarioRequestSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return await self._vehiculo_service.asignar_propietario(
            vehiculo_id,
            propietario_id=payload.propietario_id,
            nuevo_estado_comercial=payload.nuevo_estado_comercial,
            motivo=payload.motivo,
            actor=actor,
        )

    def historial_propietarios(
        self,
        vehiculo_id: int,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        items = self._vehiculo_service.listar_historial_propietarios(vehiculo_id)
        return {"vehiculo_id": vehiculo_id, "total": len(items), "items": items}

    async def modo_exhibicion(
        self,
        vehiculo_id: int,
        payload: ModoExhibicionRequestSchema,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        actor = self.require_user(self._auth, authorization, allowed_roles=("OPERADOR",))
        return await self._vehiculo_service.cambiar_modo_exhibicion(
            vehiculo_id,
            habilitar=payload.habilitar,
            motivo=payload.motivo,
            actor=actor,
        )
