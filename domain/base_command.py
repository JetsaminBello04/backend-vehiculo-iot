"""Clase base abstracta de dominio para comandos polimórficos del vehículo IoT."""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional


class ComandoBase(ABC):
    """Define el contrato abstracto de validación, protección y construcción de trama WSS."""

    def __init__(
        self,
        *,
        comando_id: int,
        vehiculo_id: int,
        codigo_logico: int,
        codigo_fisico: int,
        nombre: str,
        categoria: str,
        protegido: bool,
        activo: bool,
        permitido_invitado: bool,
        duracion_ms: Optional[int],
        prioridad: int,
    ) -> None:
        self._comando_id: int = int(comando_id)
        self._vehiculo_id: int = int(vehiculo_id)
        self._codigo_logico: int = int(codigo_logico)
        self._codigo_fisico: int = int(codigo_fisico)
        self._nombre: str = str(nombre)
        self._categoria: str = str(categoria)
        self._protegido: bool = bool(protegido)
        self._activo: bool = bool(activo)
        self._permitido_invitado: bool = bool(permitido_invitado)
        self._duracion_ms: Optional[int] = int(duracion_ms) if duracion_ms else None
        self._prioridad: int = int(prioridad)

    @property
    def comando_id(self) -> int:
        return self._comando_id

    @property
    def codigo_logico(self) -> int:
        return self._codigo_logico

    @property
    def codigo_fisico(self) -> int:
        return self._codigo_fisico

    @property
    def nombre(self) -> str:
        return self._nombre

    @property
    def categoria(self) -> str:
        return self._categoria

    @property
    def protegido(self) -> bool:
        return self._protegido

    @property
    def activo(self) -> bool:
        return self._activo

    @property
    def permitido_invitado(self) -> bool:
        return self._permitido_invitado

    @property
    def duracion_ms(self) -> Optional[int]:
        return self._duracion_ms

    @property
    def prioridad(self) -> int:
        return self._prioridad

    @abstractmethod
    def puede_desactivarse(self) -> bool:
        """Indica si el comando puede deshabilitarse."""

    @abstractmethod
    def puede_eliminarse(self) -> bool:
        """Indica si el comando puede eliminarse del catálogo."""

    @abstractmethod
    def es_protegido_para_operador(self) -> bool:
        """Indica si un operador propietario no puede editarlo ni eliminarlo."""

    @abstractmethod
    def validar_ejecucion(
        self,
        *,
        rol_actor: str,
        capacidad_activa: bool = True,
        base_activa: bool = True,
    ) -> None:
        """Valida polimórficamente si el comando puede despacharse."""

    @abstractmethod
    def construir_payload(
        self,
        *,
        evento_id: int,
        vehiculo_id: int,
        origen: str,
        timestamp: str,
        duracion_ms_override: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Construye la trama WebSocket estandarizada para navegadores, Gemelo 3D y hardware."""

    def validar_actualizacion(
        self,
        *,
        activo: bool,
        codigo_fisico: int,
        duracion_ms: Optional[int],
    ) -> None:
        """Permite sobrescritura de protección en comandos críticos."""
        return None
