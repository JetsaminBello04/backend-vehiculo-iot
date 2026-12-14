"""Fixtures y dobles POO en memoria para probar el 100 % del backend sin Amazon RDS vivo."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi.testclient import TestClient
import pytest

from core.config import AppSettings
from core.database import DatabaseManager
from core.exceptions import ConflictError, ValidationDomainError
from core.security import SecurityManager
from domain.entities import (
    CapacidadModeloEntity,
    ComandoUnidadEntity,
    EventoAuditoriaEntity,
    HistorialComandoEntity,
    ModeloEntity,
    PaseSoporteEntity,
    PasoRutinaEntity,
    ReservaExhibicionEntity,
    RutinaEntity,
    TrazabilidadPropietarioEntity,
    UsuarioEntity,
    VehiculoEntity,
)
from domain.voice_providers import ProveedorVozBase, RegistroProveedoresVoz
from main import IoTBackendApplication
from repositories.bitacora_repository import BitacoraRepository
from repositories.comando_repository import ComandoRepository
from repositories.historial_repository import HistorialRepository
from repositories.invitado_repository import InvitadoRepository
from repositories.modelo_repository import ModeloRepository
from repositories.secuencia_repository import SecuenciaRepository
from repositories.soporte_repository import SoporteRepository
from repositories.usuario_repository import UsuarioRepository
from repositories.vehiculo_repository import VehiculoRepository


class FakeDatabaseManager(DatabaseManager):
    """Doble de prueba de DatabaseManager con salud configurable."""

    def __init__(self, settings: AppSettings, healthy: bool = True) -> None:
        super().__init__(settings)
        self._healthy: bool = healthy

    def set_healthy(self, healthy: bool) -> None:
        self._healthy = healthy

    def check_health(self) -> Dict[str, Any]:
        if self._healthy:
            return {
                "status": "ok",
                "latency_ms": 2.4,
                "database": "rds-mysql",
                "detail": None,
            }
        return {
            "status": "error",
            "latency_ms": 8.0,
            "database": "rds-mysql",
            "detail": "Servicio de base de datos RDS no disponible temporalmente.",
        }


class InMemoryUsuarioRepository(UsuarioRepository):
    """Repositorio en memoria de cuentas y tokens revocados."""

    def __init__(self, db: DatabaseManager, usuarios: List[UsuarioEntity]) -> None:
        super().__init__(db)
        self._items: Dict[int, UsuarioEntity] = {u.id: u for u in usuarios}
        self._revoked_jtis: set[str] = set()
        self._next_id: int = max(self._items.keys(), default=0) + 1

    def find_by_id(self, entity_id: int) -> Optional[UsuarioEntity]:
        return self._items.get(int(entity_id))

    def find_all(self) -> List[UsuarioEntity]:
        return list(self._items.values())

    def find_by_email(self, email: str) -> Optional[UsuarioEntity]:
        target = email.strip().lower()
        for u in self._items.values():
            if u.email.lower() == target:
                return u
        return None

    def find_system_guest_account(self) -> Optional[UsuarioEntity]:
        for u in self._items.values():
            if u.rol == "INVITADO" and u.activo:
                return u
        return None

    def create(
        self,
        *,
        nombre: str,
        email: str,
        password_hash: str,
        rol: str = "OPERADOR",
        activo: bool = True,
    ) -> UsuarioEntity:
        nuevo = UsuarioEntity(
            id=self._next_id,
            nombre=nombre,
            email=email,
            password_hash=password_hash,
            rol=rol,
            activo=activo,
            version_token=1,
            creado_en=datetime.now(timezone.utc),
        )
        self._items[nuevo.id] = nuevo
        self._next_id += 1
        return nuevo

    def update(
        self,
        usuario_id: int,
        *,
        nombre: Optional[str] = None,
        rol: Optional[str] = None,
        activo: Optional[bool] = None,
        password_hash: Optional[str] = None,
        increment_token_version: bool = False,
    ) -> Optional[UsuarioEntity]:
        actual = self._items.get(int(usuario_id))
        if actual is None:
            return None
        updated = UsuarioEntity(
            id=actual.id,
            nombre=nombre if nombre is not None else actual.nombre,
            email=actual.email,
            password_hash=password_hash if password_hash is not None else actual.password_hash,
            rol=rol if rol is not None else actual.rol,
            activo=activo if activo is not None else actual.activo,
            version_token=actual.version_token + 1 if increment_token_version else actual.version_token,
            creado_en=actual.creado_en,
        )
        self._items[actual.id] = updated
        return updated

    def revoke_token(
        self,
        *,
        jti: str,
        usuario_id: int,
        tipo_token: str,
        expira_en: datetime,
        motivo: str = "LOGOUT",
    ) -> None:
        self._revoked_jtis.add(jti)

    def is_token_revoked(self, jti: str) -> bool:
        return jti in self._revoked_jtis

    def count_by_role(self) -> List[Dict[str, Any]]:
        buckets: Dict[str, Dict[str, int]] = {}
        for u in self._items.values():
            b = buckets.setdefault(u.rol, {"total": 0, "activos": 0})
            b["total"] += 1
            if u.activo:
                b["activos"] += 1
        return [{"rol": k, **v} for k, v in sorted(buckets.items())]


class InMemoryModeloRepository(ModeloRepository):
    """Repositorio en memoria de modelos y capacidades físicas."""

    def __init__(
        self,
        db: DatabaseManager,
        modelos: List[ModeloEntity],
        capacidades: List[CapacidadModeloEntity],
    ) -> None:
        super().__init__(db)
        self._modelos: Dict[int, ModeloEntity] = {m.id: m for m in modelos}
        self._caps: Dict[int, CapacidadModeloEntity] = {c.id: c for c in capacidades}
        self._next_m_id: int = max(self._modelos.keys(), default=0) + 1
        self._next_c_id: int = max(self._caps.keys(), default=0) + 1
        self._vehiculo_repo_ref: Any = None

    def bind_vehiculo_repo(self, repo: Any) -> None:
        self._vehiculo_repo_ref = repo

    def find_by_id(self, entity_id: int) -> Optional[ModeloEntity]:
        m = self._modelos.get(int(entity_id))
        if not m:
            return None
        return ModeloEntity(
            id=m.id,
            clave_modelo=m.clave_modelo,
            nombre_comercial=m.nombre_comercial,
            descripcion=m.descripcion,
            url_ilustracion=m.url_ilustracion,
            especificaciones_json=m.especificaciones_json,
            activo=m.activo,
            capacidades=self.find_capacidades(m.id, only_active=False),
        )

    def find_all(self, only_active: bool = False) -> List[ModeloEntity]:
        out: List[ModeloEntity] = []
        for m in self._modelos.values():
            if only_active and not m.activo:
                continue
            out.append(
                ModeloEntity(
                    id=m.id,
                    clave_modelo=m.clave_modelo,
                    nombre_comercial=m.nombre_comercial,
                    descripcion=m.descripcion,
                    url_ilustracion=m.url_ilustracion,
                    especificaciones_json=m.especificaciones_json,
                    activo=m.activo,
                    capacidades=self.find_capacidades(m.id, only_active=only_active),
                )
            )
        return out

    def create(
        self,
        *,
        clave_modelo: str,
        nombre_comercial: str,
        descripcion: str = "",
        url_ilustracion: Optional[str] = None,
        especificaciones_json: Optional[Any] = None,
        activo: bool = True,
    ) -> ModeloEntity:
        for existing in self._modelos.values():
            if existing.clave_modelo.lower() == clave_modelo.strip().lower():
                raise ConflictError("Clave de modelo duplicada.")
        nuevo = ModeloEntity(
            id=self._next_m_id,
            clave_modelo=clave_modelo,
            nombre_comercial=nombre_comercial,
            descripcion=descripcion,
            url_ilustracion=url_ilustracion,
            especificaciones_json=especificaciones_json,
            activo=activo,
        )
        self._modelos[nuevo.id] = nuevo
        self._next_m_id += 1
        return nuevo

    def update(
        self,
        modelo_id: int,
        *,
        clave_modelo: str,
        nombre_comercial: str,
        descripcion: str,
        url_ilustracion: Optional[str],
        especificaciones_json: Optional[Any],
        activo: bool,
    ) -> Optional[ModeloEntity]:
        if int(modelo_id) not in self._modelos:
            return None
        updated = ModeloEntity(
            id=int(modelo_id),
            clave_modelo=clave_modelo,
            nombre_comercial=nombre_comercial,
            descripcion=descripcion,
            url_ilustracion=url_ilustracion,
            especificaciones_json=especificaciones_json,
            activo=activo,
        )
        self._modelos[int(modelo_id)] = updated
        return self.find_by_id(modelo_id)

    def delete_hybrid(self, modelo_id: int) -> Tuple[bool, str]:
        m = self._modelos.get(int(modelo_id))
        if m is None:
            return False, ""
        has_units = (
            self._vehiculo_repo_ref is not None
            and any(v.modelo_id == int(modelo_id) for v in self._vehiculo_repo_ref.find_all())
        )
        if has_units:
            self._modelos[int(modelo_id)] = ModeloEntity(
                id=m.id,
                clave_modelo=m.clave_modelo,
                nombre_comercial=m.nombre_comercial,
                descripcion=m.descripcion,
                url_ilustracion=m.url_ilustracion,
                especificaciones_json=m.especificaciones_json,
                activo=False,
            )
            return True, "BAJA_LOGICA"
        del self._modelos[int(modelo_id)]
        return True, "ELIMINACION_FISICA"

    def find_capacidades(
        self,
        modelo_id: int,
        *,
        only_active: bool = False,
    ) -> List[CapacidadModeloEntity]:
        items = [
            c
            for c in self._caps.values()
            if c.modelo_id == int(modelo_id) and (not only_active or c.activo)
        ]
        return sorted(items, key=lambda c: c.codigo_fisico)

    def find_capacidad_by_id(self, capacidad_id: int) -> Optional[CapacidadModeloEntity]:
        return self._caps.get(int(capacidad_id))

    def find_capacidad_by_modelo_and_codigo(
        self,
        modelo_id: int,
        codigo_fisico: int,
    ) -> Optional[CapacidadModeloEntity]:
        for c in self._caps.values():
            if c.modelo_id == int(modelo_id) and c.codigo_fisico == int(codigo_fisico):
                return c
        return None

    def create_capacidad(
        self,
        *,
        modelo_id: int,
        codigo_fisico: int,
        nombre_base: str,
        descripcion: str,
        categoria: str,
        admite_pulso: bool,
        habilitado_invitado_base: bool,
        activo: bool,
    ) -> CapacidadModeloEntity:
        nuevo = CapacidadModeloEntity(
            id=self._next_c_id,
            modelo_id=modelo_id,
            codigo_fisico=codigo_fisico,
            nombre_base=nombre_base,
            descripcion=descripcion,
            categoria=categoria,
            admite_pulso=admite_pulso,
            habilitado_invitado_base=habilitado_invitado_base,
            activo=activo,
        )
        self._caps[nuevo.id] = nuevo
        self._next_c_id += 1
        return nuevo

    def update_capacidad(
        self,
        capacidad_id: int,
        *,
        codigo_fisico: int,
        nombre_base: str,
        descripcion: str,
        categoria: str,
        admite_pulso: bool,
        habilitado_invitado_base: bool,
        activo: bool,
    ) -> Optional[CapacidadModeloEntity]:
        old = self._caps.get(int(capacidad_id))
        if old is None:
            return None
        updated = CapacidadModeloEntity(
            id=old.id,
            modelo_id=old.modelo_id,
            codigo_fisico=codigo_fisico,
            nombre_base=nombre_base,
            descripcion=descripcion,
            categoria=categoria,
            admite_pulso=admite_pulso,
            habilitado_invitado_base=habilitado_invitado_base,
            activo=activo,
        )
        self._caps[old.id] = updated
        return updated

    def delete_capacidad(self, capacidad_id: int) -> bool:
        return self._caps.pop(int(capacidad_id), None) is not None

    def count_kpi(self) -> Dict[str, int]:
        total = len(self._modelos)
        activos = sum(1 for m in self._modelos.values() if m.activo)
        return {"total": total, "activos": activos}


class InMemoryVehiculoRepository(VehiculoRepository):
    """Repositorio en memoria de unidades, propietarios y telemetría."""

    def __init__(
        self,
        db: DatabaseManager,
        vehiculos: List[VehiculoEntity],
        usuario_repo: InMemoryUsuarioRepository,
        soporte_repo_ref: Any = None,
    ) -> None:
        super().__init__(db)
        self._items: Dict[int, VehiculoEntity] = {v.id: v for v in vehiculos}
        self._usuario_repo: InMemoryUsuarioRepository = usuario_repo
        self._soporte_repo_ref: Any = soporte_repo_ref
        self._history_owners: List[TrazabilidadPropietarioEntity] = []
        self._telemetry: Dict[int, Dict[str, Any]] = {}
        self._next_id: int = max(self._items.keys(), default=0) + 1
        self._next_traz_id: int = 1

    def bind_soporte_repo(self, repo: Any) -> None:
        self._soporte_repo_ref = repo

    def find_by_id(self, entity_id: int) -> Optional[VehiculoEntity]:
        return self._items.get(int(entity_id))

    def find_all(
        self,
        *,
        estado_comercial: Optional[str] = None,
        modelo_id: Optional[int] = None,
        solo_activos: Optional[bool] = None,
    ) -> List[VehiculoEntity]:
        out = list(self._items.values())
        if estado_comercial:
            out = [v for v in out if v.estado_comercial == estado_comercial.strip().upper()]
        if modelo_id is not None:
            out = [v for v in out if v.modelo_id == int(modelo_id)]
        if solo_activos is True:
            out = [v for v in out if v.activo]
        return out

    def find_by_propietario(self, propietario_id: int) -> List[VehiculoEntity]:
        return [
            v for v in self._items.values() if v.propietario_id == int(propietario_id) and v.activo
        ]

    def find_exhibicion_publica(self) -> List[VehiculoEntity]:
        return [v for v in self._items.values() if v.activo and v.estado_comercial == "EXHIBICION"]

    def find_by_modelo(self, modelo_id: int) -> List[VehiculoEntity]:
        return [v for v in self._items.values() if v.modelo_id == int(modelo_id) and v.activo]

    def create(
        self,
        *,
        nombre: str,
        modelo_id: Optional[int],
        modelo_texto: str,
        numero_serie: Optional[str],
        controlador_hw: str,
        descripcion: str,
        estado_comercial: str,
        propietario_id: Optional[int] = None,
    ) -> VehiculoEntity:
        nuevo = VehiculoEntity(
            id=self._next_id,
            nombre=nombre,
            modelo_id=modelo_id,
            modelo_texto=modelo_texto,
            numero_serie=numero_serie,
            controlador_hw=controlador_hw,
            descripcion=descripcion,
            estado_comercial=estado_comercial,
            propietario_id=propietario_id,
            activo=True,
        )
        self._items[nuevo.id] = nuevo
        self._next_id += 1
        return nuevo

    def update(
        self,
        vehiculo_id: int,
        *,
        nombre: Optional[str] = None,
        modelo_id: Optional[int] = None,
        modelo_texto: Optional[str] = None,
        numero_serie: Optional[str] = None,
        controlador_hw: Optional[str] = None,
        descripcion: Optional[str] = None,
        estado_comercial: Optional[str] = None,
        activo: Optional[bool] = None,
    ) -> Optional[VehiculoEntity]:
        cur = self._items.get(int(vehiculo_id))
        if cur is None:
            return None
        updated = VehiculoEntity(
            id=cur.id,
            nombre=nombre if nombre is not None else cur.nombre,
            modelo_id=modelo_id if modelo_id is not None else cur.modelo_id,
            modelo_texto=modelo_texto if modelo_texto is not None else cur.modelo_texto,
            numero_serie=numero_serie if numero_serie is not None else cur.numero_serie,
            controlador_hw=controlador_hw if controlador_hw is not None else cur.controlador_hw,
            descripcion=descripcion if descripcion is not None else cur.descripcion,
            estado_comercial=estado_comercial if estado_comercial is not None else cur.estado_comercial,
            propietario_id=cur.propietario_id,
            activo=activo if activo is not None else cur.activo,
            clave_modelo=cur.clave_modelo,
            url_ilustracion=cur.url_ilustracion,
        )
        self._items[cur.id] = updated
        return updated

    def assign_owner_atomic(
        self,
        *,
        vehiculo_id: int,
        nuevo_propietario_id: Optional[int],
        nuevo_estado_comercial: Optional[str],
        asignado_por_id: int,
        motivo: str,
    ) -> Tuple[Optional[VehiculoEntity], Optional[int]]:
        cur = self._items.get(int(vehiculo_id))
        if cur is None:
            return None, None
        anterior_id = cur.propietario_id
        estado_final = (
            nuevo_estado_comercial.upper()
            if nuevo_estado_comercial
            else ("VENDIDO" if nuevo_propietario_id is not None else "DISPONIBLE")
        )
        owner = self._usuario_repo.find_by_id(nuevo_propietario_id) if nuevo_propietario_id else None
        updated = VehiculoEntity(
            id=cur.id,
            nombre=cur.nombre,
            modelo_id=cur.modelo_id,
            modelo_texto=cur.modelo_texto,
            numero_serie=cur.numero_serie,
            controlador_hw=cur.controlador_hw,
            descripcion=cur.descripcion,
            estado_comercial=estado_final,
            propietario_id=nuevo_propietario_id,
            activo=cur.activo,
            clave_modelo=cur.clave_modelo,
            url_ilustracion=cur.url_ilustracion,
            propietario_nombre=owner.nombre if owner else None,
            propietario_email=owner.email if owner else None,
        )
        self._items[cur.id] = updated
        self._history_owners.append(
            TrazabilidadPropietarioEntity(
                id=self._next_traz_id,
                vehiculo_id=cur.id,
                propietario_anterior_id=anterior_id,
                propietario_nuevo_id=nuevo_propietario_id,
                asignado_por_id=asignado_por_id,
                motivo=motivo,
            )
        )
        self._next_traz_id += 1
        if self._soporte_repo_ref is not None:
            for pase in list(self._soporte_repo_ref.find_por_vehiculo(cur.id)):
                if pase.estado == "ACTIVO":
                    self._soporte_repo_ref.revocar(pase.id, revocado_por_id=asignado_por_id)
        return updated, anterior_id

    def find_owner_history(self, vehiculo_id: int) -> List[TrazabilidadPropietarioEntity]:
        return [t for t in reversed(self._history_owners) if t.to_dict()["vehiculo_id"] == int(vehiculo_id)]

    def delete_hybrid(self, vehiculo_id: int) -> Tuple[bool, str]:
        cur = self._items.get(int(vehiculo_id))
        if cur is None:
            return False, ""
        if cur.propietario_id is not None or any(
            t.to_dict()["vehiculo_id"] == int(vehiculo_id) for t in self._history_owners
        ):
            self._items[cur.id] = VehiculoEntity(
                id=cur.id,
                nombre=cur.nombre,
                modelo_id=cur.modelo_id,
                modelo_texto=cur.modelo_texto,
                numero_serie=cur.numero_serie,
                controlador_hw=cur.controlador_hw,
                descripcion=cur.descripcion,
                estado_comercial="INACTIVO",
                propietario_id=cur.propietario_id,
                activo=False,
                dado_baja_en=datetime.now(timezone.utc),
            )
            return True, "BAJA_LOGICA"
        del self._items[cur.id]
        return True, "ELIMINACION_FISICA"

    def upsert_telemetry(
        self,
        vehiculo_id: int,
        *,
        ultimo_comando_id: Optional[int] = None,
        hw_en_linea: Optional[bool] = None,
    ) -> None:
        cur = self._telemetry.get(int(vehiculo_id), {"ultimo_comando_id": None, "hw_en_linea": False})
        if ultimo_comando_id is not None:
            cur["ultimo_comando_id"] = ultimo_comando_id
        if hw_en_linea is not None:
            cur["hw_en_linea"] = bool(hw_en_linea)
        self._telemetry[int(vehiculo_id)] = cur

    def count_by_estado(self) -> Dict[str, int]:
        counts = {"DISPONIBLE": 0, "EXHIBICION": 0, "VENDIDO": 0, "INACTIVO": 0}
        for v in self._items.values():
            if v.estado_comercial in counts:
                counts[v.estado_comercial] += 1
        counts["total"] = sum(counts.values())
        return counts


class InMemoryComandoRepository(ComandoRepository):
    """Repositorio en memoria de comandos base y presets temporizados."""

    def __init__(self, db: DatabaseManager, comandos: List[ComandoUnidadEntity]) -> None:
        super().__init__(db)
        self._items: Dict[int, ComandoUnidadEntity] = {c.id: c for c in comandos}
        self._next_id: int = max(self._items.keys(), default=0) + 1

    def find_by_id(self, entity_id: int) -> Optional[ComandoUnidadEntity]:
        return self._items.get(int(entity_id))

    def find_all(self) -> List[ComandoUnidadEntity]:
        return list(self._items.values())

    def find_by_vehiculo(self, vehiculo_id: int) -> List[ComandoUnidadEntity]:
        return sorted(
            [c for c in self._items.values() if c.vehiculo_id == int(vehiculo_id)],
            key=lambda c: c.codigo_logico,
        )

    def find_by_vehiculo_and_codigo_logico(
        self, vehiculo_id: int, codigo_logico: int
    ) -> Optional[ComandoUnidadEntity]:
        for c in self._items.values():
            if c.vehiculo_id == int(vehiculo_id) and c.codigo_logico == int(codigo_logico):
                return c
        return None

    def find_base_by_vehiculo_and_fisico(
        self, vehiculo_id: int, codigo_fisico: int
    ) -> Optional[ComandoUnidadEntity]:
        for c in self._items.values():
            if c.vehiculo_id == int(vehiculo_id) and c.codigo_fisico == int(codigo_fisico) and not c.es_preset():
                return c
        return None

    def next_preset_logical_code(self, vehiculo_id: int) -> int:
        codes = [c.codigo_logico for c in self._items.values() if c.vehiculo_id == int(vehiculo_id)]
        return max(100, max(codes, default=99) + 1)

    def create(
        self,
        *,
        vehiculo_id: int,
        codigo_logico: int,
        codigo_fisico: int,
        nombre: str,
        descripcion: str,
        categoria: str,
        protegido: bool,
        duracion_ms: Optional[int],
        permitido_invitado: bool,
        activo: bool = True,
    ) -> ComandoUnidadEntity:
        nuevo = ComandoUnidadEntity(
            id=self._next_id,
            vehiculo_id=vehiculo_id,
            codigo_logico=codigo_logico,
            codigo_fisico=codigo_fisico,
            nombre=nombre,
            descripcion=descripcion,
            categoria=categoria,
            protegido=protegido,
            duracion_ms=duracion_ms,
            permitido_invitado=permitido_invitado,
            activo=activo,
        )
        self._items[nuevo.id] = nuevo
        self._next_id += 1
        return nuevo

    def update(
        self,
        comando_id: int,
        *,
        nombre: Optional[str] = None,
        codigo_fisico: Optional[int] = None,
        descripcion: Optional[str] = None,
        duracion_ms: Optional[int] = None,
        update_duracion: bool = False,
        permitido_invitado: Optional[bool] = None,
        activo: Optional[bool] = None,
    ) -> Optional[ComandoUnidadEntity]:
        cur = self._items.get(int(comando_id))
        if cur is None:
            return None
        final_dur = (
            (int(duracion_ms) if duracion_ms and int(duracion_ms) > 0 else None)
            if update_duracion
            else cur.duracion_ms
        )
        updated = ComandoUnidadEntity(
            id=cur.id,
            vehiculo_id=cur.vehiculo_id,
            codigo_logico=cur.codigo_logico,
            codigo_fisico=codigo_fisico if codigo_fisico is not None else cur.codigo_fisico,
            nombre=nombre if nombre is not None else cur.nombre,
            descripcion=descripcion if descripcion is not None else cur.descripcion,
            categoria=cur.categoria,
            protegido=cur.protegido,
            duracion_ms=final_dur,
            permitido_invitado=permitido_invitado if permitido_invitado is not None else cur.permitido_invitado,
            activo=activo if activo is not None else cur.activo,
        )
        self._items[cur.id] = updated
        return updated

    def delete(self, comando_id: int) -> bool:
        return self._items.pop(int(comando_id), None) is not None


class InMemoryHistorialRepository(HistorialRepository):
    """Repositorio en memoria de historial de comandos."""

    def __init__(self, db: DatabaseManager, comando_repo: InMemoryComandoRepository) -> None:
        super().__init__(db)
        self._comando_repo: InMemoryComandoRepository = comando_repo
        self._items: List[HistorialComandoEntity] = []
        self._next_id: int = 1

    def find_by_id(self, entity_id: int) -> Optional[HistorialComandoEntity]:
        for h in self._items:
            if h.id == int(entity_id):
                return h
        return None

    def find_all(self) -> List[HistorialComandoEntity]:
        return list(reversed(self._items))

    def create(
        self,
        *,
        vehiculo_id: int,
        comando_id: Optional[int],
        usuario_id: Optional[int],
        codigo_fisico: int,
        origen: str,
        estado: str = "ACEPTADO",
        duracion_ms: Optional[int] = None,
    ) -> HistorialComandoEntity:
        cmd = self._comando_repo.find_by_id(comando_id) if comando_id else None
        entity = HistorialComandoEntity(
            id=self._next_id,
            vehiculo_id=vehiculo_id,
            comando_id=comando_id,
            usuario_id=usuario_id,
            codigo_fisico=codigo_fisico,
            origen=origen,
            estado=estado,
            duracion_ms=duracion_ms,
            creado_en=datetime.now(timezone.utc),
            nombre_comando=cmd.nombre if cmd else None,
            codigo_logico=cmd.codigo_logico if cmd else codigo_fisico,
        )
        self._items.append(entity)
        self._next_id += 1
        return entity

    def find_by_vehiculo(
        self, vehiculo_id: int, *, limit: int = 25, origen: Optional[str] = None
    ) -> List[HistorialComandoEntity]:
        filtered = [h for h in reversed(self._items) if h.vehiculo_id == int(vehiculo_id)]
        if origen:
            filtered = [h for h in filtered if h.origen.upper() == origen.strip().upper()]
        return filtered[:limit]

    def count_all(self) -> int:
        return len(self._items)


class InMemorySecuenciaRepository(SecuenciaRepository):
    """Repositorio en memoria de rutinas y pasos con reordenamiento atómico."""

    def __init__(
        self,
        db: DatabaseManager,
        comando_repo: InMemoryComandoRepository,
        rutinas: List[RutinaEntity],
    ) -> None:
        super().__init__(db)
        self._comando_repo: InMemoryComandoRepository = comando_repo
        self._rutinas: Dict[int, RutinaEntity] = {r.id: r for r in rutinas}
        self._next_r_id: int = max(self._rutinas.keys(), default=0) + 1
        self._next_p_id: int = 200

    def find_pasos(self, rutina_id: int) -> List[PasoRutinaEntity]:
        r = self._rutinas.get(int(rutina_id))
        return sorted(r.pasos, key=lambda p: p.orden) if r else []

    def find_paso_by_id(self, paso_id: int) -> Optional[PasoRutinaEntity]:
        for r in self._rutinas.values():
            for p in r.pasos:
                if p.id == int(paso_id):
                    return p
        return None

    def find_by_id(self, entity_id: int) -> Optional[RutinaEntity]:
        return self._rutinas.get(int(entity_id))

    def find_all(self) -> List[RutinaEntity]:
        return list(self._rutinas.values())

    def find_by_vehiculo(self, vehiculo_id: int) -> List[RutinaEntity]:
        return [r for r in self._rutinas.values() if r.vehiculo_id == int(vehiculo_id)]

    def create(
        self,
        *,
        vehiculo_id: int,
        modelo_id: Optional[int],
        nombre: str,
        descripcion: str,
        ambito: str,
        propietario_id: Optional[int],
        pasos: Optional[List[Tuple[int, int, int, int]]] = None,
    ) -> RutinaEntity:
        rid = self._next_r_id
        self._next_r_id += 1
        paso_objs: List[PasoRutinaEntity] = []
        for orden, cmd_id, dur_ms, pausa_ms in pasos or []:
            cmd = self._comando_repo.find_by_id(cmd_id)
            paso_objs.append(
                PasoRutinaEntity(
                    id=self._next_p_id,
                    rutina_id=rid,
                    orden=orden,
                    comando_id=cmd_id,
                    duracion_ms=dur_ms,
                    pausa_ms=pausa_ms,
                    nombre_comando=cmd.nombre if cmd else None,
                    codigo_fisico=cmd.codigo_fisico if cmd else cmd_id,
                    codigo_logico=cmd.codigo_logico if cmd else cmd_id,
                )
            )
            self._next_p_id += 1
        nueva = RutinaEntity(
            id=rid,
            vehiculo_id=vehiculo_id,
            modelo_id=modelo_id,
            nombre=nombre,
            descripcion=descripcion,
            ambito=ambito,
            propietario_id=propietario_id if ambito.upper() == "PRIVADA" else None,
            activo=True,
            pasos=paso_objs,
        )
        self._rutinas[rid] = nueva
        return nueva

    def update(self, rutina_id: int, *, nombre: str, descripcion: str, activo: bool) -> Optional[RutinaEntity]:
        r = self._rutinas.get(int(rutina_id))
        if r is None:
            return None
        updated = RutinaEntity(
            id=r.id,
            vehiculo_id=r.vehiculo_id,
            nombre=nombre,
            descripcion=descripcion,
            ambito=r.ambito,
            propietario_id=r.propietario_id,
            activo=activo,
            pasos=r.pasos,
        )
        self._rutinas[r.id] = updated
        return updated

    def delete(self, rutina_id: int) -> bool:
        return self._rutinas.pop(int(rutina_id), None) is not None

    def add_paso(
        self, *, rutina_id: int, comando_id: int, orden: int, duracion_ms: int, pausa_ms: int
    ) -> PasoRutinaEntity:
        r = self._rutinas[int(rutina_id)]
        cmd = self._comando_repo.find_by_id(comando_id)
        paso = PasoRutinaEntity(
            id=self._next_p_id,
            rutina_id=r.id,
            orden=orden,
            comando_id=comando_id,
            duracion_ms=duracion_ms,
            pausa_ms=pausa_ms,
            nombre_comando=cmd.nombre if cmd else None,
            codigo_fisico=cmd.codigo_fisico if cmd else comando_id,
            codigo_logico=cmd.codigo_logico if cmd else comando_id,
        )
        self._next_p_id += 1
        self._rutinas[r.id] = RutinaEntity(
            id=r.id,
            vehiculo_id=r.vehiculo_id,
            nombre=r.nombre,
            descripcion=r.descripcion,
            ambito=r.ambito,
            propietario_id=r.propietario_id,
            activo=r.activo,
            pasos=r.pasos + [paso],
        )
        return paso

    def update_paso(
        self, paso_id: int, *, comando_id: int, orden: int, duracion_ms: int, pausa_ms: int
    ) -> Optional[PasoRutinaEntity]:
        old = self.find_paso_by_id(paso_id)
        if old is None:
            return None
        r = self._rutinas[old.rutina_id]
        cmd = self._comando_repo.find_by_id(comando_id)
        updated = PasoRutinaEntity(
            id=old.id,
            rutina_id=r.id,
            orden=orden,
            comando_id=comando_id,
            duracion_ms=duracion_ms,
            pausa_ms=pausa_ms,
            nombre_comando=cmd.nombre if cmd else None,
            codigo_fisico=cmd.codigo_fisico if cmd else comando_id,
            codigo_logico=cmd.codigo_logico if cmd else comando_id,
        )
        new_steps = [updated if p.id == old.id else p for p in r.pasos]
        self._rutinas[r.id] = RutinaEntity(
            id=r.id,
            vehiculo_id=r.vehiculo_id,
            nombre=r.nombre,
            descripcion=r.descripcion,
            ambito=r.ambito,
            propietario_id=r.propietario_id,
            activo=r.activo,
            pasos=new_steps,
        )
        return updated

    def delete_paso(self, paso_id: int) -> bool:
        old = self.find_paso_by_id(paso_id)
        if old is None:
            return False
        r = self._rutinas[old.rutina_id]
        self._rutinas[r.id] = RutinaEntity(
            id=r.id,
            vehiculo_id=r.vehiculo_id,
            nombre=r.nombre,
            descripcion=r.descripcion,
            ambito=r.ambito,
            propietario_id=r.propietario_id,
            activo=r.activo,
            pasos=[p for p in r.pasos if p.id != old.id],
        )
        return True

    def reorder_pasos(self, rutina_id: int, orden_ids: List[int]) -> List[PasoRutinaEntity]:
        r = self._rutinas[int(rutina_id)]
        by_id = {p.id: p for p in r.pasos}
        if len(orden_ids) != len(set(orden_ids)) or set(orden_ids) != set(by_id.keys()):
            raise ValidationDomainError("orden_ids inválido.", error_code="ORDEN_PASOS_INVALIDO")
        reordered: List[PasoRutinaEntity] = []
        for idx, pid in enumerate(orden_ids, start=1):
            p = by_id[pid]
            reordered.append(
                PasoRutinaEntity(
                    id=p.id,
                    rutina_id=p.rutina_id,
                    orden=idx,
                    comando_id=p.comando_id,
                    duracion_ms=p.duracion_ms,
                    pausa_ms=p.pausa_ms,
                    nombre_comando=p.nombre_comando,
                    codigo_fisico=p.codigo_fisico,
                )
            )
        self._rutinas[r.id] = RutinaEntity(
            id=r.id,
            vehiculo_id=r.vehiculo_id,
            nombre=r.nombre,
            descripcion=r.descripcion,
            ambito=r.ambito,
            propietario_id=r.propietario_id,
            activo=r.activo,
            pasos=reordered,
        )
        return reordered


class InMemoryInvitadoRepository(InvitadoRepository):
    """Repositorio en memoria de reservas exclusivas de exhibición."""

    def __init__(self, db: DatabaseManager, vehiculo_repo: InMemoryVehiculoRepository) -> None:
        super().__init__(db)
        self._vehiculo_repo: InMemoryVehiculoRepository = vehiculo_repo
        self._items: Dict[int, ReservaExhibicionEntity] = {}
        self._next_id: int = 1

    def expirar_vencidas(self) -> int:
        changed = 0
        for rid, r in list(self._items.items()):
            if r.estado == "ACTIVA" and r.segundos_restantes == 0:
                self._items[rid] = ReservaExhibicionEntity(
                    id=r.id,
                    vehiculo_id=r.vehiculo_id,
                    identificador_visitante=r.identificador_visitante,
                    estado="EXPIRADA",
                    duracion_seg=r.duracion_seg,
                    inicia_en=datetime.fromisoformat(r.to_dict()["inicia_en"]),
                    expira_en=r.expira_en,
                    cerrada_en=datetime.now(timezone.utc),
                    vehiculo_nombre=r.to_dict().get("vehiculo_nombre"),
                )
                changed += 1
        return changed

    def find_by_id(self, entity_id: int) -> Optional[ReservaExhibicionEntity]:
        self.expirar_vencidas()
        return self._items.get(int(entity_id))

    def find_all(self) -> List[ReservaExhibicionEntity]:
        self.expirar_vencidas()
        return list(reversed(self._items.values()))

    def find_activas(self) -> List[ReservaExhibicionEntity]:
        self.expirar_vencidas()
        return [r for r in self._items.values() if r.esta_vigente()]

    def find_activa_por_vehiculo(self, vehiculo_id: int) -> Optional[ReservaExhibicionEntity]:
        self.expirar_vencidas()
        for r in reversed(list(self._items.values())):
            if r.vehiculo_id == int(vehiculo_id) and r.esta_vigente():
                return r
        return None

    def create_exclusive(
        self,
        *,
        vehiculo_id: int,
        usuario_invitado_id: Optional[int],
        identificador_visitante: str,
        duracion_seg: int,
    ) -> ReservaExhibicionEntity:
        self.expirar_vencidas()
        unit = self._vehiculo_repo.find_by_id(vehiculo_id)
        if unit is None or not unit.activo or unit.estado_comercial != "EXHIBICION":
            raise ConflictError("Unidad no disponible en modo EXHIBICION.", error_code="UNIDAD_NO_EXHIBICION")
        if self.find_activa_por_vehiculo(vehiculo_id) is not None:
            raise ConflictError("Unidad ocupada por otro invitado.", error_code="UNIDAD_OCUPADA_INVITADO")
        now = datetime.now(timezone.utc)
        nueva = ReservaExhibicionEntity(
            id=self._next_id,
            vehiculo_id=vehiculo_id,
            usuario_invitado_id=usuario_invitado_id,
            identificador_visitante=identificador_visitante,
            estado="ACTIVA",
            duracion_seg=duracion_seg,
            inicia_en=now,
            expira_en=now + timedelta(seconds=int(duracion_seg)),
            vehiculo_nombre=unit.nombre,
        )
        self._items[nueva.id] = nueva
        self._next_id += 1
        return nueva

    def cerrar_reserva(self, reserva_id: int, estado_final: str) -> Optional[ReservaExhibicionEntity]:
        r = self._items.get(int(reserva_id))
        if r is None:
            return None
        d = r.to_dict()
        cerrada = ReservaExhibicionEntity(
            id=r.id,
            vehiculo_id=r.vehiculo_id,
            identificador_visitante=r.identificador_visitante,
            estado=estado_final.upper(),
            duracion_seg=r.duracion_seg,
            inicia_en=datetime.fromisoformat(d["inicia_en"]),
            expira_en=r.expira_en,
            cerrada_en=datetime.now(timezone.utc),
            vehiculo_nombre=d.get("vehiculo_nombre"),
        )
        self._items[r.id] = cerrada
        return cerrada


class InMemorySoporteRepository(SoporteRepository):
    """Repositorio en memoria de pases temporales de soporte."""

    def __init__(
        self,
        db: DatabaseManager,
        vehiculo_repo: InMemoryVehiculoRepository,
        usuario_repo: InMemoryUsuarioRepository,
    ) -> None:
        super().__init__(db)
        self._vehiculo_repo: InMemoryVehiculoRepository = vehiculo_repo
        self._usuario_repo: InMemoryUsuarioRepository = usuario_repo
        self._items: Dict[int, PaseSoporteEntity] = {}
        self._next_id: int = 1

    def expirar_vencidos(self) -> int:
        return 0

    def find_by_id(self, entity_id: int) -> Optional[PaseSoporteEntity]:
        return self._items.get(int(entity_id))

    def find_all(self) -> List[PaseSoporteEntity]:
        return list(reversed(self._items.values()))

    def find_activos(self) -> List[PaseSoporteEntity]:
        return [p for p in self._items.values() if p.esta_vigente()]

    def find_por_vehiculo(self, vehiculo_id: int) -> List[PaseSoporteEntity]:
        return [p for p in reversed(list(self._items.values())) if p.vehiculo_id == int(vehiculo_id)]

    def tiene_soporte_activo(self, vehiculo_id: int, admin_id: Optional[int] = None) -> bool:
        return any(
            p.vehiculo_id == int(vehiculo_id) and p.esta_vigente(admin_id=admin_id)
            for p in self._items.values()
        )

    def create(
        self,
        *,
        vehiculo_id: int,
        propietario_id: int,
        motivo: str,
        duracion_min: int,
        admin_autorizado_id: Optional[int] = None,
    ) -> PaseSoporteEntity:
        v = self._vehiculo_repo.find_by_id(vehiculo_id)
        u = self._usuario_repo.find_by_id(propietario_id)
        now = datetime.now(timezone.utc)
        pase = PaseSoporteEntity(
            id=self._next_id,
            vehiculo_id=vehiculo_id,
            propietario_id=propietario_id,
            admin_autorizado_id=admin_autorizado_id,
            motivo=motivo,
            estado="ACTIVO",
            duracion_min=duracion_min,
            inicia_en=now,
            expira_en=now + timedelta(minutes=int(duracion_min)),
            vehiculo_nombre=v.nombre if v else None,
            propietario_nombre=u.nombre if u else None,
        )
        self._items[pase.id] = pase
        self._next_id += 1
        return pase

    def revocar(self, pase_id: int, revocado_por_id: Optional[int] = None) -> Optional[PaseSoporteEntity]:
        p = self._items.get(int(pase_id))
        if p is None:
            return None
        d = p.to_dict()
        rev = PaseSoporteEntity(
            id=p.id,
            vehiculo_id=p.vehiculo_id,
            propietario_id=p.propietario_id,
            admin_autorizado_id=p.admin_autorizado_id,
            motivo=d["motivo"],
            estado="REVOCADO",
            duracion_min=d["duracion_min"],
            inicia_en=datetime.fromisoformat(d["inicia_en"]),
            expira_en=p.expira_en,
            revocado_en=datetime.now(timezone.utc),
            vehiculo_nombre=d.get("vehiculo_nombre"),
            propietario_nombre=d.get("propietario_nombre"),
        )
        self._items[p.id] = rev
        return rev


class InMemoryBitacoraRepository(BitacoraRepository):
    """Repositorio en memoria de bitácora paginada."""

    def __init__(self, db: DatabaseManager) -> None:
        super().__init__(db)
        self._items: List[EventoAuditoriaEntity] = []
        self._next_id: int = 1

    def find_by_id(self, entity_id: int) -> Optional[EventoAuditoriaEntity]:
        for e in self._items:
            if e.id == int(entity_id):
                return e
        return None

    def create(
        self,
        *,
        usuario_id: Optional[int],
        rol_actor: str,
        accion: str,
        recurso_tipo: str,
        recurso_id: Optional[str] = None,
        resultado: str = "EXITO",
        detalle_json: Optional[Any] = None,
    ) -> EventoAuditoriaEntity:
        ev = EventoAuditoriaEntity(
            id=self._next_id,
            usuario_id=usuario_id,
            rol_actor=rol_actor,
            accion=accion,
            recurso_tipo=recurso_tipo,
            recurso_id=recurso_id,
            resultado=resultado,
            detalle_json=detalle_json,
            creado_en=datetime.now(timezone.utc),
        )
        self._items.append(ev)
        self._next_id += 1
        return ev

    def find_paginated(
        self,
        *,
        fecha_desde: Optional[str] = None,
        fecha_hasta: Optional[str] = None,
        usuario_id: Optional[int] = None,
        rol_actor: Optional[str] = None,
        accion: Optional[str] = None,
        recurso_tipo: Optional[str] = None,
        resultado: Optional[str] = None,
        limit: int = 25,
        offset: int = 0,
    ) -> Tuple[int, List[EventoAuditoriaEntity]]:
        items = list(reversed(self._items))
        if rol_actor:
            items = [i for i in items if i.rol_actor == rol_actor.strip().upper()]
        if accion:
            items = [i for i in items if accion.strip().upper() in i.accion]
        if recurso_tipo:
            items = [i for i in items if i.recurso_tipo == recurso_tipo.strip().upper()]
        if resultado:
            items = [i for i in items if i.resultado == resultado.strip().upper()]
        total = len(items)
        return total, items[offset : offset + limit]


class FakeVoiceProvider(ProveedorVozBase):
    """Adaptador IA simulado para probar `/api/voz/interpretar` sin red externa."""

    def __init__(self, provider_name: str, *, configured: bool = True) -> None:
        self._name: str = provider_name
        self._configured: bool = configured
        self._next_raw: Dict[str, Any] = {
            "valido": True,
            "transcripcion": "Avanza",
            "codigo": 1,
            "duracion_ms": 700,
            "motivo_rechazo": None,
        }

    def set_next_raw(self, payload: Dict[str, Any]) -> None:
        self._next_raw = dict(payload)

    @property
    def nombre(self) -> str:
        return self._name

    def esta_configurado(self) -> bool:
        return self._configured

    def resumen_estado(self) -> Dict[str, Any]:
        return {"configured": self._configured, "model": f"mock-{self._name}"}

    async def interpretar_audio(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str,
        safe_filename: str,
        system_prompt: str,
        timeout_seconds: float,
    ) -> Dict[str, Any]:
        return dict(self._next_raw)

    async def interpretar_texto(
        self,
        *,
        texto: str,
        system_prompt: str,
        timeout_seconds: float,
    ) -> Dict[str, Any]:
        return dict(self._next_raw)


class BackendTestFactory:
    """Construye una instancia IoTBackendApplication completa y aislada en memoria."""

    @classmethod
    def build(cls, healthy_db: bool = True) -> Dict[str, Any]:
        settings = AppSettings()
        security = SecurityManager(settings)
        fake_db = FakeDatabaseManager(settings, healthy=healthy_db)

        usuarios = [
            UsuarioEntity(1, "Admin Test", "admin@orchid-iot.local", security.hash_password("AdminOrchid2026!"), "ADMIN", True),
            UsuarioEntity(2, "Operador Test", "operador@orchid-iot.local", security.hash_password("OperadorOrchid2026!"), "OPERADOR", True),
            UsuarioEntity(3, "Visitante Sistema", "invitado@orchid-iot.local", security.hash_password("InvitadoSistema2026!"), "INVITADO", True),
            UsuarioEntity(4, "Inactivo Test", "inactivo@orchid-iot.local", security.hash_password("Inactivo2026!"), "OPERADOR", False),
            UsuarioEntity(5, "Otro Operador", "otro@orchid-iot.local", security.hash_password("OtroOrchid2026!"), "OPERADOR", True),
        ]

        modelos = [
            ModeloEntity(1, "ORQ-GRUA-14F", "Grua Orquidea IoT 14 Funciones", "Unidad articulada 14F", "./assets/modelo-orquidea-grua.svg", activo=True),
        ]
        cap_defs = [
            (1, "Avanzar", "DESPLAZAMIENTO", True, True),
            (2, "Retroceder", "DESPLAZAMIENTO", True, True),
            (3, "Girar izquierda", "DESPLAZAMIENTO", True, True),
            (4, "Girar derecha", "DESPLAZAMIENTO", True, True),
            (5, "Alzar pala", "MECANISMO", True, True),
            (6, "Bajar pala", "MECANISMO", True, True),
            (7, "Diagonal derecha", "DESPLAZAMIENTO", True, True),
            (8, "Diagonal izquierda", "DESPLAZAMIENTO", True, True),
            (9, "Luces", "AUXILIAR", False, True),
            (10, "Sonido", "AUXILIAR", False, True),
            (11, "Rutina fabrica", "AUXILIAR", False, False),
            (12, "Detener", "EMERGENCIA", False, True),
            (13, "Encender", "AUXILIAR", False, False),
            (14, "Apagar", "AUXILIAR", False, False),
        ]
        capacidades = [
            CapacidadModeloEntity(idx, 1, cf, nombre, "", cat, pulso, inv, True)
            for idx, (cf, nombre, cat, pulso, inv) in enumerate(cap_defs, start=1)
        ]

        vehiculos = [
            VehiculoEntity(1, "Orquidea Exhibicion 01", "Grua Orquidea IoT 14 Funciones", "EXHIBICION", modelo_id=1, numero_serie="ORQ-01", propietario_id=None, activo=True),
            VehiculoEntity(2, "Orquidea Propietario 02", "Grua Orquidea IoT 14 Funciones", "VENDIDO", modelo_id=1, numero_serie="ORQ-02", propietario_id=2, activo=True),
            VehiculoEntity(3, "Orquidea Disponible 03", "Grua Orquidea IoT 14 Funciones", "DISPONIBLE", modelo_id=1, numero_serie="ORQ-03", propietario_id=None, activo=True),
        ]

        comandos: List[ComandoUnidadEntity] = []
        cid = 1
        for vid in (1, 2, 3):
            for cf, nombre, cat, _, inv in cap_defs:
                comandos.append(
                    ComandoUnidadEntity(
                        id=cid,
                        vehiculo_id=vid,
                        codigo_logico=cf,
                        codigo_fisico=cf,
                        nombre=nombre,
                        categoria=cat,
                        protegido=(cf == 12),
                        activo=True,
                        permitido_invitado=inv,
                    )
                )
                cid += 1

        rutinas = [
            RutinaEntity(
                id=1,
                vehiculo_id=1,
                modelo_id=1,
                nombre="Demostracion Orquidea",
                descripcion="Avance y giro",
                ambito="FABRICA",
                propietario_id=None,
                activo=True,
                pasos=[
                    PasoRutinaEntity(1, 1, 1, 1, 120, 40, "Avanzar", 1, 1),
                    PasoRutinaEntity(2, 1, 2, 9, 100, 20, "Luces", 9, 9),
                ],
            ),
            RutinaEntity(
                id=2,
                vehiculo_id=2,
                modelo_id=1,
                nombre="Calibracion Propietario",
                descripcion="Rutina privada",
                ambito="PRIVADA",
                propietario_id=2,
                activo=True,
                pasos=[
                    PasoRutinaEntity(3, 2, 1, 19, 120, 30, "Alzar pala", 5, 5),
                ],
            ),
        ]

        usuario_repo = InMemoryUsuarioRepository(fake_db, usuarios)
        modelo_repo = InMemoryModeloRepository(fake_db, modelos, capacidades)
        vehiculo_repo = InMemoryVehiculoRepository(fake_db, vehiculos, usuario_repo)
        modelo_repo.bind_vehiculo_repo(vehiculo_repo)
        comando_repo = InMemoryComandoRepository(fake_db, comandos)
        historial_repo = InMemoryHistorialRepository(fake_db, comando_repo)
        secuencia_repo = InMemorySecuenciaRepository(fake_db, comando_repo, rutinas)
        invitado_repo = InMemoryInvitadoRepository(fake_db, vehiculo_repo)
        soporte_repo = InMemorySoporteRepository(fake_db, vehiculo_repo, usuario_repo)
        vehiculo_repo.bind_soporte_repo(soporte_repo)
        bitacora_repo = InMemoryBitacoraRepository(fake_db)

        fake_gemini = FakeVoiceProvider("gemini", configured=True)
        fake_groq = FakeVoiceProvider("groq", configured=False)
        registro_voz = RegistroProveedoresVoz({"gemini": fake_gemini, "groq": fake_groq})

        backend = IoTBackendApplication(
            settings=settings,
            db_manager=fake_db,
            usuario_repository=usuario_repo,
            modelo_repository=modelo_repo,
            vehiculo_repository=vehiculo_repo,
            comando_repository=comando_repo,
            historial_repository=historial_repo,
            secuencia_repository=secuencia_repo,
            invitado_repository=invitado_repo,
            soporte_repository=soporte_repo,
            bitacora_repository=bitacora_repo,
            registro_voz=registro_voz,
        )
        return {
            "app": backend.app,
            "backend": backend,
            "fake_db": fake_db,
            "settings": settings,
            "fake_gemini": fake_gemini,
            "fake_groq": fake_groq,
        }


@pytest.fixture()
def backend_bundle() -> Dict[str, Any]:
    return BackendTestFactory.build(healthy_db=True)


@pytest.fixture()
def client(backend_bundle: Dict[str, Any]):
    with TestClient(backend_bundle["app"]) as test_client:
        yield test_client
