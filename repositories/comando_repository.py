"""Repositorio de comandos base continuos y presets temporizados por unidad."""

from typing import Any, Dict, List, Optional

from domain.entities import CapacidadModeloEntity, ComandoUnidadEntity
from repositories.base_repository import BaseRepository


class ComandoRepository(BaseRepository):
    """Persiste `comandos_unidad` con clonación desde capacidades de modelo."""

    @property
    def table_name(self) -> str:
        return "comandos_unidad"

    @staticmethod
    def _to_entity(row: Dict[str, Any]) -> ComandoUnidadEntity:
        return ComandoUnidadEntity(
            id=int(row["id"]),
            vehiculo_id=int(row["vehiculo_id"]),
            codigo_logico=int(row["codigo_logico"]),
            codigo_fisico=int(row["codigo_fisico"]),
            nombre=str(row["nombre"]),
            categoria=str(row.get("categoria") or "DESPLAZAMIENTO"),
            protegido=bool(row.get("protegido", False)),
            activo=bool(row.get("activo", True)),
            permitido_invitado=bool(row.get("permitido_invitado", False)),
            duracion_ms=row.get("duracion_ms"),
            descripcion=str(row.get("descripcion") or ""),
        )

    def find_by_id(self, entity_id: int) -> Optional[ComandoUnidadEntity]:
        row = self._db.fetch_one(
            "SELECT id, vehiculo_id, codigo_logico, codigo_fisico, nombre, descripcion, "
            "categoria, protegido, duracion_ms, permitido_invitado, activo "
            "FROM comandos_unidad WHERE id = %s",
            (int(entity_id),),
        )
        return self._to_entity(row) if row else None

    def find_all(self) -> List[ComandoUnidadEntity]:
        rows = self._db.fetch_all(
            "SELECT id, vehiculo_id, codigo_logico, codigo_fisico, nombre, descripcion, "
            "categoria, protegido, duracion_ms, permitido_invitado, activo "
            "FROM comandos_unidad ORDER BY vehiculo_id ASC, codigo_logico ASC"
        )
        return [self._to_entity(r) for r in rows]

    def find_by_vehiculo(self, vehiculo_id: int) -> List[ComandoUnidadEntity]:
        rows = self._db.fetch_all(
            "SELECT id, vehiculo_id, codigo_logico, codigo_fisico, nombre, descripcion, "
            "categoria, protegido, duracion_ms, permitido_invitado, activo "
            "FROM comandos_unidad WHERE vehiculo_id = %s ORDER BY codigo_logico ASC",
            (int(vehiculo_id),),
        )
        return [self._to_entity(r) for r in rows]

    def find_by_vehiculo_and_codigo_logico(
        self,
        vehiculo_id: int,
        codigo_logico: int,
    ) -> Optional[ComandoUnidadEntity]:
        row = self._db.fetch_one(
            "SELECT id, vehiculo_id, codigo_logico, codigo_fisico, nombre, descripcion, "
            "categoria, protegido, duracion_ms, permitido_invitado, activo "
            "FROM comandos_unidad WHERE vehiculo_id = %s AND codigo_logico = %s",
            (int(vehiculo_id), int(codigo_logico)),
        )
        return self._to_entity(row) if row else None

    def find_base_by_vehiculo_and_fisico(
        self,
        vehiculo_id: int,
        codigo_fisico: int,
    ) -> Optional[ComandoUnidadEntity]:
        row = self._db.fetch_one(
            "SELECT id, vehiculo_id, codigo_logico, codigo_fisico, nombre, descripcion, "
            "categoria, protegido, duracion_ms, permitido_invitado, activo "
            "FROM comandos_unidad WHERE vehiculo_id = %s AND codigo_fisico = %s "
            "AND duracion_ms IS NULL ORDER BY id ASC LIMIT 1",
            (int(vehiculo_id), int(codigo_fisico)),
        )
        return self._to_entity(row) if row else None

    def next_preset_logical_code(self, vehiculo_id: int) -> int:
        row = self._db.fetch_one(
            "SELECT COALESCE(MAX(codigo_logico), 99) AS max_cod FROM comandos_unidad WHERE vehiculo_id = %s",
            (int(vehiculo_id),),
        )
        return max(100, int((row or {}).get("max_cod") or 99) + 1)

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
        norm_dur = int(duracion_ms) if duracion_ms and int(duracion_ms) > 0 else None
        try:
            new_id = self._db.execute(
                "INSERT INTO comandos_unidad "
                "(vehiculo_id, codigo_logico, codigo_fisico, nombre, descripcion, categoria, "
                "protegido, duracion_ms, permitido_invitado, activo) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    int(vehiculo_id),
                    int(codigo_logico),
                    int(codigo_fisico),
                    nombre.strip(),
                    descripcion.strip(),
                    categoria.upper(),
                    bool(protegido),
                    norm_dur,
                    bool(permitido_invitado),
                    bool(activo),
                ),
            )
        except Exception as exc:
            raise self.translate_sql_error(exc) from exc
        created = self.find_by_id(new_id)
        if created is None:
            raise RuntimeError("No se pudo recuperar el comando recién creado.")
        return created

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
        current = self.find_by_id(comando_id)
        if current is None:
            return None
        final_dur = (
            (int(duracion_ms) if duracion_ms and int(duracion_ms) > 0 else None)
            if update_duracion
            else current.duracion_ms
        )
        try:
            self._db.execute(
                "UPDATE comandos_unidad SET nombre = %s, codigo_fisico = %s, descripcion = %s, "
                "duracion_ms = %s, permitido_invitado = %s, activo = %s WHERE id = %s",
                (
                    nombre.strip() if nombre is not None else current.nombre,
                    int(codigo_fisico) if codigo_fisico is not None else current.codigo_fisico,
                    descripcion.strip() if descripcion is not None else current.descripcion,
                    final_dur,
                    bool(permitido_invitado)
                    if permitido_invitado is not None
                    else current.permitido_invitado,
                    bool(activo) if activo is not None else current.activo,
                    int(comando_id),
                ),
            )
        except Exception as exc:
            raise self.translate_sql_error(exc) from exc
        return self.find_by_id(comando_id)

    def delete(self, comando_id: int) -> bool:
        try:
            affected = self._db.execute(
                "DELETE FROM comandos_unidad WHERE id = %s",
                (int(comando_id),),
            )
            return affected > 0
        except Exception as exc:
            raise self.translate_sql_error(exc) from exc

    def clone_from_capacidades(
        self,
        vehiculo_id: int,
        capacidades: List[CapacidadModeloEntity],
        *,
        detener_codigo_fisico: int = 12,
    ) -> List[ComandoUnidadEntity]:
        """Clona las capacidades físicas activas de un modelo hacia comandos_unidad."""
        created: List[ComandoUnidadEntity] = []
        for cap in capacidades:
            if not cap.activo:
                continue
            item = self.create(
                vehiculo_id=vehiculo_id,
                codigo_logico=cap.codigo_fisico,
                codigo_fisico=cap.codigo_fisico,
                nombre=cap.nombre_base,
                descripcion=cap.descripcion,
                categoria=cap.categoria,
                protegido=(cap.codigo_fisico == detener_codigo_fisico),
                duracion_ms=None,
                permitido_invitado=(
                    True if cap.codigo_fisico == detener_codigo_fisico else cap.habilitado_invitado_base
                ),
                activo=True,
            )
            created.append(item)
        return created
