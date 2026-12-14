"""Controlador WebSocket en tiempo real para navegadores/Gemelo 3D y hardware físico."""

from datetime import datetime, timezone
import json
from typing import Optional

from fastapi import Query, WebSocket, WebSocketDisconnect

from controllers.base_controller import BaseController
from core.exceptions import AppBaseException, AuthError
from core.security import SecurityManager
from services.auth_service import AuthService
from services.autorizacion_service import AutorizacionService
from services.invitado_service import InvitadoService
from services.secuencia_service import SecuenciaService
from services.vehiculo_service import VehiculoService
from services.ws_manager_service import WSManagerService


class WSController(BaseController):
    """Administra `/ws/vehiculos/{id}` (JWT + BOLA) y `/ws/dispositivos/{id}` (token hardware)."""

    def __init__(
        self,
        *,
        auth_service: AuthService,
        autorizacion_service: AutorizacionService,
        vehiculo_service: VehiculoService,
        invitado_service: InvitadoService,
        secuencia_service: SecuenciaService,
        ws_manager: WSManagerService,
        security_manager: SecurityManager,
    ) -> None:
        super().__init__(prefix="", tags=["WebSockets"])
        self._auth: AuthService = auth_service
        self._authz: AutorizacionService = autorizacion_service
        self._vehiculo_service: VehiculoService = vehiculo_service
        self._invitado_service: InvitadoService = invitado_service
        self._secuencia_service: SecuenciaService = secuencia_service
        self._ws_manager: WSManagerService = ws_manager
        self._security: SecurityManager = security_manager
        self.register_routes()

    def register_routes(self) -> None:
        self._router.add_api_websocket_route(
            "/ws/vehiculos/{vehiculo_id}",
            self.ws_navegador,
        )
        self._router.add_api_websocket_route(
            "/ws/dispositivos/{vehiculo_id}",
            self.ws_hardware,
        )

    @staticmethod
    def _is_ping_message(raw_msg: str) -> bool:
        cleaned = raw_msg.strip()
        if cleaned.upper() == "PING":
            return True
        if cleaned.startswith("{"):
            try:
                parsed = json.loads(cleaned)
                return isinstance(parsed, dict) and str(parsed.get("evento", "")).upper() == "PING"
            except ValueError:
                return False
        return False

    async def ws_navegador(
        self,
        websocket: WebSocket,
        vehiculo_id: int,
        token: Optional[str] = Query(default=None),
    ) -> None:
        raw_token = token
        if not raw_token:
            auth_header = websocket.headers.get("authorization", "")
            if auth_header.lower().startswith("bearer "):
                raw_token = auth_header[7:].strip()

        if not raw_token:
            await websocket.accept()
            await websocket.close(code=4401, reason="Token JWT requerido")
            return

        try:
            usuario = self._auth.authenticate_access_token(raw_token)
        except AuthError as exc:
            await websocket.accept()
            await websocket.close(code=4401, reason=exc.message[:120])
            return

        try:
            vehiculo = self._authz.assert_unit_operational(
                usuario, vehiculo_id, accion="CONECTAR_WSS", allow_guest=True
            )
        except AppBaseException as exc:
            close_code = 4404 if exc.status_code == 404 else 4403
            await websocket.accept()
            await websocket.close(code=close_code, reason=exc.message[:120])
            return

        client = await self._ws_manager.connect_browser(
            websocket,
            vehiculo_id=vehiculo_id,
            usuario_id=usuario.id,
            rol=usuario.rol,
            reserva_id=usuario.reserva_id,
            identificador_visitante=usuario.identificador_visitante,
        )

        try:
            hw_online = self._ws_manager.is_hardware_connected(vehiculo_id)
            initial_msg = {
                "evento": "ESTADO_INICIAL",
                "vehiculo_id": vehiculo.id,
                "nombre": vehiculo.nombre,
                "modelo": vehiculo.modelo_texto,
                "estado": vehiculo.estado_comercial,
                "hardware_conectado": hw_online,
                "secuencia_activa": self._secuencia_service.get_active_summary(vehiculo_id),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            await websocket.send_text(json.dumps(initial_msg, default=str, ensure_ascii=False))

            while True:
                raw_msg = await websocket.receive_text()
                if self._is_ping_message(raw_msg):
                    await websocket.send_text(
                        json.dumps(
                            {
                                "evento": "PONG",
                                "vehiculo_id": vehiculo_id,
                                "timestamp": datetime.now(timezone.utc).isoformat(),
                            },
                            ensure_ascii=False,
                        )
                    )
        except WebSocketDisconnect:
            pass
        finally:
            self._ws_manager.disconnect_browser(websocket, vehiculo_id)
            if (
                client.rol == "INVITADO"
                and client.reserva_id is not None
                and not self._ws_manager.has_other_guest_socket(vehiculo_id, client.reserva_id)
            ):
                try:
                    await self._invitado_service.cerrar_reserva_propia(
                        usuario,
                        estado_final="CANCELADA",
                        motivo="DESCONEXION_WSS",
                    )
                except Exception:
                    pass

    async def ws_hardware(
        self,
        websocket: WebSocket,
        vehiculo_id: int,
        token: Optional[str] = Query(default=None),
    ) -> None:
        candidate = token or websocket.headers.get("x-device-token")
        if not self._security.verify_hardware_token(candidate):
            await websocket.accept()
            await websocket.close(code=4401, reason="Token de hardware inválido")
            return

        if not self._vehiculo_service.verificar_unidad_para_hardware(vehiculo_id):
            await websocket.accept()
            await websocket.close(code=4404, reason="Unidad inexistente o inactiva")
            return

        await self._ws_manager.connect_hardware(websocket, vehiculo_id)
        try:
            self._vehiculo_service.set_hardware_online(vehiculo_id, True)
        except Exception:
            pass

        ts = datetime.now(timezone.utc).isoformat()
        await self._ws_manager.broadcast_event(
            vehiculo_id,
            {
                "evento": "HARDWARE_CONEXION",
                "vehiculo_id": vehiculo_id,
                "conectado": True,
                "timestamp": ts,
            },
            include_browsers=True,
            include_hardware=False,
        )
        await websocket.send_text(
            json.dumps(
                {
                    "evento": "HARDWARE_CONECTADO",
                    "vehiculo_id": vehiculo_id,
                    "timestamp": ts,
                },
                ensure_ascii=False,
            )
        )

        try:
            while True:
                raw_msg = await websocket.receive_text()
                if self._is_ping_message(raw_msg):
                    await websocket.send_text(
                        json.dumps(
                            {
                                "evento": "PONG",
                                "vehiculo_id": vehiculo_id,
                                "timestamp": datetime.now(timezone.utc).isoformat(),
                            },
                            ensure_ascii=False,
                        )
                    )
        except WebSocketDisconnect:
            pass
        finally:
            still_online = self._ws_manager.disconnect_hardware(websocket, vehiculo_id)
            if not still_online:
                try:
                    self._vehiculo_service.set_hardware_online(vehiculo_id, False)
                except Exception:
                    pass
                await self._ws_manager.broadcast_event(
                    vehiculo_id,
                    {
                        "evento": "HARDWARE_CONEXION",
                        "vehiculo_id": vehiculo_id,
                        "conectado": False,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                    include_browsers=True,
                    include_hardware=False,
                )
