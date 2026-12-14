"""Servicio de bitácora de auditoría sanitizada contra fuga de secretos."""

import logging
from typing import Any, Dict, Optional

from core.security import SecurityManager
from repositories.bitacora_repository import BitacoraRepository
from services.base_service import BaseService


class BitacoraService(BaseService):
    """Registra eventos de seguridad y negocio redactando campos sensibles."""

    _VALID_ROLES = frozenset({"ADMIN", "OPERADOR", "INVITADO", "SISTEMA"})
    _VALID_RESULTS = frozenset({"EXITO", "DENEGADO", "ERROR"})

    def __init__(self, bitacora_repository: BitacoraRepository) -> None:
        self._repo: BitacoraRepository = bitacora_repository
        self._logger: logging.Logger = logging.getLogger(self.__class__.__name__)

    @property
    def service_name(self) -> str:
        return "bitacora_service"

    def registrar(
        self,
        *,
        usuario_id: Optional[int],
        rol_actor: str,
        accion: str,
        recurso_tipo: str,
        recurso_id: Optional[Any] = None,
        resultado: str = "EXITO",
        detalle: Optional[Dict[str, Any]] = None,
    ) -> None:
        rol = rol_actor.upper() if rol_actor.upper() in self._VALID_ROLES else "SISTEMA"
        res = resultado.upper() if resultado.upper() in self._VALID_RESULTS else "ERROR"
        clean_detail = (
            SecurityManager.sanitize_audit_detail(detalle) if detalle is not None else None
        )
        try:
            self._repo.create(
                usuario_id=usuario_id,
                rol_actor=rol,
                accion=accion,
                recurso_tipo=recurso_tipo,
                recurso_id=str(recurso_id) if recurso_id is not None else None,
                resultado=res,
                detalle_json=clean_detail,
            )
        except Exception as exc:
            self._logger.warning("No se pudo persistir auditoría (%s): %s", accion, exc)

    def listar_paginado(
        self,
        *,
        fecha_desde: Optional[str] = None,
        fecha_hasta: Optional[str] = None,
        usuario_id: Optional[int] = None,
        rol_actor: Optional[str] = None,
        accion: Optional[str] = None,
        recurso_tipo: Optional[str] = None,
        resultado: Optional[str] = None,
        limit: int = 25,
        offset: int = 0,
    ) -> Dict[str, Any]:
        total, items = self._repo.find_paginated(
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
        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": [e.to_dict() for e in items],
        }
