"""Servicio de gestión de unidades IoT, propietarios, estado vivo y modo exhibición."""

from typing import Any, Dict, List, Optional

from core.config import AppSettings
from core.exceptions import ForbiddenError, NotFoundError, ValidationDomainError
from domain.entities import UsuarioEntity
from repositories.comando_repository import ComandoRepository
from repositories.historial_repository import HistorialRepository
from repositories.invitado_repository import InvitadoRepository
from repositories.modelo_repository import ModeloRepository
from repositories.usuario_repository import UsuarioRepository
from repositories.vehiculo_repository import VehiculoRepository
from services.autorizacion_service import AutorizacionService
from services.base_service import BaseService
from services.bitacora_service import BitacoraService
from services.ws_manager_service import WSManagerService


class VehiculoService(BaseService):
    """Gestiona inventario comercial, trazabilidad de propietarios y estado de unidades IoT."""

    def __init__(
        self,
        *,
        vehiculo_repository: VehiculoRepository,
        modelo_repository: ModeloRepository,
        comando_repository: ComandoRepository,
        historial_repository: HistorialRepository,
        usuario_repository: UsuarioRepository,
        invitado_repository: InvitadoRepository,
        autorizacion_service: AutorizacionService,
        ws_manager: WSManagerService,
        settings: AppSettings,
        bitacora_service: Optional[BitacoraService] = None,
    ) -> None:
        self._vehiculo_repo: VehiculoRepository = vehiculo_repository
        self._modelo_repo: ModeloRepository = modelo_repository
        self._comando_repo: ComandoRepository = comando_repository
        self._historial_repo: HistorialRepository = historial_repository
        self._usuario_repo: UsuarioRepository = usuario_repository
        self._invitado_repo: InvitadoRepository = invitado_repository
        self._authz: AutorizacionService = autorizacion_service
        self._ws_manager: WSManagerService = ws_manager
        self._settings: AppSettings = settings
        self._bitacora: Optional[BitacoraService] = bitacora_service
        self._invitado_service: Any = None
        self._secuencia_service: Any = None

    @property
    def service_name(self) -> str:
        return "vehiculo_service"

    def bind_collaborators(self, invitado_service: Any, secuencia_service: Any) -> None:
        self._invitado_service = invitado_service
        self._secuencia_service = secuencia_service

    def listar_para_usuario(
        self,
        usuario: UsuarioEntity,
        *,
        estado_comercial: Optional[str] = None,
        modelo_id: Optional[int] = None,
        solo_activos: Optional[bool] = None,
    ) -> List[Dict[str, Any]]:
        if usuario.es_invitado():
            raise ForbiddenError("Los invitados deben consultar el catálogo de exhibición pública.")
        if usuario.es_admin():
            unidades = self._vehiculo_repo.find_all(
                estado_comercial=estado_comercial,
                modelo_id=modelo_id,
                solo_activos=solo_activos,
            )
        else:
            unidades = self._vehiculo_repo.find_by_propietario(usuario.id)

        result: List[Dict[str, Any]] = []
        for u in unidades:
            soporte = self._authz.has_active_support(u.id, usuario.id if usuario.es_admin() else None)
            reserva = self._invitado_repo.find_activa_por_vehiculo(u.id) is not None
            hw = self._ws_manager.is_hardware_connected(u.id)
            result.append(
                u.to_dict(
                    sanitized_guest=False,
                    hw_en_linea=hw,
                    soporte_activo=soporte,
                    reserva_activa=reserva,
                )
            )
        return result

    def obtener_detalle(self, vehiculo_id: int, usuario: UsuarioEntity) -> Dict[str, Any]:
        vehiculo = self._authz.assert_unit_read(usuario, vehiculo_id, accion="VER_UNIDAD")
        hw = self._ws_manager.is_hardware_connected(vehiculo.id)
        soporte = self._authz.has_active_support(
            vehiculo.id, usuario.id if usuario.es_admin() else None
        )
        reserva = self._invitado_repo.find_activa_por_vehiculo(vehiculo.id) is not None
        return vehiculo.to_dict(
            sanitized_guest=usuario.es_invitado(),
            hw_en_linea=hw,
            soporte_activo=soporte,
            reserva_activa=reserva,
        )

    def obtener_estado_vivo(self, vehiculo_id: int, usuario: UsuarioEntity) -> Dict[str, Any]:
        vehiculo = self._authz.assert_unit_operational(
            usuario, vehiculo_id, accion="VER_ESTADO", allow_guest=True
        )
        hw = self._ws_manager.is_hardware_connected(vehiculo.id)
        soporte = self._authz.has_active_support(
            vehiculo.id, usuario.id if usuario.es_admin() else None
        )
        reserva = self._invitado_repo.find_activa_por_vehiculo(vehiculo.id)
        ultimo = self._historial_repo.find_latest_by_vehiculo(vehiculo.id)
        return {
            "vehiculo": vehiculo.to_dict(
                sanitized_guest=usuario.es_invitado(),
                hw_en_linea=hw,
                soporte_activo=soporte,
                reserva_activa=reserva is not None,
            ),
            "hardware_conectado": hw,
            "ws_clientes": self._ws_manager.browser_count(vehiculo.id),
            "ultimo_comando": ultimo.to_dict() if ultimo else None,
            "reserva_activa": reserva.to_dict() if reserva else None,
            "secuencia_activa": (
                self._secuencia_service.get_active_summary(vehiculo.id)
                if self._secuencia_service
                else None
            ),
        }

    def crear_unidad(
        self,
        *,
        nombre: str,
        modelo_id: Optional[int],
        modelo_texto: str,
        numero_serie: Optional[str],
        controlador_hw: str,
        descripcion: str,
        estado_comercial: str,
        propietario_id: Optional[int],
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        modelo = self._modelo_repo.find_by_id(modelo_id) if modelo_id is not None else None
        if modelo_id is not None and (modelo is None or not modelo.activo):
            raise ValidationDomainError(
                "El modelo seleccionado no existe o está inactivo.",
                error_code="MODELO_INACTIVO",
            )
        if propietario_id is not None:
            owner = self._usuario_repo.find_by_id(propietario_id)
            if owner is None or not owner.activo or not owner.es_operador():
                raise ValidationDomainError(
                    "El propietario debe ser una cuenta OPERADOR activa.",
                    error_code="PROPIETARIO_INVALIDO",
                )
        final_modelo_txt = modelo_texto.strip() or (modelo.nombre_comercial if modelo else "IoT-14F")
        created = self._vehiculo_repo.create(
            nombre=nombre,
            modelo_id=modelo.id if modelo else None,
            modelo_texto=final_modelo_txt,
            numero_serie=numero_serie,
            controlador_hw=controlador_hw,
            descripcion=descripcion,
            estado_comercial=estado_comercial,
            propietario_id=propietario_id,
        )
        cloned_count = 0
        if modelo is not None:
            caps = self._modelo_repo.find_capacidades(modelo.id, only_active=True)
            cloned = self._comando_repo.clone_from_capacidades(
                created.id,
                caps,
                detener_codigo_fisico=self._settings.detener_codigo_fisico,
            )
            cloned_count = len(cloned)

        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="CREAR_VEHICULO",
                recurso_tipo="VEHICULO",
                recurso_id=created.id,
                resultado="EXITO",
                detalle={"modelo_id": created.modelo_id, "comandos_clonados": cloned_count},
            )
        return {
            "mensaje": "Unidad IoT creada correctamente.",
            "id": created.id,
            "comandos_clonados": cloned_count,
            "vehiculo": created.to_dict(),
        }

    async def actualizar_unidad(
        self,
        vehiculo_id: int,
        *,
        nombre: Optional[str],
        modelo_id: Optional[int],
        modelo_texto: Optional[str],
        numero_serie: Optional[str],
        controlador_hw: Optional[str],
        descripcion: Optional[str],
        estado_comercial: Optional[str],
        activo: Optional[bool],
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        actual = self._vehiculo_repo.find_by_id(vehiculo_id)
        if actual is None:
            raise NotFoundError(f"Unidad IoT #{vehiculo_id} no encontrada.")

        updated = self._vehiculo_repo.update(
            vehiculo_id,
            nombre=nombre,
            modelo_id=modelo_id,
            modelo_texto=modelo_texto,
            numero_serie=numero_serie,
            controlador_hw=controlador_hw,
            descripcion=descripcion,
            estado_comercial=estado_comercial,
            activo=activo,
        )
        if updated is None:
            raise NotFoundError(f"Unidad IoT #{vehiculo_id} no encontrada.")

        reserva_cancelada = False
        if (not updated.activo or updated.estado_comercial != "EXHIBICION") and self._invitado_service:
            reserva_cancelada = await self._invitado_service.cancelar_si_activa_por_vehiculo(
                vehiculo_id,
                actor=actor,
                motivo="CAMBIO_ESTADO_UNIDAD",
            )
        if not updated.esta_activa():
            if self._secuencia_service:
                await self._secuencia_service.cancelar_si_activa(vehiculo_id)
            if self._invitado_service:
                await self._invitado_service.emitir_detener_seguridad(vehiculo_id, motivo="UNIDAD_INACTIVA")
            await self._ws_manager.close_matching_browsers(
                vehiculo_id=vehiculo_id,
                code=4410,
                reason="Unidad desactivada por administración",
            )

        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="ACTUALIZAR_VEHICULO",
                recurso_tipo="VEHICULO",
                recurso_id=vehiculo_id,
                resultado="EXITO",
                detalle={"estado_comercial": updated.estado_comercial, "activo": updated.activo},
            )
        return {
            "mensaje": "Unidad IoT actualizada correctamente.",
            "reserva_invitado_cancelada": reserva_cancelada,
            "vehiculo": updated.to_dict(hw_en_linea=self._ws_manager.is_hardware_connected(vehiculo_id)),
        }

    async def eliminar_unidad(self, vehiculo_id: int, actor: UsuarioEntity) -> Dict[str, Any]:
        if self._invitado_service:
            await self._invitado_service.cancelar_si_activa_por_vehiculo(
                vehiculo_id, actor=actor, motivo="BAJA_UNIDAD"
            )
        if self._secuencia_service:
            await self._secuencia_service.cancelar_si_activa(vehiculo_id)
        if self._invitado_service:
            await self._invitado_service.emitir_detener_seguridad(vehiculo_id, motivo="BAJA_UNIDAD")
        await self._ws_manager.close_matching_browsers(
            vehiculo_id=vehiculo_id,
            code=4410,
            reason="Unidad dada de baja por administración",
        )

        ok, modo = self._vehiculo_repo.delete_hybrid(vehiculo_id)
        if not ok:
            raise NotFoundError(f"Unidad IoT #{vehiculo_id} no encontrada.")
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="ELIMINAR_VEHICULO",
                recurso_tipo="VEHICULO",
                recurso_id=vehiculo_id,
                resultado="EXITO",
                detalle={"modo_baja": modo},
            )
        return {"mensaje": "Unidad procesada correctamente.", "modo_baja": modo}

    async def asignar_propietario(
        self,
        vehiculo_id: int,
        *,
        propietario_id: Optional[int],
        nuevo_estado_comercial: Optional[str],
        motivo: str,
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        if propietario_id is not None:
            owner = self._usuario_repo.find_by_id(propietario_id)
            if owner is None or not owner.activo or not owner.es_operador():
                raise ValidationDomainError(
                    "El nuevo propietario debe existir, estar activo y tener rol OPERADOR.",
                    error_code="PROPIETARIO_INVALIDO",
                )
        updated, anterior_id = self._vehiculo_repo.assign_owner_atomic(
            vehiculo_id=vehiculo_id,
            nuevo_propietario_id=propietario_id,
            nuevo_estado_comercial=nuevo_estado_comercial,
            asignado_por_id=actor.id,
            motivo=motivo,
        )
        if updated is None:
            raise NotFoundError(f"Unidad IoT #{vehiculo_id} no encontrada.")

        reserva_cancelada = False
        if self._invitado_service:
            reserva_cancelada = await self._invitado_service.cancelar_si_activa_por_vehiculo(
                vehiculo_id, actor=actor, motivo="CAMBIO_PROPIETARIO"
            )
        if self._secuencia_service:
            await self._secuencia_service.cancelar_si_activa(vehiculo_id)
        if self._invitado_service:
            await self._invitado_service.emitir_detener_seguridad(vehiculo_id, motivo="CAMBIO_PROPIETARIO")

        if anterior_id is not None and anterior_id != propietario_id:
            await self._ws_manager.close_matching_browsers(
                vehiculo_id=vehiculo_id,
                usuario_id=anterior_id,
                code=4403,
                reason="La propiedad de esta unidad fue reasignada",
            )
        if updated.es_propia_de_cliente():
            await self._ws_manager.close_matching_browsers(
                vehiculo_id=vehiculo_id,
                roles={"ADMIN"},
                code=4403,
                reason="Unidad asignada a cliente; requiere soporte temporal",
            )
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="ASIGNAR_PROPIETARIO",
                recurso_tipo="VEHICULO",
                recurso_id=vehiculo_id,
                resultado="EXITO",
                detalle={
                    "anterior_id": anterior_id,
                    "nuevo_id": propietario_id,
                    "estado_comercial": updated.estado_comercial,
                },
            )
        return {
            "mensaje": "Propietario asignado correctamente.",
            "vehiculo_id": vehiculo_id,
            "propietario_id": updated.propietario_id,
            "estado_comercial": updated.estado_comercial,
            "reserva_invitado_cancelada": reserva_cancelada,
            "vehiculo": updated.to_dict(),
        }

    def listar_historial_propietarios(self, vehiculo_id: int) -> List[Dict[str, Any]]:
        if self._vehiculo_repo.find_by_id(vehiculo_id) is None:
            raise NotFoundError(f"Unidad IoT #{vehiculo_id} no encontrada.")
        return [item.to_dict() for item in self._vehiculo_repo.find_owner_history(vehiculo_id)]

    async def cambiar_modo_exhibicion(
        self,
        vehiculo_id: int,
        *,
        habilitar: bool,
        motivo: str,
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        self._authz.assert_owner_of_unit(actor, vehiculo_id, accion="CAMBIAR_MODO_EXHIBICION")
        nuevo_estado = "EXHIBICION" if habilitar else "VENDIDO"
        updated = self._vehiculo_repo.update(vehiculo_id, estado_comercial=nuevo_estado)
        if updated is None:
            raise NotFoundError(f"Unidad IoT #{vehiculo_id} no encontrada.")

        reserva_cancelada = False
        if not habilitar and self._invitado_service:
            reserva_cancelada = await self._invitado_service.cancelar_si_activa_por_vehiculo(
                vehiculo_id,
                actor=actor,
                motivo=motivo or "EXHIBICION_DESHABILITADA",
            )
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="MODO_EXHIBICION",
                recurso_tipo="VEHICULO",
                recurso_id=vehiculo_id,
                resultado="EXITO",
                detalle={"estado_comercial": nuevo_estado, "reserva_cancelada": reserva_cancelada},
            )
        return {
            "mensaje": f"Modo comercial actualizado a {nuevo_estado}.",
            "vehiculo_id": vehiculo_id,
            "estado_comercial": nuevo_estado,
            "reserva_invitado_cancelada": reserva_cancelada,
            "vehiculo": updated.to_dict(hw_en_linea=self._ws_manager.is_hardware_connected(vehiculo_id)),
        }

    def verificar_unidad_para_hardware(self, vehiculo_id: int) -> bool:
        unit = self._vehiculo_repo.find_by_id(vehiculo_id)
        return unit is not None and unit.esta_activa()

    def set_hardware_online(self, vehiculo_id: int, online: bool) -> None:
        self._vehiculo_repo.upsert_telemetry(vehiculo_id, hw_en_linea=online)
