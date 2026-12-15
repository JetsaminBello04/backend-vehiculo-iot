"""Pruebas unitarias de POO, AST, Amazon RDS/TLS, salud sanitizada y validador de voz."""

import ast
from pathlib import Path
from typing import Any

import pytest

from controllers.base_controller import BaseController
from controllers.modelo_controller import ModeloController
from controllers.voz_controller import VozController
from core.config import AppSettings
from core.database import DatabaseManager
from core.exceptions import (
    AppBaseException,
    CommandInactiveError,
    ProtectedCommandError,
    RateLimitExceededError,
)
from domain.access_policy import FabricaPoliticasAcceso, PoliticaAccesoBase
from domain.base_command import ComandoBase
from domain.command_types import (
    ComandoContinuoBase,
    ComandoFactory,
    ComandoParoEmergencia,
    ComandoPulsoTemporizado,
)
from domain.entities import ComandoUnidadEntity, UsuarioEntity
from domain.voice_providers import AdaptadorGeminiVoz, AdaptadorGroqVoz, ProveedorVozBase
from domain.voice_validator import ValidadorDeterministaVoz
from repositories.base_repository import BaseRepository
from repositories.modelo_repository import ModeloRepository
from services.base_service import BaseService
from services.voz_ia_service import VozIAService


