"""Punto de entrada principal de la aplicación FastAPI 100 % orientada a objetos."""

from typing import Optional

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from controllers.admin_controller import AdminController
from controllers.auth_controller import AuthController
from controllers.base_controller import BaseController
from controllers.comando_controller import ComandoController
from controllers.health_controller import HealthController
from controllers.invitado_controller import InvitadoController
from controllers.modelo_controller import ModeloController
from controllers.secuencia_controller import SecuenciaController
from controllers.soporte_controller import SoporteController
from controllers.usuario_controller import UsuarioController
from controllers.vehiculo_controller import VehiculoController
from controllers.voz_controller import VozController
from controllers.ws_controller import WSController
from core.config import AppSettings
from core.database import DatabaseManager
from core.exceptions import AppBaseException
from core.rate_limiter import RateLimiter
from core.security import SecurityManager
from domain.voice_providers import (
    AdaptadorGeminiVoz,
    AdaptadorGroqVoz,
    RegistroProveedoresVoz,
)
from repositories.bitacora_repository import BitacoraRepository
from repositories.comando_repository import ComandoRepository
from repositories.historial_repository import HistorialRepository
from repositories.invitado_repository import InvitadoRepository
from repositories.modelo_repository import ModeloRepository
from repositories.secuencia_repository import SecuenciaRepository
from repositories.soporte_repository import SoporteRepository
from repositories.usuario_repository import UsuarioRepository
from repositories.vehiculo_repository import VehiculoRepository
from services.auth_service import AuthService
from services.autorizacion_service import AutorizacionService
from services.bitacora_service import BitacoraService
from services.comando_service import ComandoService
from services.invitado_service import InvitadoService
from services.modelo_service import ModeloService
from services.secuencia_service import SecuenciaService
from services.soporte_service import SoporteService
from services.usuario_service import UsuarioService
from services.vehiculo_service import VehiculoService
from services.voz_ia_service import VozIAService
from services.ws_manager_service import WSManagerService


