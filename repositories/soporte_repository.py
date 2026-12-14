"""Repositorio de pases temporales de soporte técnico otorgados al ADMIN."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from domain.entities import PaseSoporteEntity
from repositories.base_repository import BaseRepository


class SoporteRepository(BaseRepository):
    """Persiste `pases_soporte` en Amazon RDS."""

    @property
    def table_name(self) -> str:
        return "pases_soporte"

    @staticmethod
    def _to_entity(row: Dict[str, Any]) -> PaseSoporteEntity:
        return PaseSoporteEntity(
            id=int(row["id"]),
            vehiculo_id=int(row["vehiculo_id"]),
            propietario_id=int(row["propietario_id"]),
            admin_autorizado_id=row.get("admin_autorizado_id"),
            motivo=str(row["motivo"]),
            estado=str(row["estado"]),
            duracion_min=int(row["duracion_min"]),
            inicia_en=row["inicia_en"],
            expira_en=row["expira_en"],
            revocado_en=row.get("revocado_en"),
            vehiculo_nombre=row.get("vehiculo_nombre"),
            propietario_nombre=row.get("propietario_nombre"),
        )

    def expirar_vencidos(self) -> int:
        return self._db.execute(
            "UPDATE pases_soporte SET estado = 'EXPIRADO' "
            "WHERE estado = 'ACTIVO' AND expira_en <= CURRENT_TIMESTAMP"
        )

    def find_by_id(self, entity_id: int) -> Optional[PaseSoporteEntity]:
        self.expirar_vencidos()
        row = self._db.fetch_one(
            "SELECT s.*, u.nombre AS vehiculo_nombre, p.nombre AS propietario_nombre "
            "FROM pases_soporte s "
            "LEFT JOIN unidades_iot u ON u.id = s.vehiculo_id "
            "LEFT JOIN cuentas_usuario p ON p.id = s.propietario_id "
            "WHERE s.id = %s",
            (int(entity_id),),
        )
        return self._to_entity(row) if row else None

    def find_all(self) -> List[PaseSoporteEntity]:
        self.expirar_vencidos()
        rows = self._db.fetch_all(
            "SELECT s.*, u.nombre AS vehiculo_nombre, p.nombre AS propietario_nombre "
            "FROM pases_soporte s "
            "LEFT JOIN unidades_iot u ON u.id = s.vehiculo_id "
            "LEFT JOIN cuentas_usuario p ON p.id = s.propietario_id "
            "ORDER BY s.inicia_en DESC, s.id DESC LIMIT 100"
        )
        return [self._to_entity(r) for r in rows]

    def find_activos(self) -> List[PaseSoporteEntity]:
        self.expirar_vencidos()
        rows = self._db.fetch_all(
            "SELECT s.*, u.nombre AS vehiculo_nombre, p.nombre AS propietario_nombre "
            "FROM pases_soporte s "
            "LEFT JOIN unidades_iot u ON u.id = s.vehiculo_id "
            "LEFT JOIN cuentas_usuario p ON p.id = s.propietario_id "
            "WHERE s.estado = 'ACTIVO' AND s.expira_en > CURRENT_TIMESTAMP "
            "ORDER BY s.expira_en ASC"
        )
        return [self._to_entity(r) for r in rows]

    def find_por_vehiculo(self, vehiculo_id: int) -> List[PaseSoporteEntity]:
        self.expirar_vencidos()
        rows = self._db.fetch_all(
            "SELECT s.*, u.nombre AS vehiculo_nombre, p.nombre AS propietario_nombre "
            "FROM pases_soporte s "
            "LEFT JOIN unidades_iot u ON u.id = s.vehiculo_id "
            "LEFT JOIN cuentas_usuario p ON p.id = s.propietario_id "
            "WHERE s.vehiculo_id = %s ORDER BY s.inicia_en DESC, s.id DESC",
            (int(vehiculo_id),),
        )
        return [self._to_entity(r) for r in rows]

    def tiene_soporte_activo(self, vehiculo_id: int, admin_id: Optional[int] = None) -> bool:
        self.expirar_vencidos()
        if admin_id is not None:
            row = self._db.fetch_one(
                "SELECT id FROM pases_soporte "
                "WHERE vehiculo_id = %s AND estado = 'ACTIVO' AND expira_en > CURRENT_TIMESTAMP "
                "AND (admin_autorizado_id IS NULL OR admin_autorizado_id = %s) LIMIT 1",
                (int(vehiculo_id), int(admin_id)),
            )
        else:
            row = self._db.fetch_one(
                "SELECT id FROM pases_soporte "
                "WHERE vehiculo_id = %s AND estado = 'ACTIVO' AND expira_en > CURRENT_TIMESTAMP LIMIT 1",
                (int(vehiculo_id),),
            )
        return row is not None

    def create(
        self,
        *,
        vehiculo_id: int,
        propietario_id: int,
        motivo: str,
        duracion_min: int,
        admin_autorizado_id: Optional[int] = None,
    ) -> PaseSoporteEntity:
        now = datetime.now(timezone.utc)
        expira = now + timedelta(minutes=int(duracion_min))
        new_id = self._db.execute(
            "INSERT INTO pases_soporte "
            "(vehiculo_id, propietario_id, admin_autorizado_id, motivo, estado, duracion_min, inicia_en, expira_en) "
            "VALUES (%s, %s, %s, %s, 'ACTIVO', %s, %s, %s)",
            (
                int(vehiculo_id),
                int(propietario_id),
                admin_autorizado_id,
                motivo.strip()[:255],
                int(duracion_min),
                now.replace(tzinfo=None),
                expira.replace(tzinfo=None),
            ),
        )
        created = self.find_by_id(new_id)
        if created is None:
            raise RuntimeError("No se pudo recuperar el pase de soporte recién creado.")
        return created

    def revocar(self, pase_id: int, revocado_por_id: Optional[int] = None) -> Optional[PaseSoporteEntity]:
        self._db.execute(
            "UPDATE pases_soporte SET estado = 'REVOCADO', revocado_en = CURRENT_TIMESTAMP, "
            "revocado_por_id = %s WHERE id = %s AND estado = 'ACTIVO'",
            (revocado_por_id, int(pase_id)),
        )
        return self.find_by_id(pase_id)
