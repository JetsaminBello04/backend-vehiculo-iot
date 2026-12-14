"""Clase abstracta base para la capa de persistencia sobre Amazon RDS MySQL 8."""

from abc import ABC, abstractmethod
from typing import Any, List, Optional

from mysql.connector import Error as MySQLError

from core.database import DatabaseManager
from core.exceptions import ConflictError, ValidationDomainError


class BaseRepository(ABC):
    """Define la interfaz común y traducción segura de errores SQL para repositorios."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self._db: DatabaseManager = db_manager

    @property
    @abstractmethod
    def table_name(self) -> str:
        """Nombre de la tabla principal encapsulada por el repositorio."""

    @abstractmethod
    def find_by_id(self, entity_id: int) -> Optional[Any]:
        """Recupera una entidad por su identificador primario."""

    @abstractmethod
    def find_all(self) -> List[Any]:
        """Recupera el listado completo de entidades."""

    @staticmethod
    def translate_sql_error(exc: Exception) -> Exception:
        """Traduce códigos de error MySQL (1062 duplicado, 1451 FK) a excepciones de dominio."""
        if isinstance(exc, MySQLError):
            errno = getattr(exc, "errno", None)
            if errno == 1062:
                return ConflictError(
                    "Ya existe un registro con el mismo identificador único.",
                    error_code="DUPLICATE_ENTRY",
                )
            if errno == 1451:
                return ConflictError(
                    "No es posible eliminar el recurso porque está referenciado por otros registros.",
                    error_code="FOREIGN_KEY_CONFLICT",
                )
            if errno in {1264, 1452, 3819}:
                return ValidationDomainError(
                    "Los datos enviados violan una restricción de integridad de la base de datos.",
                    error_code="INTEGRITY_ERROR",
                )
            if errno == 1644:
                msg = getattr(exc, "msg", None) or str(exc)
                return ValidationDomainError(
                    str(msg),
                    error_code="STORED_PROCEDURE_RULE",
                )
        return exc
