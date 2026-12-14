"""Repositorio de rutinas autónomas (`FABRICA`/`PRIVADA`) y pasos ordenados."""

from typing import Any, Dict, List, Optional, Tuple

from core.exceptions import ValidationDomainError
from domain.entities import PasoRutinaEntity, RutinaEntity
from repositories.base_repository import BaseRepository


class SecuenciaRepository(BaseRepository):
    """Persiste `rutinas_autonomas` y `pasos_rutina` con reordenamiento atómico."""

    @property
    def table_name(self) -> str:
        return "rutinas_autonomas"

    @staticmethod
    def _paso_to_entity(row: Dict[str, Any]) -> PasoRutinaEntity:
        return PasoRutinaEntity(
            id=int(row["id"]),
            rutina_id=int(row["rutina_id"]),
            orden=int(row["orden"]),
            comando_id=int(row["comando_id"]),
            duracion_ms=int(row["duracion_ms"]),
            pausa_ms=int(row.get("pausa_ms") or 0),
            nombre_comando=row.get("nombre_comando"),
            codigo_fisico=row.get("codigo_fisico"),
            codigo_logico=row.get("codigo_logico"),
        )

    def find_pasos(self, rutina_id: int) -> List[PasoRutinaEntity]:
        rows = self._db.fetch_all(
            "SELECT p.id, p.rutina_id, p.orden, p.comando_id, p.duracion_ms, p.pausa_ms, "
            "c.nombre AS nombre_comando, c.codigo_fisico, c.codigo_logico "
            "FROM pasos_rutina p "
            "JOIN comandos_unidad c ON c.id = p.comando_id "
            "WHERE p.rutina_id = %s ORDER BY p.orden ASC",
            (int(rutina_id),),
        )
        return [self._paso_to_entity(r) for r in rows]

    def find_paso_by_id(self, paso_id: int) -> Optional[PasoRutinaEntity]:
        row = self._db.fetch_one(
            "SELECT p.id, p.rutina_id, p.orden, p.comando_id, p.duracion_ms, p.pausa_ms, "
            "c.nombre AS nombre_comando, c.codigo_fisico, c.codigo_logico "
            "FROM pasos_rutina p "
            "JOIN comandos_unidad c ON c.id = p.comando_id "
            "WHERE p.id = %s",
            (int(paso_id),),
        )
        return self._paso_to_entity(row) if row else None

    def _row_to_rutina(self, row: Dict[str, Any]) -> RutinaEntity:
        rid = int(row["id"])
        return RutinaEntity(
            id=rid,
            vehiculo_id=int(row["vehiculo_id"]),
            nombre=str(row["nombre"]),
            descripcion=str(row.get("descripcion") or ""),
            ambito=str(row.get("ambito") or "FABRICA"),
            propietario_id=(
                int(row["propietario_id"]) if row.get("propietario_id") is not None else None
            ),
            modelo_id=int(row["modelo_id"]) if row.get("modelo_id") is not None else None,
            activo=bool(row.get("activo", True)),
            creado_en=row.get("creado_en"),
            pasos=self.find_pasos(rid),
        )

    def find_by_id(self, entity_id: int) -> Optional[RutinaEntity]:
        row = self._db.fetch_one(
            "SELECT id, vehiculo_id, modelo_id, nombre, descripcion, ambito, propietario_id, "
            "activo, creado_en FROM rutinas_autonomas WHERE id = %s",
            (int(entity_id),),
        )
        return self._row_to_rutina(row) if row else None

    def find_all(self) -> List[RutinaEntity]:
        rows = self._db.fetch_all(
            "SELECT id, vehiculo_id, modelo_id, nombre, descripcion, ambito, propietario_id, "
            "activo, creado_en FROM rutinas_autonomas ORDER BY id ASC"
        )
        return [self._row_to_rutina(r) for r in rows]

    def find_by_vehiculo(self, vehiculo_id: int) -> List[RutinaEntity]:
        rows = self._db.fetch_all(
            "SELECT id, vehiculo_id, modelo_id, nombre, descripcion, ambito, propietario_id, "
            "activo, creado_en FROM rutinas_autonomas WHERE vehiculo_id = %s ORDER BY id ASC",
            (int(vehiculo_id),),
        )
        return [self._row_to_rutina(r) for r in rows]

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
        """Crea una rutina y sus pasos opcionales `(orden, comando_id, duracion_ms, pausa_ms)`."""
        try:
            with self._db.transaction() as conn:
                cursor = conn.cursor()
                try:
                    cursor.execute(
                        "INSERT INTO rutinas_autonomas "
                        "(vehiculo_id, modelo_id, nombre, descripcion, ambito, propietario_id, activo) "
                        "VALUES (%s, %s, %s, %s, %s, %s, TRUE)",
                        (
                            int(vehiculo_id),
                            modelo_id,
                            nombre.strip(),
                            descripcion.strip(),
                            ambito.upper(),
                            propietario_id if ambito.upper() == "PRIVADA" else None,
                        ),
                    )
                    rutina_id = int(cursor.lastrowid)
                    for orden, cmd_id, dur_ms, pausa_ms in pasos or []:
                        cursor.execute(
                            "INSERT INTO pasos_rutina (rutina_id, comando_id, orden, duracion_ms, pausa_ms) "
                            "VALUES (%s, %s, %s, %s, %s)",
                            (rutina_id, int(cmd_id), int(orden), int(dur_ms), int(pausa_ms)),
                        )
                finally:
                    cursor.close()
        except Exception as exc:
            raise self.translate_sql_error(exc) from exc
        created = self.find_by_id(rutina_id)
        if created is None:
            raise RuntimeError("No se pudo recuperar la rutina recién creada.")
        return created

    def update(
        self,
        rutina_id: int,
        *,
        nombre: str,
        descripcion: str,
        activo: bool,
    ) -> Optional[RutinaEntity]:
        if self.find_by_id(rutina_id) is None:
            return None
        self._db.execute(
            "UPDATE rutinas_autonomas SET nombre = %s, descripcion = %s, activo = %s WHERE id = %s",
            (nombre.strip(), descripcion.strip(), bool(activo), int(rutina_id)),
        )
        return self.find_by_id(rutina_id)

    def delete(self, rutina_id: int) -> bool:
        affected = self._db.execute(
            "DELETE FROM rutinas_autonomas WHERE id = %s",
            (int(rutina_id),),
        )
        return affected > 0

    def add_paso(
        self,
        *,
        rutina_id: int,
        comando_id: int,
        orden: int,
        duracion_ms: int,
        pausa_ms: int,
    ) -> PasoRutinaEntity:
        try:
            paso_id = self._db.execute(
                "INSERT INTO pasos_rutina (rutina_id, comando_id, orden, duracion_ms, pausa_ms) "
                "VALUES (%s, %s, %s, %s, %s)",
                (int(rutina_id), int(comando_id), int(orden), int(duracion_ms), int(pausa_ms)),
            )
        except Exception as exc:
            raise self.translate_sql_error(exc) from exc
        created = self.find_paso_by_id(paso_id)
        if created is None:
            raise RuntimeError("No se pudo recuperar el paso recién agregado.")
        return created

    def update_paso(
        self,
        paso_id: int,
        *,
        comando_id: int,
        orden: int,
        duracion_ms: int,
        pausa_ms: int,
    ) -> Optional[PasoRutinaEntity]:
        if self.find_paso_by_id(paso_id) is None:
            return None
        try:
            self._db.execute(
                "UPDATE pasos_rutina SET comando_id = %s, orden = %s, duracion_ms = %s, pausa_ms = %s "
                "WHERE id = %s",
                (int(comando_id), int(orden), int(duracion_ms), int(pausa_ms), int(paso_id)),
            )
        except Exception as exc:
            raise self.translate_sql_error(exc) from exc
        return self.find_paso_by_id(paso_id)

    def delete_paso(self, paso_id: int) -> bool:
        affected = self._db.execute(
            "DELETE FROM pasos_rutina WHERE id = %s",
            (int(paso_id),),
        )
        return affected > 0

    def reorder_pasos(self, rutina_id: int, orden_ids: List[int]) -> List[PasoRutinaEntity]:
        """Reordena atómicamente los pasos usando offset +10000 para evitar colisión de uk_paso_rutina_orden."""
        with self._db.transaction() as conn:
            cursor = conn.cursor(dictionary=True)
            try:
                cursor.execute(
                    "SELECT id FROM pasos_rutina WHERE rutina_id = %s FOR UPDATE",
                    (int(rutina_id),),
                )
                existing_ids = {int(r["id"]) for r in cursor.fetchall()}
                requested_set = {int(i) for i in orden_ids}
                if len(orden_ids) != len(requested_set) or existing_ids != requested_set:
                    raise ValidationDomainError(
                        "orden_ids debe incluir exactamente todos los pasos actuales de la rutina sin duplicados.",
                        error_code="ORDEN_PASOS_INVALIDO",
                    )
                cursor.execute(
                    "UPDATE pasos_rutina SET orden = orden + 10000 WHERE rutina_id = %s",
                    (int(rutina_id),),
                )
                for idx, paso_id in enumerate(orden_ids, start=1):
                    cursor.execute(
                        "UPDATE pasos_rutina SET orden = %s WHERE id = %s AND rutina_id = %s",
                        (idx, int(paso_id), int(rutina_id)),
                    )
            finally:
                cursor.close()
        return self.find_pasos(rutina_id)
