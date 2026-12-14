"""Servicio centralizado de autorización RBAC y BOLA (unidades, comandos y rutinas)."""

from typing import Optional, Tuple

from core.exceptions import ForbiddenError, NotFoundError
from domain.access_policy import FabricaPoliticasAcceso
from domain.entities import RutinaEntity, UsuarioEntity, VehiculoEntity
from repositories.invitado_repository import InvitadoRepository
from repositories.secuencia_repository import SecuenciaRepository
from repositories.soporte_repository import SoporteRepository
from repositories.vehiculo_repository import VehiculoRepository
from services.base_service import BaseService
from services.bitacora_service import BitacoraService


class AutorizacionService(BaseService):
    """Evalúa permisos polimórficos por rol y audita denegaciones BOLA."""

    def __init__(
        self,
        *,
        vehiculo_repository: VehiculoRepository,
        soporte_repository: SoporteRepository,
        invitado_repository: InvitadoRepository,
        secuencia_repository: Optional[SecuenciaRepository] = None,
        bitacora_service: Optional[BitacoraService] = None,
    ) -> None:
        self._vehiculo_repo: VehiculoRepository = vehiculo_repository
        self._soporte_repo: SoporteRepository = soporte_repository
        self._invitado_repo: InvitadoRepository = invitado_repository
        self._secuencia_repo: Optional[SecuenciaRepository] = secuencia_repository
        self._bitacora: Optional[BitacoraService] = bitacora_service

    @property
    def service_name(self) -> str:
        return "autorizacion_service"

    def _registrar_denegacion(
        self,
        usuario: UsuarioEntity,
        accion: str,
        recurso_tipo: str,
        recurso_id: int,
        motivo: str,
    ) -> None:
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=usuario.id,
                rol_actor=usuario.rol,
                accion=accion,
                recurso_tipo=recurso_tipo,
                recurso_id=recurso_id,
                resultado="DENEGADO",
                detalle={"motivo": motivo},
            )

    def has_active_guest_reservation(self, usuario: UsuarioEntity, vehiculo_id: int) -> bool:
        if not usuario.es_invitado() or usuario.reserva_id is None:
            return False
        reserva = self._invitado_repo.find_by_id(usuario.reserva_id)
        return (
            reserva is not None
            and reserva.esta_vigente()
            and reserva.vehiculo_id == int(vehiculo_id)
        )

    def has_active_support(self, vehiculo_id: int, admin_id: Optional[int] = None) -> bool:
        return self._soporte_repo.tiene_soporte_activo(vehiculo_id, admin_id=admin_id)

    def assert_unit_read(
        self,
        usuario: UsuarioEntity,
        vehiculo_id: int,
        *,
        accion: str = "VER_UNIDAD",
    ) -> VehiculoEntity:
        vehiculo = self._vehiculo_repo.find_by_id(vehiculo_id)
        if vehiculo is None:
            raise NotFoundError(f"Unidad IoT #{vehiculo_id} no encontrada.")

        policy = FabricaPoliticasAcceso.para_usuario(usuario)
        reserva_ok = self.has_active_guest_reservation(usuario, vehiculo_id)
        if not policy.puede_leer_unidad(usuario, vehiculo, reserva_activa=reserva_ok):
            self._registrar_denegacion(usuario, accion, "VEHICULO", vehiculo_id, "sin_acceso_lectura")
            raise ForbiddenError(
                "No tienes permisos para consultar esta unidad.",
                error_code="BOLA_LECTURA_DENEGADA",
            )
        return vehiculo

    def assert_unit_operational(
        self,
        usuario: UsuarioEntity,
        vehiculo_id: int,
        *,
        accion: str = "OPERAR_UNIDAD",
        allow_guest: bool = True,
    ) -> VehiculoEntity:
        vehiculo = self._vehiculo_repo.find_by_id(vehiculo_id)
        if vehiculo is None:
            raise NotFoundError(f"Unidad IoT #{vehiculo_id} no encontrada.")

        policy = FabricaPoliticasAcceso.para_usuario(usuario)
        tiene_soporte = self.has_active_support(vehiculo_id, usuario.id) if usuario.es_admin() else False
        reserva_ok = self.has_active_guest_reservation(usuario, vehiculo_id)

        if not policy.puede_operar_unidad(
            usuario,
            vehiculo,
            tiene_soporte=tiene_soporte,
            reserva_activa=reserva_ok,
            allow_guest=allow_guest,
        ):
            if usuario.es_admin() and vehiculo.es_propia_de_cliente() and not tiene_soporte:
                msg = (
                    "Esta unidad pertenece a un cliente (VENDIDO). "
                    "Se requiere una autorización temporal de soporte activa para operarla."
                )
                code = "SOPORTE_TEMPORAL_REQUERIDO"
            elif usuario.es_invitado() and not allow_guest:
                msg = "Las sesiones de invitado no tienen acceso a este recurso."
                code = "INVITADO_NO_AUTORIZADO"
            else:
                msg = "No tienes autorización operacional sobre esta unidad."
                code = "BOLA_OPERACION_DENEGADA"
            self._registrar_denegacion(usuario, accion, "VEHICULO", vehiculo_id, code)
            raise ForbiddenError(msg, error_code=code)
        return vehiculo

    def assert_owner_of_unit(
        self,
        usuario: UsuarioEntity,
        vehiculo_id: int,
        *,
        accion: str = "GESTION_PROPIETARIO",
    ) -> VehiculoEntity:
        vehiculo = self._vehiculo_repo.find_by_id(vehiculo_id)
        if vehiculo is None:
            raise NotFoundError(f"Unidad IoT #{vehiculo_id} no encontrada.")
        if not usuario.es_operador() or vehiculo.propietario_id != usuario.id or not vehiculo.activo:
            self._registrar_denegacion(usuario, accion, "VEHICULO", vehiculo_id, "no_es_propietario")
            raise ForbiddenError(
                "Solo el propietario actual de esta unidad puede realizar esta acción.",
                error_code="SOLO_PROPIETARIO",
            )
        return vehiculo

    def assert_rutina_write(
        self,
        usuario: UsuarioEntity,
        rutina_id: int,
        *,
        accion: str = "EDITAR_RUTINA",
    ) -> Tuple[RutinaEntity, VehiculoEntity]:
        if self._secuencia_repo is None:
            raise RuntimeError("SecuenciaRepository no inyectado en AutorizacionService.")
        rutina = self._secuencia_repo.find_by_id(rutina_id)
        if rutina is None:
            raise NotFoundError(f"Rutina #{rutina_id} no encontrada.")
        vehiculo = self.assert_unit_read(usuario, rutina.vehiculo_id, accion=accion)
        policy = FabricaPoliticasAcceso.para_usuario(usuario)
        if not policy.puede_gestionar_rutina_ambito(rutina.ambito):
            self._registrar_denegacion(usuario, accion, "RUTINA", rutina_id, "ambito_restringido")
            raise ForbiddenError(
                f"Tu rol ({usuario.rol}) no puede modificar rutinas de ámbito {rutina.ambito}.",
                error_code="AMBITO_RUTINA_PROHIBIDO",
            )
        if rutina.ambito == "PRIVADA" and rutina.propietario_id != usuario.id:
            self._registrar_denegacion(usuario, accion, "RUTINA", rutina_id, "rutina_ajena")
            raise ForbiddenError(
                "No puedes modificar una rutina privada que pertenece a otro propietario.",
                error_code="RUTINA_AJENA",
            )
        return rutina, vehiculo
