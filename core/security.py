"""Gestor de seguridad criptográfica: bcrypt, JWT ACCESS/REFRESH con jti y sanitización."""

from datetime import datetime, timedelta, timezone
import hmac
import secrets
from typing import Any, Dict, Optional
import uuid

import bcrypt
import jwt
from jwt import PyJWTError

from core.config import AppSettings
from core.exceptions import AuthError


class SecurityManager:
    """Encapsula hashing seguro, emisión/verificación de JWT y limpieza de detalles sensibles."""

    _SENSITIVE_KEYWORDS = (
        "password",
        "passwd",
        "secret",
        "token",
        "authorization",
        "api_key",
        "apikey",
        "credential",
        "hash",
    )

    def __init__(self, settings: AppSettings) -> None:
        self._settings: AppSettings = settings

    def hash_password(self, plain_password: str) -> str:
        """Genera un hash bcrypt salteado con factor de coste 12."""
        encoded = plain_password.encode("utf-8")[:72]
        return bcrypt.hashpw(encoded, bcrypt.gensalt(rounds=12)).decode("utf-8")

    def generate_random_password_hash(self) -> str:
        """Genera un hash aleatorio seguro para cuentas aprovisionadas por proveedores OAuth."""
        return self.hash_password(secrets.token_urlsafe(32))

    def verify_password(self, plain_password: str, password_hash: str) -> bool:
        """Verifica una contraseña en texto plano frente a su hash bcrypt almacenado."""
        if not plain_password or not password_hash:
            return False
        try:
            return bcrypt.checkpw(
                plain_password.encode("utf-8")[:72],
                password_hash.encode("utf-8"),
            )
        except ValueError:
            return False

    def create_access_token(
        self,
        *,
        usuario_id: int,
        email: str,
        rol: str,
        version_token: int = 1,
        expires_in_seconds: Optional[int] = None,
        extra_claims: Optional[Dict[str, Any]] = None,
    ) -> tuple[str, str, datetime]:
        """Emite un JWT ACCESS firmado y devuelve `(token, jti, expires_at)`."""
        now = datetime.now(timezone.utc)
        ttl_sec = (
            max(30, int(expires_in_seconds))
            if expires_in_seconds is not None
            else self._settings.jwt_access_expire_minutes * 60
        )
        expires_at = now + timedelta(seconds=ttl_sec)
        jti = str(uuid.uuid4())
        payload: Dict[str, Any] = {
            "sub": str(usuario_id),
            "email": email,
            "rol": rol.upper(),
            "typ": "ACCESS",
            "ver": int(version_token),
            "jti": jti,
            "iat": int(now.timestamp()),
            "exp": int(expires_at.timestamp()),
        }
        if extra_claims:
            payload.update(extra_claims)
        token = jwt.encode(
            payload,
            self._settings.jwt_secret,
            algorithm=self._settings.jwt_algorithm,
        )
        return token, jti, expires_at

    def create_refresh_token(
        self,
        *,
        usuario_id: int,
        email: str,
        rol: str,
        version_token: int = 1,
    ) -> tuple[str, str, datetime]:
        """Emite un JWT REFRESH firmado y devuelve `(token, jti, expires_at)`."""
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(days=self._settings.jwt_refresh_expire_days)
        jti = str(uuid.uuid4())
        payload: Dict[str, Any] = {
            "sub": str(usuario_id),
            "email": email,
            "rol": rol.upper(),
            "typ": "REFRESH",
            "ver": int(version_token),
            "jti": jti,
            "iat": int(now.timestamp()),
            "exp": int(expires_at.timestamp()),
        }
        token = jwt.encode(
            payload,
            self._settings.jwt_secret,
            algorithm=self._settings.jwt_algorithm,
        )
        return token, jti, expires_at

    def decode_token(
        self,
        token: str,
        expected_type: Optional[str] = "ACCESS",
    ) -> Dict[str, Any]:
        """Valida firma, vigencia y tipo esperado de un JWT Bearer."""
        if not token or not token.strip():
            raise AuthError("Token JWT ausente o vacío.", error_code="TOKEN_REQUERIDO")
        try:
            payload = jwt.decode(
                token.strip(),
                self._settings.jwt_secret,
                algorithms=[self._settings.jwt_algorithm],
            )
        except PyJWTError as exc:
            raise AuthError(
                "Token JWT inválido o expirado.",
                error_code="TOKEN_INVALIDO",
            ) from exc

        token_type = str(payload.get("typ", "ACCESS")).upper()
        if expected_type and token_type != expected_type.upper():
            raise AuthError(
                f"Tipo de token inválido (se esperaba {expected_type}).",
                error_code="TIPO_TOKEN_INVALIDO",
            )
        return payload

    def verify_hardware_token(self, candidate: Optional[str]) -> bool:
        """Compara en tiempo constante el token compartido del dispositivo físico."""
        if not candidate or not self._settings.hardware_ws_token:
            return False
        return hmac.compare_digest(
            candidate.strip().encode("utf-8"),
            self._settings.hardware_ws_token.encode("utf-8"),
        )

    @classmethod
    def sanitize_audit_detail(cls, data: Any) -> Any:
        """Elimina o redacta claves sensibles antes de persistir JSON en bitacora_auditoria."""
        if isinstance(data, dict):
            clean: Dict[str, Any] = {}
            for key, value in data.items():
                key_lower = str(key).lower()
                if any(word in key_lower for word in cls._SENSITIVE_KEYWORDS):
                    clean[str(key)] = "[REDACTED]"
                else:
                    clean[str(key)] = cls.sanitize_audit_detail(value)
            return clean
        if isinstance(data, list):
            return [cls.sanitize_audit_detail(item) for item in data]
        return data
