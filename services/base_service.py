"""Clase abstracta base para servicios de dominio de la plataforma IoT."""

from abc import ABC, abstractmethod


class BaseService(ABC):
    """Contrato común para todos los servicios de negocio."""

    @property
    @abstractmethod
    def service_name(self) -> str:
        """Identificador único del servicio."""
