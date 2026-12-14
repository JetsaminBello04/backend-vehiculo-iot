"""Servicio de catálogo comercial de modelos y capacidades físicas (protección DETENER 12)."""

from typing import Any, Dict, List, Optional

from core.config import AppSettings
from core.exceptions import NotFoundError, ProtectedCommandError
from domain.entities import UsuarioEntity
from repositories.comando_repository import ComandoRepository
from repositories.modelo_repository import ModeloRepository
from repositories.vehiculo_repository import VehiculoRepository
from services.base_service import BaseService
from services.bitacora_service import BitacoraService
from services.ws_manager_service import WSManagerService


class ModeloService(BaseService):
    """Administra modelos, capacidades físicas y propagación WSS a unidades asociadas."""

    def __init__(
        self,
        modelo_repository: ModeloRepository,
        vehiculo_repository: VehiculoRepository,
        comando_repository: ComandoRepository,
        ws_manager: WSManagerService,
        settings: AppSettings,
        bitacora_service: Optional[BitacoraService] = None,
    ) -> None:
        self._modelo_repo: ModeloRepository = modelo_repository
        self._vehiculo_repo: VehiculoRepository = vehiculo_repository
        self._comando_repo: ComandoRepository = comando_repository
        self._ws_manager: WSManagerService = ws_manager
        self._settings: AppSettings = settings
        self._bitacora: Optional[BitacoraService] = bitacora_service

    @property
    def service_name(self) -> str:
        return "modelo_service"

    def listar_modelos(self, *, only_active: bool = False, include_capacidades: bool = True) -> List[Dict[str, Any]]:
        modelos = self._modelo_repo.find_all(only_active=only_active)
        return [m.to_dict(include_capacidades=include_capacidades) for m in modelos]

    def obtener_modelo(self, modelo_id: int, *, only_active: bool = False) -> Dict[str, Any]:
        modelo = self._modelo_repo.find_by_id(modelo_id)
        if modelo is None or (only_active and not modelo.activo):
            raise NotFoundError(f"Modelo #{modelo_id} no encontrado.")
        return modelo.to_dict(include_capacidades=True)

    def crear_modelo(
        self,
        *,
        clave_modelo: str,
        nombre_comercial: str,
        descripcion: str,
        url_ilustracion: Optional[str],
        especificaciones_json: Optional[Any],
        activo: bool,
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        created = self._modelo_repo.create(
            clave_modelo=clave_modelo,
            nombre_comercial=nombre_comercial,
            descripcion=descripcion,
            url_ilustracion=url_ilustracion,
            especificaciones_json=especificaciones_json,
            activo=activo,
        )
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="CREAR_MODELO",
                recurso_tipo="MODELO",
                recurso_id=created.id,
                resultado="EXITO",
                detalle={"clave_modelo": created.clave_modelo},
            )
        return created.to_dict(include_capacidades=True)

    def actualizar_modelo(
        self,
        modelo_id: int,
        *,
        clave_modelo: str,
        nombre_comercial: str,
        descripcion: str,
        url_ilustracion: Optional[str],
        especificaciones_json: Optional[Any],
        activo: bool,
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        updated = self._modelo_repo.update(
            modelo_id,
            clave_modelo=clave_modelo,
            nombre_comercial=nombre_comercial,
            descripcion=descripcion,
            url_ilustracion=url_ilustracion,
            especificaciones_json=especificaciones_json,
            activo=activo,
        )
        if updated is None:
            raise NotFoundError(f"Modelo #{modelo_id} no encontrado.")
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="ACTUALIZAR_MODELO",
                recurso_tipo="MODELO",
                recurso_id=modelo_id,
                resultado="EXITO",
                detalle={"activo": updated.activo},
            )
        return updated.to_dict(include_capacidades=True)

    def eliminar_modelo(self, modelo_id: int, actor: UsuarioEntity) -> Dict[str, Any]:
        ok, modo = self._modelo_repo.delete_hybrid(modelo_id)
        if not ok:
            raise NotFoundError(f"Modelo #{modelo_id} no encontrado.")
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="ELIMINAR_MODELO",
                recurso_tipo="MODELO",
                recurso_id=modelo_id,
                resultado="EXITO",
                detalle={"modo_baja": modo},
            )
        return {"mensaje": "Modelo procesado correctamente.", "modo_baja": modo}

    def listar_capacidades(self, modelo_id: int, *, only_active: bool = False) -> List[Dict[str, Any]]:
        modelo = self._modelo_repo.find_by_id(modelo_id)
        if modelo is None or (only_active and not modelo.activo):
            raise NotFoundError(f"Modelo #{modelo_id} no encontrado.")
        caps = self._modelo_repo.find_capacidades(modelo_id, only_active=only_active)
        return [c.to_dict() for c in caps]

    async def _notificar_unidades_del_modelo(self, modelo_id: int, motivo: str) -> None:
        unidades = self._vehiculo_repo.find_by_modelo(modelo_id)
        for u in unidades:
            cmds = [c.to_dict() for c in self._comando_repo.find_by_vehiculo(u.id)]
            await self._ws_manager.broadcast_catalog_updated(
                u.id,
                cmds,
                motivo=motivo,
                detener_codigo=self._settings.detener_codigo_fisico,
            )

    async def crear_capacidad(
        self,
        modelo_id: int,
        *,
        codigo_fisico: int,
        nombre_base: str,
        descripcion: str,
        categoria: str,
        admite_pulso: bool,
        habilitado_invitado_base: bool,
        activo: bool,
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        if self._modelo_repo.find_by_id(modelo_id) is None:
            raise NotFoundError(f"Modelo #{modelo_id} no encontrado.")
        created = self._modelo_repo.create_capacidad(
            modelo_id=modelo_id,
            codigo_fisico=codigo_fisico,
            nombre_base=nombre_base,
            descripcion=descripcion,
            categoria=categoria,
            admite_pulso=admite_pulso,
            habilitado_invitado_base=habilitado_invitado_base,
            activo=activo,
        )
        await self._notificar_unidades_del_modelo(modelo_id, "CAPACIDAD_CREADA")
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="CREAR_CAPACIDAD_MODELO",
                recurso_tipo="MODELO",
                recurso_id=modelo_id,
                resultado="EXITO",
                detalle={"codigo_fisico": codigo_fisico},
            )
        return created.to_dict()

    async def actualizar_capacidad(
        self,
        capacidad_id: int,
        *,
        codigo_fisico: int,
        nombre_base: str,
        descripcion: str,
        categoria: str,
        admite_pulso: bool,
        habilitado_invitado_base: bool,
        activo: bool,
        actor: UsuarioEntity,
    ) -> Dict[str, Any]:
        actual = self._modelo_repo.find_capacidad_by_id(capacidad_id)
        if actual is None:
            raise NotFoundError(f"Capacidad #{capacidad_id} no encontrada.")
        stop_code = self._settings.detener_codigo_fisico
        if actual.codigo_fisico == stop_code and (not activo or int(codigo_fisico) != stop_code):
            raise ProtectedCommandError(
                "La capacidad física DETENER (12) no puede desactivarse ni remapease."
            )
        updated = self._modelo_repo.update_capacidad(
            capacidad_id,
            codigo_fisico=codigo_fisico,
            nombre_base=nombre_base,
            descripcion=descripcion,
            categoria=categoria,
            admite_pulso=admite_pulso,
            habilitado_invitado_base=habilitado_invitado_base,
            activo=activo,
        )
        if updated is None:
            raise NotFoundError(f"Capacidad #{capacidad_id} no encontrada.")
        await self._notificar_unidades_del_modelo(actual.modelo_id, "CAPACIDAD_ACTUALIZADA")
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="ACTUALIZAR_CAPACIDAD_MODELO",
                recurso_tipo="MODELO",
                recurso_id=actual.modelo_id,
                resultado="EXITO",
                detalle={"capacidad_id": capacidad_id, "activo": activo},
            )
        return updated.to_dict()

    async def eliminar_capacidad(self, capacidad_id: int, actor: UsuarioEntity) -> Dict[str, str]:
        actual = self._modelo_repo.find_capacidad_by_id(capacidad_id)
        if actual is None:
            raise NotFoundError(f"Capacidad #{capacidad_id} no encontrada.")
        if actual.codigo_fisico == self._settings.detener_codigo_fisico:
            raise ProtectedCommandError("La capacidad física DETENER (12) no puede eliminarse.")
        self._modelo_repo.delete_capacidad(capacidad_id)
        await self._notificar_unidades_del_modelo(actual.modelo_id, "CAPACIDAD_ELIMINADA")
        if self._bitacora:
            self._bitacora.registrar(
                usuario_id=actor.id,
                rol_actor=actor.rol,
                accion="ELIMINAR_CAPACIDAD_MODELO",
                recurso_tipo="MODELO",
                recurso_id=actual.modelo_id,
                resultado="EXITO",
                detalle={"capacidad_id": capacidad_id},
            )
        return {"mensaje": "Capacidad eliminada correctamente."}
