"""Servicio administrativo de cuentas de usuario con rotación de version_token y cierre WS."""

from typing import Any, Dict, List, Optional

from core.exceptions import ConflictError, ForbiddenError, NotFoundError
from core.security import SecurityManager
from domain.entities import UsuarioEntity
from repositories.usuario_repository import UsuarioRepository
from services.base_service import BaseService
from services.bitacora_service import BitacoraService
from services.ws_manager_service import WSManagerService


class UsuarioService(BaseService):
    """Gestiona CRUD de cuentas para ADMIN protegiendo la cuenta de sistema INVITADO."""

    def __init__(
        self,
        usuario_repository: UsuarioRepository,
        security_manager: SecurityManager,
        ws_manager: WSManagerService,
        bitacora_service: Optional[BitacoraService] = None,
    ) -> None:
        self._repo: UsuarioRepository = usuario_repository
        self._security: SecurityManager = security_manager
        self._ws_manager: WSManagerService = ws_manager
        self._bitacora: Optional[BitacoraService] = bitacora_service

    @property
    def service_name(self) -> str:
        return "usuario_service"

    def listar_usuarios(self) -> List[Dict[str, Any]]:
        return [u.to_public_dict() for u in self._repo.find_all()]

    def obtener_usuario(self, usuario_id: int) -> Dict[str, Any]:
        usuario = self._repo.find_by_id(usuario_id)
        if usuario is None:
            raise NotFoundError(f"Usuario #{usuario_id} no encontrado.")
        return usuario.to_public_dict()

    def crear_usuario(
        self,
        *,
        nombre: str,
        email: str,
        password: str,
        rol: str,
        activo: bool,
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        if self._repo.find_by_email(email) is not None:
            raise ConflictError("Ya existe una cuenta registrada con ese correo.", error_code="EMAIL_DUPLICADO")
        created = self._repo.create(
            nombre=nombre,
            email=email,
            password_hash=self._security.hash_password(password),
            rol=rol.upper(),
            activo=activo,
        )
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="CREAR_USUARIO",
                recurso_tipo="USUARIO",
                recurso_id=created.id,
                resultado="EXITO",
                detalle={"email": created.email, "rol": created.rol},
            )
        return created.to_public_dict()

    async def actualizar_usuario(
        self,
        usuario_id: int,
        *,
        nombre: Optional[str],
        rol: Optional[str],
        activo: Optional[bool],
        password: Optional[str],
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        objetivo = self._repo.find_by_id(usuario_id)
        if objetivo is None:
            raise NotFoundError(f"Usuario #{usuario_id} no encontrado.")
        if objetivo.es_invitado():
            raise ForbiddenError(
                "La cuenta de sistema INVITADO está protegida contra edición.",
                error_code="CUENTA_INVITADO_PROTEGIDA",
            )
        if objetivo.id == actor.id and activo is False:
            raise ForbiddenError(
                "No puedes desactivar tu propia cuenta administrativa activa.",
                error_code="AUTO_DESACTIVACION_PROHIBIDA",
            )

        pwd_hash = self._security.hash_password(password) if password else None
        sensitive_change = (
            pwd_hash is not None
            or (rol is not None and rol.upper() != objetivo.rol)
            or (activo is False and objetivo.activo)
        )
        updated = self._repo.update(
            usuario_id,
            nombre=nombre,
            rol=rol,
            activo=activo,
            password_hash=pwd_hash,
            increment_token_version=sensitive_change,
        )
        if updated is None:
            raise NotFoundError(f"Usuario #{usuario_id} no encontrado.")

        if sensitive_change:
            await self._ws_manager.close_matching_browsers(
                usuario_id=usuario_id,
                code=4401,
                reason="Credenciales o permisos actualizados por administración",
            )
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="ACTUALIZAR_USUARIO",
                recurso_tipo="USUARIO",
                recurso_id=usuario_id,
                resultado="EXITO",
                detalle={"rol": updated.rol, "activo": updated.activo},
            )
        return updated.to_public_dict()

    async def desactivar_usuario(self, usuario_id: int, actor: UsuarioEntity) -> Dict[str, Any]:
        return await self.actualizar_usuario(
            usuario_id,
            nombre=None,
            rol=None,
            activo=False,
            password=None,
            actor=actor,
        )
