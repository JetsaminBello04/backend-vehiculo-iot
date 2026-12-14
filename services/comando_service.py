"""Servicio polimórfico de comandos, presets temporizados y despacho en tiempo real."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.config import AppSettings
from core.exceptions import (
    ForbiddenError,
    NotFoundError,
    ProtectedCommandError,
    RateLimitExceededError,
    ValidationDomainError,
)
from core.rate_limiter import RateLimiter
from domain.access_policy import FabricaPoliticasAcceso
from domain.command_types import ComandoFactory, ComandoParoEmergencia
from domain.entities import ComandoUnidadEntity, UsuarioEntity
from repositories.comando_repository import ComandoRepository
from repositories.historial_repository import HistorialRepository
from repositories.modelo_repository import ModeloRepository
from repositories.vehiculo_repository import VehiculoRepository
from services.autorizacion_service import AutorizacionService
from services.base_service import BaseService
from services.bitacora_service import BitacoraService
from services.ws_manager_service import WSManagerService


class ComandoService(BaseService):
    """Gestiona catálogo en cascada, presets temporizados y ejecución multimodal con bypass DETENER."""

    def __init__(
        self,
        *,
        vehiculo_repository: VehiculoRepository,
        modelo_repository: ModeloRepository,
        comando_repository: ComandoRepository,
        historial_repository: HistorialRepository,
        autorizacion_service: AutorizacionService,
        ws_manager: WSManagerService,
        settings: AppSettings,
        rate_limiter: RateLimiter,
        bitacora_service: Optional[BitacoraService] = None,
    ) -> None:
        self._vehiculo_repo: VehiculoRepository = vehiculo_repository
        self._modelo_repo: ModeloRepository = modelo_repository
        self._comando_repo: ComandoRepository = comando_repository
        self._historial_repo: HistorialRepository = historial_repository
        self._authz: AutorizacionService = autorizacion_service
        self._ws_manager: WSManagerService = ws_manager
        self._settings: AppSettings = settings
        self._rate_limiter: RateLimiter = rate_limiter
        self._bitacora: Optional[BitacoraService] = bitacora_service
        self._secuencia_service: Any = None
        self._invitado_service: Any = None

    @property
    def service_name(self) -> str:
        return "comando_service"

    def bind_collaborators(self, secuencia_service: Any, invitado_service: Any) -> None:
        self._secuencia_service = secuencia_service
        self._invitado_service = invitado_service

    def _enriquecer_catalogo(self, vehiculo_id: int) -> List[Dict[str, Any]]:
        vehiculo = self._vehiculo_repo.find_by_id(vehiculo_id)
        comandos = self._comando_repo.find_by_vehiculo(vehiculo_id)
        stop_code = self._settings.detener_codigo_fisico

        cap_activas: Optional[Dict[int, bool]] = None
        if vehiculo and vehiculo.modelo_id is not None:
            caps = self._modelo_repo.find_capacidades(vehiculo.modelo_id, only_active=False)
            cap_activas = {c.codigo_fisico: c.activo for c in caps}

        bases_activas: Dict[int, bool] = {}
        for cmd in comandos:
            if not cmd.es_preset():
                bases_activas[cmd.codigo_fisico] = cmd.activo

        enriched: List[Dict[str, Any]] = []
        for cmd in comandos:
            item = cmd.to_dict()
            cf = cmd.codigo_fisico
            cap_ok = True if (cf == stop_code or cap_activas is None) else bool(cap_activas.get(cf, False))
            base_ok = True if cf == stop_code else (cap_ok and bool(bases_activas.get(cf, True)))
            item["capacidad_activa"] = cap_ok
            item["base_activa"] = base_ok
            enriched.append(item)
        return enriched

    def listar_catalogo(self, vehiculo_id: int, usuario: UsuarioEntity) -> List[Dict[str, Any]]:
        self._authz.assert_unit_read(usuario, vehiculo_id, accion="VER_CATALOGO")
        enriched = self._enriquecer_catalogo(vehiculo_id)
        if usuario.es_invitado():
            stop_code = self._settings.detener_codigo_fisico
            return [
                c
                for c in enriched
                if bool(c.get("permitido_invitado")) or int(c.get("codigo_fisico") or 0) == stop_code
            ]
        return enriched

    def listar_historial(
        self,
        vehiculo_id: int,
        usuario: UsuarioEntity,
        *,
        limit: int = 25,
        origen: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        self._authz.assert_unit_operational(
            usuario, vehiculo_id, accion="VER_HISTORIAL", allow_guest=False
        )
        items = self._historial_repo.find_by_vehiculo(vehiculo_id, limit=limit, origen=origen)
        return [h.to_dict() for h in items]

    def _resolver_comando(
        self,
        vehiculo_id: int,
        *,
        comando_id: Optional[int],
        codigo: Optional[int],
    ) -> ComandoUnidadEntity:
        cmd: Optional[ComandoUnidadEntity] = None
        if comando_id is not None:
            cmd = self._comando_repo.find_by_id(comando_id)
            if cmd is not None and cmd.vehiculo_id != int(vehiculo_id):
                cmd = None
        elif codigo is not None:
            cmd = self._comando_repo.find_by_vehiculo_and_codigo_logico(vehiculo_id, codigo)
            if cmd is None:
                cmd = self._comando_repo.find_base_by_vehiculo_and_fisico(vehiculo_id, codigo)
        else:
            raise ValidationDomainError(
                "Debes indicar `comando_id` o `codigo` para despachar un movimiento.",
                status_code=422,
            )
        if cmd is None:
            raise NotFoundError("Comando no encontrado en el catálogo de esta unidad.")
        return cmd

    async def ejecutar_comando(
        self,
        vehiculo_id: int,
        *,
        usuario: UsuarioEntity,
        comando_id: Optional[int] = None,
        codigo: Optional[int] = None,
        origen: str = "WEB",
        duracion_ms: Optional[int] = None,
        es_emergencia: bool = False,
        client_ip: str = "127.0.0.1",
        bypass_rate_limit: bool = False,
    ) -> Dict[str, Any]:
        vehiculo = self._authz.assert_unit_operational(
            usuario, vehiculo_id, accion="EJECUTAR_COMANDO", allow_guest=True
        )
        cmd_entity = self._resolver_comando(vehiculo_id, comando_id=comando_id, codigo=codigo)
        cmd_domain = ComandoFactory.crear(
            cmd_entity,
            detener_codigo_fisico=self._settings.detener_codigo_fisico,
        )
        is_stop = isinstance(cmd_domain, ComandoParoEmergencia) or es_emergencia

        if not is_stop and not bypass_rate_limit:
            rate_key = f"cmd:{client_ip}:{usuario.id}"
            allowed, retry_after = self._rate_limiter.check_and_record(
                rate_key,
                limit=self._settings.rate_limit_commands_per_min,
            )
            if not allowed:
                raise RateLimitExceededError(
                    "Límite de frecuencia de comandos excedido. Espera unos segundos.",
                    retry_after=retry_after,
                )

        # Validar estado en cascada (capacidad de modelo + comando base + comando + rol invitado)
        cap_ok = True
        base_ok = True
        if vehiculo.modelo_id is not None and not is_stop:
            cap = self._modelo_repo.find_capacidad_by_modelo_and_codigo(
                vehiculo.modelo_id, cmd_entity.codigo_fisico
            )
            if cap is not None:
                cap_ok = cap.activo
        if cmd_entity.es_preset() and not is_stop:
            base_cmd = self._comando_repo.find_base_by_vehiculo_and_fisico(
                vehiculo_id, cmd_entity.codigo_fisico
            )
            if base_cmd is not None:
                base_ok = base_cmd.activo

        cmd_domain.validar_ejecucion(
            rol_actor=usuario.rol,
            capacidad_activa=cap_ok,
            base_activa=base_ok,
        )

        # Regla B2B2C: si el propietario envía un comando manual mientras hay un invitado, retoma control
        if usuario.es_operador() and self._invitado_service:
            await self._invitado_service.cancelar_si_activa_por_vehiculo(
                vehiculo_id,
                actor=usuario,
                motivo="PROPIETARIO_RETOMO_CONTROL",
                emit_stop=False,
            )

        # Prioridad absoluta de DETENER: cancela cualquier rutina autónoma en curso
        if is_stop and self._secuencia_service:
            await self._secuencia_service.cancelar_si_activa(vehiculo_id)

        final_origin = "INVITADO" if usuario.es_invitado() else str(origen or "WEB").strip().upper()
        final_dur = None if is_stop else (duracion_ms or cmd_entity.duracion_ms)

        hist = self._historial_repo.create(
            vehiculo_id=vehiculo_id,
            comando_id=cmd_entity.id,
            usuario_id=usuario.id,
            codigo_fisico=cmd_entity.codigo_fisico,
            origen=final_origin,
            estado="ACEPTADO",
            duracion_ms=final_dur,
        )
        self._vehiculo_repo.upsert_telemetry(
            vehiculo_id,
            ultimo_comando_id=cmd_entity.id,
            hw_en_linea=self._ws_manager.is_hardware_connected(vehiculo_id),
        )

        ts = datetime.now(timezone.utc).isoformat()
        payload = cmd_domain.construir_payload(
            evento_id=hist.id,
            vehiculo_id=vehiculo_id,
            origen=final_origin,
            timestamp=ts,
            duracion_ms_override=final_dur,
        )
        ws_notified, hw_notified = await self._ws_manager.broadcast_event(vehiculo_id, payload)

        return {
            "evento_id": hist.id,
            "vehiculo_id": vehiculo_id,
            "comando_id": cmd_entity.id,
            "codigo": cmd_entity.codigo_fisico,
            "codigo_logico": cmd_entity.codigo_logico,
            "codigo_fisico": cmd_entity.codigo_fisico,
            "nombre": cmd_entity.nombre,
            "categoria": cmd_entity.categoria,
            "origen": final_origin,
            "duracion_ms": payload["duracion_ms"],
            "aceptado_en": ts,
            "ws_notificados": ws_notified,
            "hardware_notificados": hw_notified,
        }

    async def crear_comando(
        self,
        vehiculo_id: int,
        *,
        nombre: str,
        codigo_logico: Optional[int],
        codigo_fisico: int,
        descripcion: str,
        categoria: str,
        duracion_ms: Optional[int],
        permitido_invitado: bool,
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        vehiculo = self._authz.assert_unit_read(actor, vehiculo_id, accion="CREAR_COMANDO")
        policy = FabricaPoliticasAcceso.para_usuario(actor)

        es_preset = duracion_ms is not None and int(duracion_ms) > 0
        if not es_preset and not policy.puede_gestionar_comando_base():
            raise ForbiddenError(
                "Solo el administrador puede crear comandos físicos base continuos.",
                error_code="SOLO_ADMIN_COMANDO_BASE",
            )

        if vehiculo.modelo_id is not None:
            cap = self._modelo_repo.find_capacidad_by_modelo_and_codigo(
                vehiculo.modelo_id, codigo_fisico
            )
            if cap is None or not cap.activo:
                raise ValidationDomainError(
                    "El código físico no es compatible con las capacidades activas del modelo.",
                    error_code="CAPACIDAD_INCOMPATIBLE",
                )
            if es_preset and not cap.admite_pulso:
                raise ValidationDomainError(
                    "Esta capacidad física no admite ejecución temporizada (duracion_ms).",
                    error_code="TEMPORIZADO_NO_ADMITIDO",
                )

        if es_preset:
            base_cmd = self._comando_repo.find_base_by_vehiculo_and_fisico(vehiculo_id, codigo_fisico)
            if base_cmd is None or not base_cmd.activo:
                raise ValidationDomainError(
                    "El comando base asociado debe existir y estar activo.",
                    error_code="BASE_INACTIVA",
                )

        final_code = (
            int(codigo_logico)
            if codigo_logico is not None
            else (
                self._comando_repo.next_preset_logical_code(vehiculo_id)
                if es_preset
                else int(codigo_fisico)
            )
        )
        created = self._comando_repo.create(
            vehiculo_id=vehiculo_id,
            codigo_logico=final_code,
            codigo_fisico=codigo_fisico,
            nombre=nombre,
            descripcion=descripcion,
            categoria=categoria,
            protegido=(not es_preset and int(codigo_fisico) == self._settings.detener_codigo_fisico),
            duracion_ms=duracion_ms if es_preset else None,
            permitido_invitado=permitido_invitado,
            activo=True,
        )
        await self._ws_manager.broadcast_catalog_updated(
            vehiculo_id,
            self._enriquecer_catalogo(vehiculo_id),
            motivo="COMANDO_CREADO",
            detener_codigo=self._settings.detener_codigo_fisico,
        )
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="CREAR_COMANDO",
                recurso_tipo="COMANDO",
                recurso_id=created.id,
                resultado="EXITO",
                detalle={"vehiculo_id": vehiculo_id, "codigo_fisico": codigo_fisico},
            )
        return created.to_dict()

    async def actualizar_comando(
        self,
        comando_id: int,
        *,
        nombre: Optional[str],
        codigo_fisico: Optional[int],
        descripcion: Optional[str],
        duracion_ms: Optional[int],
        permitido_invitado: Optional[bool],
        activo: Optional[bool],
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        actual = self._comando_repo.find_by_id(comando_id)
        if actual is None:
            raise NotFoundError(f"Comando #{comando_id} no encontrado.")
        self._authz.assert_unit_read(actor, actual.vehiculo_id, accion="ACTUALIZAR_COMANDO")

        cmd_domain = ComandoFactory.crear(
            actual,
            detener_codigo_fisico=self._settings.detener_codigo_fisico,
        )
        if actor.es_operador() and cmd_domain.es_protegido_para_operador():
            raise ForbiddenError(
                "No puedes modificar comandos físicos base; solo tus presets temporizados.",
                error_code="COMANDO_BASE_SOLO_ADMIN",
            )
        if actor.es_operador() and duracion_ms == 0:
            raise ForbiddenError(
                "Los operadores no pueden convertir un preset en comando continuo base.",
                error_code="PRESET_REQUIERE_DURACION",
            )

        target_activo = actual.activo if activo is None else bool(activo)
        target_cf = actual.codigo_fisico if codigo_fisico is None else int(codigo_fisico)
        target_dur = actual.duracion_ms if duracion_ms is None else (duracion_ms if duracion_ms > 0 else None)
        cmd_domain.validar_actualizacion(
            activo=target_activo,
            codigo_fisico=target_cf,
            duracion_ms=target_dur,
        )

        updated = self._comando_repo.update(
            comando_id,
            nombre=nombre,
            codigo_fisico=codigo_fisico,
            descripcion=descripcion,
            duracion_ms=duracion_ms,
            update_duracion=(duracion_ms is not None),
            permitido_invitado=permitido_invitado,
            activo=activo,
        )
        if updated is None:
            raise NotFoundError(f"Comando #{comando_id} no encontrado.")

        await self._ws_manager.broadcast_catalog_updated(
            actual.vehiculo_id,
            self._enriquecer_catalogo(actual.vehiculo_id),
            motivo="COMANDO_ACTUALIZADO",
            detener_codigo=self._settings.detener_codigo_fisico,
        )
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="ACTUALIZAR_COMANDO",
                recurso_tipo="COMANDO",
                recurso_id=comando_id,
                resultado="EXITO",
                detalle={"activo": updated.activo, "permitido_invitado": updated.permitido_invitado},
            )
        return updated.to_dict()

    async def eliminar_comando(self, comando_id: int, actor: UsuarioEntity) -> Dict[str, str]:
        actual = self._comando_repo.find_by_id(comando_id)
        if actual is None:
            raise NotFoundError(f"Comando #{comando_id} no encontrado.")
        self._authz.assert_unit_read(actor, actual.vehiculo_id, accion="ELIMINAR_COMANDO")

        cmd_domain = ComandoFactory.crear(
            actual,
            detener_codigo_fisico=self._settings.detener_codigo_fisico,
        )
        if not cmd_domain.puede_eliminarse():
            raise ProtectedCommandError()
        if actor.es_operador() and cmd_domain.es_protegido_para_operador():
            raise ForbiddenError(
                "Solo puedes eliminar presets temporizados personalizados.",
                error_code="COMANDO_BASE_SOLO_ADMIN",
            )

        self._comando_repo.delete(comando_id)
        await self._ws_manager.broadcast_catalog_updated(
            actual.vehiculo_id,
            self._enriquecer_catalogo(actual.vehiculo_id),
            motivo="COMANDO_ELIMINADO",
            detener_codigo=self._settings.detener_codigo_fisico,
        )
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="ELIMINAR_COMANDO",
                recurso_tipo="COMANDO",
                recurso_id=comando_id,
                resultado="EXITO",
            )
        return {"mensaje": "Comando eliminado correctamente."}
