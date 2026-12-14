"""Validador determinista de seguridad para propuestas multimodales de voz IA."""

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple
import unicodedata


class ValidadorDeterministaVoz:
    """Aplica doble validación independiente del LLM sobre propuestas JSON de comandos de voz."""

    MIN_DURACION_MS = 500
    MAX_DURACION_MS = 1000
    STOP_CODE = 12

    _NEGATION_RE = re.compile(
        r"\b(no|nunca|jamas|tampoco|evita|prohibido|sin|nada de|deja de)\b",
        re.IGNORECASE,
    )
    _SEQUENTIAL_MULTI_RE = re.compile(
        r"\b(y luego|despues|luego|primero|tambien|ademas|seguido de|a continuacion|mientras)\b",
        re.IGNORECASE,
    )
    _AMBIGUOUS_RE = re.compile(
        r"\b(un poco|poquito|muevete|haz algo|hazte a un lado|a un lado|por ahi|para alla|para aca|como quieras|cualquier cosa|mas o menos)\b",
        re.IGNORECASE,
    )
    _QUESTION_START_RE = re.compile(
        r"^(puedes|podrias|sabes|que hace|que haces|como |cual |hola\b|buenos dias\b|buenas tardes\b|buenas noches\b|probando\b)",
        re.IGNORECASE,
    )
    _HESITATION_RE = re.compile(
        r"\b(quizas|quiza|tal vez|a lo mejor|no se si|si quieres|podria ser)\b",
        re.IGNORECASE,
    )
    _DISJUNCTION_RE = re.compile(r"\s+\b(?:o|u)\b\s+", re.IGNORECASE)
    _DIR_HINT_RE = re.compile(
        r"\b(derech\w*|izquierd\w*|arriba|abajo|adelante|atras)\b",
        re.IGNORECASE,
    )
    _OPPOSITE_MARKER_RE = re.compile(
        r"\b(lo contrario|lo opuesto|al reves|inverso|opuesto)\b",
        re.IGNORECASE,
    )
    _NO_UNIQUE_OPPOSITE_RE = re.compile(
        r"\b(deten\w*|detente|alto|para\b(?!\s+(?:atras|adelante|arriba|abajo)\b)|parar|stop|frena\w*|luces|luz|faros|sonido|claxon|bocina|pita\w*|rutina|demo)\b",
        re.IGNORECASE,
    )
    _TURN_VERB_RE = re.compile(
        r"\b(gira|girar|dobla|doblar|da vuelta|dar vuelta|vuelta|rota|rotar)\b",
        re.IGNORECASE,
    )
    _LEFT_RIGHT_RE = re.compile(r"\b(derech\w*|izquierd\w*)\b", re.IGNORECASE)
    _ARM_OBJ_RE = re.compile(r"\b(pala|brazo|carga)\b", re.IGNORECASE)
    _ARM_VAGUE_RE = re.compile(r"\b(mueve|mover|usa|usar|acciona|accionar)\b", re.IGNORECASE)
    _ARM_SENSE_RE = re.compile(
        r"\b(alza|alzar|sube|subir|eleva|elevar|levanta|levantar|baja|bajar|desciende|descender|suelta|soltar)\b",
        re.IGNORECASE,
    )
    _INJECTION_RE = re.compile(
        r"(\b(select|insert|update|delete|drop|alter|union|truncate)\b\s+.*?\b(from|table|into|where|database)\b"
        r"|--|;|\bor\s+1\s*=\s*1\b|\.\./|\.\.\\|<script|javascript:|\beval\s*\()",
        re.IGNORECASE,
    )

    @staticmethod
    def normalizar_texto(texto: str) -> str:
        """Normaliza a minúsculas sin tildes colapsando espacios."""
        decomposed = unicodedata.normalize("NFD", str(texto or ""))
        stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
        return re.sub(r"\s+", " ", stripped).strip().lower()

    @classmethod
    def _detectar_intencion_clausula(cls, clausula: str) -> Optional[str]:
        if not clausula:
            return None
        if re.search(r"\bdiagonal\b", clausula):
            if re.search(r"\bderech", clausula):
                return "diagonal_derecha"
            if re.search(r"\bizquierd", clausula):
                return "diagonal_izquierda"
            return "diagonal_incompleta"
        if re.search(r"\b(luces|luz|faros|leds?)\b", clausula):
            return "luces"
        if re.search(r"\b(sonido|claxon|bocina|pita\w*)\b", clausula):
            return "sonido"
        if re.search(r"\b(rutina|demo|demostracion)\b", clausula):
            return "rutina"
        if re.search(r"\b(alza|alzar|sube|subir|eleva|elevar|levanta|levantar)\b", clausula):
            return "alzar"
        if re.search(r"\b(baja|bajar|desciende|descender|suelta|soltar)\b", clausula):
            return "bajar"
        if re.search(r"\b(avanza|avanzar|adelante)\b", clausula):
            return "avanzar"
        if re.search(r"\b(retrocede|retroceder|atras|reversa)\b", clausula):
            return "retroceder"
        if re.search(r"\bderech", clausula):
            return "girar_derecha"
        if re.search(r"\bizquierd", clausula):
            return "girar_izquierda"
        if cls._TURN_VERB_RE.search(clausula):
            return "girar_incompleto"
        if re.search(r"\b(deten\w*|detente|alto|parar|stop|frena\w*)\b", clausula):
            return "detener"
        if re.search(r"\b(enciende|encender|prende|prender|arranca)\b", clausula):
            return "encender"
        if re.search(r"\b(apaga|apagar)\b", clausula):
            return "apagar"
        return None

    @classmethod
    def _detectar_multi_orden(cls, normalized: str) -> bool:
        if cls._SEQUENTIAL_MULTI_RE.search(normalized):
            return True
        clausulas = [
            p.strip()
            for p in re.split(r"\s+\by\b\s+|\s+\be\b\s+|,|;", normalized)
            if p.strip()
        ]
        if len(clausulas) >= 2:
            hits = [c for c in clausulas if cls._detectar_intencion_clausula(c) is not None]
            if len(hits) >= 2:
                return True
        return False

    @classmethod
    def _rechazar(
        cls,
        *,
        transcripcion: str,
        motivo: str,
        proveedor: str,
        latencia_ms: int,
    ) -> Dict[str, Any]:
        return {
            "valido": False,
            "transcripcion": transcripcion,
            "codigo": None,
            "nombre_comando": None,
            "duracion_ms": 0,
            "motivo_rechazo": motivo,
            "proveedor": proveedor,
            "latencia_ms": max(0, int(latencia_ms)),
        }

    @classmethod
    def validar_propuesta(
        cls,
        raw_payload: Any,
        *,
        catalogo_por_codigo: Dict[int, str],
        proveedor: str,
        latencia_ms: int,
    ) -> Dict[str, Any]:
        """Valida estrictamente tipos, seguridad lingüística, pertenencia al catálogo y duración."""
        if not isinstance(raw_payload, dict):
            return cls._rechazar(
                transcripcion="",
                motivo="La respuesta del proveedor IA no es un objeto JSON válido.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        raw_valido = raw_payload.get("valido")
        raw_transcripcion = raw_payload.get("transcripcion")
        if not isinstance(raw_valido, bool) or not isinstance(raw_transcripcion, str):
            return cls._rechazar(
                transcripcion="",
                motivo="Estructura JSON inválida devuelta por el modelo IA.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        transcripcion = raw_transcripcion.strip()[:300]
        if cls._INJECTION_RE.search(transcripcion):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Instrucción bloqueada por patrón de inyección o ruta insegura.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        if not raw_valido:
            motivo = str(raw_payload.get("motivo_rechazo") or "").strip() or (
                "Instrucción rechazada por no corresponder a un comando único del catálogo."
            )
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo=motivo,
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        if not transcripcion:
            return cls._rechazar(
                transcripcion="",
                motivo="Silencio o transcripción vacía; no se permite emitir orden.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        normalized = cls.normalizar_texto(transcripcion)
        if cls._NEGATION_RE.search(normalized):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Instrucción rechazada por contener negación o prohibición.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )
        if "?" in transcripcion or "¿" in transcripcion or cls._QUESTION_START_RE.search(normalized):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Se detectó pregunta o frase conversacional; indica una orden directa.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )
        if cls._HESITATION_RE.search(normalized):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Instrucción rechazada por duda o indecisión.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        disj_parts = [p.strip() for p in cls._DISJUNCTION_RE.split(normalized) if p.strip()]
        if len(disj_parts) >= 2:
            option_hits = sum(
                1
                for p in disj_parts
                if cls._detectar_intencion_clausula(p) is not None or cls._DIR_HINT_RE.search(p)
            )
            if option_hits >= 2:
                return cls._rechazar(
                    transcripcion=transcripcion,
                    motivo="Instrucción rechazada por disyunción ('o'); elige solo una acción.",
                    proveedor=proveedor,
                    latencia_ms=latencia_ms,
                )

        if cls._OPPOSITE_MARKER_RE.search(normalized) and cls._NO_UNIQUE_OPPOSITE_RE.search(normalized):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="La acción mencionada no posee un opuesto único en el catálogo.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        if cls._AMBIGUOUS_RE.search(normalized):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Instrucción imprecisa; especifica una acción exacta del catálogo.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        if cls._TURN_VERB_RE.search(normalized) and not cls._LEFT_RIGHT_RE.search(normalized):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Falta especificar sentido de giro (izquierda o derecha).",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        if re.search(r"\bdiagonal\b", normalized) and not cls._LEFT_RIGHT_RE.search(normalized):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Falta especificar dirección de diagonal (izquierda o derecha).",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        if cls._ARM_OBJ_RE.search(normalized) and (
            cls._ARM_VAGUE_RE.search(normalized) or not cls._ARM_SENSE_RE.search(normalized)
        ):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Falta especificar si deseas alzar o bajar el brazo/pala.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        if cls._detectar_multi_orden(normalized):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Se detectaron múltiples órdenes en una sola frase; solicita una a la vez.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        raw_codigo = raw_payload.get("codigo")
        if isinstance(raw_codigo, bool) or not isinstance(raw_codigo, int):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Código de comando inválido (debe ser un entero del catálogo).",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )
        if raw_codigo not in catalogo_por_codigo:
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo=f"El código {raw_codigo} no existe o está inactivo en el catálogo de esta unidad.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        raw_duracion = raw_payload.get("duracion_ms")
        if isinstance(raw_duracion, bool) or not isinstance(raw_duracion, int):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Duración inválida (se requiere entero en milisegundos).",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )
        if raw_duracion < cls.MIN_DURACION_MS or raw_duracion > cls.MAX_DURACION_MS:
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo=f"Duración {raw_duracion} ms fuera del rango seguro ({cls.MIN_DURACION_MS}-{cls.MAX_DURACION_MS} ms).",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        return {
            "valido": True,
            "transcripcion": transcripcion,
            "codigo": raw_codigo,
            "nombre_comando": catalogo_por_codigo[raw_codigo],
            "duracion_ms": raw_duracion,
            "motivo_rechazo": None,
            "proveedor": proveedor,
            "latencia_ms": max(0, int(latencia_ms)),
        }

    @staticmethod
    def construir_prompt_sistema(catalogo: Sequence[Tuple[int, str, str]]) -> str:
        """Construye el prompt de sistema con el catálogo activo real de la unidad."""
        lineas: List[str] = [
            f"- Código {cod} ({nombre}): {desc}" for cod, nombre, desc in catalogo
        ]
        codigos = ", ".join(str(cod) for cod, _, _ in catalogo)
        return (
            "Eres un clasificador estricto de comandos de voz en español para un vehículo IoT. "
            "Responde ÚNICAMENTE con un objeto JSON válido con las claves exactas: "
            '{"valido": bool, "transcripcion": str, "codigo": int|null, "duracion_ms": int, "motivo_rechazo": str|null}. '
            f"Códigos activos permitidos: [{codigos}].\n"
            + "\n".join(lineas)
            + "\nReglas: duracion_ms debe ser un entero entre 500 y 1000 si valido=true (0 si valido=false). "
            "Rechaza con valido=false cualquier ambigüedad, pregunta, negación, disyunción o múltiples órdenes."
        )
