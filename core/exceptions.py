"""Jerarquía orientada a objetos de excepciones de dominio con código X-Error-Code."""

from typing import Any, Dict, Optional


class AppBaseException(Exception):
    """Excepción base encapsulada para respuestas HTTP homogéneas de la plataforma."""

    def __init__(
        self,
        message: str,
        status_code: int = 400,
        error_code: str = "DOMAIN_ERROR",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self._message: str = message
        self._status_code: int = int(status_code)
        self._error_code: str = error_code
        self._details: Dict[str, Any] = dict(details) if details else {}

    @property
    def message(self) -> str:
        return self._message

    @property
    def status_code(self) -> int:
        return self._status_code

    @property
    def error_code(self) -> str:
        return self._error_code

    @property
    def details(self) -> Dict[str, Any]:
        return dict(self._details)

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "error": self._error_code,
            "code": self._error_code,
            "detail": self._message,
        }
        if self._details:
            payload["meta"] = dict(self._details)
        return payload


class NotFoundError(AppBaseException):
    """Recurso no encontrado (HTTP 404)."""

    def __init__(self, message: str, error_code: str = "NOT_FOUND") -> None:
        super().__init__(message=message, status_code=404, error_code=error_code)


class AuthError(AppBaseException):
    """Error de autenticación o credenciales inválidas (HTTP 401)."""

    def __init__(self, message: str, error_code: str = "AUTH_ERROR") -> None:
        super().__init__(message=message, status_code=401, error_code=error_code)


class ForbiddenError(AppBaseException):
    """Operación no autorizada por RBAC o BOLA (HTTP 403)."""

    def __init__(
        self,
        message: str,
        error_code: str = "FORBIDDEN",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message,
            status_code=403,
            error_code=error_code,
            details=details,
        )


class ConflictError(AppBaseException):
    """Conflicto de unicidad o concurrencia operativa (HTTP 409)."""

    def __init__(
        self,
        message: str,
        error_code: str = "CONFLICT",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message,
            status_code=409,
            error_code=error_code,
            details=details,
        )


class ValidationDomainError(AppBaseException):
    """Error de validación semántica de reglas de negocio (HTTP 400/422)."""

    def __init__(
        self,
        message: str,
        status_code: int = 400,
        error_code: str = "VALIDATION_ERROR",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message,
            status_code=status_code,
            error_code=error_code,
            details=details,
        )


class CommandInactiveError(AppBaseException):
    """Intento de ejecutar un comando o capacidad deshabilitada (HTTP 409)."""

    def __init__(
        self,
        message: str,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(
            message=message,
            status_code=409,
            error_code="COMANDO_INACTIVO",
            details=details,
        )


class ProtectedCommandError(AppBaseException):
    """Intento de desactivar, modificar o eliminar DETENER (código físico 12) (HTTP 400)."""

    def __init__(
        self,
        message: str = "El comando de emergencia DETENER (12) está protegido y no puede desactivarse ni eliminarse.",
    ) -> None:
        super().__init__(
            message=message,
            status_code=400,
            error_code="DETENER_PROTEGIDO",
        )


class RateLimitExceededError(AppBaseException):
    """Exceso de peticiones dentro de la ventana deslizante (HTTP 429)."""

    def __init__(self, message: str, retry_after: int = 10) -> None:
        super().__init__(
            message=message,
            status_code=429,
            error_code="RATE_LIMIT_EXCEEDED",
            details={"retry_after": max(1, int(retry_after))},
        )


class ServiceUnavailableError(AppBaseException):
    """Servicio externo o requisito de configuración no disponible (HTTP 503)."""

    def __init__(self, message: str, error_code: str = "SERVICE_UNAVAILABLE") -> None:
        super().__init__(message=message, status_code=503, error_code=error_code)


class ExternalProviderError(AppBaseException):
    """Error controlado al invocar un proveedor externo de IA o identidad."""

    def __init__(
        self,
        message: str,
        status_code: int = 502,
        error_code: str = "EXTERNAL_PROVIDER_ERROR",
    ) -> None:
        super().__init__(
            message=message,
            status_code=status_code,
            error_code=error_code,
        )
