"""Servicio de autorizaciones temporales de soporte técnico otorgadas al ADMIN."""

from typing import Any, Dict, List, Optional

from core.exceptions import ConflictError, ForbiddenError, NotFoundError
from domain.entities import UsuarioEntity
from repositories.soporte_repository import SoporteRepository
from repositories.vehiculo_repository import VehiculoRepository
from services.autorizacion_service import AutorizacionService
from services.base_service import BaseService
from services.bitacora_service import BitacoraService
from services.ws_manager_service import WSManagerService


class SoporteService(BaseService):
    """Permite al propietario autorizar o revocar soporte temporal al ADMIN sobre unidades VENDIDO."""

    def __init__(
        self,
        *,
        vehiculo_repository: VehiculoRepository,
        soporte_repository: SoporteRepository,
        autorizacion_service: AutorizacionService,
        ws_manager: WSManagerService,
        bitacora_service: Optional[BitacoraService] = None,
    ) -> None:
        self._vehiculo_repo: VehiculoRepository = vehiculo_repository
        self._soporte_repo: SoporteRepository = soporte_repository
        self._authz: AutorizacionService = autorizacion_service
        self._ws_manager: WSManagerService = ws_manager
        self._bitacora: Optional[BitacoraService] = bitacora_service
        self._secuencia_service: Any = None
        self._invitado_service: Any = None

    @property
    def service_name(self) -> str:
        return "soporte_service"

    def bind_collaborators(self, secuencia_service: Any, invitado_service: Any) -> None:
        self._secuencia_service = secuencia_service
        self._invitado_service = invitado_service

    def listar_pases(self, vehiculo_id: int, usuario: UsuarioEntity) -> List[Dict[str, Any]]:
        self._authz.assert_unit_read(usuario, vehiculo_id, accion="VER_SOPORTE")
        return [p.to_dict() for p in self._soporte_repo.find_por_vehiculo(vehiculo_id)]

    def otorgar_pase(
        self,
        vehiculo_id: int,
        *,
        motivo: str,
        duracion_min: int,
        admin_autorizado_id: Optional[int],
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        vehiculo = self._authz.assert_owner_of_unit(actor, vehiculo_id, accion="OTORGAR_SOPORTE")
        if vehiculo.estado_comercial != "VENDIDO":
            raise ConflictError(
                "Solo puedes otorgar soporte temporal cuando tu unidad está en estado VENDIDO.",
                error_code="SOPORTE_REQUIERE_VENDIDO",
            )
        pase = self._soporte_repo.create(
            vehiculo_id=vehiculo_id,
            propietario_id=actor.id,
            motivo=motivo,
            duracion_min=duracion_min,
            admin_autorizado_id=admin_autorizado_id,
        )
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="OTORGAR_SOPORTE",
                recurso_tipo="SOPORTE",
                recurso_id=pase.id,
                resultado="EXITO",
                detalle={"vehiculo_id": vehiculo_id, "duracion_min": duracion_min},
            )
        return pase.to_dict()

    async def revocar_pase(self, pase_id: int, actor: UsuarioEntity) -> Dict[str, Any]:
        pase = self._soporte_repo.find_by_id(pase_id)
        if pase is None:
            raise NotFoundError(f"Pase de soporte #{pase_id} no encontrado.")
        if pase.propietario_id != actor.id:
            raise ForbiddenError("Solo el propietario que otorgó el pase puede revocarlo.")
        if pase.estado != "ACTIVO":
            raise ConflictError("El pase de soporte ya no está activo.")

        revocado = self._soporte_repo.revocar(pase_id, revocado_por_id=actor.id)
        if not self._soporte_repo.tiene_soporte_activo(pase.vehiculo_id):
            if self._secuencia_service:
                await self._secuencia_service.cancelar_si_activa(pase.vehiculo_id)
            if self._invitado_service:
                await self._invitado_service.emitir_detener_seguridad(
                    pase.vehiculo_id, motivo="SOPORTE_REVOCADO"
                )
            await self._ws_manager.close_matching_browsers(
                vehiculo_id=pase.vehiculo_id,
                roles={"ADMIN"},
                code=4403,
                reason="Autorización temporal de soporte revocada por el propietario",
            )
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="REVOCAR_SOPORTE",
                recurso_tipo="SOPORTE",
                recurso_id=pase_id,
                resultado="EXITO",
                detalle={"vehiculo_id": pase.vehiculo_id},
            )
        return (revocado or pase).to_dict()
