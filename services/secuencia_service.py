"""Servicio de rutinas autónomas (`FABRICA`/`PRIVADA`) y motor asíncrono en vivo."""

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from core.config import AppSettings
from core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationDomainError
from domain.access_policy import FabricaPoliticasAcceso
from domain.entities import RutinaEntity, UsuarioEntity
from repositories.comando_repository import ComandoRepository
from repositories.secuencia_repository import SecuenciaRepository
from repositories.vehiculo_repository import VehiculoRepository
from services.autorizacion_service import AutorizacionService
from services.base_service import BaseService
from services.bitacora_service import BitacoraService
from services.ws_manager_service import WSManagerService


class SecuenciaService(BaseService):
    """Administra CRUD de rutinas, pasos, reordenamiento y ejecución asíncrona por unidad."""

    def __init__(
        self,
        *,
        vehiculo_repository: VehiculoRepository,
        comando_repository: ComandoRepository,
        secuencia_repository: SecuenciaRepository,
        autorizacion_service: AutorizacionService,
        ws_manager: WSManagerService,
        settings: AppSettings,
        bitacora_service: Optional[BitacoraService] = None,
    ) -> None:
        self._vehiculo_repo: VehiculoRepository = vehiculo_repository
        self._comando_repo: ComandoRepository = comando_repository
        self._repo: SecuenciaRepository = secuencia_repository
        self._authz: AutorizacionService = autorizacion_service
        self._ws_manager: WSManagerService = ws_manager
        self._settings: AppSettings = settings
        self._bitacora: Optional[BitacoraService] = bitacora_service
        self._running_tasks: Dict[int, asyncio.Task[Any]] = {}
        self._active_meta: Dict[int, Dict[str, Any]] = {}
        self._comando_service: Any = None
        self._invitado_service: Any = None

    @property
    def service_name(self) -> str:
        return "secuencia_service"

    def bind_collaborators(self, comando_service: Any, invitado_service: Any) -> None:
        self._comando_service = comando_service
        self._invitado_service = invitado_service

    def get_active_summary(self, vehiculo_id: int) -> Optional[Dict[str, Any]]:
        task = self._running_tasks.get(int(vehiculo_id))
        if task and not task.done():
            return self._active_meta.get(int(vehiculo_id))
        return None

    async def cancelar_si_activa(self, vehiculo_id: int) -> bool:
        task = self._running_tasks.get(int(vehiculo_id))
        if task and not task.done():
            task.cancel()
            return True
        return False

    def listar_rutinas(self, vehiculo_id: int, usuario: UsuarioEntity) -> List[Dict[str, Any]]:
        if usuario.es_invitado():
            self._authz.assert_unit_operational(usuario, vehiculo_id, accion="VER_RUTINAS", allow_guest=True)
            todas = self._repo.find_by_vehiculo(vehiculo_id)
            cmds = {c.id: c for c in self._comando_repo.find_by_vehiculo(vehiculo_id)}
            stop_code = self._settings.detener_codigo_fisico
            permitidas: List[Dict[str, Any]] = []
            for r in todas:
                if not r.activo or r.ambito != "FABRICA":
                    continue
                ok = True
                for paso in r.pasos:
                    cmd = cmds.get(paso.comando_id)
                    if cmd is None or not cmd.activo:
                        ok = False
                        break
                    if not cmd.permitido_invitado and cmd.codigo_fisico != stop_code:
                        ok = False
                        break
                if ok:
                    permitidas.append(r.to_dict())
            return permitidas

        vehiculo = self._authz.assert_unit_read(usuario, vehiculo_id, accion="VER_RUTINAS")
        todas = self._repo.find_by_vehiculo(vehiculo_id)
        if usuario.es_operador():
            return [
                r.to_dict()
                for r in todas
                if r.activo and (r.ambito == "FABRICA" or r.propietario_id == usuario.id)
            ]
        if vehiculo.es_propia_de_cliente():
            tiene_soporte = self._authz.has_active_support(vehiculo_id, usuario.id)
            if not tiene_soporte:
                return [r.to_dict() for r in todas if r.ambito == "FABRICA"]
        return [r.to_dict() for r in todas]

    async def crear_rutina(
        self,
        vehiculo_id: int,
        *,
        nombre: str,
        descripcion: str,
        ambito_solicitado: Optional[str],
        pasos: List[Tuple[int, int, int, int]],
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        vehiculo = self._authz.assert_unit_read(actor, vehiculo_id, accion="CREAR_RUTINA")
        policy = FabricaPoliticasAcceso.para_usuario(actor)
        ambito = (ambito_solicitado or ("FABRICA" if actor.es_admin() else "PRIVADA")).upper()
        if not policy.puede_gestionar_rutina_ambito(ambito):
            raise ForbiddenError(
                f"El rol {actor.rol} no puede crear rutinas de ámbito {ambito}.",
                error_code="AMBITO_RUTINA_PROHIBIDO",
            )
        for _, cmd_id, _, _ in pasos:
            cmd = self._comando_repo.find_by_id(cmd_id)
            if cmd is None or cmd.vehiculo_id != int(vehiculo_id):
                raise ValidationDomainError(f"El comando #{cmd_id} no pertenece a esta unidad.")

        created = self._repo.create(
            vehiculo_id=vehiculo_id,
            modelo_id=vehiculo.modelo_id,
            nombre=nombre,
            descripcion=descripcion,
            ambito=ambito,
            propietario_id=actor.id if ambito == "PRIVADA" else None,
            pasos=pasos,
        )
        await self._ws_manager.broadcast_routines_updated(vehiculo_id, motivo="RUTINA_CREADA")
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="CREAR_RUTINA",
                recurso_tipo="RUTINA",
                recurso_id=created.id,
                resultado="EXITO",
                detalle={"vehiculo_id": vehiculo_id, "ambito": ambito},
            )
        return created.to_dict()

    async def actualizar_rutina(
        self,
        rutina_id: int,
        *,
        nombre: str,
        descripcion: str,
        activo: bool,
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        rutina, _ = self._authz.assert_rutina_write(actor, rutina_id, accion="ACTUALIZAR_RUTINA")
        updated = self._repo.update(rutina_id, nombre=nombre, descripcion=descripcion, activo=activo)
        if updated is None:
            raise NotFoundError(f"Rutina #{rutina_id} no encontrada.")
        if not activo:
            if await self.cancelar_si_activa(rutina.vehiculo_id) and self._invitado_service:
                await self._invitado_service.emitir_detener_seguridad(
                    rutina.vehiculo_id, motivo="RUTINA_DESACTIVADA"
                )
        await self._ws_manager.broadcast_routines_updated(rutina.vehiculo_id, motivo="RUTINA_ACTUALIZADA")
        return updated.to_dict()

    async def eliminar_rutina(self, rutina_id: int, actor: UsuarioEntity) -> Dict[str, str]:
        rutina, _ = self._authz.assert_rutina_write(actor, rutina_id, accion="ELIMINAR_RUTINA")
        self._repo.delete(rutina_id)
        if await self.cancelar_si_activa(rutina.vehiculo_id) and self._invitado_service:
            await self._invitado_service.emitir_detener_seguridad(
                rutina.vehiculo_id, motivo="RUTINA_ELIMINADA"
            )
        await self._ws_manager.broadcast_routines_updated(rutina.vehiculo_id, motivo="RUTINA_ELIMINADA")
        return {"mensaje": "Rutina eliminada correctamente."}

    def listar_pasos(self, rutina_id: int, usuario: UsuarioEntity) -> List[Dict[str, Any]]:
        if usuario.es_invitado():
            raise ForbiddenError("Los invitados no pueden inspeccionar pasos internos de rutinas.")
        rutina = self._repo.find_by_id(rutina_id)
        if rutina is None:
            raise NotFoundError(f"Rutina #{rutina_id} no encontrada.")
        vehiculo = self._authz.assert_unit_read(usuario, rutina.vehiculo_id, accion="VER_PASOS")
        if usuario.es_admin() and rutina.ambito == "PRIVADA" and vehiculo.es_propia_de_cliente():
            if not self._authz.has_active_support(rutina.vehiculo_id, usuario.id):
                raise ForbiddenError("Se requiere pase de soporte activo para leer rutinas privadas.")
        return [p.to_dict() for p in self._repo.find_pasos(rutina_id)]

    def agregar_paso(
        self,
        rutina_id: int,
        *,
        comando_id: int,
        orden: int,
        duracion_ms: int,
        pausa_ms: int,
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        rutina, _ = self._authz.assert_rutina_write(actor, rutina_id, accion="AGREGAR_PASO")
        cmd = self._comando_repo.find_by_id(comando_id)
        if cmd is None or cmd.vehiculo_id != rutina.vehiculo_id or not cmd.activo:
            raise ValidationDomainError("El comando debe pertenecer a esta unidad y estar activo.")
        created = self._repo.add_paso(
            rutina_id=rutina_id,
            comando_id=comando_id,
            orden=orden,
            duracion_ms=duracion_ms,
            pausa_ms=pausa_ms,
        )
        return created.to_dict()

    def actualizar_paso(
        self,
        paso_id: int,
        *,
        comando_id: int,
        orden: int,
        duracion_ms: int,
        pausa_ms: int,
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        paso = self._repo.find_paso_by_id(paso_id)
        if paso is None:
            raise NotFoundError(f"Paso #{paso_id} no encontrado.")
        rutina, _ = self._authz.assert_rutina_write(actor, paso.rutina_id, accion="ACTUALIZAR_PASO")
        cmd = self._comando_repo.find_by_id(comando_id)
        if cmd is None or cmd.vehiculo_id != rutina.vehiculo_id or not cmd.activo:
            raise ValidationDomainError("El comando debe pertenecer a esta unidad y estar activo.")
        updated = self._repo.update_paso(
            paso_id,
            comando_id=comando_id,
            orden=orden,
            duracion_ms=duracion_ms,
            pausa_ms=pausa_ms,
        )
        if updated is None:
            raise NotFoundError(f"Paso #{paso_id} no encontrado.")
        return updated.to_dict()

    def eliminar_paso(self, paso_id: int, actor: UsuarioEntity) -> Dict[str, str]:
        paso = self._repo.find_paso_by_id(paso_id)
        if paso is None:
            raise NotFoundError(f"Paso #{paso_id} no encontrado.")
        self._authz.assert_rutina_write(actor, paso.rutina_id, accion="ELIMINAR_PASO")
        self._repo.delete_paso(paso_id)
        return {"mensaje": "Paso eliminado correctamente."}

    def reordenar_pasos(
        self,
        rutina_id: int,
        orden_ids: List[int],
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        self._authz.assert_rutina_write(actor, rutina_id, accion="REORDENAR_PASOS")
        pasos = self._repo.reorder_pasos(rutina_id, orden_ids)
        return {
            "mensaje": "Pasos reordenados correctamente.",
            "pasos": [p.to_dict() for p in pasos],
        }

    async def iniciar_rutina(
        self,
        vehiculo_id: int,
        rutina_id: int,
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        self._authz.assert_unit_operational(actor, vehiculo_id, accion="EJECUTAR_RUTINA", allow_guest=True)
        rutina = self._repo.find_by_id(rutina_id)
        if rutina is None or rutina.vehiculo_id != int(vehiculo_id) or not rutina.activo:
            raise NotFoundError("Rutina no encontrada o inactiva para esta unidad.")
        if not rutina.pasos:
            raise ValidationDomainError("La rutina no tiene pasos configurados.")
        if actor.es_invitado() and rutina.ambito != "FABRICA":
            raise ForbiddenError("Los invitados solo pueden ejecutar rutinas de fábrica autorizadas.")
        if self.get_active_summary(vehiculo_id) is not None:
            raise ConflictError("Ya existe una rutina en ejecución para esta unidad.")

        if actor.es_operador() and self._invitado_service:
            await self._invitado_service.cancelar_si_activa_por_vehiculo(
                vehiculo_id, actor=actor, motivo="PROPIETARIO_INICIO_RUTINA", emit_stop=False
            )

        self._active_meta[int(vehiculo_id)] = {
            "rutina_id": rutina.id,
            "nombre": rutina.nombre,
            "total_pasos": len(rutina.pasos),
        }
        task = asyncio.create_task(self._ejecutar_bucle_rutina(vehiculo_id, rutina, actor))
        self._running_tasks[int(vehiculo_id)] = task
        return {
            "mensaje": "Rutina iniciada en segundo plano por WebSocket.",
            "rutina_id": rutina.id,
            "vehiculo_id": vehiculo_id,
        }

    async def cancelar_rutina(self, vehiculo_id: int, actor: UsuarioEntity) -> Dict[str, str]:
        self._authz.assert_unit_operational(actor, vehiculo_id, accion="CANCELAR_RUTINA", allow_guest=True)
        cancelled = await self.cancelar_si_activa(vehiculo_id)
        if not cancelled:
            raise ValidationDomainError("No hay ninguna rutina activa en esta unidad.")
        if self._invitado_service:
            await self._invitado_service.emitir_detener_seguridad(vehiculo_id, motivo="CANCELACION_RUTINA")
        return {"mensaje": "Rutina cancelada y comando DETENER emitido."}

    async def _ejecutar_bucle_rutina(
        self,
        vehiculo_id: int,
        rutina: RutinaEntity,
        actor: UsuarioEntity,
    ) -> None:
        try:
            await self._ws_manager.broadcast_event(
                vehiculo_id,
                {
                    "evento": "RUTINA_INICIADA",
                    "vehiculo_id": vehiculo_id,
                    "rutina_id": rutina.id,
                    "nombre": rutina.nombre,
                    "total_pasos": len(rutina.pasos),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )
            total = len(rutina.pasos)
            for paso in rutina.pasos:
                unit = self._vehiculo_repo.find_by_id(vehiculo_id)
                cmd = self._comando_repo.find_by_id(paso.comando_id)
                if not unit or not unit.esta_activa() or not cmd or not cmd.activo:
                    if self._invitado_service:
                        await self._invitado_service.emitir_detener_seguridad(
                            vehiculo_id, motivo="RUTINA_INTERRUMPIDA"
                        )
                    await self._ws_manager.broadcast_event(
                        vehiculo_id,
                        {
                            "evento": "RUTINA_INTERRUMPIDA",
                            "vehiculo_id": vehiculo_id,
                            "rutina_id": rutina.id,
                            "nombre": rutina.nombre,
                            "detail": "Unidad o comando deshabilitado durante la ejecución.",
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                        },
                        include_hardware=False,
                    )
                    return

                await self._ws_manager.broadcast_event(
                    vehiculo_id,
                    {
                        "evento": "RUTINA_PASO",
                        "vehiculo_id": vehiculo_id,
                        "rutina_id": rutina.id,
                        "nombre_rutina": rutina.nombre,
                        "orden": paso.orden,
                        "total_pasos": total,
                        "comando_id": cmd.id,
                        "codigo": cmd.codigo_fisico,
                        "codigo_fisico": cmd.codigo_fisico,
                        "nombre": cmd.nombre,
                        "duracion_ms": paso.duracion_ms,
                        "pausa_ms": paso.pausa_ms,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                )
                if self._comando_service:
                    await self._comando_service.ejecutar_comando(
                        vehiculo_id,
                        usuario=actor,
                        comando_id=cmd.id,
                        origen="SECUENCIA",
                        duracion_ms=paso.duracion_ms,
                        bypass_rate_limit=True,
                    )
                await asyncio.sleep((paso.duracion_ms + paso.pausa_ms) / 1000.0)

            if self._invitado_service:
                await self._invitado_service.emitir_detener_seguridad(vehiculo_id, motivo="RUTINA_FINALIZADA")
            await self._ws_manager.broadcast_event(
                vehiculo_id,
                {
                    "evento": "RUTINA_FINALIZADA",
                    "vehiculo_id": vehiculo_id,
                    "rutina_id": rutina.id,
                    "nombre": rutina.nombre,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )
        except asyncio.CancelledError:
            await self._ws_manager.broadcast_event(
                vehiculo_id,
                {
                    "evento": "RUTINA_CANCELADA",
                    "vehiculo_id": vehiculo_id,
                    "rutina_id": rutina.id,
                    "nombre": rutina.nombre,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )
        finally:
            self._running_tasks.pop(int(vehiculo_id), None)
            self._active_meta.pop(int(vehiculo_id), None)
