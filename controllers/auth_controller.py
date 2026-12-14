"""Controlador REST de autenticación JWT, registro, Google Sign-In, refresh y logout."""

from typing import Optional

from fastapi import Body, Header, Request

from controllers.base_controller import BaseController
from core.config import AppSettings
from core.exceptions import RateLimitExceededError
from core.rate_limiter import RateLimiter
from schemas.auth_schema import (
    AuthProvidersResponseSchema,
    GoogleLoginRequestSchema,
    LoginRequestSchema,
    LogoutRequestSchema,
    PerfilActualResponseSchema,
    RefreshRequestSchema,
    RefreshResponseSchema,
    RegisterRequestSchema,
    TokenResponseSchema,
)
from services.auth_service import AuthService


class AuthController(BaseController):
    """Expone `/api/auth/*` con rate limiting en login/registro y revocación persistente."""

    def __init__(
        self,
        auth_service: AuthService,
        settings: AppSettings,
        rate_limiter: RateLimiter,
    ) -> None:
        super().__init__(prefix="/api/auth", tags=["Autenticación"])
        self._auth: AuthService = auth_service
        self._settings: AppSettings = settings
        self._rate_limiter: RateLimiter = rate_limiter
        self.register_routes()

    def register_routes(self) -> None:
        self._router.add_api_route(
            "/providers",
            self.get_providers,
            methods=["GET"],
            response_model=AuthProvidersResponseSchema,
            summary="Proveedores de autenticación habilitados",
        )
        self._router.add_api_route(
            "/login",
            self.login,
            methods=["POST"],
            response_model=TokenResponseSchema,
            summary="Inicio de sesión con correo y contraseña",
        )
        self._router.add_api_route(
            "/register",
            self.register,
            methods=["POST"],
            status_code=201,
            response_model=TokenResponseSchema,
            summary="Registro público de cuenta OPERADOR",
        )
        self._router.add_api_route(
            "/google",
            self.login_google,
            methods=["POST"],
            response_model=TokenResponseSchema,
            summary="Inicio de sesión con Google Identity Services (si está habilitado)",
        )
        self._router.add_api_route(
            "/refresh",
            self.refresh,
            methods=["POST"],
            response_model=RefreshResponseSchema,
            summary="Renovación de access_token mediante refresh_token",
        )
        self._router.add_api_route(
            "/logout",
            self.logout,
            methods=["POST"],
            summary="Cierre de sesión y revocación de tokens JWT",
        )
        self._router.add_api_route(
            "/me",
            self.me,
            methods=["GET"],
            response_model=PerfilActualResponseSchema,
            summary="Perfil autenticado actual",
        )

    def _check_rate(self, prefix: str, request: Request, limit: int) -> None:
        client_ip = request.client.host if request.client else "127.0.0.1"
        ok, retry_after = self._rate_limiter.check_and_record(f"{prefix}:{client_ip}", limit=limit)
        if not ok:
            raise RateLimitExceededError(
                "Demasiados intentos en poco tiempo. Espera unos segundos.",
                retry_after=retry_after,
            )

    def get_providers(self) -> dict:
        return self._auth.get_providers_info()

    def login(self, payload: LoginRequestSchema, request: Request) -> dict:
        self._check_rate("login", request, self._settings.rate_limit_login_per_min)
        return self._auth.login(payload.email, payload.password)

    def register(self, payload: RegisterRequestSchema, request: Request) -> dict:
        self._check_rate("register", request, self._settings.rate_limit_register_per_min)
        return self._auth.register(payload.nombre, payload.email, payload.password)

    async def login_google(self, payload: GoogleLoginRequestSchema, request: Request) -> dict:
        self._check_rate("google", request, self._settings.rate_limit_register_per_min)
        return await self._auth.login_google(payload.credential)

    def refresh(self, payload: RefreshRequestSchema) -> dict:
        return self._auth.refresh_access_token(payload.refresh_token)

    def logout(
        self,
        payload: Optional[LogoutRequestSchema] = Body(default=None),
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        token = self.extract_bearer_token(authorization)
        return self._auth.logout(token, payload.refresh_token if payload else None)

    def me(
        self,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization)
        return self._auth.get_current_profile(usuario)
