"""Adaptadores polimórficos de proveedores IA multimodales (Gemini y Groq vía httpx)."""

from abc import ABC, abstractmethod
import base64
import json
import re
from typing import Any, Dict, Optional, Tuple

import httpx

from core.exceptions import ExternalProviderError, ServiceUnavailableError


class ProveedorVozBase(ABC):
    """Contrato abstracto para interpretación multimodal de audio y texto a propuesta JSON."""

    ALLOWED_AUDIO_MIMES: Dict[str, Tuple[str, str]] = {
        "audio/webm": ("audio/webm", ".webm"),
        "audio/ogg": ("audio/ogg", ".ogg"),
        "audio/mp4": ("audio/mp4", ".m4a"),
        "audio/m4a": ("audio/mp4", ".m4a"),
        "audio/x-m4a": ("audio/mp4", ".m4a"),
        "audio/wav": ("audio/wav", ".wav"),
        "audio/x-wav": ("audio/wav", ".wav"),
        "audio/mpeg": ("audio/mpeg", ".mp3"),
        "audio/flac": ("audio/flac", ".flac"),
    }

    @property
    @abstractmethod
    def nombre(self) -> str:
        """Identificador del proveedor (`gemini` o `groq`)."""

    @abstractmethod
    def esta_configurado(self) -> bool:
        """Indica si el proveedor tiene credencial configurada."""

    @abstractmethod
    def resumen_estado(self) -> Dict[str, Any]:
        """Devuelve estado público sanitizado para `/api/voz/salud`."""

    @abstractmethod
    async def interpretar_audio(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str,
        safe_filename: str,
        system_prompt: str,
        timeout_seconds: float,
    ) -> Dict[str, Any]:
        """Interpreta audio en RAM y devuelve JSON crudo."""

    @abstractmethod
    async def interpretar_texto(
        self,
        *,
        texto: str,
        system_prompt: str,
        timeout_seconds: float,
    ) -> Dict[str, Any]:
        """Interpreta texto de respaldo y devuelve JSON crudo."""

    @classmethod
    def normalizar_mime(cls, content_type: Optional[str], filename: Optional[str]) -> Tuple[str, str]:
        """Valida MIME de audio y devuelve `(mime_normalizado, nombre_seguro)`."""
        base_mime = (content_type or "").split(";", 1)[0].strip().lower()
        if base_mime in cls.ALLOWED_AUDIO_MIMES:
            norm, ext = cls.ALLOWED_AUDIO_MIMES[base_mime]
            return norm, f"orden_voz{ext}"
        if not base_mime and filename:
            lower_name = filename.lower()
            for mime_key, (norm, ext) in cls.ALLOWED_AUDIO_MIMES.items():
                if lower_name.endswith(ext):
                    return norm, f"orden_voz{ext}"
        raise ValueError(
            "Formato de audio no permitido. Usa audio/webm, audio/ogg, audio/mp4, audio/wav o audio/mpeg."
        )

    @staticmethod
    def extraer_objeto_json(raw_text: str, proveedor: str) -> Dict[str, Any]:
        """Decodifica estrictamente un objeto JSON desde la salida textual del modelo."""
        cleaned = str(raw_text or "").strip()
        if not cleaned:
            raise ExternalProviderError(
                f"{proveedor.upper()} devolvió una respuesta vacía.",
                status_code=502,
                error_code="AI_EMPTY_RESPONSE",
            )
        fenced = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, re.DOTALL | re.IGNORECASE)
        if fenced:
            cleaned = fenced.group(1).strip()
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise ExternalProviderError(
                f"{proveedor.upper()} devolvió JSON inválido.",
                status_code=502,
                error_code="AI_INVALID_JSON",
            ) from exc
        if not isinstance(parsed, dict):
            raise ExternalProviderError(
                f"{proveedor.upper()} no devolvió un objeto clave-valor.",
                status_code=502,
                error_code="AI_INVALID_JSON",
            )
        return parsed


