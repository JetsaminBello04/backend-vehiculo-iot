"""Clase abstracta base para controladores HTTP y WebSocket de FastAPI."""

from abc import ABC, abstractmethod
from typing import List, Optional, Tuple

from fastapi import APIRouter

from core.exceptions import AuthError, ForbiddenError
from domain.entities import UsuarioEntity


class BaseController(ABC):
    """Encapsula APIRouter y utilidades comunes de extracción/autorización Bearer JWT."""

    def __init__(self, prefix: str = "", tags: Optional[List[str]] = None) -> None:
        self._router: APIRouter = APIRouter(prefix=prefix, tags=tags or [])

    @property
    def router(self) -> APIRouter:
        return self._router

    @abstractmethod
    def register_routes(self) -> None:
        """Registra las rutas HTTP o WebSocket del controlador."""

    @staticmethod
    def extract_bearer_token(authorization: Optional[str]) -> str:
        """Extrae el token JWT del encabezado `Authorization: Bearer <token>`."""
        if not authorization or not authorization.strip():
            raise AuthError("Se requiere encabezado Authorization: Bearer <JWT>.", error_code="TOKEN_REQUERIDO")
        parts = authorization.strip().split(" ", 1)
        if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
            raise AuthError("Formato de encabezado Authorization inválido.", error_code="FORMATO_AUTH_INVALIDO")
        return parts[1].strip()

    @classmethod
    def require_user(
        cls,
        auth_service: object,
        authorization: Optional[str],
        *,
        allowed_roles: Optional[Tuple[str, ...]] = None,
    ) -> UsuarioEntity:
        """Autentica el JWT en vivo y opcionalmente valida que el rol pertenezca a allowed_roles."""
        token = cls.extract_bearer_token(authorization)
        usuario: UsuarioEntity = getattr(auth_service, "authenticate_access_token")(token)
        if allowed_roles is not None:
            normalized = {r.upper() for r in allowed_roles}
            if usuario.rol.upper() not in normalized:
                raise ForbiddenError(
                    f"Esta operación requiere uno de los roles: {', '.join(sorted(normalized))}.",
                    error_code="ROL_INSUFICIENTE",
                )
        return usuario
