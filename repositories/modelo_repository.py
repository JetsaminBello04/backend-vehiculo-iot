"""Repositorio para catálogo de modelos comerciales y capacidades físicas."""

import json
from typing import Any, Dict, List, Optional, Tuple

from domain.entities import CapacidadModeloEntity, ModeloEntity
from repositories.base_repository import BaseRepository


class ModeloRepository(BaseRepository):
    """Persiste `catalogo_modelos` y `capacidades_modelo` con baja híbrida segura."""

    @property
    def table_name(self) -> str:
        return "catalogo_modelos"

    @staticmethod
    def _cap_to_entity(row: Dict[str, Any]) -> CapacidadModeloEntity:
        return CapacidadModeloEntity(
            id=int(row["id"]),
            modelo_id=int(row["modelo_id"]),
            codigo_fisico=int(row["codigo_fisico"]),
            nombre_base=str(row["nombre_base"]),
            descripcion=str(row.get("descripcion") or ""),
            categoria=str(row.get("categoria") or "DESPLAZAMIENTO"),
            admite_pulso=bool(row.get("admite_pulso", True)),
            habilitado_invitado_base=bool(row.get("habilitado_invitado_base", False)),
            activo=bool(row.get("activo", True)),
        )

    @staticmethod
    def _model_to_entity(
        row: Dict[str, Any],
        capacidades: Optional[List[CapacidadModeloEntity]] = None,
    ) -> ModeloEntity:
        raw_spec = row.get("especificaciones_json")
        if isinstance(raw_spec, str):
            try:
                raw_spec = json.loads(raw_spec)
            except ValueError:
                pass
        return ModeloEntity(
            id=int(row["id"]),
            clave_modelo=str(row["clave_modelo"]),
            nombre_comercial=str(row["nombre_comercial"]),
            descripcion=str(row.get("descripcion") or ""),
            url_ilustracion=row.get("url_ilustracion"),
            especificaciones_json=raw_spec,
            activo=bool(row.get("activo", True)),
            creado_en=row.get("creado_en"),
            capacidades=capacidades or [],
        )

    def find_by_id(self, entity_id: int) -> Optional[ModeloEntity]:
        row = self._db.fetch_one(
            "SELECT id, clave_modelo, nombre_comercial, descripcion, url_ilustracion, "
            "especificaciones_json, activo, creado_en "
            "FROM catalogo_modelos WHERE id = %s",
            (int(entity_id),),
        )
        if not row:
            return None
        caps = self.find_capacidades(int(entity_id), only_active=False)
        return self._model_to_entity(row, capacidades=caps)

    def find_all(self, only_active: bool = False) -> List[ModeloEntity]:
        where = "WHERE activo = TRUE " if only_active else ""
        rows = self._db.fetch_all(
            "SELECT id, clave_modelo, nombre_comercial, descripcion, url_ilustracion, "
            f"especificaciones_json, activo, creado_en FROM catalogo_modelos {where}ORDER BY id ASC"
        )
        result: List[ModeloEntity] = []
        for row in rows:
            caps = self.find_capacidades(int(row["id"]), only_active=only_active)
            result.append(self._model_to_entity(row, capacidades=caps))
        return result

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
        spec_str = (
            json.dumps(especificaciones_json, ensure_ascii=False)
            if especificaciones_json is not None
            else None
        )
        try:
            new_id = self._db.execute(
                "INSERT INTO catalogo_modelos "
                "(clave_modelo, nombre_comercial, descripcion, url_ilustracion, especificaciones_json, activo) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (
                    clave_modelo.strip(),
                    nombre_comercial.strip(),
                    descripcion.strip(),
                    url_ilustracion,
                    spec_str,
                    bool(activo),
                ),
            )
        except Exception as exc:
            raise self.translate_sql_error(exc) from exc
        created = self.find_by_id(new_id)
        if created is None:
            raise RuntimeError("No se pudo recuperar el modelo recién creado.")
        return created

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
        if self.find_by_id(modelo_id) is None:
            return None
        spec_str = (
            json.dumps(especificaciones_json, ensure_ascii=False)
            if especificaciones_json is not None
            else None
        )
        try:
            self._db.execute(
                "UPDATE catalogo_modelos SET clave_modelo = %s, nombre_comercial = %s, "
                "descripcion = %s, url_ilustracion = %s, especificaciones_json = %s, activo = %s "
                "WHERE id = %s",
                (
                    clave_modelo.strip(),
                    nombre_comercial.strip(),
                    descripcion.strip(),
                    url_ilustracion,
                    spec_str,
                    bool(activo),
                    int(modelo_id),
                ),
            )
        except Exception as exc:
            raise self.translate_sql_error(exc) from exc
        return self.find_by_id(modelo_id)

    def delete_hybrid(self, modelo_id: int) -> Tuple[bool, str]:
        """Aplica baja lógica si existen unidades o rutinas referenciando el modelo; física si no."""
        if self.find_by_id(modelo_id) is None:
            return False, ""
        ref_units = self._db.fetch_one(
            "SELECT id FROM unidades_iot WHERE modelo_id = %s LIMIT 1",
            (int(modelo_id),),
        )
        ref_rut = self._db.fetch_one(
            "SELECT id FROM rutinas_autonomas WHERE modelo_id = %s LIMIT 1",
            (int(modelo_id),),
        )
        if ref_units or ref_rut:
            self._db.execute(
                "UPDATE catalogo_modelos SET activo = FALSE WHERE id = %s",
                (int(modelo_id),),
            )
            return True, "BAJA_LOGICA"
        self._db.execute("DELETE FROM catalogo_modelos WHERE id = %s", (int(modelo_id),))
        return True, "ELIMINACION_FISICA"

    def find_capacidades(
        self,
        modelo_id: int,
        *,
        only_active: bool = False,
    ) -> List[CapacidadModeloEntity]:
        where = "AND activo = TRUE " if only_active else ""
        rows = self._db.fetch_all(
            "SELECT id, modelo_id, codigo_fisico, nombre_base, descripcion, categoria, "
            "admite_pulso, habilitado_invitado_base, activo "
            f"FROM capacidades_modelo WHERE modelo_id = %s {where}ORDER BY codigo_fisico ASC",
            (int(modelo_id),),
        )
        return [self._cap_to_entity(r) for r in rows]

    def find_capacidad_by_id(self, capacidad_id: int) -> Optional[CapacidadModeloEntity]:
        row = self._db.fetch_one(
            "SELECT id, modelo_id, codigo_fisico, nombre_base, descripcion, categoria, "
            "admite_pulso, habilitado_invitado_base, activo "
            "FROM capacidades_modelo WHERE id = %s",
            (int(capacidad_id),),
        )
        return self._cap_to_entity(row) if row else None

    def find_capacidad_by_modelo_and_codigo(
        self,
        modelo_id: int,
        codigo_fisico: int,
    ) -> Optional[CapacidadModeloEntity]:
        row = self._db.fetch_one(
            "SELECT id, modelo_id, codigo_fisico, nombre_base, descripcion, categoria, "
            "admite_pulso, habilitado_invitado_base, activo "
            "FROM capacidades_modelo WHERE modelo_id = %s AND codigo_fisico = %s",
            (int(modelo_id), int(codigo_fisico)),
        )
        return self._cap_to_entity(row) if row else None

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
        try:
            new_id = self._db.execute(
                "INSERT INTO capacidades_modelo "
                "(modelo_id, codigo_fisico, nombre_base, descripcion, categoria, "
                "admite_pulso, habilitado_invitado_base, activo) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    int(modelo_id),
                    int(codigo_fisico),
                    nombre_base.strip(),
                    descripcion.strip(),
                    categoria.upper(),
                    bool(admite_pulso),
                    bool(habilitado_invitado_base),
                    bool(activo),
                ),
            )
        except Exception as exc:
            raise self.translate_sql_error(exc) from exc
        created = self.find_capacidad_by_id(new_id)
        if created is None:
            raise RuntimeError("No se pudo recuperar la capacidad recién creada.")
        return created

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
        if self.find_capacidad_by_id(capacidad_id) is None:
            return None
        try:
            self._db.execute(
                "UPDATE capacidades_modelo SET codigo_fisico = %s, nombre_base = %s, "
                "descripcion = %s, categoria = %s, admite_pulso = %s, "
                "habilitado_invitado_base = %s, activo = %s WHERE id = %s",
                (
                    int(codigo_fisico),
                    nombre_base.strip(),
                    descripcion.strip(),
                    categoria.upper(),
                    bool(admite_pulso),
                    bool(habilitado_invitado_base),
                    bool(activo),
                    int(capacidad_id),
                ),
            )
        except Exception as exc:
            raise self.translate_sql_error(exc) from exc
        return self.find_capacidad_by_id(capacidad_id)

    def delete_capacidad(self, capacidad_id: int) -> bool:
        affected = self._db.execute(
            "DELETE FROM capacidades_modelo WHERE id = %s",
            (int(capacidad_id),),
        )
        return affected > 0

    def count_kpi(self) -> Dict[str, int]:
        row = self._db.fetch_one(
            "SELECT COUNT(*) AS total, SUM(CASE WHEN activo = TRUE THEN 1 ELSE 0 END) AS activos "
            "FROM catalogo_modelos"
        )
        return {
            "total": int((row or {}).get("total") or 0),
            "activos": int((row or {}).get("activos") or 0),
        }