class AdaptadorGeminiVoz(ProveedorVozBase):
    """Adaptador HTTP asíncrono para Google Gemini GenerateContent API."""

    def __init__(self, *, api_key: str, model: str = "gemini-2.5-flash-lite") -> None:
        self._api_key: str = (api_key or "").strip()
        self._model: str = (model or "gemini-2.5-flash-lite").strip()

    @property
    def nombre(self) -> str:
        return "gemini"

    def esta_configurado(self) -> bool:
        return bool(self._api_key)

    def resumen_estado(self) -> Dict[str, Any]:
        return {
            "configured": self.esta_configurado(),
            "model": self._model,
        }

    async def _invocar_api(self, parts: list[Dict[str, Any]], timeout_seconds: float) -> Dict[str, Any]:
        if not self.esta_configurado():
            raise ServiceUnavailableError(
                "El proveedor GEMINI no tiene GEMINI_API_KEY configurada en .env.",
                error_code="AI_PROVIDER_NOT_CONFIGURED",
            )
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._model}:generateContent"
        )
        body = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
            },
        }
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                resp = await client.post(
                    url,
                    params={"key": self._api_key},
                    json=body,
                )
        except httpx.TimeoutException as exc:
            raise ExternalProviderError(
                f"Tiempo de espera agotado ({timeout_seconds:.0f} s) consultando a GEMINI.",
                status_code=504,
                error_code="AI_TIMEOUT",
            ) from exc
        except httpx.HTTPError as exc:
            raise ExternalProviderError(
                "No fue posible conectar con el proveedor GEMINI.",
                status_code=502,
                error_code="AI_PROVIDER_ERROR",
            ) from exc

        if resp.status_code == 429:
            raise ExternalProviderError(
                "Cuota gratuita temporalmente agotada en GEMINI (HTTP 429).",
                status_code=429,
                error_code="AI_FREE_QUOTA_EXCEEDED",
            )
        if resp.status_code >= 400:
            raise ExternalProviderError(
                f"GEMINI respondió con error HTTP {resp.status_code}.",
                status_code=502,
                error_code="AI_PROVIDER_ERROR",
            )

        data = resp.json()
        candidates = data.get("candidates") or []
        text = ""
        if candidates:
            content_parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(str(p.get("text", "")) for p in content_parts if isinstance(p, dict))
        return self.extraer_objeto_json(text, self.nombre)

    async def interpretar_audio(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str,
        safe_filename: str,
        system_prompt: str,
        timeout_seconds: float,
    ) -> Dict[str, Any]:
        encoded = base64.b64encode(audio_bytes).decode("ascii")
        parts = [
            {"text": system_prompt},
            {"inlineData": {"mimeType": mime_type, "data": encoded}},
        ]
        return await self._invocar_api(parts, timeout_seconds)

    async def interpretar_texto(
        self,
        *,
        texto: str,
        system_prompt: str,
        timeout_seconds: float,
    ) -> Dict[str, Any]:
        parts = [
            {"text": system_prompt},
            {"text": f"Instrucción recibida (texto de respaldo): {texto}"},
        ]
        return await self._invocar_api(parts, timeout_seconds)