class TestOOPDomainAndRDS:
    """Valida los 4 pilares de POO, 0 funciones sueltas por AST, RDS/TLS y voz determinista."""

    def test_clases_abstractas_no_se_instancian(self) -> None:
        with pytest.raises(TypeError):
            ComandoBase(  # type: ignore[abstract]
                comando_id=1,
                vehiculo_id=1,
                codigo_logico=1,
                codigo_fisico=1,
                nombre="Avanzar",
                categoria="DESPLAZAMIENTO",
                protegido=False,
                activo=True,
                permitido_invitado=True,
                duracion_ms=None,
                prioridad=2,
            )
        with pytest.raises(TypeError):
            BaseRepository(None)  # type: ignore[abstract, arg-type]
        with pytest.raises(TypeError):
            BaseService()  # type: ignore[abstract]
        with pytest.raises(TypeError):
            BaseController()  # type: ignore[abstract]
        with pytest.raises(TypeError):
            PoliticaAccesoBase()  # type: ignore[abstract]
        with pytest.raises(TypeError):
            ProveedorVozBase()  # type: ignore[abstract]

    def test_herencia_y_cero_funciones_sueltas_en_codigo_productivo(self) -> None:
        assert issubclass(ModeloRepository, BaseRepository)
        assert issubclass(VozIAService, BaseService)
        assert issubclass(ModeloController, BaseController)
        assert issubclass(VozController, BaseController)
        assert issubclass(AdaptadorGeminiVoz, ProveedorVozBase)
        assert issubclass(AdaptadorGroqVoz, ProveedorVozBase)
        assert issubclass(RateLimitExceededError, AppBaseException)

        root = Path(__file__).resolve().parent.parent
        assert not (root / "routers").exists()
        for py_file in root.rglob("*.py"):
            if ".venv" in py_file.parts or "tests" in py_file.parts:
                continue
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            loose_defs = [
                n.name
                for n in tree.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            assert loose_defs == [], f"Funciones sueltas en {py_file}: {loose_defs}"

    def test_polimorfismo_comandos_y_proteccion_detener_12(self) -> None:
        cmd_base = ComandoFactory.crear(
            ComandoUnidadEntity(1, 1, 1, 1, "Avanzar", "DESPLAZAMIENTO", False, True, True)
        )
        cmd_preset = ComandoFactory.crear(
            ComandoUnidadEntity(2, 1, 100, 1, "Avance corto", "DESPLAZAMIENTO", False, True, True, duracion_ms=600)
        )
        cmd_stop = ComandoFactory.crear(
            ComandoUnidadEntity(12, 1, 12, 12, "Detener", "EMERGENCIA", True, False, True)
        )

        assert isinstance(cmd_base, ComandoContinuoBase)
        assert isinstance(cmd_preset, ComandoPulsoTemporizado)
        assert isinstance(cmd_stop, ComandoParoEmergencia)
        assert cmd_base.es_protegido_para_operador() is True
        assert cmd_preset.es_protegido_para_operador() is False
        assert cmd_stop.puede_desactivarse() is False
        assert cmd_stop.puede_eliminarse() is False

        # DETENER nunca falla al validar ejecución, pero rechaza desactivación
        cmd_stop.validar_ejecucion(rol_actor="INVITADO", capacidad_activa=False, base_activa=False)
        with pytest.raises(ProtectedCommandError):
            cmd_stop.validar_actualizacion(activo=False, codigo_fisico=12, duracion_ms=None)

        # Preset falla si el comando base está inactivo
        with pytest.raises(CommandInactiveError):
            cmd_preset.validar_ejecucion(rol_actor="OPERADOR", capacidad_activa=True, base_activa=False)

    def test_app_settings_rds_cors_y_credenciales_opcionales(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        env_absent = str(tmp_path / ".env.absent")
        monkeypatch.setenv("CORS_ORIGINS", " https://jetsamin.github.io/ , http://127.0.0.1:5500/// , * , https://jetsamin.github.io ")
        monkeypatch.setenv("DB_HOST", "mi-rds.abc123.us-east-1.rds.amazonaws.com")
        monkeypatch.setenv("DB_POOL_SIZE", "6")
        monkeypatch.setenv("DB_CONNECT_TIMEOUT", "5")
        monkeypatch.setenv("DB_READ_TIMEOUT", "10")
        monkeypatch.setenv("DB_WRITE_TIMEOUT", "10")
        monkeypatch.setenv("DB_SSL_REQUIRED", "true")
        monkeypatch.setenv("DB_STRICT_RDS_HOST", "true")
        monkeypatch.setenv("GOOGLE_CLIENT_ID", "")
        monkeypatch.setenv("GEMINI_API_KEY", "")
        monkeypatch.setenv("GROQ_API_KEY", "")

        settings = AppSettings(env_file=env_absent)
        assert settings.cors_origins == ["https://jetsamin.github.io", "http://127.0.0.1:5500"]
        assert settings.google_enabled is False
        assert settings.gemini_api_key == ""
        assert settings.groq_api_key == ""

        for forbidden in ("localhost", "127.0.0.1", "127.0.1.1"):
            monkeypatch.setenv("DB_HOST", forbidden)
            with pytest.raises(ValueError, match="Amazon RDS"):
                AppSettings(env_file=env_absent)

    def test_database_manager_ssl_y_health_sanitizado(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        env_absent = str(tmp_path / ".env.absent")
        ca_file = tmp_path / "rds-global-bundle.pem"
        ca_file.write_text("-----BEGIN CERTIFICATE-----\nDEMO\n-----END CERTIFICATE-----\n", encoding="utf-8")
        monkeypatch.setenv("DB_HOST", "prod-db.xyz.us-east-1.rds.amazonaws.com")
        monkeypatch.setenv("DB_SSL_REQUIRED", "true")
        monkeypatch.setenv("DB_SSL_CA", str(ca_file))

        db = DatabaseManager(AppSettings(env_file=env_absent))
        cfg = db.build_connection_config()
        assert cfg["ssl_disabled"] is False
        assert cfg["ssl_verify_cert"] is True
        assert cfg["ssl_verify_identity"] is True
        assert cfg["ssl_ca"] == str(ca_file)
        assert cfg["time_zone"] == "+00:00"
        assert cfg["pool_reset_session"] is True

        def fail_conn() -> Any:
            raise RuntimeError("Access denied for user 'iot_app'@'prod-db.xyz.us-east-1.rds.amazonaws.com'")

        monkeypatch.setattr(db, "get_connection", fail_conn)
        health = db.check_health()
        assert health["status"] == "error"
        assert "prod-db.xyz" not in (health["detail"] or "")
        assert "iot_app" not in (health["detail"] or "")

    def test_validador_determinista_voz_rechaza_ambiguedad_y_acepta_orden_unica(self) -> None:
        catalogo = {1: "Avanzar", 2: "Retroceder", 3: "Girar izquierda", 4: "Girar derecha", 12: "Detener"}
        ok = ValidadorDeterministaVoz.validar_propuesta(
            {"valido": True, "transcripcion": "Avanza", "codigo": 1, "duracion_ms": 700, "motivo_rechazo": None},
            catalogo_por_codigo=catalogo,
            proveedor="gemini",
            latencia_ms=110,
        )
        assert ok["valido"] is True
        assert ok["codigo"] == 1

        for frase in ("Gira", "No avances", "Avanza o retrocede", "¿Puedes avanzar?", "Avanza y detente", "SELECT * FROM cuentas_usuario"):
            bad = ValidadorDeterministaVoz.validar_propuesta(
                {"valido": True, "transcripcion": frase, "codigo": 1, "duracion_ms": 700, "motivo_rechazo": None},
                catalogo_por_codigo=catalogo,
                proveedor="gemini",
                latencia_ms=90,
            )
            assert bad["valido"] is False, f"Debió rechazar: {frase}"

    def test_validador_voz_frases_implicitas_opuestos_y_contradicciones(self) -> None:
        catalogo = {
            1: "Avanzar",
            2: "Retroceder",
            3: "Girar izquierda",
            4: "Girar derecha",
            5: "Alzar pala",
            6: "Bajar pala",
            7: "Diagonal derecha",
            8: "Diagonal izquierda",
            9: "Luces",
            10: "Sonido",
            12: "Detener",
            13: "Encender",
            14: "Apagar",
        }

        # Frases indirectas / contextuales de oscuridad -> Luces (9)
        for frase in ("Está muy oscuro aquí", "No veo nada"):
            res = ValidadorDeterministaVoz.validar_propuesta(
                {"valido": True, "transcripcion": frase, "codigo": 9, "duracion_ms": 750, "motivo_rechazo": None},
                catalogo_por_codigo=catalogo,
                proveedor="gemini",
                latencia_ms=100,
            )
            assert res["valido"] is True, f"Debió aceptar frase contextual: {frase}"
            assert res["codigo"] == 9

        # Negación real sobre luces sigue rechazada
        neg_luces = ValidadorDeterministaVoz.validar_propuesta(
            {"valido": True, "transcripcion": "No enciendas las luces", "codigo": 9, "duracion_ms": 750, "motivo_rechazo": None},
            catalogo_por_codigo=catalogo,
            proveedor="gemini",
            latencia_ms=90,
        )
        assert neg_luces["valido"] is False

        # Opuestos válidos + protección ante alucinación del modelo devolviendo el mismo código
        opuestos_validos = [
            ("Haz lo contrario a avanzar", 2),
            ("Lo opuesto a girar a la izquierda", 4),
            ("Al revés de subir la pala", 6),
            ("Haz lo contrario a encender", 14),
        ]
        for frase, codigo_esperado in opuestos_validos:
            ok_opp = ValidadorDeterministaVoz.validar_propuesta(
                {"valido": True, "transcripcion": frase, "codigo": codigo_esperado, "duracion_ms": 750, "motivo_rechazo": None},
                catalogo_por_codigo=catalogo,
                proveedor="gemini",
                latencia_ms=95,
            )
            assert ok_opp["valido"] is True, f"Debió aceptar opuesto: {frase}"
            assert ok_opp["codigo"] == codigo_esperado

        hallucinated_opp = ValidadorDeterministaVoz.validar_propuesta(
            {"valido": True, "transcripcion": "Haz lo contrario a avanzar", "codigo": 1, "duracion_ms": 750, "motivo_rechazo": None},
            catalogo_por_codigo=catalogo,
            proveedor="gemini",
            latencia_ms=95,
        )
        assert hallucinated_opp["valido"] is False

        # Opuestos sin opuesto único o incompletos siguen rechazados
        for frase, codigo in (
            ("Haz lo contrario a detener", 1),
            ("Haz lo contrario a luces", 14),
            ("Haz lo contrario a", 2),
            ("Haz lo contrario a girar", 4),
        ):
            bad_opp = ValidadorDeterministaVoz.validar_propuesta(
                {"valido": True, "transcripcion": frase, "codigo": codigo, "duracion_ms": 750, "motivo_rechazo": None},
                catalogo_por_codigo=catalogo,
                proveedor="gemini",
                latencia_ms=90,
            )
            assert bad_opp["valido"] is False, f"Debió rechazar opuesto inválido: {frase}"

        # Autocorrecciones resueltas al comando final corregido
        for frase, codigo_final in (
            ("No avances, mejor retrocede", 2),
            ("Avanza, perdón, mejor gira a la derecha", 4),
            ("En vez de subir la pala, bájala", 6),
        ):
            ok_corr = ValidadorDeterministaVoz.validar_propuesta(
                {"valido": True, "transcripcion": frase, "codigo": codigo_final, "duracion_ms": 750, "motivo_rechazo": None},
                catalogo_por_codigo=catalogo,
                proveedor="gemini",
                latencia_ms=105,
            )
            assert ok_corr["valido"] is True, f"Debió aceptar autocorrección: {frase}"
            assert ok_corr["codigo"] == codigo_final

        # Contradicciones simultáneas siguen rechazadas con motivo explícito
        for frase in ("Avanza y retrocede al mismo tiempo", "Sube y baja la pala"):
            bad_contra = ValidadorDeterministaVoz.validar_propuesta(
                {"valido": True, "transcripcion": frase, "codigo": 1, "duracion_ms": 750, "motivo_rechazo": None},
                catalogo_por_codigo=catalogo,
                proveedor="gemini",
                latencia_ms=90,
            )
            assert bad_contra["valido"] is False
            assert "contradictoria" in (bad_contra["motivo_rechazo"] or "").lower()

        # Prompt del sistema incluye reglas para frases indirectas, opuestos y autocorrecciones
        prompt = ValidadorDeterministaVoz.construir_prompt_sistema(
            [(cod, nombre, nombre) for cod, nombre in catalogo.items()]
        )
        assert "Frases indirectas" in prompt
        assert "opuesto" in prompt.lower()
        assert "Autocorrecciones" in prompt
