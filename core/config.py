"""Configuración centralizada de la aplicación cargada desde variables de entorno (Amazon RDS)."""

import os
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv


class AppSettings:
    """Encapsula los parámetros de configuración leídos desde `.env` y entorno del sistema."""

    _FORBIDDEN_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "0.0.0.0"})

    def __init__(self, env_file: Optional[str] = None) -> None:
        base_dir = Path(__file__).resolve().parent.parent
        target_env = Path(env_file) if env_file else base_dir / ".env"
        if target_env.exists():
            load_dotenv(dotenv_path=target_env, override=False)

        self._app_title: str = "Plataforma de Control IoT · Jetsamin Bello Gonzales"
        self._app_version: str = "2.0.0"
        self._detener_codigo_fisico: int = 12

        self._db_strict_rds_host: bool = self._parse_bool(
            os.getenv("DB_STRICT_RDS_HOST", "true"),
            default=True,
        )
        raw_host = os.getenv(
            "DB_HOST",
            "[TU-INSTANCIA].xxxxxxxx.[REGION].rds.amazonaws.com",
        ).strip()
        self._db_host: str = self._validate_rds_host(
            raw_host,
            strict=self._db_strict_rds_host,
        )
        self._db_port: int = self._parse_int_range(
            os.getenv("DB_PORT", "3306"),
            field_name="DB_PORT",
            min_value=1,
            max_value=65535,
        )
        self._db_user: str = os.getenv("DB_USER", "iot_app").strip()
        self._db_password: str = os.getenv("DB_PASSWORD", "")
        self._db_name: str = os.getenv("DB_NAME", "vehiculo_iot").strip()
        self._db_pool_size: int = self._parse_int_range(
            os.getenv("DB_POOL_SIZE", "6"),
            field_name="DB_POOL_SIZE",
            min_value=1,
            max_value=20,
        )
        self._db_connect_timeout: int = self._parse_int_range(
            os.getenv("DB_CONNECT_TIMEOUT", "5"),
            field_name="DB_CONNECT_TIMEOUT",
            min_value=1,
            max_value=60,
        )
        self._db_read_timeout: int = self._parse_int_range(
            os.getenv("DB_READ_TIMEOUT", "10"),
            field_name="DB_READ_TIMEOUT",
            min_value=1,
            max_value=120,
        )
        self._db_write_timeout: int = self._parse_int_range(
            os.getenv("DB_WRITE_TIMEOUT", "10"),
            field_name="DB_WRITE_TIMEOUT",
            min_value=1,
            max_value=120,
        )
        self._db_ssl_required: bool = self._parse_bool(
            os.getenv("DB_SSL_REQUIRED", "true"),
            default=True,
        )
        raw_ssl_ca = os.getenv("DB_SSL_CA", "").strip()
        self._db_ssl_ca: Optional[str] = raw_ssl_ca or None

        self._jwt_secret: str = os.getenv(
            "JWT_SECRET",
            "clave_desarrollo_orchid_no_usar_en_produccion_2026",
        )
        self._jwt_algorithm: str = "HS256"
        self._jwt_access_expire_minutes: int = max(
            5,
            int(os.getenv("JWT_ACCESS_EXPIRE_MINUTES", os.getenv("JWT_EXPIRE_MINUTES", "60"))),
        )
        self._jwt_refresh_expire_days: int = max(
            1,
            int(os.getenv("JWT_REFRESH_EXPIRE_DAYS", "7")),
        )

        self._hardware_ws_token: str = os.getenv(
            "HARDWARE_WS_TOKEN",
            "token_hardware_desarrollo_orchid_2026",
        ).strip()
        self._rate_limit_commands_per_min: int = max(
            10, int(os.getenv("RATE_LIMIT_COMMANDS_PER_MIN", "60"))
        )
        self._rate_limit_login_per_min: int = max(
            3, int(os.getenv("RATE_LIMIT_LOGIN_PER_MIN", "10"))
        )
        self._rate_limit_register_per_min: int = max(
            2, int(os.getenv("RATE_LIMIT_REGISTER_PER_MIN", "5"))
        )
        self._voice_rate_limit_per_min: int = max(
            3, int(os.getenv("VOICE_RATE_LIMIT_PER_MIN", "15"))
        )

        raw_origins = os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5500,http://127.0.0.1:5500,http://localhost:8080,http://127.0.0.1:8080",
        )
        self._cors_origins: List[str] = self._parse_cors_origins(raw_origins)

        # Credenciales externas opcionales (tolerantes a cadena vacía)
        self._google_client_id: str = os.getenv("GOOGLE_CLIENT_ID", "").strip()
        self._gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
        self._gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
        self._groq_api_key: str = os.getenv("GROQ_API_KEY", "").strip()
        self._groq_stt_model: str = (
            os.getenv("GROQ_STT_MODEL", "whisper-large-v3-turbo").strip() or "whisper-large-v3-turbo"
        )
        self._groq_chat_model: str = (
            os.getenv("GROQ_CHAT_MODEL", "llama-3.3-70b-versatile").strip() or "llama-3.3-70b-versatile"
        )
        self._voice_ai_timeout_seconds: float = max(
            2.0, float(os.getenv("VOICE_AI_TIMEOUT_SECONDS", "20"))
        )
        self._voice_max_audio_bytes: int = max(
            1024, int(os.getenv("VOICE_MAX_AUDIO_BYTES", str(2 * 1024 * 1024)))
        )
        self._voice_max_audio_seconds: float = max(
            1.0, float(os.getenv("VOICE_MAX_AUDIO_SECONDS", "8"))
        )

    @staticmethod
    def _parse_bool(raw_value: str, default: bool = False) -> bool:
        """Convierte cadenas de entorno a booleano explícito."""
        normalized = str(raw_value or "").strip().lower()
        if not normalized:
            return default
        if normalized in {"1", "true", "yes", "si", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False
        raise ValueError(f"Valor booleano inválido en configuración: {raw_value!r}")

    @staticmethod
    def _parse_int_range(
        raw_value: str,
        field_name: str,
        min_value: int,
        max_value: int,
    ) -> int:
        """Valida que un parámetro entero se encuentre dentro de un rango seguro."""
        parsed = int(str(raw_value).strip())
        if parsed < min_value or parsed > max_value:
            raise ValueError(
                f"{field_name} fuera de rango seguro ({min_value}..{max_value}): {parsed}"
            )
        return parsed

    @classmethod
    def _validate_rds_host(cls, host: str, strict: bool) -> str:
        """Valida que DB_HOST no apunte a direcciones locales cuando DB_STRICT_RDS_HOST=true."""
        cleaned = host.strip()
        if strict:
            lowered = cleaned.lower()
            if not lowered or lowered in cls._FORBIDDEN_LOCAL_HOSTS or lowered.startswith("127."):
                raise ValueError(
                    "DB_HOST inválido con DB_STRICT_RDS_HOST=true: "
                    "debe apuntar a un endpoint de Amazon RDS, no a localhost/127.0.0.1."
                )
        return cleaned

    @staticmethod
    def _parse_cors_origins(raw_origins: str) -> List[str]:
        """Normaliza orígenes CORS en minúsculas, quita espacios/barras finales, deduplica y excluye '*'."""
        parsed: List[str] = []
        seen: set[str] = set()
        for item in raw_origins.split(","):
            cleaned = item.strip().rstrip("/").lower()
            if not cleaned or cleaned == "*" or cleaned in seen:
                continue
            seen.add(cleaned)
            parsed.append(cleaned)
        return parsed

    @property
    def app_title(self) -> str:
        return self._app_title

    @property
    def app_version(self) -> str:
        return self._app_version

    @property
    def detener_codigo_fisico(self) -> int:
        return self._detener_codigo_fisico

    @property
    def db_host(self) -> str:
        return self._db_host

    @property
    def db_port(self) -> int:
        return self._db_port

    @property
    def db_user(self) -> str:
        return self._db_user

    @property
    def db_password(self) -> str:
        return self._db_password

    @property
    def db_name(self) -> str:
        return self._db_name

    @property
    def db_pool_size(self) -> int:
        return self._db_pool_size

    @property
    def db_connect_timeout(self) -> int:
        return self._db_connect_timeout

    @property
    def db_read_timeout(self) -> int:
        return self._db_read_timeout

    @property
    def db_write_timeout(self) -> int:
        return self._db_write_timeout

    @property
    def db_ssl_required(self) -> bool:
        return self._db_ssl_required

    @property
    def db_ssl_ca(self) -> Optional[str]:
        return self._db_ssl_ca

    @property
    def db_strict_rds_host(self) -> bool:
        return self._db_strict_rds_host

    @property
    def jwt_secret(self) -> str:
        return self._jwt_secret

    @property
    def jwt_algorithm(self) -> str:
        return self._jwt_algorithm

    @property
    def jwt_expire_minutes(self) -> int:
        return self._jwt_access_expire_minutes

    @property
    def jwt_access_expire_minutes(self) -> int:
        return self._jwt_access_expire_minutes

    @property
    def jwt_refresh_expire_days(self) -> int:
        return self._jwt_refresh_expire_days

    @property
    def cors_origins(self) -> List[str]:
        return list(self._cors_origins)

    @property
    def hardware_ws_token(self) -> str:
        return self._hardware_ws_token

    @property
    def rate_limit_commands_per_min(self) -> int:
        return self._rate_limit_commands_per_min

    @property
    def rate_limit_login_per_min(self) -> int:
        return self._rate_limit_login_per_min

    @property
    def rate_limit_register_per_min(self) -> int:
        return self._rate_limit_register_per_min

    @property
    def voice_rate_limit_per_min(self) -> int:
        return self._voice_rate_limit_per_min

    @property
    def google_client_id(self) -> str:
        return self._google_client_id

    @property
    def google_enabled(self) -> bool:
        return bool(self._google_client_id)

    @property
    def gemini_api_key(self) -> str:
        return self._gemini_api_key

    @property
    def gemini_model(self) -> str:
        return self._gemini_model

    @property
    def groq_api_key(self) -> str:
        return self._groq_api_key

    @property
    def groq_stt_model(self) -> str:
        return self._groq_stt_model

    @property
    def groq_chat_model(self) -> str:
        return self._groq_chat_model

    @property
    def voice_ai_timeout_seconds(self) -> float:
        return self._voice_ai_timeout_seconds

    @property
    def voice_max_audio_bytes(self) -> int:
        return self._voice_max_audio_bytes

    @property
    def voice_max_audio_seconds(self) -> float:
        return self._voice_max_audio_seconds
