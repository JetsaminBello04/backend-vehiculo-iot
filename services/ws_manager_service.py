"""Gestor encapsulado de canales WebSocket en tiempo real (navegadores vs hardware físico)."""

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import WebSocket

from services.base_service import BaseService


@dataclass
class BrowserSessionSocket:
    """Metadatos de una conexión WebSocket de operador, Gemelo 3D o invitado."""

    websocket: WebSocket
    vehiculo_id: int
    usuario_id: int
    rol: str
    reserva_id: Optional[int] = None
    identificador_visitante: Optional[str] = None


class WSManagerService(BaseService):
    """Separa canales de navegadores y hardware físico, soportando revocaciones selectivas."""

    def __init__(self) -> None:
        self._browser_connections: Dict[int, List[BrowserSessionSocket]] = {}
        self._hardware_connections: Dict[int, List[WebSocket]] = {}

    @property
    def service_name(self) -> str:
        return "ws_manager_service"

    @property
    def connected_hardware_vehicle_ids(self) -> List[int]:
        return [vid for vid, conns in self._hardware_connections.items() if conns]

    async def connect_browser(
        self,
        websocket: WebSocket,
        *,
        vehiculo_id: int,
        usuario_id: int,
        rol: str,
        reserva_id: Optional[int] = None,
        identificador_visitante: Optional[str] = None,
    ) -> BrowserSessionSocket:
        await websocket.accept()
        client = BrowserSessionSocket(
            websocket=websocket,
            vehiculo_id=int(vehiculo_id),
            usuario_id=int(usuario_id),
            rol=rol.upper(),
            reserva_id=reserva_id,
            identificador_visitante=identificador_visitante,
        )
        self._browser_connections.setdefault(int(vehiculo_id), []).append(client)
        return client

    def disconnect_browser(self, websocket: WebSocket, vehiculo_id: int) -> Optional[BrowserSessionSocket]:
        conns = self._browser_connections.get(int(vehiculo_id))
        if not conns:
            return None
        removed: Optional[BrowserSessionSocket] = None
        remaining: List[BrowserSessionSocket] = []
        for c in conns:
            if c.websocket is websocket and removed is None:
                removed = c
            else:
                remaining.append(c)
        if remaining:
            self._browser_connections[int(vehiculo_id)] = remaining
        else:
            self._browser_connections.pop(int(vehiculo_id), None)
        return removed

    def has_other_guest_socket(self, vehiculo_id: int, reserva_id: int) -> bool:
        return any(
            c.reserva_id == int(reserva_id)
            for c in self._browser_connections.get(int(vehiculo_id), [])
        )

    async def connect_hardware(self, websocket: WebSocket, vehiculo_id: int) -> None:
        await websocket.accept()
        self._hardware_connections.setdefault(int(vehiculo_id), []).append(websocket)

    def disconnect_hardware(self, websocket: WebSocket, vehiculo_id: int) -> bool:
        """Remueve un socket de hardware y retorna True si queda otro socket físico activo."""
        conns = self._hardware_connections.get(int(vehiculo_id))
        if not conns:
            return False
        remaining = [ws for ws in conns if ws is not websocket]
        if remaining:
            self._hardware_connections[int(vehiculo_id)] = remaining
            return True
        self._hardware_connections.pop(int(vehiculo_id), None)
        return False

    def is_hardware_connected(self, vehiculo_id: int) -> bool:
        return bool(self._hardware_connections.get(int(vehiculo_id)))

    def browser_count(self, vehiculo_id: int) -> int:
        return len(self._browser_connections.get(int(vehiculo_id), []))

    async def broadcast_event(
        self,
        vehiculo_id: int,
        payload: Dict[str, Any],
        *,
        include_browsers: bool = True,
        include_hardware: bool = True,
    ) -> Tuple[int, int]:
        """Difunde un evento JSON a navegadores y/o hardware; devuelve `(notificados_ws, notificados_hw)`."""
        serialized = json.dumps(payload, default=str, ensure_ascii=False)
        browser_sent = 0
        hw_sent = 0

        if include_browsers:
            dead_browsers: List[WebSocket] = []
            for client in list(self._browser_connections.get(int(vehiculo_id), [])):
                try:
                    await client.websocket.send_text(serialized)
                    browser_sent += 1
                except Exception:
                    dead_browsers.append(client.websocket)
            for ws in dead_browsers:
                self.disconnect_browser(ws, vehiculo_id)

        if include_hardware:
            dead_hw: List[WebSocket] = []
            for ws in list(self._hardware_connections.get(int(vehiculo_id), [])):
                try:
                    await ws.send_text(serialized)
                    hw_sent += 1
                except Exception:
                    dead_hw.append(ws)
            for ws in dead_hw:
                self.disconnect_hardware(ws, vehiculo_id)

        return browser_sent, hw_sent

    async def broadcast_catalog_updated(
        self,
        vehiculo_id: int,
        comandos: List[Dict[str, Any]],
        *,
        motivo: str = "",
        detener_codigo: int = 12,
    ) -> None:
        """Difunde el catálogo actualizado (filtrado para invitados conectados)."""
        conns = list(self._browser_connections.get(int(vehiculo_id), []))
        if not conns:
            return
        ts = datetime.now(timezone.utc).isoformat()
        full_msg = json.dumps(
            {
                "evento": "CATALOGO_ACTUALIZADO",
                "vehiculo_id": int(vehiculo_id),
                "comandos": comandos,
                "motivo": motivo,
                "timestamp": ts,
            },
            default=str,
            ensure_ascii=False,
        )
        guest_cmds = [
            c
            for c in comandos
            if bool(c.get("permitido_invitado")) or int(c.get("codigo_fisico") or 0) == detener_codigo
        ]
        guest_msg = json.dumps(
            {
                "evento": "CATALOGO_ACTUALIZADO",
                "vehiculo_id": int(vehiculo_id),
                "comandos": guest_cmds,
                "motivo": motivo,
                "timestamp": ts,
            },
            default=str,
            ensure_ascii=False,
        )
        dead: List[WebSocket] = []
        for client in conns:
            try:
                await client.websocket.send_text(guest_msg if client.rol == "INVITADO" else full_msg)
            except Exception:
                dead.append(client.websocket)
        for ws in dead:
            self.disconnect_browser(ws, vehiculo_id)

    async def broadcast_routines_updated(self, vehiculo_id: int, *, motivo: str = "") -> None:
        await self.broadcast_event(
            vehiculo_id,
            {
                "evento": "RUTINAS_ACTUALIZADAS",
                "vehiculo_id": int(vehiculo_id),
                "motivo": motivo,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            include_browsers=True,
            include_hardware=False,
        )

    async def close_matching_browsers(
        self,
        *,
        vehiculo_id: Optional[int] = None,
        usuario_id: Optional[int] = None,
        reserva_id: Optional[int] = None,
        roles: Optional[Set[str]] = None,
        exclude_user_id: Optional[int] = None,
        code: int = 4403,
        reason: str = "Acceso revocado",
    ) -> List[int]:
        """Desconecta en vivo navegadores que perdieron permisos y devuelve vehículos afectados."""
        target_vids = (
            [int(vehiculo_id)]
            if vehiculo_id is not None
            else list(self._browser_connections.keys())
        )
        affected: List[int] = []
        ts = datetime.now(timezone.utc).isoformat()
        for vid in target_vids:
            for client in list(self._browser_connections.get(vid, [])):
                if usuario_id is not None and client.usuario_id != int(usuario_id):
                    continue
                if reserva_id is not None and client.reserva_id != int(reserva_id):
                    continue
                if roles is not None and client.rol not in roles:
                    continue
                if exclude_user_id is not None and client.usuario_id == int(exclude_user_id):
                    continue
                self.disconnect_browser(client.websocket, vid)
                if vid not in affected:
                    affected.append(vid)
                try:
                    await client.websocket.send_text(
                        json.dumps(
                            {
                                "evento": "ACCESO_REVOCADO",
                                "code": int(code),
                                "motivo": reason,
                                "vehiculo_id": vid,
                                "timestamp": ts,
                            },
                            ensure_ascii=False,
                        )
                    )
                except Exception:
                    pass
                try:
                    await client.websocket.close(code=int(code), reason=reason[:120])
                except Exception:
                    pass
        return affected
