"""Políticas polimórficas de autorización RBAC + BOLA por rol de actor."""

from abc import ABC, abstractmethod
from typing import Any, Dict

from domain.entities import UsuarioEntity, VehiculoEntity


class PoliticaAccesoBase(ABC):
    """Contrato abstracto para reglas de acceso a unidades, comandos y rutinas."""

    @abstractmethod
    def puede_leer_unidad(
        self,
        usuario: UsuarioEntity,
        vehiculo: VehiculoEntity,
        *,
        reserva_activa: bool = False,
    ) -> bool:
        """Indica si el actor puede consultar detalle y catálogo de la unidad."""

    @abstractmethod
    def puede_operar_unidad(
        self,
        usuario: UsuarioEntity,
        vehiculo: VehiculoEntity,
        *,
        tiene_soporte: bool = False,
        reserva_activa: bool = False,
        allow_guest: bool = True,
    ) -> bool:
        """Indica si el actor puede despachar comandos o conectar WSS a la unidad."""

    @abstractmethod
    def puede_gestionar_comando_base(self) -> bool:
        """Indica si puede crear/editar/eliminar comandos base continuos."""

    @abstractmethod
    def puede_gestionar_rutina_ambito(self, ambito: str) -> bool:
        """Indica si puede gestionar rutinas `FABRICA` o `PRIVADA`."""

    @abstractmethod
    def contexto_auditoria(self, usuario: UsuarioEntity) -> Dict[str, Any]:
        """Metadatos estructurados del actor para bitácora."""


class PoliticaAdmin(PoliticaAccesoBase):
    """ADMIN gestiona flota libre y solo opera unidades VENDIDO con pase de soporte activo."""

    def puede_leer_unidad(
        self,
        usuario: UsuarioEntity,
        vehiculo: VehiculoEntity,
        *,
        reserva_activa: bool = False,
    ) -> bool:
        return True

    def puede_operar_unidad(
        self,
        usuario: UsuarioEntity,
        vehiculo: VehiculoEntity,
        *,
        tiene_soporte: bool = False,
        reserva_activa: bool = False,
        allow_guest: bool = True,
    ) -> bool:
        if not vehiculo.esta_activa():
            return False
        if vehiculo.es_propia_de_cliente():
            return bool(tiene_soporte)
        return True

    def puede_gestionar_comando_base(self) -> bool:
        return True

    def puede_gestionar_rutina_ambito(self, ambito: str) -> bool:
        return str(ambito).upper() == "FABRICA"

    def contexto_auditoria(self, usuario: UsuarioEntity) -> Dict[str, Any]:
        return {"rol": "ADMIN", "usuario_id": usuario.id}


class PoliticaOperador(PoliticaAccesoBase):
    """OPERADOR propietario opera exclusivamente sus unidades asignadas y rutinas PRIVADA."""

    def puede_leer_unidad(
        self,
        usuario: UsuarioEntity,
        vehiculo: VehiculoEntity,
        *,
        reserva_activa: bool = False,
    ) -> bool:
        return vehiculo.activo and vehiculo.propietario_id == usuario.id

    def puede_operar_unidad(
        self,
        usuario: UsuarioEntity,
        vehiculo: VehiculoEntity,
        *,
        tiene_soporte: bool = False,
        reserva_activa: bool = False,
        allow_guest: bool = True,
    ) -> bool:
        return vehiculo.esta_activa() and vehiculo.propietario_id == usuario.id

    def puede_gestionar_comando_base(self) -> bool:
        return False

    def puede_gestionar_rutina_ambito(self, ambito: str) -> bool:
        return str(ambito).upper() == "PRIVADA"

    def contexto_auditoria(self, usuario: UsuarioEntity) -> Dict[str, Any]:
        return {"rol": "OPERADOR", "usuario_id": usuario.id}


class PoliticaInvitado(PoliticaAccesoBase):
    """INVITADO opera exclusivamente la unidad reservada en EXHIBICION mientras dure su sesión."""

    def puede_leer_unidad(
        self,
        usuario: UsuarioEntity,
        vehiculo: VehiculoEntity,
        *,
        reserva_activa: bool = False,
    ) -> bool:
        return (
            bool(reserva_activa)
            and usuario.reserva_id is not None
            and usuario.vehiculo_invitado_id == vehiculo.id
        )

    def puede_operar_unidad(
        self,
        usuario: UsuarioEntity,
        vehiculo: VehiculoEntity,
        *,
        tiene_soporte: bool = False,
        reserva_activa: bool = False,
        allow_guest: bool = True,
    ) -> bool:
        if not allow_guest or not vehiculo.esta_activa():
            return False
        return (
            bool(reserva_activa)
            and usuario.reserva_id is not None
            and usuario.vehiculo_invitado_id == vehiculo.id
            and vehiculo.estado_comercial == "EXHIBICION"
        )

    def puede_gestionar_comando_base(self) -> bool:
        return False

    def puede_gestionar_rutina_ambito(self, ambito: str) -> bool:
        return False

    def contexto_auditoria(self, usuario: UsuarioEntity) -> Dict[str, Any]:
        meta: Dict[str, Any] = {"rol": "INVITADO"}
        if usuario.reserva_id is not None:
            meta["reserva_id"] = usuario.reserva_id
        if usuario.identificador_visitante:
            meta["visitante"] = usuario.identificador_visitante
        return meta


class FabricaPoliticasAcceso:
    """Fábrica polimórfica que devuelve la política de autorización para cada rol."""

    _MAP = {
        "ADMIN": PoliticaAdmin,
        "OPERADOR": PoliticaOperador,
        "INVITADO": PoliticaInvitado,
    }

    @classmethod
    def para_usuario(cls, usuario: UsuarioEntity) -> PoliticaAccesoBase:
        policy_cls = cls._MAP.get(usuario.rol.upper())
        if policy_cls is None:
            raise ValueError(f"Rol de usuario no soportado: {usuario.rol}")
        return policy_cls()
