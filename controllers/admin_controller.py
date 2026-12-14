"""Controlador REST administrativo para dashboard de KPIs y auditoría paginada (ADMIN)."""

from typing import Optional

from fastapi import Header, Query

from controllers.base_controller import BaseController
from repositories.historial_repository import HistorialRepository
from repositories.invitado_repository import InvitadoRepository
from repositories.modelo_repository import ModeloRepository
from repositories.soporte_repository import SoporteRepository
from repositories.usuario_repository import UsuarioRepository
from repositories.vehiculo_repository import VehiculoRepository
from schemas.admin_schema import AdminDashboardResponseSchema, BitacoraPaginadaResponseSchema
from services.auth_service import AuthService
from services.bitacora_service import BitacoraService
from services.ws_manager_service import WSManagerService


class AdminController(BaseController):
    """Expone `/api/admin/dashboard` y `/api/admin/auditoria` exclusivamente para ADMIN."""

    def __init__(
        self,
        *,
        auth_service: AuthService,
        bitacora_service: BitacoraService,
        modelo_repository: ModeloRepository,
        vehiculo_repository: VehiculoRepository,
        usuario_repository: UsuarioRepository,
        historial_repository: HistorialRepository,
        invitado_repository: InvitadoRepository,
        soporte_repository: SoporteRepository,
        ws_manager: WSManagerService,
    ) -> None:
        super().__init__(prefix="/api/admin", tags=["Administración (ADMIN)"])
        self._auth: AuthService = auth_service
        self._bitacora: BitacoraService = bitacora_service
        self._modelo_repo: ModeloRepository = modelo_repository
        self._vehiculo_repo: VehiculoRepository = vehiculo_repository
        self._usuario_repo: UsuarioRepository = usuario_repository
        self._historial_repo: HistorialRepository = historial_repository
        self._invitado_repo: InvitadoRepository = invitado_repository
        self._soporte_repo: SoporteRepository = soporte_repository
        self._ws_manager: WSManagerService = ws_manager
        self.register_routes()

    def register_routes(self) -> None:
        self._router.add_api_route(
            "/dashboard",
            self.obtener_dashboard,
            methods=["GET"],
            response_model=AdminDashboardResponseSchema,
            summary="Métricas agregadas KPI de la plataforma y conexiones en vivo",
        )
        self._router.add_api_route(
            "/auditoria",
            self.listar_auditoria,
            methods=["GET"],
            response_model=BitacoraPaginadaResponseSchema,
            summary="Bitácora de auditoría paginada y filtrable",
        )

    def obtener_dashboard(
        self,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        recientes = self._bitacora.listar_paginado(limit=10, offset=0)
        return {
            "modelos": self._modelo_repo.count_kpi(),
            "vehiculos_por_estado": self._vehiculo_repo.count_by_estado(),
            "usuarios_por_rol": self._usuario_repo.count_by_role(),
            "reservas_invitado_activas": [r.to_dict() for r in self._invitado_repo.find_activas()],
            "pases_soporte_activos": [p.to_dict() for p in self._soporte_repo.find_activos()],
            "hardware_conectado_ids": self._ws_manager.connected_hardware_vehicle_ids,
            "comandos_registrados": self._historial_repo.count_all(),
            "ultimos_eventos": recientes["items"],
        }

    def listar_auditoria(
        self,
        fecha_desde: Optional[str] = Query(default=None),
        fecha_hasta: Optional[str] = Query(default=None),
        usuario_id: Optional[int] = Query(default=None, ge=1),
        rol_actor: Optional[str] = Query(default=None),
        accion: Optional[str] = Query(default=None),
        recurso_tipo: Optional[str] = Query(default=None),
        resultado: Optional[str] = Query(default=None),
        limit: int = Query(default=25, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        self.require_user(self._auth, authorization, allowed_roles=("ADMIN",))
        return self._bitacora.listar_paginado(
            fecha_desde=fecha_desde,
            fecha_hasta=fecha_hasta,
            usuario_id=usuario_id,
            rol_actor=rol_actor,
            accion=accion,
            recurso_tipo=recurso_tipo,
            resultado=resultado,
            limit=limit,
            offset=offset,
        )
