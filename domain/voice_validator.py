"""Validador determinista de seguridad para propuestas multimodales de voz IA."""

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple
import unicodedata


class ValidadorDeterministaVoz:
    """Aplica doble validación independiente del LLM sobre propuestas JSON de comandos de voz."""

    MIN_DURACION_MS = 500
    MAX_DURACION_MS = 1000
    STOP_CODE = 12

    _INTENT_TO_CODE: Dict[str, int] = {
        "avanzar": 1,
        "retroceder": 2,
        "girar_izquierda": 3,
        "girar_derecha": 4,
        "alzar": 5,
        "bajar": 6,
        "diagonal_derecha": 7,
        "diagonal_izquierda": 8,
        "luces": 9,
        "sonido": 10,
        "rutina": 11,
        "detener": 12,
        "encender": 13,
        "apagar": 14,
    }
    _OPPOSITE_CODES: Dict[int, int] = {
        1: 2,
        2: 1,
        3: 4,
        4: 3,
        5: 6,
        6: 5,
        7: 8,
        8: 7,
        13: 14,
        14: 13,
    }

    _NEGATION_RE = re.compile(
        r"\b(no|nunca|jamas|tampoco|evita|prohibido|sin|nada de|deja de)\b",
        re.IGNORECASE,
    )
    _IMPLICIT_DARKNESS_RE = re.compile(
        r"\b(no veo|no se ve|no hay luz|no alcanza a ver|sin luz|sin iluminacion|sin visibilidad|"
        r"muy oscuro|demasiado oscuro|esta oscuro|oscuridad|poca luz|falta luz|necesito luz|"
        r"alumbra\w*|ilumina\w*)\b",
        re.IGNORECASE,
    )
    _NEGATED_LIGHTS_RE = re.compile(
        r"\b(?:no|nunca|jamas|deja de|evita|prohibido)\b[^,.]{0,20}"
        r"\b(?:enciend\w*|prend\w*|activ\w*|pon\w*|us\w*|quier\w*)\b[^,.]{0,12}"
        r"\b(?:luces|luz|faros|leds?)\b|"
        r"\bsin\s+(?:luces|faros|leds?)\b|"
        r"\b(?:nunca|jamas|prohibido)\s+(?:luces|luz|faros|leds?)\b",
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
        r"\b(lo contrario|contrario a|contrario de|lo opuesto|opuesto a|opuesto de|"
        r"al reves|inverso|sentido contrario|direccion contraria|sentido opuesto)\b",
        re.IGNORECASE,
    )
    _NO_UNIQUE_OPPOSITE_RE = re.compile(
        r"\b(deten\w*|detente|alto|para\b(?!\s+(?:atras|adelante|arriba|abajo|(?:la\s+)?(?:izquierda|derecha))\b)|"
        r"parar|stop|frena\w*|luces|luz|faros|sonido|claxon|bocina|pita\w*|rutina|demo)\b",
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
        r"\b(alza\w*|sube\w*|subi\w*|eleva\w*|levanta\w*|baja\w*|desciend\w*|descender|suelta\w*|soltar)\b",
        re.IGNORECASE,
    )
    _REPLACEMENT_PREFIX_RE = re.compile(
        r"^en\s+(?:vez|lugar)\s+de\s+.+?(?:,|;)\s*(.+)$",
        re.IGNORECASE,
    )
    _NEGATED_REPLACEMENT_RE = re.compile(
        r"^(?:no|nunca|deja de|evita)\s+(.+?)(?:\s*(?:,|;)\s*(?:mejor|mas bien|solo|solamente|sino)?\s*|\s+\bsino\b\s*(?:mejor|mas bien)?\s*)(.+)$",
        re.IGNORECASE,
    )
    _MID_CORRECTION_RE = re.compile(
        r"^.+?(?:,|;|\s)\s*(?:(?:perdon|espera|olvidalo|corrijo|digo)\b\s*,?|\bno\s*,|\bno\s+(?:mejor|espera|perdon)\b\s*,?)\s*(?:mejor\b\s*,?|mas bien\b\s*,?|espera\b\s*,?)?\s*(.+)$",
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
        if re.search(r"\b(luces|luz|faros|leds?)\b", clausula) or (
            cls._IMPLICIT_DARKNESS_RE.search(clausula) and not cls._NEGATED_LIGHTS_RE.search(clausula)
        ):
            return "luces"
        if re.search(r"\b(sonido|claxon|bocina|pita\w*|haz ruido|avisa\w*)\b", clausula):
            return "sonido"
        if re.search(r"\b(rutina|demo|demostracion)\b", clausula):
            return "rutina"
        if re.search(r"\b(alza\w*|sube\w*|subi\w*|eleva\w*|levanta\w*|recoge\w*)\b", clausula):
            return "alzar"
        if re.search(r"\b(baja\w*|desciend\w*|descender|suelta\w*|soltar|descarga\w*)\b", clausula):
            return "bajar"
        if re.search(r"\b(avanza\w*|adelante)\b", clausula):
            return "avanzar"
        if re.search(r"\b(retroced\w*|atras|reversa)\b", clausula):
            return "retroceder"
        if re.search(r"\bderech", clausula):
            return "girar_derecha"
        if re.search(r"\bizquierd", clausula):
            return "girar_izquierda"
        if cls._TURN_VERB_RE.search(clausula):
            return "girar_incompleto"
        if re.search(r"\b(deten\w*|detente|alto|parar|stop|frena\w*|quieto|chocar)\b", clausula):
            return "detener"
        if re.search(r"\b(enciend\w*|encender|prend\w*|arranca\w*)\b", clausula):
            return "encender"
        if re.search(r"\b(apag\w*|apagar)\b", clausula):
            return "apagar"
        return None

    @classmethod
    def _extraer_autocorreccion(cls, normalized: str) -> Optional[str]:
        """Extrae la cláusula corregida en frases con reemplazo explícito."""
        m_prefix = cls._REPLACEMENT_PREFIX_RE.match(normalized)
        if m_prefix:
            repl = m_prefix.group(1).strip(" ,;")
            return repl or None

        m_mid = cls._MID_CORRECTION_RE.match(normalized)
        if m_mid:
            repl = m_mid.group(1).strip(" ,;")
            return repl or None

        m_neg = cls._NEGATED_REPLACEMENT_RE.match(normalized)
        if m_neg:
            neg_part = m_neg.group(1).strip(" ,;")
            repl = m_neg.group(2).strip(" ,;")
            if not repl or cls._detectar_intencion_clausula(repl) is None:
                return None
            has_explicit_marker = bool(
                re.search(r"\b(mejor|mas bien|solo|solamente|sino)\b", normalized)
            )
            if has_explicit_marker or (
                cls._detectar_intencion_clausula(neg_part) != cls._detectar_intencion_clausula(repl)
            ):
                return repl
        return None

    @classmethod
    def _detectar_contradiccion_opuesta(cls, normalized: str) -> bool:
        """Detecta pares simultáneos mutuamente excluyentes (ej. avanza y retrocede)."""
        clausulas = [
            p.strip()
            for p in re.split(r"\s+\by\b\s+|\s+\be\b\s+|,|;|\bal mismo tiempo\b|\ba la vez\b", normalized)
            if p.strip()
        ]
        codes: List[int] = []
        for clausula in clausulas:
            intent = cls._detectar_intencion_clausula(clausula)
            if intent and intent in cls._INTENT_TO_CODE:
                codes.append(cls._INTENT_TO_CODE[intent])
        for idx, code_a in enumerate(codes):
            opposite = cls._OPPOSITE_CODES.get(code_a)
            if opposite is not None and opposite in codes[idx + 1 :]:
                return True
        return False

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
        corrected = cls._extraer_autocorreccion(normalized)
        eval_text = corrected if corrected and not cls._NEGATION_RE.search(corrected) else normalized

        if cls._NEGATION_RE.search(eval_text):
            is_implicit_darkness = (
                bool(cls._IMPLICIT_DARKNESS_RE.search(eval_text))
                and not cls._NEGATED_LIGHTS_RE.search(eval_text)
                and raw_payload.get("codigo") == 9
            )
            if not is_implicit_darkness:
                return cls._rechazar(
                    transcripcion=transcripcion,
                    motivo="Instrucción rechazada por contener negación o prohibición.",
                    proveedor=proveedor,
                    latencia_ms=latencia_ms,
                )
        if "?" in transcripcion or "¿" in transcripcion or cls._QUESTION_START_RE.search(eval_text):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Se detectó pregunta o frase conversacional; indica una orden directa.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )
        if cls._HESITATION_RE.search(eval_text):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Instrucción rechazada por duda o indecisión.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        disj_parts = [p.strip() for p in cls._DISJUNCTION_RE.split(eval_text) if p.strip()]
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

        expected_opposite: Optional[int] = None
        if cls._OPPOSITE_MARKER_RE.search(eval_text):
            if cls._NO_UNIQUE_OPPOSITE_RE.search(eval_text):
                return cls._rechazar(
                    transcripcion=transcripcion,
                    motivo="La acción mencionada no posee un opuesto único en el catálogo.",
                    proveedor=proveedor,
                    latencia_ms=latencia_ms,
                )
            base_intent = cls._detectar_intencion_clausula(eval_text)
            if base_intent is None:
                return cls._rechazar(
                    transcripcion=transcripcion,
                    motivo="Falta especificar la acción base a la cual aplicar lo contrario.",
                    proveedor=proveedor,
                    latencia_ms=latencia_ms,
                )
            base_code = cls._INTENT_TO_CODE.get(base_intent)
            if base_code is not None:
                expected_opposite = cls._OPPOSITE_CODES.get(base_code)

        if cls._AMBIGUOUS_RE.search(eval_text):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Instrucción imprecisa; especifica una acción exacta del catálogo.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        if cls._TURN_VERB_RE.search(eval_text) and not cls._LEFT_RIGHT_RE.search(eval_text):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Falta especificar sentido de giro (izquierda o derecha).",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        if re.search(r"\bdiagonal\b", eval_text) and not cls._LEFT_RIGHT_RE.search(eval_text):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Falta especificar dirección de diagonal (izquierda o derecha).",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        if cls._ARM_OBJ_RE.search(eval_text) and (
            cls._ARM_VAGUE_RE.search(eval_text) or not cls._ARM_SENSE_RE.search(eval_text)
        ):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Falta especificar si deseas alzar o bajar el brazo/pala.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        if cls._detectar_contradiccion_opuesta(eval_text):
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="Instrucción contradictoria: no se pueden ejecutar acciones opuestas al mismo tiempo.",
                proveedor=proveedor,
                latencia_ms=latencia_ms,
            )

        if cls._detectar_multi_orden(eval_text):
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
        if expected_opposite is not None and raw_codigo != expected_opposite:
            return cls._rechazar(
                transcripcion=transcripcion,
                motivo="La propuesta del modelo no corresponde al comando opuesto solicitado.",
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
            "Eres un clasificador inteligente y estricto de comandos de voz en español para un vehículo IoT. "
            "Responde ÚNICAMENTE con un objeto JSON válido con las claves exactas: "
            '{"valido": bool, "transcripcion": str, "codigo": int|null, "duracion_ms": int, "motivo_rechazo": str|null}. '
            f"Códigos activos permitidos: [{codigos}].\n"
            + "\n".join(lineas)
            + "\nReglas de interpretación:\n"
            "1) duracion_ms debe ser un entero entre 500 y 1000 si valido=true (usa 750 por defecto si no se indica), o 0 si valido=false.\n"
            "2) Frases indirectas o contextuales: si expresan una necesidad inequívoca del entorno aunque no nombren el comando, "
            "mapea al código activo correspondiente (ej. 'está muy oscuro aquí', 'no veo nada', 'falta luz' -> Luces 9; "
            "'avisa que pasamos', 'haz ruido' -> Sonido 10; 'cuidado, vas a chocar', 'quieto' -> Detener 12; "
            "'recoge la tierra' -> Alzar pala 5; 'descarga la tierra' -> Bajar pala 6; 'échate para atrás' -> Retroceder 2).\n"
            "3) Órdenes por opuesto o inverso: resuelve expresiones como 'haz lo contrario a...', 'lo opuesto a...', 'al revés de...' "
            "al comando opuesto único (Avanzar 1 <-> Retroceder 2, Girar izquierda 3 <-> Girar derecha 4, Alzar pala 5 <-> Bajar pala 6, "
            "Diagonal derecha 7 <-> Diagonal izquierda 8, Encender 13 <-> Apagar 14). Rechaza con valido=false si la acción no tiene opuesto único "
            "(Detener, Luces, Sonido, Rutina) o si falta especificar la acción/sentido (ej. 'haz lo contrario a', 'haz lo contrario a girar').\n"
            "4) Autocorrecciones vs contradicciones: si la persona se corrige explícitamente en la misma frase "
            "('no avances, mejor retrocede', 'avanza, perdón, gira a la derecha', 'en vez de subir la pala, bájala'), devuelve la orden final corregida (valido=true). "
            "Rechaza con valido=false contradicciones simultáneas sin corrección ('avanza y retrocede al mismo tiempo', 'sube y baja la pala'), "
            "negaciones puras sin alternativa ('no avances', 'no enciendas las luces'), disyunciones ('avanza o retrocede'), preguntas o ambigüedades reales ('gira', 'haz algo')."
        )
