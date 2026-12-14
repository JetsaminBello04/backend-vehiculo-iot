"""Pruebas estáticas de schema.sql (Amazon RDS MySQL 8, FKs y 29 procedimientos INVOKER)."""

from contextlib import contextmanager
from pathlib import Path
import re
from typing import Any, Dict, Iterator, List, Tuple

from core.config import AppSettings
from core.database import DatabaseManager


class _FakeStoredResult:
    """Resultado simulado de `cursor.stored_results()` para probar `call_procedure`."""

    def __init__(self, columns: Tuple[str, ...], rows: List[Tuple[Any, ...]]) -> None:
        self.column_names: Tuple[str, ...] = columns
        self._rows: List[Tuple[Any, ...]] = rows

    def fetchall(self) -> List[Tuple[Any, ...]]:
        return list(self._rows)


class _FakeCursor:
    """Cursor simulado que registra invocaciones a `callproc()`."""

    def __init__(self) -> None:
        self.calls: List[Tuple[str, List[Any]]] = []
        self.closed: bool = False

    def callproc(self, proc_name: str, args: List[Any]) -> List[Any]:
        self.calls.append((proc_name, list(args)))
        return args

    def stored_results(self) -> List[_FakeStoredResult]:
        return [_FakeStoredResult(("id", "modo_baja"), [(7, "BAJA_LOGICA")])]

    def close(self) -> None:
        self.closed = True


class _FakeConnection:
    """Conexión simulada para verificar commit y cierre en `DatabaseManager.call_procedure`."""

    def __init__(self) -> None:
        self.cursor_obj: _FakeCursor = _FakeCursor()
        self.committed: bool = False
        self.rolled_back: bool = False

    def cursor(self) -> _FakeCursor:
        return self.cursor_obj

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True


class _StubDatabaseManager(DatabaseManager):
    """Subclase de prueba que inyecta `_FakeConnection` sin abrir red."""

    def __init__(self, settings: AppSettings, fake_conn: _FakeConnection) -> None:
        super().__init__(settings)
        self._fake_conn: _FakeConnection = fake_conn

    @contextmanager
    def get_connection(self) -> Iterator[_FakeConnection]:
        yield self._fake_conn


class TestSchemaRDSProcedures:
    """Valida compatibilidad estricta de `database/schema.sql` con Amazon RDS MySQL 8."""

    EXPECTED_PROCEDURES: Tuple[str, ...] = (
        "pa_listar_unidades",
        "pa_obtener_unidad",
        "pa_crear_unidad",
        "pa_actualizar_unidad",
        "pa_eliminar_unidad_hibrida",
        "pa_asignar_propietario_unidad",
        "pa_obtener_telemetria_unidad",
        "pa_actualizar_telemetria_unidad",
        "pa_listar_comandos_unidad",
        "pa_crear_comando_base",
        "pa_crear_comando_validado",
        "pa_actualizar_comando_base",
        "pa_actualizar_comando_validado",
        "pa_eliminar_comando_unidad",
        "pa_registrar_historial_comando",
        "pa_listar_historial_unidad",
        "pa_listar_rutinas_unidad",
        "pa_crear_rutina",
        "pa_actualizar_rutina",
        "pa_eliminar_rutina",
        "pa_listar_pasos_rutina",
        "pa_agregar_paso_rutina",
        "pa_actualizar_paso_rutina",
        "pa_eliminar_paso_rutina",
        "pa_iniciar_reserva_invitado",
        "pa_cerrar_reserva_invitado",
        "pa_otorgar_pase_soporte",
        "pa_revocar_pase_soporte",
        "pa_registrar_bitacora",
    )

    @staticmethod
    def _read_schema() -> str:
        schema_path = Path(__file__).resolve().parent.parent / "database" / "schema.sql"
        return schema_path.read_text(encoding="utf-8")

    def test_schema_rds_safety_rules_and_fk_fixes(self) -> None:
        sql = self._read_schema()

        # Cero cláusulas prohibidas en Amazon RDS (ignorando comentarios --)
        code_lines = [line for line in sql.splitlines() if not line.lstrip().startswith("--")]
        code_sql = "\n".join(code_lines)

        assert re.search(r"\bDEFINER\b", code_sql, re.IGNORECASE) is None
        assert re.search(r"\bSUPER\b", code_sql, re.IGNORECASE) is None
        assert re.search(r"\bDROP\s+DATABASE\b", code_sql, re.IGNORECASE) is None

        # Corrección exacta de las 2 llaves foráneas incompatibles en MySQL 8
        fk_rutina = re.search(
            r"CONSTRAINT\s+fk_rutina_propietario\s+FOREIGN\s+KEY\s*\(propietario_id\)\s+"
            r"REFERENCES\s+cuentas_usuario\(id\)\s+ON\s+DELETE\s+RESTRICT\s+ON\s+UPDATE\s+RESTRICT",
            code_sql,
            re.IGNORECASE,
        )
        assert fk_rutina is not None, "fk_rutina_propietario debe usar ON UPDATE RESTRICT"

        fk_reserva = re.search(
            r"CONSTRAINT\s+fk_reserva_vehiculo\s+FOREIGN\s+KEY\s*\(vehiculo_id\)\s+"
            r"REFERENCES\s+unidades_iot\(id\)\s+ON\s+DELETE\s+RESTRICT\s+ON\s+UPDATE\s+RESTRICT",
            code_sql,
            re.IGNORECASE,
        )
        assert fk_reserva is not None, "fk_reserva_vehiculo debe usar ON UPDATE RESTRICT"

    def test_all_29_procedures_ported_with_invoker_security(self) -> None:
        sql = self._read_schema()
        assert "DELIMITER $$" in sql
        assert "DELIMITER ;" in sql

        created = re.findall(r"CREATE\s+PROCEDURE\s+([a-z0-9_]+)\s*\(", sql, re.IGNORECASE)
        assert len(created) == 29
        assert set(created) == set(self.EXPECTED_PROCEDURES)

        invoker_blocks = re.findall(
            r"DROP\s+PROCEDURE\s+IF\s+EXISTS\s+([a-z0-9_]+)\$\$\s*"
            r"CREATE\s+PROCEDURE\s+\1\s*\(.*?\)\s*SQL\s+SECURITY\s+INVOKER\s+BEGIN",
            sql,
            re.IGNORECASE | re.DOTALL,
        )
        assert len(invoker_blocks) == 29
        assert set(invoker_blocks) == set(self.EXPECTED_PROCEDURES)

    def test_database_manager_call_procedure_uses_callproc_and_stored_results(
        self,
        backend_bundle: Dict[str, Any],
    ) -> None:
        fake_conn = _FakeConnection()
        db = _StubDatabaseManager(backend_bundle["settings"], fake_conn)
        rows = db.call_procedure("pa_eliminar_unidad_hibrida", (42,), commit=True)

        assert fake_conn.cursor_obj.calls == [("pa_eliminar_unidad_hibrida", [42])]
        assert fake_conn.cursor_obj.closed is True
        assert fake_conn.committed is True
        assert rows == [{"id": 7, "modo_baja": "BAJA_LOGICA"}]

    def test_readme_includes_execute_grant_for_iot_app(self) -> None:
        readme = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
        assert "EXECUTE" in readme
        assert "iot_app" in readme
