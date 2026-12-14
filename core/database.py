"""Gestor de conexiones Amazon RDS MySQL 8 mediante pool resiliente con TLS y salud sanitizada."""

from contextlib import contextmanager
import logging
from pathlib import Path
import time
from typing import Any, Dict, Iterator, List, Optional, Tuple

from mysql.connector import Error as MySQLError
from mysql.connector.pooling import MySQLConnectionPool

from core.config import AppSettings


class DatabaseManager:
    """Administra el pool hacia Amazon RDS MySQL 8 con TLS estricto, reconexión y transacciones."""

    _SANITIZED_HEALTH_ERROR = "Servicio de base de datos RDS no disponible temporalmente."

    def __init__(self, settings: AppSettings) -> None:
        self._settings: AppSettings = settings
        self._pool: Optional[MySQLConnectionPool] = None
        self._logger: logging.Logger = logging.getLogger(self.__class__.__name__)

    def _build_ssl_options(self) -> Dict[str, Any]:
        """Construye opciones TLS reales sin desactivar verificación de identidad ni certificado."""
        if not self._settings.db_ssl_required:
            return {"ssl_disabled": True}

        ssl_options: Dict[str, Any] = {
            "ssl_disabled": False,
            "ssl_verify_cert": True,
            "ssl_verify_identity": True,
        }
        if self._settings.db_ssl_ca:
            ca_path = Path(self._settings.db_ssl_ca)
            if not ca_path.is_file():
                raise FileNotFoundError(
                    f"Certificado CA de Amazon RDS no encontrado en: {ca_path}"
                )
            ssl_options["ssl_ca"] = str(ca_path)
        return ssl_options

    def build_connection_config(self) -> Dict[str, Any]:
        """Genera el diccionario de configuración del pool para Amazon RDS MySQL 8."""
        config: Dict[str, Any] = {
            "pool_name": "iot_rds_mysql_pool",
            "pool_size": self._settings.db_pool_size,
            "pool_reset_session": True,
            "host": self._settings.db_host,
            "port": self._settings.db_port,
            "user": self._settings.db_user,
            "password": self._settings.db_password,
            "database": self._settings.db_name,
            "charset": "utf8mb4",
            "collation": "utf8mb4_unicode_ci",
            "time_zone": "+00:00",
            "use_pure": True,
            "autocommit": False,
            "connection_timeout": self._settings.db_connect_timeout,
            "read_timeout": self._settings.db_read_timeout,
            "write_timeout": self._settings.db_write_timeout,
        }
        config.update(self._build_ssl_options())
        return config

    def _ensure_pool(self) -> MySQLConnectionPool:
        """Inicializa el pool de forma perezosa cuando se solicita la primera conexión."""
        if self._pool is None:
            self._pool = MySQLConnectionPool(**self.build_connection_config())
        return self._pool

    @staticmethod
    def _close_quietly(connection: Any) -> None:
        """Cierra o devuelve al pool una conexión sin propagar errores secundarios."""
        if connection is None:
            return
        try:
            connection.close()
        except Exception:
            pass

    @contextmanager
    def get_connection(self) -> Iterator[Any]:
        """Obtiene una conexión viva del pool (maneja sesiones caducadas de RDS) y la devuelve al cerrar."""
        pool = self._ensure_pool()
        connection = pool.get_connection()
        try:
            try:
                connection.ping(reconnect=True, attempts=2, delay=1)
            except MySQLError:
                self._close_quietly(connection)
                connection = pool.get_connection()
                connection.ping(reconnect=True, attempts=2, delay=1)
            yield connection
        finally:
            self._close_quietly(connection)

    @contextmanager
    def transaction(self) -> Iterator[Any]:
        """Contexto transaccional atómico con commit automático o rollback ante error."""
        with self.get_connection() as conn:
            try:
                yield conn
                conn.commit()
            except Exception:
                try:
                    conn.rollback()
                except Exception:
                    pass
                raise

    def fetch_one(
        self,
        query: str,
        params: Optional[Tuple[Any, ...]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Ejecuta una consulta SELECT y devuelve una única fila como diccionario."""
        with self.get_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            try:
                cursor.execute(query, params or ())
                row = cursor.fetchone()
                return dict(row) if row is not None else None
            finally:
                cursor.close()

    def fetch_all(
        self,
        query: str,
        params: Optional[Tuple[Any, ...]] = None,
    ) -> List[Dict[str, Any]]:
        """Ejecuta una consulta SELECT y devuelve todas las filas como diccionarios."""
        with self.get_connection() as conn:
            cursor = conn.cursor(dictionary=True)
            try:
                cursor.execute(query, params or ())
                rows = cursor.fetchall()
                return [dict(row) for row in rows]
            finally:
                cursor.close()

    def execute(
        self,
        query: str,
        params: Optional[Tuple[Any, ...]] = None,
    ) -> int:
        """Ejecuta INSERT/UPDATE/DELETE con commit y retorna lastrowid o rowcount."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(query, params or ())
                conn.commit()
                return int(cursor.lastrowid) if cursor.lastrowid else int(cursor.rowcount)
            except Exception:
                conn.rollback()
                raise
            finally:
                cursor.close()

    def call_procedure(
        self,
        proc_name: str,
        params: Optional[Tuple[Any, ...]] = None,
        *,
        commit: bool = False,
    ) -> List[Dict[str, Any]]:
        """Invoca un procedimiento almacenado mediante cursor.callproc() y stored_results()."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.callproc(proc_name, list(params or ()))
                rows: List[Dict[str, Any]] = []
                for result in cursor.stored_results():
                    columns = list(result.column_names)
                    for raw_row in result.fetchall():
                        rows.append(dict(zip(columns, raw_row)))
                if commit:
                    conn.commit()
                return rows
            except Exception:
                if commit:
                    try:
                        conn.rollback()
                    except Exception:
                        pass
                raise
            finally:
                cursor.close()

    def check_health(self) -> Dict[str, Any]:
        """Ejecuta SELECT 1 real contra Amazon RDS y devuelve diagnóstico sanitizado sin exponer trazas."""
        started = time.perf_counter()
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                try:
                    cursor.execute("SELECT 1")
                    cursor.fetchone()
                finally:
                    cursor.close()
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
            return {
                "status": "ok",
                "latency_ms": elapsed_ms,
                "database": "rds-mysql",
                "detail": None,
            }
        except (MySQLError, Exception) as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
            self._logger.error(
                "Fallo en check_health contra Amazon RDS MySQL (latencia=%.2f ms): %s",
                elapsed_ms,
                exc.__class__.__name__,
                exc_info=True,
            )
            return {
                "status": "error",
                "latency_ms": elapsed_ms,
                "database": "rds-mysql",
                "detail": self._SANITIZED_HEALTH_ERROR,
            }
