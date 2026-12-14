"""Servicio multimodal de interpretación de voz IA con lectura acotada en RAM y doble validación."""

from datetime import datetime, timezone
import time
from typing import Any, Dict, List, Optional, Tuple

from fastapi import UploadFile

from core.config import AppSettings
from core.exceptions import RateLimitExceededError, ValidationDomainError
from core.rate_limiter import RateLimiter
from domain.entities import UsuarioEntity
from domain.voice_providers import ProveedorVozBase, RegistroProveedoresVoz
from domain.voice_validator import ValidadorDeterministaVoz
from services.base_service import BaseService
from services.comando_service import ComandoService


class VozIAService(BaseService):
    """Interpreta audio/texto en RAM vía Gemini o Groq devolviendo propuesta JSON doblemente validada."""

    def __init__(
        self,
        *,
        settings: AppSettings,
        registro_proveedores: RegistroProveedoresVoz,
        comando_service: ComandoService,
        rate_limiter: RateLimiter,
    ) -> None:
        self._settings: AppSettings = settings
        self._registro: RegistroProveedoresVoz = registro_proveedores
        self._comando_service: ComandoService = comando_service
        self._rate_limiter: RateLimiter = rate_limiter

    @property
    def service_name(self) -> str:
        return "voz_ia_service"

    def obtener_salud(self) -> Dict[str, Any]:
        return {
            "status": "ok",
            "service": "orchid-iot-voice-ai",
            "providers": self._registro.listar_estados(),
            "limits": {
                "max_audio_bytes": self._settings.voice_max_audio_bytes,
                "max_audio_seconds": int(self._settings.voice_max_audio_seconds),
                "rate_limit_per_min": self._settings.voice_rate_limit_per_min,
                "ai_timeout_seconds": int(self._settings.voice_ai_timeout_seconds),
            },
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    async def _leer_audio_en_ram(self, upload: UploadFile) -> bytes:
        chunks: List[bytes] = []
        total = 0
        max_bytes = self._settings.voice_max_audio_bytes
        while True:
            chunk = await upload.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                await upload.close()
                raise ValidationDomainError(
                    f"El archivo de audio excede el límite máximo ({max_bytes // (1024 * 1024)} MB).",
                    status_code=413,
                    error_code="AUDIO_TOO_LARGE",
                )
            chunks.append(chunk)
        await upload.close()
        data = b"".join(chunks)
        if not data:
            raise ValidationDomainError(
                "El archivo de audio recibido está vacío.",
                status_code=422,
                error_code="AUDIO_EMPTY",
            )
        return data

    async def interpretar(
        self,
        *,
        usuario: UsuarioEntity,
        vehiculo_id: int,
        proveedor: str,
        audio: Optional[UploadFile],
        texto_respaldo: Optional[str],
        duracion_seg: Optional[float],
        client_ip: str = "127.0.0.1",
    ) -> Dict[str, Any]:
        allowed, retry_after = self._rate_limiter.check_and_record(
            f"voice:{usuario.id}:{client_ip}",
            limit=self._settings.voice_rate_limit_per_min,
        )
        if not allowed:
            raise RateLimitExceededError(
                f"Límite de solicitudes de voz IA alcanzado. Intenta en {retry_after} s.",
                retry_after=retry_after,
            )

        adapter = self._registro.obtener(proveedor)
        if adapter is None:
            raise ValidationDomainError(
                "Proveedor IA inválido. Valores admitidos: 'gemini' o 'groq'.",
                status_code=422,
                error_code="AI_PROVIDER_INVALID",
            )

        cleaned_text = (texto_respaldo or "").strip()
        if audio is None and not cleaned_text:
            raise ValidationDomainError(
                "Debes enviar un archivo de audio o un texto de respaldo.",
                status_code=422,
                error_code="VOICE_INPUT_REQUIRED",
            )

        audio_bytes: Optional[bytes] = None
        norm_mime = ""
        safe_name = ""
        if audio is not None:
            if duracion_seg is not None and (
                duracion_seg <= 0 or duracion_seg > self._settings.voice_max_audio_seconds
            ):
                raise ValidationDomainError(
                    f"La duración del audio excede el límite de {self._settings.voice_max_audio_seconds:.0f} s.",
                    status_code=422,
                    error_code="AUDIO_DURATION_EXCEEDED",
                )
            try:
                norm_mime, safe_name = ProveedorVozBase.normalizar_mime(
                    audio.content_type, audio.filename
                )
            except ValueError as exc:
                await audio.close()
                raise ValidationDomainError(str(exc), status_code=422, error_code="AUDIO_MIME_INVALID") from exc
            audio_bytes = await self._leer_audio_en_ram(audio)
        elif len(cleaned_text) > 240:
            raise ValidationDomainError(
                "El texto de respaldo supera el máximo de 240 caracteres.",
                status_code=422,
                error_code="TEXT_TOO_LONG",
            )

        # Cargar catálogo real activo autorizado para este usuario y unidad
        catalogo_items = self._comando_service.listar_catalogo(vehiculo_id, usuario)
        catalogo_prompt: List[Tuple[int, str, str]] = []
        catalogo_por_codigo: Dict[int, str] = {}
        for item in catalogo_items:
            if not item.get("activo") or not item.get("capacidad_activa", True) or not item.get("base_activa", True):
                continue
            cf = int(item.get("codigo_fisico") or item.get("codigo") or 0)
            if cf <= 0 or cf in catalogo_por_codigo:
                continue
            nombre = str(item.get("nombre") or f"CMD {cf}")
            desc = str(item.get("descripcion") or "")
            catalogo_por_codigo[cf] = nombre
            catalogo_prompt.append((cf, nombre, desc))

        system_prompt = ValidadorDeterministaVoz.construir_prompt_sistema(catalogo_prompt)
        started = time.perf_counter()
        if audio_bytes is not None:
            raw_proposal = await adapter.interpretar_audio(
                audio_bytes=audio_bytes,
                mime_type=norm_mime,
                safe_filename=safe_name,
                system_prompt=system_prompt,
                timeout_seconds=self._settings.voice_ai_timeout_seconds,
            )
        else:
            raw_proposal = await adapter.interpretar_texto(
                texto=cleaned_text,
                system_prompt=system_prompt,
                timeout_seconds=self._settings.voice_ai_timeout_seconds,
            )
        latency_ms = int((time.perf_counter() - started) * 1000)

        return ValidadorDeterministaVoz.validar_propuesta(
            raw_proposal,
            catalogo_por_codigo=catalogo_por_codigo,
            proveedor=adapter.nombre,
            latencia_ms=latency_ms,
        )