class IoTBackendApplication:
    """Ensambla FastAPI, CORS, manejadores globales con X-Error-Code y 12 controladores POO."""

    def __init__(
        self,
        *,
        settings: Optional[AppSettings] = None,
        db_manager: Optional[DatabaseManager] = None,
        usuario_repository: Optional[UsuarioRepository] = None,
        modelo_repository: Optional[ModeloRepository] = None,
        vehiculo_repository: Optional[VehiculoRepository] = None,
        comando_repository: Optional[ComandoRepository] = None,
        historial_repository: Optional[HistorialRepository] = None,
        secuencia_repository: Optional[SecuenciaRepository] = None,
        invitado_repository: Optional[InvitadoRepository] = None,
        soporte_repository: Optional[SoporteRepository] = None,
        bitacora_repository: Optional[BitacoraRepository] = None,
        registro_voz: Optional[RegistroProveedoresVoz] = None,
        ws_manager: Optional[WSManagerService] = None,
        rate_limiter: Optional[RateLimiter] = None,
    ) -> None:
        self._settings: AppSettings = settings or AppSettings()
        self._db_manager: DatabaseManager = db_manager or DatabaseManager(self._settings)
        self._security: SecurityManager = SecurityManager(self._settings)
        self._rate_limiter: RateLimiter = rate_limiter or RateLimiter()

        self._usuario_repo: UsuarioRepository = usuario_repository or UsuarioRepository(self._db_manager)
        self._modelo_repo: ModeloRepository = modelo_repository or ModeloRepository(self._db_manager)
        self._vehiculo_repo: VehiculoRepository = vehiculo_repository or VehiculoRepository(self._db_manager)
        self._comando_repo: ComandoRepository = comando_repository or ComandoRepository(self._db_manager)
        self._historial_repo: HistorialRepository = historial_repository or HistorialRepository(self._db_manager)
        self._secuencia_repo: SecuenciaRepository = secuencia_repository or SecuenciaRepository(self._db_manager)
        self._invitado_repo: InvitadoRepository = invitado_repository or InvitadoRepository(self._db_manager)
        self._soporte_repo: SoporteRepository = soporte_repository or SoporteRepository(self._db_manager)
        self._bitacora_repo: BitacoraRepository = bitacora_repository or BitacoraRepository(self._db_manager)

        self._ws_manager: WSManagerService = ws_manager or WSManagerService()
        self._bitacora_service: BitacoraService = BitacoraService(self._bitacora_repo)
        self._autorizacion_service: AutorizacionService = AutorizacionService(
            vehiculo_repository=self._vehiculo_repo,
            soporte_repository=self._soporte_repo,
            invitado_repository=self._invitado_repo,
            secuencia_repository=self._secuencia_repo,
            bitacora_service=self._bitacora_service,
        )
        self._auth_service: AuthService = AuthService(
            self._usuario_repo,
            self._security,
            self._settings,
            invitado_repository=self._invitado_repo,
            bitacora_service=self._bitacora_service,
        )
        self._usuario_service: UsuarioService = UsuarioService(
            self._usuario_repo,
            self._security,
            self._ws_manager,
            bitacora_service=self._bitacora_service,
        )
        self._modelo_service: ModeloService = ModeloService(
            self._modelo_repo,
            self._vehiculo_repo,
            self._comando_repo,
            self._ws_manager,
            self._settings,
            bitacora_service=self._bitacora_service,
        )
        self._vehiculo_service: VehiculoService = VehiculoService(
            vehiculo_repository=self._vehiculo_repo,
            modelo_repository=self._modelo_repo,
            comando_repository=self._comando_repo,
            historial_repository=self._historial_repo,
            usuario_repository=self._usuario_repo,
            invitado_repository=self._invitado_repo,
            autorizacion_service=self._autorizacion_service,
            ws_manager=self._ws_manager,
            settings=self._settings,
            bitacora_service=self._bitacora_service,
        )
        self._comando_service: ComandoService = ComandoService(
            vehiculo_repository=self._vehiculo_repo,
            modelo_repository=self._modelo_repo,
            comando_repository=self._comando_repo,
            historial_repository=self._historial_repo,
            autorizacion_service=self._autorizacion_service,
            ws_manager=self._ws_manager,
            settings=self._settings,
            rate_limiter=self._rate_limiter,
            bitacora_service=self._bitacora_service,
        )
        self._secuencia_service: SecuenciaService = SecuenciaService(
            vehiculo_repository=self._vehiculo_repo,
            comando_repository=self._comando_repo,
            secuencia_repository=self._secuencia_repo,
            autorizacion_service=self._autorizacion_service,
            ws_manager=self._ws_manager,
            settings=self._settings,
            bitacora_service=self._bitacora_service,
        )
        self._invitado_service: InvitadoService = InvitadoService(
            vehiculo_repository=self._vehiculo_repo,
            modelo_repository=self._modelo_repo,
            comando_repository=self._comando_repo,
            usuario_repository=self._usuario_repo,
            invitado_repository=self._invitado_repo,
            security_manager=self._security,
            ws_manager=self._ws_manager,
            settings=self._settings,
            bitacora_service=self._bitacora_service,
        )
        self._soporte_service: SoporteService = SoporteService(
            vehiculo_repository=self._vehiculo_repo,
            soporte_repository=self._soporte_repo,
            autorizacion_service=self._autorizacion_service,
            ws_manager=self._ws_manager,
            bitacora_service=self._bitacora_service,
        )

        # Vinculación de colaboradores sin ciclos de importación
        self._vehiculo_service.bind_collaborators(self._invitado_service, self._secuencia_service)
        self._comando_service.bind_collaborators(self._secuencia_service, self._invitado_service)
        self._secuencia_service.bind_collaborators(self._comando_service, self._invitado_service)
        self._invitado_service.bind_secuencia_service(self._secuencia_service)
        self._soporte_service.bind_collaborators(self._secuencia_service, self._invitado_service)

        self._registro_voz: RegistroProveedoresVoz = registro_voz or RegistroProveedoresVoz(
            {
                "gemini": AdaptadorGeminiVoz(
                    api_key=self._settings.gemini_api_key,
                    model=self._settings.gemini_model,
                ),
                "groq": AdaptadorGroqVoz(
                    api_key=self._settings.groq_api_key,
                    stt_model=self._settings.groq_stt_model,
                    chat_model=self._settings.groq_chat_model,
                ),
            }
        )
        self._voz_service: VozIAService = VozIAService(
            settings=self._settings,
            registro_proveedores=self._registro_voz,
            comando_service=self._comando_service,
            rate_limiter=self._rate_limiter,
        )

        self._app: FastAPI = FastAPI(
            title=self._settings.app_title,
            version=self._settings.app_version,
            description=(
                "Backend IoT 100 % POO desarrollado por Jetsamin Bello Gonzales · "
                "Amazon RDS MySQL 8, RBAC/BOLA, Exhibición, Soporte, Rutinas, Voz IA y WebSockets."
            ),
            docs_url="/docs",
            openapi_url="/openapi.json",
        )

        self._configure_cors()
        self._register_exception_handlers()
        self._register_controllers()

    @property
    def app(self) -> FastAPI:
        return self._app

    @property
    def settings(self) -> AppSettings:
        return self._settings

    @property
    def security(self) -> SecurityManager:
        return self._security

    @property
    def rate_limiter(self) -> RateLimiter:
        return self._rate_limiter

    def _configure_cors(self) -> None:
        self._app.add_middleware(
            CORSMiddleware,
            allow_origins=self._settings.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "Accept"],
        )

    def _register_exception_handlers(self) -> None:
        self._app.add_exception_handler(AppBaseException, self._handle_app_exception)
        self._app.add_exception_handler(Exception, self._handle_unexpected_exception)

    async def _handle_app_exception(
        self,
        _request: Request,
        exc: Exception,
    ) -> JSONResponse:
        if isinstance(exc, AppBaseException):
            headers = {"X-Error-Code": exc.error_code}
            if exc.status_code == 429 and "retry_after" in exc.details:
                headers["Retry-After"] = str(exc.details["retry_after"])
            return JSONResponse(
                status_code=exc.status_code,
                content=exc.to_dict(),
                headers=headers,
            )
        return JSONResponse(
            status_code=500,
            content={"error": "INTERNAL_ERROR", "detail": "Error interno del servidor."},
            headers={"X-Error-Code": "INTERNAL_ERROR"},
        )

    async def _handle_unexpected_exception(
        self,
        _request: Request,
        _exc: Exception,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={"error": "INTERNAL_ERROR", "detail": "Error interno inesperado."},
            headers={"X-Error-Code": "INTERNAL_ERROR"},
        )

    def _register_controllers(self) -> None:
        controllers: list[BaseController] = [
            HealthController(self._db_manager),
            AuthController(self._auth_service, self._settings, self._rate_limiter),
            UsuarioController(self._usuario_service, self._auth_service),
            ModeloController(self._modelo_service, self._auth_service),
            VehiculoController(self._vehiculo_service, self._auth_service),
            ComandoController(self._comando_service, self._auth_service),
            SecuenciaController(self._secuencia_service, self._auth_service),
            InvitadoController(self._invitado_service, self._auth_service, self._rate_limiter),
            SoporteController(self._soporte_service, self._auth_service),
            AdminController(
                auth_service=self._auth_service,
                bitacora_service=self._bitacora_service,
                modelo_repository=self._modelo_repo,
                vehiculo_repository=self._vehiculo_repo,
                usuario_repository=self._usuario_repo,
                historial_repository=self._historial_repo,
                invitado_repository=self._invitado_repo,
                soporte_repository=self._soporte_repo,
                ws_manager=self._ws_manager,
            ),
            VozController(self._voz_service, self._auth_service),
            WSController(
                auth_service=self._auth_service,
                autorizacion_service=self._autorizacion_service,
                vehiculo_service=self._vehiculo_service,
                invitado_service=self._invitado_service,
                secuencia_service=self._secuencia_service,
                ws_manager=self._ws_manager,
                security_manager=self._security,
            ),
        ]
        for controller in controllers:
            self._app.include_router(controller.router)


application = IoTBackendApplication()
app = application.app
