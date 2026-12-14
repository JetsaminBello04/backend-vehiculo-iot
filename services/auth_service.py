"""Servicio de autenticación JWT (ACCESS/REFRESH), registro, Google OAuth y validación en vivo."""

from datetime import datetime, timezone
import re
from typing import Any, Dict, Optional

import httpx

from core.config import AppSettings
from core.exceptions import (
    AuthError,
    ConflictError,
    ExternalProviderError,
    ForbiddenError,
    ServiceUnavailableError,
    ValidationDomainError,
)
from core.security import SecurityManager
from domain.entities import UsuarioEntity
from repositories.invitado_repository import InvitadoRepository
from repositories.usuario_repository import UsuarioRepository
from services.base_service import BaseService
from services.bitacora_service import BitacoraService


class AuthService(BaseService):
    """Gestiona login, registro, Google Sign-In condicional, refresh, logout jti y perfil."""

    _EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

    def __init__(
        self,
        usuario_repository: UsuarioRepository,
        security_manager: SecurityManager,
        settings: AppSettings,
        invitado_repository: Optional[InvitadoRepository] = None,
        bitacora_service: Optional[BitacoraService] = None,
    ) -> None:
        self._usuario_repo: UsuarioRepository = usuario_repository
        self._security: SecurityManager = security_manager
        self._settings: AppSettings = settings
        self._invitado_repo: Optional[InvitadoRepository] = invitado_repository
        self._bitacora: Optional[BitacoraService] = bitacora_service

    @property
    def service_name(self) -> str:
        return "auth_service"

    def get_providers_info(self) -> Dict[str, Any]:
        return {
            "google_enabled": self._settings.google_enabled,
            "google_client_id": self._settings.google_client_id or None,
        }

    def _issue_session_payload(self, usuario: UsuarioEntity) -> Dict[str, Any]:
        ttl = 1800 if usuario.es_invitado() else self._settings.jwt_access_expire_minutes * 60
        access_token, _, _ = self._security.create_access_token(
            usuario_id=usuario.id,
            email=usuario.email,
            rol=usuario.rol,
            version_token=usuario.version_token,
            expires_in_seconds=ttl,
        )
        refresh_token: Optional[str] = None
        if not usuario.es_invitado():
            refresh_token, _, _ = self._security.create_refresh_token(
                usuario_id=usuario.id,
                email=usuario.email,
                rol=usuario.rol,
                version_token=usuario.version_token,
            )
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "expires_in": ttl,
            "usuario": usuario.to_public_dict(),
        }

    def login(self, email: str, password: str) -> Dict[str, Any]:
        usuario = self._usuario_repo.find_by_email(email)
        if usuario is None or not self._security.verify_password(password, usuario.password_hash):
            if self._bitacora:
                self._bitacora.registrar(
                    usuario_id=usuario.id if usuario else None,
                    rol_actor=usuario.rol if usuario else "SISTEMA",
                    accion="LOGIN",
                    recurso_tipo="AUTH",
                    resultado="DENEGADO",
                    detalle={"email": email.strip().lower(), "motivo": "credenciales_invalidas"},
                )
            raise AuthError("Credenciales inválidas.", error_code="CREDENCIALES_INVALIDAS")

        if not usuario.activo:
            if self._bitacora:
                self._bitacora.registrar(
                    usuario_id=usuario.id,
                    rol_actor=usuario.rol,
                    accion="LOGIN",
                    recurso_tipo="AUTH",
                    resultado="DENEGADO",
                    detalle={"motivo": "cuenta_inactiva"},
                )
            raise ForbiddenError("Tu cuenta se encuentra desactivada.", error_code="CUENTA_INACTIVA")

        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=usuario.id,
                rol_actor=usuario.rol,
                accion="LOGIN",
                recurso_tipo="AUTH",
                recurso_id=usuario.id,
                resultado="EXITO",
            )
        return self._issue_session_payload(usuario)

    def register(self, nombre: str, email: str, password: str) -> Dict[str, Any]:
        cleaned_email = email.strip().lower()
        if not self._EMAIL_RE.match(cleaned_email):
            raise ValidationDomainError("Formato de correo electrónico inválido.", status_code=422)
        if self._usuario_repo.find_by_email(cleaned_email) is not None:
            raise ConflictError("El correo electrónico ya está registrado.", error_code="EMAIL_DUPLICADO")

        pwd_hash = self._security.hash_password(password)
        nuevo = self._usuario_repo.create(
            nombre=nombre.strip(),
            email=cleaned_email,
            password_hash=pwd_hash,
            rol="OPERADOR",
            activo=True,
        )
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=nuevo.id,
                rol_actor=nuevo.rol,
                accion="REGISTRO",
                recurso_tipo="AUTH",
                recurso_id=nuevo.id,
                resultado="EXITO",
            )
        return self._issue_session_payload(nuevo)

    async def login_google(self, credential: str) -> Dict[str, Any]:
        """Valida ID Token de Google Identity Services si GOOGLE_CLIENT_ID está configurado."""
        if not self._settings.google_enabled:
            raise ServiceUnavailableError(
                "El inicio de sesión con Google no está habilitado en este servidor.",
                error_code="GOOGLE_AUTH_DISABLED",
            )
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(
                    "https://oauth2.googleapis.com/tokeninfo",
                    params={"id_token": credential.strip()},
                )
        except httpx.HTTPError as exc:
            raise ExternalProviderError(
                "No fue posible verificar el token de Google.",
                status_code=502,
                error_code="GOOGLE_VERIFY_FAILED",
            ) from exc

        if resp.status_code != 200:
            raise AuthError("Token de Google inválido o expirado.", error_code="GOOGLE_TOKEN_INVALIDO")
        info = resp.json()
        if str(info.get("aud", "")) != self._settings.google_client_id:
            raise AuthError("Audiencia de Google no coincide con la aplicación.", error_code="GOOGLE_AUD_INVALIDA")
        if str(info.get("email_verified", "")).lower() != "true":
            raise AuthError("La cuenta de Google no tiene correo verificado.", error_code="GOOGLE_EMAIL_NO_VERIFICADO")

        email = str(info.get("email") or "").strip().lower()
        nombre = str(info.get("name") or email.split("@")[0]).strip()[:120]
        usuario = self._usuario_repo.find_by_email(email)
        accion = "LOGIN_GOOGLE"
        if usuario is None:
            usuario = self._usuario_repo.create(
                nombre=nombre,
                email=email,
                password_hash=self._security.generate_random_password_hash(),
                rol="OPERADOR",
                activo=True,
            )
            accion = "REGISTRO_GOOGLE"
        elif not usuario.activo:
            raise ForbiddenError("Tu cuenta se encuentra desactivada.", error_code="CUENTA_INACTIVA")

        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=usuario.id,
                rol_actor=usuario.rol,
                accion=accion,
                recurso_tipo="AUTH",
                recurso_id=usuario.id,
                resultado="EXITO",
            )
        return self._issue_session_payload(usuario)

    def refresh_access_token(self, refresh_token: str) -> Dict[str, Any]:
        payload = self._security.decode_token(refresh_token, expected_type="REFRESH")
        jti = str(payload.get("jti") or "")
        if jti and self._usuario_repo.is_token_revoked(jti):
            raise AuthError("El refresh token fue revocado.", error_code="TOKEN_REVOCADO")

        user_id = int(payload["sub"])
        usuario = self._usuario_repo.find_by_id(user_id)
        if usuario is None or not usuario.activo:
            raise AuthError("Cuenta inactiva o inexistente.", error_code="CUENTA_INACTIVA")
        if usuario.es_invitado():
            raise ForbiddenError("Los invitados no pueden renovar tokens.", error_code="REFRESH_INVITADO_PROHIBIDO")
        if int(payload.get("ver", 1)) != usuario.version_token:
            raise AuthError("Sesión invalidada por actualización de seguridad.", error_code="VERSION_TOKEN_INVALIDA")

        ttl = self._settings.jwt_access_expire_minutes * 60
        new_access, _, _ = self._security.create_access_token(
            usuario_id=usuario.id,
            email=usuario.email,
            rol=usuario.rol,
            version_token=usuario.version_token,
            expires_in_seconds=ttl,
        )
        return {"access_token": new_access, "token_type": "bearer", "expires_in": ttl}

    def logout(self, access_token: str, refresh_token: Optional[str] = None) -> Dict[str, str]:
        payload = self._security.decode_token(access_token, expected_type="ACCESS")
        user_id = int(payload["sub"])
        jti = str(payload.get("jti") or "")
        exp_ts = int(payload.get("exp") or int(datetime.now(timezone.utc).timestamp()) + 3600)
        if jti:
            self._usuario_repo.revoke_token(
                jti=jti,
                usuario_id=user_id,
                tipo_token="ACCESS",
                expira_en=datetime.fromtimestamp(exp_ts, tz=timezone.utc),
                motivo="LOGOUT",
            )
        if refresh_token:
            try:
                ref_payload = self._security.decode_token(refresh_token, expected_type="REFRESH")
                if int(ref_payload["sub"]) == user_id and ref_payload.get("jti"):
                    ref_exp = int(ref_payload.get("exp") or exp_ts)
                    self._usuario_repo.revoke_token(
                        jti=str(ref_payload["jti"]),
                        usuario_id=user_id,
                        tipo_token="REFRESH",
                        expira_en=datetime.fromtimestamp(ref_exp, tz=timezone.utc),
                        motivo="LOGOUT",
                    )
            except AuthError:
                pass
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=user_id,
                rol_actor=str(payload.get("rol", "OPERADOR")),
                accion="LOGOUT",
                recurso_tipo="AUTH",
                recurso_id=user_id,
                resultado="EXITO",
            )
        return {"mensaje": "Sesión cerrada y tokens revocados correctamente."}

    def authenticate_access_token(self, token: str) -> UsuarioEntity:
        """Valida JWT ACCESS en caliente contra cuenta activa, version_token, revocaciones y reserva."""
        payload = self._security.decode_token(token, expected_type="ACCESS")
        jti = str(payload.get("jti") or "")
        if jti and self._usuario_repo.is_token_revoked(jti):
            raise AuthError("Token revocado. Inicia sesión nuevamente.", error_code="TOKEN_REVOCADO")

        user_id = int(payload["sub"])
        usuario = self._usuario_repo.find_by_id(user_id)
        if usuario is None or not usuario.activo:
            raise AuthError("Cuenta inactiva o inexistente.", error_code="CUENTA_INACTIVA")
        if int(payload.get("ver", 1)) != usuario.version_token:
            raise AuthError("Sesión invalidada por cambio de credenciales.", error_code="VERSION_TOKEN_INVALIDA")

        if usuario.es_invitado() and payload.get("reserva_id") is not None:
            reserva_id = int(payload["reserva_id"])
            vehiculo_id = int(payload.get("vehiculo_id") or 0)
            visitante = str(payload.get("identificador_visitante") or "Visitante")
            if self._invitado_repo is not None:
                reserva = self._invitado_repo.find_by_id(reserva_id)
                if reserva is None or not reserva.esta_vigente():
                    raise AuthError(
                        "Tu sesión temporal de exhibición ha expirado o fue cerrada.",
                        error_code="RESERVA_INVITADO_EXPIRADA",
                    )
            return usuario.with_guest_context(
                reserva_id=reserva_id,
                vehiculo_id=vehiculo_id,
                identificador_visitante=visitante,
            )
        return usuario

    def get_current_profile(self, usuario: UsuarioEntity) -> Dict[str, Any]:
        profile = usuario.to_public_dict()
        if usuario.es_invitado() and usuario.reserva_id is not None and self._invitado_repo is not None:
            reserva = self._invitado_repo.find_by_id(usuario.reserva_id)
            profile["reserva_invitado"] = reserva.to_dict() if reserva else None
        else:
            profile["reserva_invitado"] = None
        return profile
