"""Servicio de catálogo público en exhibición y reservas temporales exclusivas de invitado."""

from datetime import datetime, timezone
import secrets
from typing import Any, Dict, List, Optional

from core.config import AppSettings
from core.exceptions import ConflictError, NotFoundError, ServiceUnavailableError
from core.security import SecurityManager
from domain.entities import UsuarioEntity
from repositories.comando_repository import ComandoRepository
from repositories.invitado_repository import InvitadoRepository
from repositories.modelo_repository import ModeloRepository
from repositories.usuario_repository import UsuarioRepository
from repositories.vehiculo_repository import VehiculoRepository
from services.base_service import BaseService
from services.bitacora_service import BitacoraService
from services.ws_manager_service import WSManagerService


class InvitadoService(BaseService):
    """Gestiona catálogo público, reservas exclusivas en EXHIBICION y cierre seguro con DETENER."""

    def __init__(
        self,
        *,
        vehiculo_repository: VehiculoRepository,
        modelo_repository: ModeloRepository,
        comando_repository: ComandoRepository,
        usuario_repository: UsuarioRepository,
        invitado_repository: InvitadoRepository,
        security_manager: SecurityManager,
        ws_manager: WSManagerService,
        settings: AppSettings,
        bitacora_service: Optional[BitacoraService] = None,
    ) -> None:
        self._vehiculo_repo: VehiculoRepository = vehiculo_repository
        self._modelo_repo: ModeloRepository = modelo_repository
        self._comando_repo: ComandoRepository = comando_repository
        self._usuario_repo: UsuarioRepository = usuario_repository
        self._invitado_repo: InvitadoRepository = invitado_repository
        self._security: SecurityManager = security_manager
        self._ws_manager: WSManagerService = ws_manager
        self._settings: AppSettings = settings
        self._bitacora: Optional[BitacoraService] = bitacora_service
        self._secuencia_service: Any = None

    @property
    def service_name(self) -> str:
        return "invitado_service"

    def bind_secuencia_service(self, secuencia_service: Any) -> None:
        self._secuencia_service = secuencia_service

    def listar_modelos_publicos(self) -> List[Dict[str, Any]]:
        modelos = self._modelo_repo.find_all(only_active=True)
        return [m.to_dict(include_capacidades=True) for m in modelos]

    def listar_exhibicion_publica(self) -> List[Dict[str, Any]]:
        self._invitado_repo.expirar_vencidas()
        unidades = self._vehiculo_repo.find_exhibicion_publica()
        items: List[Dict[str, Any]] = []
        for u in unidades:
            activa = self._invitado_repo.find_activa_por_vehiculo(u.id)
            items.append(
                {
                    "id": u.id,
                    "nombre": u.nombre,
                    "modelo_id": u.modelo_id,
                    "modelo": u.modelo_texto,
                    "clave_modelo": u.clave_modelo,
                    "url_ilustracion": u.url_ilustracion,
                    "descripcion": u.descripcion,
                    "estado_comercial": u.estado_comercial,
                    "disponible_ahora": activa is None,
                    "ocupado_hasta": activa.expira_en.isoformat() if activa else None,
                    "segundos_ocupacion": activa.segundos_restantes if activa else 0,
                    "hw_en_linea": self._ws_manager.is_hardware_connected(u.id),
                }
            )
        return items

    async def emitir_detener_seguridad(self, vehiculo_id: int, *, motivo: str = "SEGURIDAD") -> None:
        """Envía una trama directa de paro físico DETENER (12) a navegadores y hardware."""
        stop_code = self._settings.detener_codigo_fisico
        stop_cmd = self._comando_repo.find_base_by_vehiculo_and_fisico(vehiculo_id, stop_code)
        ts = datetime.now(timezone.utc).isoformat()
        await self._ws_manager.broadcast_event(
            vehiculo_id,
            {
                "evento": "COMANDO_EJECUTADO",
                "evento_id": 0,
                "vehiculo_id": int(vehiculo_id),
                "comando_id": stop_cmd.id if stop_cmd else 0,
                "codigo": stop_code,
                "codigo_logico": stop_cmd.codigo_logico if stop_cmd else stop_code,
                "codigo_fisico": stop_code,
                "nombre": stop_cmd.nombre if stop_cmd else "Detener",
                "categoria": "EMERGENCIA",
                "origen": "SISTEMA",
                "duracion_ms": None,
                "prioridad": 1,
                "es_emergencia": True,
                "motivo": motivo,
                "confirmacion_fisica": False,
                "timestamp": ts,
            },
        )

    def iniciar_reserva(
        self,
        *,
        vehiculo_id: int,
        duracion_seg: int,
        identificador_visitante: Optional[str],
    ) -> Dict[str, Any]:
        guest_account = self._usuario_repo.find_system_guest_account()
        if guest_account is None:
            raise ServiceUnavailableError(
                "No existe cuenta de sistema INVITADO activa configurada en la base de datos.",
                error_code="CUENTA_INVITADO_AUSENTE",
            )
        visitante = (
            identificador_visitante.strip()[:80]
            if identificador_visitante and identificador_visitante.strip()
            else f"visitante-{secrets.token_hex(4)}"
        )
        reserva = self._invitado_repo.create_exclusive(
            vehiculo_id=vehiculo_id,
            usuario_invitado_id=guest_account.id,
            identificador_visitante=visitante,
            duracion_seg=duracion_seg,
        )
        token, _, _ = self._security.create_access_token(
            usuario_id=guest_account.id,
            email=guest_account.email,
            rol="INVITADO",
            version_token=guest_account.version_token,
            expires_in_seconds=int(duracion_seg),
            extra_claims={
                "reserva_id": reserva.id,
                "vehiculo_id": reserva.vehiculo_id,
                "identificador_visitante": reserva.identificador_visitante,
            },
        )
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=guest_account.id,
                rol_actor="INVITADO",
                accion="INICIAR_RESERVA_INVITADO",
                recurso_tipo="RESERVA_INVITADO",
                recurso_id=reserva.id,
                resultado="EXITO",
                detalle={"vehiculo_id": vehiculo_id, "duracion_seg": duracion_seg},
            )
        guest_user = guest_account.with_guest_context(
            reserva_id=reserva.id,
            vehiculo_id=reserva.vehiculo_id,
            identificador_visitante=reserva.identificador_visitante,
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_in": int(duracion_seg),
            "reserva": reserva.to_dict(),
            "usuario": {**guest_user.to_public_dict(), "nombre": visitante},
        }

    def obtener_reserva_actual(self, usuario: UsuarioEntity) -> Dict[str, Any]:
        if usuario.reserva_id is None:
            raise NotFoundError("No hay reserva asociada al token actual.")
        reserva = self._invitado_repo.find_by_id(usuario.reserva_id)
        if reserva is None:
            raise NotFoundError("Reserva no encontrada.")
        return reserva.to_dict()

    async def cerrar_reserva_propia(
        self,
        usuario: UsuarioEntity,
        *,
        estado_final: str = "FINALIZADA",
        motivo: str = "CIERRE_INVITADO",
    ) -> Dict[str, str]:
        if usuario.reserva_id is None:
            raise NotFoundError("No existe reserva activa para cerrar.")
        reserva = self._invitado_repo.find_by_id(usuario.reserva_id)
        if reserva is None:
            raise NotFoundError("Reserva no encontrada.")

        self._invitado_repo.cerrar_reserva(reserva.id, estado_final)
        if self._secuencia_service:
            await self._secuencia_service.cancelar_si_activa(reserva.vehiculo_id)
        await self.emitir_detener_seguridad(reserva.vehiculo_id, motivo=motivo)
        await self._ws_manager.broadcast_event(
            reserva.vehiculo_id,
            {
                "evento": "RESERVA_INVITADO_ESTADO",
                "vehiculo_id": reserva.vehiculo_id,
                "reserva_id": reserva.id,
                "estado": estado_final,
                "motivo": motivo,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            include_hardware=False,
        )
        await self._ws_manager.close_matching_browsers(
            vehiculo_id=reserva.vehiculo_id,
            reserva_id=reserva.id,
            code=4401,
            reason="Sesión temporal de invitado finalizada",
        )
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=usuario.id,
                rol_actor="INVITADO",
                accion="CERRAR_RESERVA_INVITADO",
                recurso_tipo="RESERVA_INVITADO",
                recurso_id=reserva.id,
                resultado="EXITO",
                detalle={"estado": estado_final, "motivo": motivo},
            )
        return {"mensaje": "Reserva finalizada y paro DETENER emitido."}

    async def cancelar_reserva_admin(self, reserva_id: int, actor: UsuarioEntity) -> Dict[str, str]:
        reserva = self._invitado_repo.find_by_id(reserva_id)
        if reserva is None:
            raise NotFoundError(f"Reserva #{reserva_id} no encontrada.")
        if reserva.estado != "ACTIVA":
            raise ConflictError("La reserva ya no se encuentra activa.")

        self._invitado_repo.cerrar_reserva(reserva.id, "CANCELADA")
        if self._secuencia_service:
            await self._secuencia_service.cancelar_si_activa(reserva.vehiculo_id)
        await self.emitir_detener_seguridad(reserva.vehiculo_id, motivo="CANCELACION_ADMIN")
        await self._ws_manager.close_matching_browsers(
            vehiculo_id=reserva.vehiculo_id,
            reserva_id=reserva.id,
            code=4401,
            reason="Reserva cancelada por administración",
        )
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="CANCELAR_RESERVA_INVITADO",
                recurso_tipo="RESERVA_INVITADO",
                recurso_id=reserva.id,
                resultado="EXITO",
                detalle={"vehiculo_id": reserva.vehiculo_id},
            )
        return {"mensaje": "Reserva cancelada y unidad detenida."}

    async def cancelar_si_activa_por_vehiculo(
        self,
        vehiculo_id: int,
        *,
        actor: UsuarioEntity,
        motivo: str,
        emit_stop: bool = True,
    ) -> bool:
        activa = self._invitado_repo.find_activa_por_vehiculo(vehiculo_id)
        if activa is None:
            return False
        self._invitado_repo.cerrar_reserva(activa.id, "CANCELADA")
        if emit_stop:
            await self.emitir_detener_seguridad(vehiculo_id, motivo=motivo)
        await self._ws_manager.close_matching_browsers(
            vehiculo_id=vehiculo_id,
            reserva_id=activa.id,
            code=4403,
            reason=motivo,
        )
        return True
