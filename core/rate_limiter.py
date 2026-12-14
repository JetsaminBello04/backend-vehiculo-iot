"""Limitador de tasa por ventana deslizante en memoria (nunca bloquea DETENER)."""

from collections import defaultdict, deque
import time
from typing import Deque, Dict, Tuple


class RateLimiter:
    """Controla la frecuencia máxima de solicitudes por clave en una ventana deslizante."""

    def __init__(self) -> None:
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)

    def check_and_record(
        self,
        key: str,
        limit: int,
        window_seconds: float = 60.0,
    ) -> Tuple[bool, int]:
        """Retorna `(permitido, retry_after_seg)` registrando la marca de tiempo si se permite."""
        now = time.monotonic()
        bucket = self._buckets[key]
        cutoff = now - window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= max(1, int(limit)):
            retry_after = max(1, int(window_seconds - (now - bucket[0])))
            return False, retry_after

        bucket.append(now)
        return True, 0

    def reset(self) -> None:
        """Limpia todos los contadores en memoria (útil para pruebas automatizadas)."""
        self._buckets.clear()
