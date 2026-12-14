"""Subclases polimórficas de ComandoBase y fábrica de comandos de dominio."""

from typing import Any, Dict, Optional

from core.exceptions import (
    CommandInactiveError,
    ForbiddenError,
    ProtectedCommandError,
)
from domain.base_command import ComandoBase
from domain.entities import ComandoUnidadEntity


class ComandoParoEmergencia(ComandoBase):
    """Comando crítico DETENER (código físico 12): indeleble, inmutable y prioritario."""

    _STOP_PHYSICAL_CODE = 12

    def puede_desactivarse(self) -> bool:
        return False

    def puede_eliminarse(self) -> bool:
        return False

    def es_protegido_para_operador(self) -> bool:
        return True

    def validar_actualizacion(
        self,
        *,
        activo: bool,
        codigo_fisico: int,
        duracion_ms: Optional[int],
    ) -> None:
        if (
            (not activo)
            or int(codigo_fisico) != self._STOP_PHYSICAL_CODE
            or (duracion_ms is not None and int(duracion_ms) > 0)
        ):
            raise ProtectedCommandError()

    def validar_ejecucion(
        self,
        *,
        rol_actor: str,
        capacidad_activa: bool = True,
        base_activa: bool = True,
    ) -> None:
        # Regla física de seguridad: DETENER nunca se bloquea.
        return None

    def construir_payload(
        self,
        *,
        evento_id: int,
        vehiculo_id: int,
        origen: str,
        timestamp: str,
        duracion_ms_override: Optional[int] = None,
    ) -> Dict[str, Any]:
        return {
            "evento": "COMANDO_EJECUTADO",
            "evento_id": int(evento_id),
            "vehiculo_id": int(vehiculo_id),
            "comando_id": self._comando_id,
            "codigo": self._codigo_fisico,
            "codigo_logico": self._codigo_logico,
            "codigo_fisico": self._codigo_fisico,
            "nombre": self._nombre,
            "categoria": "EMERGENCIA",
            "origen": origen,
            "duracion_ms": None,
            "prioridad": 1,
            "es_emergencia": True,
            "confirmacion_fisica": False,
            "timestamp": timestamp,
        }


class ComandoContinuoBase(ComandoBase):
    """Comando físico continuo de fábrica (`duracion_ms = None`, gestionado por ADMIN)."""

    def puede_desactivarse(self) -> bool:
        return True

    def puede_eliminarse(self) -> bool:
        return True

    def es_protegido_para_operador(self) -> bool:
        return True

    def _validar_estado_propio(self, *, capacidad_activa: bool) -> None:
        if not capacidad_activa:
            raise CommandInactiveError(
                f"La capacidad física '{self._nombre}' está deshabilitada en el modelo.",
                details={"comando_id": self._comando_id, "codigo_fisico": self._codigo_fisico},
            )
        if not self._activo:
            raise CommandInactiveError(
                f"El comando '{self._nombre}' se encuentra inactivo.",
                details={"comando_id": self._comando_id, "codigo_fisico": self._codigo_fisico},
            )

    def _validar_permiso_invitado(self, rol_actor: str) -> None:
        if str(rol_actor).upper() == "INVITADO" and not self._permitido_invitado:
            raise ForbiddenError(
                f"El comando '{self._nombre}' no está habilitado para invitados.",
                error_code="COMANDO_NO_PERMITIDO_INVITADO",
            )

    def validar_ejecucion(
        self,
        *,
        rol_actor: str,
        capacidad_activa: bool = True,
        base_activa: bool = True,
    ) -> None:
        self._validar_estado_propio(capacidad_activa=capacidad_activa)
        self._validar_permiso_invitado(rol_actor)

    def construir_payload(
        self,
        *,
        evento_id: int,
        vehiculo_id: int,
        origen: str,
        timestamp: str,
        duracion_ms_override: Optional[int] = None,
    ) -> Dict[str, Any]:
        duracion = int(duracion_ms_override) if duracion_ms_override else None
        return {
            "evento": "COMANDO_EJECUTADO",
            "evento_id": int(evento_id),
            "vehiculo_id": int(vehiculo_id),
            "comando_id": self._comando_id,
            "codigo": self._codigo_fisico,
            "codigo_logico": self._codigo_logico,
            "codigo_fisico": self._codigo_fisico,
            "nombre": self._nombre,
            "categoria": self._categoria,
            "origen": origen,
            "duracion_ms": duracion,
            "prioridad": self._prioridad,
            "es_emergencia": False,
            "confirmacion_fisica": False,
            "timestamp": timestamp,
        }


class ComandoPulsoTemporizado(ComandoContinuoBase):
    """Preset temporizado personalizado (`1..10000 ms`, administrable por propietario y ADMIN)."""

    def es_protegido_para_operador(self) -> bool:
        return False

    def validar_ejecucion(
        self,
        *,
        rol_actor: str,
        capacidad_activa: bool = True,
        base_activa: bool = True,
    ) -> None:
        self._validar_estado_propio(capacidad_activa=capacidad_activa)
        if not base_activa:
            raise CommandInactiveError(
                f"El comando base físico #{self._codigo_fisico} de '{self._nombre}' está desactivado.",
                details={"comando_id": self._comando_id, "codigo_fisico": self._codigo_fisico},
            )
        self._validar_permiso_invitado(rol_actor)

    def construir_payload(
        self,
        *,
        evento_id: int,
        vehiculo_id: int,
        origen: str,
        timestamp: str,
        duracion_ms_override: Optional[int] = None,
    ) -> Dict[str, Any]:
        duracion = int(duracion_ms_override) if duracion_ms_override else self._duracion_ms
        return {
            "evento": "COMANDO_EJECUTADO",
            "evento_id": int(evento_id),
            "vehiculo_id": int(vehiculo_id),
            "comando_id": self._comando_id,
            "codigo": self._codigo_fisico,
            "codigo_logico": self._codigo_logico,
            "codigo_fisico": self._codigo_fisico,
            "nombre": self._nombre,
            "categoria": self._categoria,
            "origen": origen,
            "duracion_ms": duracion,
            "prioridad": 2,
            "es_emergencia": False,
            "confirmacion_fisica": False,
            "timestamp": timestamp,
        }


class ComandoFactory:
    """Fábrica polimórfica que instancia la subclase adecuada desde ComandoUnidadEntity."""

    _PRIORIDAD_POR_CATEGORIA = {
        "EMERGENCIA": 1,
        "DESPLAZAMIENTO": 2,
        "MECANISMO": 2,
        "AUXILIAR": 3,
    }

    @classmethod
    def crear(
        cls,
        entity: ComandoUnidadEntity,
        *,
        detener_codigo_fisico: int = 12,
    ) -> ComandoBase:
        kwargs = {
            "comando_id": entity.id,
            "vehiculo_id": entity.vehiculo_id,
            "codigo_logico": entity.codigo_logico,
            "codigo_fisico": entity.codigo_fisico,
            "nombre": entity.nombre,
            "categoria": entity.categoria,
            "protegido": entity.protegido,
            "activo": entity.activo,
            "permitido_invitado": entity.permitido_invitado,
            "duracion_ms": entity.duracion_ms,
            "prioridad": cls._PRIORIDAD_POR_CATEGORIA.get(entity.categoria, 3),
        }
        if entity.duracion_ms is not None:
            return ComandoPulsoTemporizado(**kwargs)
        if entity.codigo_fisico == detener_codigo_fisico or entity.categoria == "EMERGENCIA":
            return ComandoParoEmergencia(**kwargs)
        return ComandoContinuoBase(**kwargs)