class AdaptadorGroqVoz(ProveedorVozBase):
    """Adaptador HTTP asíncrono de dos etapas en Groq (Whisper STT + Llama JSON)."""

    def __init__(
        self,
        *,
        api_key: str,
        stt_model: str = "whisper-large-v3-turbo",
        chat_model: str = "llama-3.3-70b-versatile",
    ) -> None:
        self._api_key: str = (api_key or "").strip()
        self._stt_model: str = (stt_model or "whisper-large-v3-turbo").strip()
        self._chat_model: str = (chat_model or "llama-3.3-70b-versatile").strip()

    @property
    def nombre(self) -> str:
        return "groq"

    def esta_configurado(self) -> bool:
        return bool(self._api_key)

    def resumen_estado(self) -> Dict[str, Any]:
        return {
            "configured": self.esta_configurado(),
            "stt_model": self._stt_model,
            "chat_model": self._chat_model,
        }

    async def _clasificar_texto(
        self,
        client: httpx.AsyncClient,
        transcripcion: str,
        system_prompt: str,
    ) -> Dict[str, Any]:
        resp = await client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={
                "model": self._chat_model,
                "temperature": 0.0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": transcripcion},
                ],
            },
        )
        if resp.status_code == 429:
            raise ExternalProviderError(
                "Cuota gratuita temporalmente agotada en GROQ (HTTP 429).",
                status_code=429,
                error_code="AI_FREE_QUOTA_EXCEEDED",
            )
        if resp.status_code >= 400:
            raise ExternalProviderError(
                f"GROQ respondió con error HTTP {resp.status_code}.",
                status_code=502,
                error_code="AI_PROVIDER_ERROR",
            )
        choices = resp.json().get("choices") or []
        content = choices[0].get("message", {}).get("content", "") if choices else ""
        parsed = self.extraer_objeto_json(content, self.nombre)
        if not parsed.get("transcripcion"):
            parsed["transcripcion"] = transcripcion
        return parsed

    async def interpretar_audio(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str,
        safe_filename: str,
        system_prompt: str,
        timeout_seconds: float,
    ) -> Dict[str, Any]:
        if not self.esta_configurado():
            raise ServiceUnavailableError(
                "El proveedor GROQ no tiene GROQ_API_KEY configurada en .env.",
                error_code="AI_PROVIDER_NOT_CONFIGURED",
            )
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                stt_resp = await client.post(
                    "https://api.groq.com/openai/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    data={"model": self._stt_model, "language": "es", "response_format": "json"},
                    files={"file": (safe_filename, audio_bytes, mime_type)},
                )
                if stt_resp.status_code == 429:
                    raise ExternalProviderError(
                        "Cuota gratuita agotada en GROQ Whisper (HTTP 429).",
                        status_code=429,
                        error_code="AI_FREE_QUOTA_EXCEEDED",
                    )
                if stt_resp.status_code >= 400:
                    raise ExternalProviderError(
                        f"GROQ Whisper respondió con error HTTP {stt_resp.status_code}.",
                        status_code=502,
                        error_code="AI_PROVIDER_ERROR",
                    )
                transcript = str(stt_resp.json().get("text") or "").strip()
                if not transcript:
                    return {
                        "valido": False,
                        "transcripcion": "",
                        "codigo": None,
                        "duracion_ms": 0,
                        "motivo_rechazo": "No se detectó voz comprensible.",
                    }
                return await self._clasificar_texto(client, transcript, system_prompt)
        except httpx.TimeoutException as exc:
            raise ExternalProviderError(
                f"Tiempo de espera agotado ({timeout_seconds:.0f} s) consultando a GROQ.",
                status_code=504,
                error_code="AI_TIMEOUT",
            ) from exc
        except ExternalProviderError:
            raise
        except httpx.HTTPError as exc:
            raise ExternalProviderError(
                "No fue posible conectar con el proveedor GROQ.",
                status_code=502,
                error_code="AI_PROVIDER_ERROR",
            ) from exc

    async def interpretar_texto(
        self,
        *,
        texto: str,
        system_prompt: str,
        timeout_seconds: float,
    ) -> Dict[str, Any]:
        if not self.esta_configurado():
            raise ServiceUnavailableError(
                "El proveedor GROQ no tiene GROQ_API_KEY configurada en .env.",
                error_code="AI_PROVIDER_NOT_CONFIGURED",
            )
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                return await self._clasificar_texto(client, texto.strip(), system_prompt)
        except httpx.TimeoutException as exc:
            raise ExternalProviderError(
                f"Tiempo de espera agotado ({timeout_seconds:.0f} s) consultando a GROQ.",
                status_code=504,
                error_code="AI_TIMEOUT",
            ) from exc
        except ExternalProviderError:
            raise
        except httpx.HTTPError as exc:
            raise ExternalProviderError(
                "No fue posible conectar con el proveedor GROQ.",
                status_code=502,
                error_code="AI_PROVIDER_ERROR",
            ) from exc


class RegistroProveedoresVoz:
    """Registro abierto/cerrado (OCP) de adaptadores multimodales de voz IA."""

    def __init__(self, proveedores: Dict[str, ProveedorVozBase]) -> None:
        self._proveedores: Dict[str, ProveedorVozBase] = {
            k.strip().lower(): v for k, v in proveedores.items()
        }

    def obtener(self, nombre: str) -> Optional[ProveedorVozBase]:
        return self._proveedores.get(str(nombre or "").strip().lower())

    def listar_estados(self) -> Dict[str, Dict[str, Any]]:
        return {k: v.resumen_estado() for k, v in self._proveedores.items()}
