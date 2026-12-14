"""Entidades de dominio encapsuladas con atributos privados y @property de solo lectura."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


class UsuarioEntity:
    """Cuenta de usuario del sistema (`ADMIN`, `OPERADOR` o `INVITADO`)."""

    def __init__(
        self,
        id: int,
        nombre: str,
        email: str,
        password_hash: str,
        rol: str,
        activo: bool = True,
        version_token: int = 1,
        creado_en: Optional[datetime] = None,
        reserva_id: Optional[int] = None,
        vehiculo_invitado_id: Optional[int] = None,
        identificador_visitante: Optional[str] = None,
    ) -> None:
        self._id: int = int(id)
        self._nombre: str = str(nombre).strip()
        self._email: str = str(email).strip().lower()
        self._password_hash: str = str(password_hash)
        self._rol: str = str(rol).strip().upper()
        self._activo: bool = bool(activo)
        self._version_token: int = max(1, int(version_token))
        self._creado_en: datetime = creado_en or datetime.now(timezone.utc)
        self._reserva_id: Optional[int] = int(reserva_id) if reserva_id is not None else None
        self._vehiculo_invitado_id: Optional[int] = (
            int(vehiculo_invitado_id) if vehiculo_invitado_id is not None else None
        )
        self._identificador_visitante: Optional[str] = identificador_visitante

    @property
    def id(self) -> int:
        return self._id

    @property
    def nombre(self) -> str:
        return self._nombre

    @property
    def email(self) -> str:
        return self._email

    @property
    def password_hash(self) -> str:
        return self._password_hash

    @property
    def rol(self) -> str:
        return self._rol

    @property
    def activo(self) -> bool:
        return self._activo

    @property
    def version_token(self) -> int:
        return self._version_token

    @property
    def creado_en(self) -> datetime:
        return self._creado_en

    @property
    def reserva_id(self) -> Optional[int]:
        return self._reserva_id

    @property
    def vehiculo_invitado_id(self) -> Optional[int]:
        return self._vehiculo_invitado_id

    @property
    def identificador_visitante(self) -> Optional[str]:
        return self._identificador_visitante

    def es_admin(self) -> bool:
        return self._rol == "ADMIN"

    def es_operador(self) -> bool:
        return self._rol == "OPERADOR"

    def es_invitado(self) -> bool:
        return self._rol == "INVITADO"

    def with_guest_context(
        self,
        *,
        reserva_id: int,
        vehiculo_id: int,
        identificador_visitante: str,
    ) -> "UsuarioEntity":
        """Retorna una copia con el contexto de reserva de exhibición vinculado al JWT."""
        return UsuarioEntity(
            id=self._id,
            nombre=self._nombre,
            email=self._email,
            password_hash=self._password_hash,
            rol=self._rol,
            activo=self._activo,
            version_token=self._version_token,
            creado_en=self._creado_en,
            reserva_id=reserva_id,
            vehiculo_invitado_id=vehiculo_id,
            identificador_visitante=identificador_visitante,
        )

    def to_public_dict(self) -> Dict[str, Any]:
        return {
            "id": self._id,
            "nombre": self._nombre,
            "email": self._email,
            "rol": self._rol,
            "activo": self._activo,
            "creado_en": self._creado_en.isoformat(),
        }


class CapacidadModeloEntity:
    """Capacidad física de fábrica definida sobre un modelo comercial."""

    def __init__(
        self,
        id: int,
        modelo_id: int,
        codigo_fisico: int,
        nombre_base: str,
        descripcion: str = "",
        categoria: str = "DESPLAZAMIENTO",
        admite_pulso: bool = True,
        habilitado_invitado_base: bool = False,
        activo: bool = True,
    ) -> None:
        self._id: int = int(id)
        self._modelo_id: int = int(modelo_id)
        self._codigo_fisico: int = int(codigo_fisico)
        self._nombre_base: str = str(nombre_base).strip()
        self._descripcion: str = str(descripcion or "").strip()
        self._categoria: str = str(categoria or "DESPLAZAMIENTO").strip().upper()
        self._admite_pulso: bool = bool(admite_pulso)
        self._habilitado_invitado_base: bool = bool(habilitado_invitado_base)
        self._activo: bool = bool(activo)

    @property
    def id(self) -> int:
        return self._id

    @property
    def modelo_id(self) -> int:
        return self._modelo_id

    @property
    def codigo_fisico(self) -> int:
        return self._codigo_fisico

    @property
    def nombre_base(self) -> str:
        return self._nombre_base

    @property
    def descripcion(self) -> str:
        return self._descripcion

    @property
    def categoria(self) -> str:
        return self._categoria

    @property
    def admite_pulso(self) -> bool:
        return self._admite_pulso

    @property
    def habilitado_invitado_base(self) -> bool:
        return self._habilitado_invitado_base

    @property
    def activo(self) -> bool:
        return self._activo

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self._id,
            "modelo_id": self._modelo_id,
            "codigo_fisico": self._codigo_fisico,
            "nombre_base": self._nombre_base,
            "descripcion": self._descripcion,
            "categoria": self._categoria,
            "admite_pulso": self._admite_pulso,
            "habilitado_invitado_base": self._habilitado_invitado_base,
            "activo": self._activo,
        }


class ModeloEntity:
    """Modelo comercial de vehículo IoT y sus capacidades físicas."""

    def __init__(
        self,
        id: int,
        clave_modelo: str,
        nombre_comercial: str,
        descripcion: str = "",
        url_ilustracion: Optional[str] = None,
        especificaciones_json: Optional[Any] = None,
        activo: bool = True,
        creado_en: Optional[datetime] = None,
        capacidades: Optional[List[CapacidadModeloEntity]] = None,
    ) -> None:
        self._id: int = int(id)
        self._clave_modelo: str = str(clave_modelo).strip()
        self._nombre_comercial: str = str(nombre_comercial).strip()
        self._descripcion: str = str(descripcion or "").strip()
        self._url_ilustracion: Optional[str] = url_ilustracion
        self._especificaciones_json: Optional[Any] = especificaciones_json
        self._activo: bool = bool(activo)
        self._creado_en: datetime = creado_en or datetime.now(timezone.utc)
        self._capacidades: List[CapacidadModeloEntity] = list(capacidades or [])

    @property
    def id(self) -> int:
        return self._id

    @property
    def clave_modelo(self) -> str:
        return self._clave_modelo

    @property
    def nombre_comercial(self) -> str:
        return self._nombre_comercial

    @property
    def descripcion(self) -> str:
        return self._descripcion

    @property
    def url_ilustracion(self) -> Optional[str]:
        return self._url_ilustracion

    @property
    def especificaciones_json(self) -> Optional[Any]:
        return self._especificaciones_json

    @property
    def activo(self) -> bool:
        return self._activo

    @property
    def capacidades(self) -> List[CapacidadModeloEntity]:
        return list(self._capacidades)

    def to_dict(self, include_capacidades: bool = False) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "id": self._id,
            "clave_modelo": self._clave_modelo,
            "nombre_comercial": self._nombre_comercial,
            "descripcion": self._descripcion,
            "url_ilustracion": self._url_ilustracion,
            "especificaciones_json": self._especificaciones_json,
            "activo": self._activo,
            "creado_en": self._creado_en.isoformat(),
        }
        if include_capacidades:
            payload["capacidades"] = [c.to_dict() for c in self._capacidades]
        return payload


class VehiculoEntity:
    """Unidad vehicular IoT registrada en inventario comercial."""

    def __init__(
        self,
        id: int,
        nombre: str,
        modelo_texto: str = "",
        estado_comercial: str = "DISPONIBLE",
        modelo_id: Optional[int] = None,
        numero_serie: Optional[str] = None,
        controlador_hw: str = "ESP32",
        descripcion: str = "",
        propietario_id: Optional[int] = None,
        activo: bool = True,
        dado_baja_en: Optional[datetime] = None,
        creado_en: Optional[datetime] = None,
        clave_modelo: Optional[str] = None,
        url_ilustracion: Optional[str] = None,
        propietario_nombre: Optional[str] = None,
        propietario_email: Optional[str] = None,
    ) -> None:
        self._id: int = int(id)
        self._nombre: str = str(nombre).strip()
        self._modelo_id: Optional[int] = int(modelo_id) if modelo_id is not None else None
        self._modelo_texto: str = str(modelo_texto or "").strip()
        self._numero_serie: Optional[str] = numero_serie
        self._controlador_hw: str = str(controlador_hw or "ESP32").strip()
        self._descripcion: str = str(descripcion or "").strip()
        self._estado_comercial: str = str(estado_comercial or "DISPONIBLE").strip().upper()
        self._propietario_id: Optional[int] = (
            int(propietario_id) if propietario_id is not None else None
        )
        self._activo: bool = bool(activo)
        self._dado_baja_en: Optional[datetime] = dado_baja_en
        self._creado_en: datetime = creado_en or datetime.now(timezone.utc)
        self._clave_modelo: Optional[str] = clave_modelo
        self._url_ilustracion: Optional[str] = url_ilustracion
        self._propietario_nombre: Optional[str] = propietario_nombre
        self._propietario_email: Optional[str] = propietario_email

    @property
    def id(self) -> int:
        return self._id

    @property
    def nombre(self) -> str:
        return self._nombre

    @property
    def modelo_id(self) -> Optional[int]:
        return self._modelo_id

    @property
    def modelo_texto(self) -> str:
        return self._modelo_texto

    @property
    def numero_serie(self) -> Optional[str]:
        return self._numero_serie

    @property
    def controlador_hw(self) -> str:
        return self._controlador_hw

    @property
    def descripcion(self) -> str:
        return self._descripcion

    @property
    def estado_comercial(self) -> str:
        return self._estado_comercial

    @property
    def propietario_id(self) -> Optional[int]:
        return self._propietario_id

    @property
    def activo(self) -> bool:
        return self._activo

    @property
    def dado_baja_en(self) -> Optional[datetime]:
        return self._dado_baja_en

    @property
    def clave_modelo(self) -> Optional[str]:
        return self._clave_modelo

    @property
    def url_ilustracion(self) -> Optional[str]:
        return self._url_ilustracion

    def esta_activa(self) -> bool:
        return self._activo and self._estado_comercial != "INACTIVO"

    def es_propia_de_cliente(self) -> bool:
        return self._estado_comercial == "VENDIDO" or self._propietario_id is not None

    def to_dict(
        self,
        *,
        sanitized_guest: bool = False,
        hw_en_linea: bool = False,
        soporte_activo: bool = False,
        reserva_activa: bool = False,
    ) -> Dict[str, Any]:
        base: Dict[str, Any] = {
            "id": self._id,
            "nombre": self._nombre,
            "modelo_id": self._modelo_id,
            "modelo": self._modelo_texto,
            "clave_modelo": self._clave_modelo,
            "url_ilustracion": self._url_ilustracion,
            "descripcion": self._descripcion,
            "estado": self._estado_comercial,
            "estado_comercial": self._estado_comercial,
            "activo": self._activo,
            "hw_en_linea": bool(hw_en_linea),
            "creado_en": self._creado_en.isoformat(),
        }
        if not sanitized_guest:
            base.update(
                {
                    "numero_serie": self._numero_serie,
                    "controlador_hw": self._controlador_hw,
                    "propietario_id": self._propietario_id,
                    "propietario_nombre": self._propietario_nombre,
                    "propietario_email": self._propietario_email,
                    "soporte_activo": bool(soporte_activo),
                    "reserva_invitado_activa": bool(reserva_activa),
                    "dado_baja_en": self._dado_baja_en.isoformat() if self._dado_baja_en else None,
                }
            )
        return base


class TrazabilidadPropietarioEntity:
    """Registro histórico de asignación o cambio de propietario de una unidad."""

    def __init__(
        self,
        id: int,
        vehiculo_id: int,
        propietario_anterior_id: Optional[int],
        propietario_nuevo_id: Optional[int],
        asignado_por_id: Optional[int],
        motivo: str,
        asignado_en: Optional[datetime] = None,
        propietario_anterior_nombre: Optional[str] = None,
        propietario_nuevo_nombre: Optional[str] = None,
        asignado_por_nombre: Optional[str] = None,
    ) -> None:
        self._id: int = int(id)
        self._vehiculo_id: int = int(vehiculo_id)
        self._propietario_anterior_id: Optional[int] = propietario_anterior_id
        self._propietario_nuevo_id: Optional[int] = propietario_nuevo_id
        self._asignado_por_id: Optional[int] = asignado_por_id
        self._motivo: str = str(motivo or "").strip()
        self._asignado_en: datetime = asignado_en or datetime.now(timezone.utc)
        self._propietario_anterior_nombre: Optional[str] = propietario_anterior_nombre
        self._propietario_nuevo_nombre: Optional[str] = propietario_nuevo_nombre
        self._asignado_por_nombre: Optional[str] = asignado_por_nombre

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self._id,
            "vehiculo_id": self._vehiculo_id,
            "propietario_anterior_id": self._propietario_anterior_id,
            "propietario_anterior_nombre": self._propietario_anterior_nombre,
            "propietario_nuevo_id": self._propietario_nuevo_id,
            "propietario_nuevo_nombre": self._propietario_nuevo_nombre,
            "asignado_por_id": self._asignado_por_id,
            "asignado_por_nombre": self._asignado_por_nombre,
            "motivo": self._motivo,
            "asignado_en": self._asignado_en.isoformat(),
        }


class ComandoUnidadEntity:
    """Comando base continuo o preset temporizado asociado a una unidad."""

    def __init__(
        self,
        id: int,
        vehiculo_id: int,
        codigo_logico: int,
        codigo_fisico: int,
        nombre: str,
        categoria: str = "DESPLAZAMIENTO",
        protegido: bool = False,
        activo: bool = True,
        permitido_invitado: bool = False,
        duracion_ms: Optional[int] = None,
        descripcion: str = "",
        capacidad_activa: bool = True,
        base_activa: bool = True,
    ) -> None:
        self._id: int = int(id)
        self._vehiculo_id: int = int(vehiculo_id)
        self._codigo_logico: int = int(codigo_logico)
        self._codigo_fisico: int = int(codigo_fisico)
        self._nombre: str = str(nombre).strip()
        self._categoria: str = str(categoria or "DESPLAZAMIENTO").strip().upper()
        self._protegido: bool = bool(protegido)
        self._activo: bool = bool(activo)
        self._permitido_invitado: bool = bool(permitido_invitado)
        self._duracion_ms: Optional[int] = (
            int(duracion_ms) if duracion_ms is not None and int(duracion_ms) > 0 else None
        )
        self._descripcion: str = str(descripcion or "").strip()
        self._capacidad_activa: bool = bool(capacidad_activa)
        self._base_activa: bool = bool(base_activa)

    @property
    def id(self) -> int:
        return self._id

    @property
    def vehiculo_id(self) -> int:
        return self._vehiculo_id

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
    def descripcion(self) -> str:
        return self._descripcion

    @property
    def capacidad_activa(self) -> bool:
        return self._capacidad_activa

    @property
    def base_activa(self) -> bool:
        return self._base_activa

    def es_preset(self) -> bool:
        return self._duracion_ms is not None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self._id,
            "vehiculo_id": self._vehiculo_id,
            "codigo": self._codigo_logico,
            "codigo_logico": self._codigo_logico,
            "codigo_fisico": self._codigo_fisico,
            "nombre": self._nombre,
            "descripcion": self._descripcion,
            "categoria": self._categoria,
            "protegido": self._protegido,
            "duracion_ms": self._duracion_ms,
            "permitido_invitado": self._permitido_invitado,
            "activo": self._activo,
            "capacidad_activa": self._capacidad_activa,
            "base_activa": self._base_activa,
        }


class HistorialComandoEntity:
    """Registro de comando ejecutado sobre una unidad."""

    def __init__(
        self,
        id: int,
        vehiculo_id: int,
        comando_id: Optional[int],
        usuario_id: Optional[int],
        codigo_fisico: int,
        origen: str,
        estado: str = "ACEPTADO",
        duracion_ms: Optional[int] = None,
        creado_en: Optional[datetime] = None,
        nombre_comando: Optional[str] = None,
        codigo_logico: Optional[int] = None,
    ) -> None:
        self._id: int = int(id)
        self._vehiculo_id: int = int(vehiculo_id)
        self._comando_id: Optional[int] = int(comando_id) if comando_id is not None else None
        self._usuario_id: Optional[int] = int(usuario_id) if usuario_id is not None else None
        self._codigo_fisico: int = int(codigo_fisico)
        self._origen: str = str(origen).strip().upper()
        self._estado: str = str(estado).strip().upper()
        self._duracion_ms: Optional[int] = int(duracion_ms) if duracion_ms is not None else None
        self._creado_en: datetime = creado_en or datetime.now(timezone.utc)
        self._nombre_comando: Optional[str] = nombre_comando
        self._codigo_logico: int = int(codigo_logico) if codigo_logico is not None else self._codigo_fisico

    @property
    def id(self) -> int:
        return self._id

    @property
    def vehiculo_id(self) -> int:
        return self._vehiculo_id

    @property
    def origen(self) -> str:
        return self._origen

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self._id,
            "vehiculo_id": self._vehiculo_id,
            "comando_id": self._comando_id,
            "usuario_id": self._usuario_id,
            "codigo_comando": self._codigo_logico,
            "codigo_fisico": self._codigo_fisico,
            "nombre_comando": self._nombre_comando,
            "origen": self._origen,
            "estado": self._estado,
            "duracion_ms": self._duracion_ms,
            "creado_en": self._creado_en.isoformat(),
        }


class PasoRutinaEntity:
    """Paso ordenado de una rutina autónoma (`duracion_ms` + `pausa_ms`)."""

    def __init__(
        self,
        id: int,
        rutina_id: int,
        orden: int,
        comando_id: int,
        duracion_ms: int,
        pausa_ms: int = 0,
        nombre_comando: Optional[str] = None,
        codigo_fisico: Optional[int] = None,
        codigo_logico: Optional[int] = None,
    ) -> None:
        self._id: int = int(id)
        self._rutina_id: int = int(rutina_id)
        self._orden: int = int(orden)
        self._comando_id: int = int(comando_id)
        self._duracion_ms: int = int(duracion_ms)
        self._pausa_ms: int = int(pausa_ms)
        self._nombre_comando: Optional[str] = nombre_comando
        self._codigo_fisico: int = int(codigo_fisico) if codigo_fisico is not None else int(comando_id)
        self._codigo_logico: int = int(codigo_logico) if codigo_logico is not None else self._codigo_fisico

    @property
    def id(self) -> int:
        return self._id

    @property
    def rutina_id(self) -> int:
        return self._rutina_id

    @property
    def orden(self) -> int:
        return self._orden

    @property
    def comando_id(self) -> int:
        return self._comando_id

    @property
    def duracion_ms(self) -> int:
        return self._duracion_ms

    @property
    def pausa_ms(self) -> int:
        return self._pausa_ms

    @property
    def codigo_fisico(self) -> int:
        return self._codigo_fisico

    @property
    def nombre_comando(self) -> Optional[str]:
        return self._nombre_comando

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self._id,
            "rutina_id": self._rutina_id,
            "orden": self._orden,
            "comando_id": self._comando_id,
            "codigo_fisico": self._codigo_fisico,
            "codigo_logico": self._codigo_logico,
            "nombre_comando": self._nombre_comando,
            "duracion_ms": self._duracion_ms,
            "pausa_ms": self._pausa_ms,
        }


class RutinaEntity:
    """Secuencia autónoma (`FABRICA` o `PRIVADA`) con cálculo encapsulado de duración total."""

    def __init__(
        self,
        id: int,
        vehiculo_id: int,
        nombre: str,
        descripcion: str = "",
        ambito: str = "FABRICA",
        propietario_id: Optional[int] = None,
        modelo_id: Optional[int] = None,
        activo: bool = True,
        creado_en: Optional[datetime] = None,
        pasos: Optional[List[PasoRutinaEntity]] = None,
    ) -> None:
        self._id: int = int(id)
        self._vehiculo_id: int = int(vehiculo_id)
        self._nombre: str = str(nombre).strip()
        self._descripcion: str = str(descripcion or "").strip()
        self._ambito: str = str(ambito or "FABRICA").strip().upper()
        self._propietario_id: Optional[int] = (
            int(propietario_id) if propietario_id is not None else None
        )
        self._modelo_id: Optional[int] = int(modelo_id) if modelo_id is not None else None
        self._activo: bool = bool(activo)
        self._creado_en: datetime = creado_en or datetime.now(timezone.utc)
        self._pasos: List[PasoRutinaEntity] = sorted(
            list(pasos or []),
            key=lambda p: p.orden,
        )

    @property
    def id(self) -> int:
        return self._id

    @property
    def vehiculo_id(self) -> int:
        return self._vehiculo_id

    @property
    def nombre(self) -> str:
        return self._nombre

    @property
    def descripcion(self) -> str:
        return self._descripcion

    @property
    def ambito(self) -> str:
        return self._ambito

    @property
    def propietario_id(self) -> Optional[int]:
        return self._propietario_id

    @property
    def activo(self) -> bool:
        return self._activo

    @property
    def pasos(self) -> List[PasoRutinaEntity]:
        return list(self._pasos)

    @property
    def duracion_total_ms(self) -> int:
        return sum(p.duracion_ms + p.pausa_ms for p in self._pasos)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self._id,
            "vehiculo_id": self._vehiculo_id,
            "modelo_id": self._modelo_id,
            "nombre": self._nombre,
            "descripcion": self._descripcion,
            "ambito": self._ambito,
            "propietario_id": self._propietario_id,
            "activo": self._activo,
            "duracion_total_ms": self.duracion_total_ms,
            "creado_en": self._creado_en.isoformat(),
            "pasos": [p.to_dict() for p in self._pasos],
        }


class ReservaExhibicionEntity:
    """Reserva exclusiva temporal de un visitante en una unidad en EXHIBICION."""

    def __init__(
        self,
        id: int,
        vehiculo_id: int,
        identificador_visitante: str,
        estado: str,
        duracion_seg: int,
        inicia_en: datetime,
        expira_en: datetime,
        usuario_invitado_id: Optional[int] = None,
        cerrada_en: Optional[datetime] = None,
        vehiculo_nombre: Optional[str] = None,
    ) -> None:
        self._id: int = int(id)
        self._vehiculo_id: int = int(vehiculo_id)
        self._usuario_invitado_id: Optional[int] = usuario_invitado_id
        self._identificador_visitante: str = str(identificador_visitante).strip()
        self._estado: str = str(estado).strip().upper()
        self._duracion_seg: int = int(duracion_seg)
        self._inicia_en: datetime = (
            inicia_en if inicia_en.tzinfo else inicia_en.replace(tzinfo=timezone.utc)
        )
        self._expira_en: datetime = (
            expira_en if expira_en.tzinfo else expira_en.replace(tzinfo=timezone.utc)
        )
        self._cerrada_en: Optional[datetime] = cerrada_en
        self._vehiculo_nombre: Optional[str] = vehiculo_nombre

    @property
    def id(self) -> int:
        return self._id

    @property
    def vehiculo_id(self) -> int:
        return self._vehiculo_id

    @property
    def identificador_visitante(self) -> str:
        return self._identificador_visitante

    @property
    def estado(self) -> str:
        return self._estado

    @property
    def duracion_seg(self) -> int:
        return self._duracion_seg

    @property
    def expira_en(self) -> datetime:
        return self._expira_en

    @property
    def segundos_restantes(self) -> int:
        if self._estado != "ACTIVA":
            return 0
        delta = (self._expira_en - datetime.now(timezone.utc)).total_seconds()
        return max(0, int(delta))

    def esta_vigente(self) -> bool:
        return self._estado == "ACTIVA" and self.segundos_restantes > 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self._id,
            "vehiculo_id": self._vehiculo_id,
            "vehiculo_nombre": self._vehiculo_nombre,
            "identificador_visitante": self._identificador_visitante,
            "estado": self._estado,
            "duracion_seg": self._duracion_seg,
            "segundos_restantes": self.segundos_restantes,
            "inicia_en": self._inicia_en.isoformat(),
            "expira_en": self._expira_en.isoformat(),
            "cerrada_en": self._cerrada_en.isoformat() if self._cerrada_en else None,
        }


class PaseSoporteEntity:
    """Autorización temporal otorgada por el propietario al ADMIN sobre una unidad VENDIDO."""

    def __init__(
        self,
        id: int,
        vehiculo_id: int,
        propietario_id: int,
        motivo: str,
        estado: str,
        duracion_min: int,
        inicia_en: datetime,
        expira_en: datetime,
        admin_autorizado_id: Optional[int] = None,
        revocado_en: Optional[datetime] = None,
        vehiculo_nombre: Optional[str] = None,
        propietario_nombre: Optional[str] = None,
    ) -> None:
        self._id: int = int(id)
        self._vehiculo_id: int = int(vehiculo_id)
        self._propietario_id: int = int(propietario_id)
        self._admin_autorizado_id: Optional[int] = admin_autorizado_id
        self._motivo: str = str(motivo).strip()
        self._estado: str = str(estado).strip().upper()
        self._duracion_min: int = int(duracion_min)
        self._inicia_en: datetime = (
            inicia_en if inicia_en.tzinfo else inicia_en.replace(tzinfo=timezone.utc)
        )
        self._expira_en: datetime = (
            expira_en if expira_en.tzinfo else expira_en.replace(tzinfo=timezone.utc)
        )
        self._revocado_en: Optional[datetime] = revocado_en
        self._vehiculo_nombre: Optional[str] = vehiculo_nombre
        self._propietario_nombre: Optional[str] = propietario_nombre

    @property
    def id(self) -> int:
        return self._id

    @property
    def vehiculo_id(self) -> int:
        return self._vehiculo_id

    @property
    def propietario_id(self) -> int:
        return self._propietario_id

    @property
    def admin_autorizado_id(self) -> Optional[int]:
        return self._admin_autorizado_id

    @property
    def estado(self) -> str:
        return self._estado

    @property
    def expira_en(self) -> datetime:
        return self._expira_en

    def esta_vigente(self, admin_id: Optional[int] = None) -> bool:
        if self._estado != "ACTIVO" or self._expira_en <= datetime.now(timezone.utc):
            return False
        if admin_id is not None and self._admin_autorizado_id is not None:
            return int(self._admin_autorizado_id) == int(admin_id)
        return True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self._id,
            "vehiculo_id": self._vehiculo_id,
            "vehiculo_nombre": self._vehiculo_nombre,
            "propietario_id": self._propietario_id,
            "propietario_nombre": self._propietario_nombre,
            "admin_autorizado_id": self._admin_autorizado_id,
            "motivo": self._motivo,
            "estado": self._estado,
            "duracion_min": self._duracion_min,
            "inicia_en": self._inicia_en.isoformat(),
            "expira_en": self._expira_en.isoformat(),
            "revocado_en": self._revocado_en.isoformat() if self._revocado_en else None,
        }


class EventoAuditoriaEntity:
    """Registro de bitácora de auditoría sanitizada."""

    def __init__(
        self,
        id: int,
        usuario_id: Optional[int],
        rol_actor: str,
        accion: str,
        recurso_tipo: str,
        recurso_id: Optional[str] = None,
        resultado: str = "EXITO",
        detalle_json: Optional[Any] = None,
        creado_en: Optional[datetime] = None,
    ) -> None:
        self._id: int = int(id)
        self._usuario_id: Optional[int] = usuario_id
        self._rol_actor: str = str(rol_actor).strip().upper()
        self._accion: str = str(accion).strip().upper()
        self._recurso_tipo: str = str(recurso_tipo).strip().upper()
        self._recurso_id: Optional[str] = str(recurso_id) if recurso_id is not None else None
        self._resultado: str = str(resultado).strip().upper()
        self._detalle_json: Optional[Any] = detalle_json
        self._creado_en: datetime = creado_en or datetime.now(timezone.utc)

    @property
    def id(self) -> int:
        return self._id

    @property
    def accion(self) -> str:
        return self._accion

    @property
    def rol_actor(self) -> str:
        return self._rol_actor

    @property
    def recurso_tipo(self) -> str:
        return self._recurso_tipo

    @property
    def resultado(self) -> str:
        return self._resultado

    @property
    def creado_en(self) -> datetime:
        return self._creado_en

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self._id,
            "usuario_id": self._usuario_id,
            "rol_actor": self._rol_actor,
            "accion": self._accion,
            "recurso_tipo": self._recurso_tipo,
            "recurso_id": self._recurso_id,
            "resultado": self._resultado,
            "detalle": self._detalle_json,
            "creado_en": self._creado_en.isoformat(),
        }
