"""Repositorio de unidades IoT, trazabilidad de propietarios y telemetría instantánea."""

from typing import Any, Dict, List, Optional, Tuple

from domain.entities import TrazabilidadPropietarioEntity, VehiculoEntity
from repositories.base_repository import BaseRepository


class VehiculoRepository(BaseRepository):
    """Persiste `unidades_iot`, `trazabilidad_propietarios` y `telemetria_instantanea`."""

    @property
    def table_name(self) -> str:
        return "unidades_iot"

    _SELECT_BASE = (
        "SELECT u.id, u.nombre, u.modelo_id, u.modelo_texto, u.numero_serie, u.controlador_hw, "
        "u.descripcion, u.estado_comercial, u.propietario_id, u.activo, u.dado_baja_en, u.creado_en, "
        "m.clave_modelo, m.url_ilustracion, p.nombre AS propietario_nombre, p.email AS propietario_email "
        "FROM unidades_iot u "
        "LEFT JOIN catalogo_modelos m ON m.id = u.modelo_id "
        "LEFT JOIN cuentas_usuario p ON p.id = u.propietario_id "
    )

    @staticmethod
    def _to_entity(row: Dict[str, Any]) -> VehiculoEntity:
        return VehiculoEntity(
            id=int(row["id"]),
            nombre=str(row["nombre"]),
            modelo_texto=str(row.get("modelo_texto") or ""),
            estado_comercial=str(row.get("estado_comercial") or "DISPONIBLE"),
            modelo_id=int(row["modelo_id"]) if row.get("modelo_id") is not None else None,
            numero_serie=row.get("numero_serie"),
            controlador_hw=str(row.get("controlador_hw") or "ESP32"),
            descripcion=str(row.get("descripcion") or ""),
            propietario_id=(
                int(row["propietario_id"]) if row.get("propietario_id") is not None else None
            ),
            activo=bool(row.get("activo", True)),
            dado_baja_en=row.get("dado_baja_en"),
            creado_en=row.get("creado_en"),
            clave_modelo=row.get("clave_modelo"),
            url_ilustracion=row.get("url_ilustracion"),
            propietario_nombre=row.get("propietario_nombre"),
            propietario_email=row.get("propietario_email"),
        )

    def find_by_id(self, entity_id: int) -> Optional[VehiculoEntity]:
        rows = self._db.call_procedure("pa_obtener_unidad", (int(entity_id),))
        return self._to_entity(rows[0]) if rows else None

    def find_all(
        self,
        *,
        estado_comercial: Optional[str] = None,
        modelo_id: Optional[int] = None,
        solo_activos: Optional[bool] = None,
    ) -> List[VehiculoEntity]:
        if estado_comercial is None and modelo_id is None and solo_activos is not True:
            rows = self._db.call_procedure("pa_listar_unidades")
            return [self._to_entity(r) for r in rows]
        clauses: List[str] = []
        params: List[Any] = []
        if estado_comercial:
            clauses.append("u.estado_comercial = %s")
            params.append(estado_comercial.strip().upper())
        if modelo_id is not None:
            clauses.append("u.modelo_id = %s")
            params.append(int(modelo_id))
        if solo_activos is True:
            clauses.append("u.activo = TRUE")
        where = f"WHERE {' AND '.join(clauses)} " if clauses else ""
        rows = self._db.fetch_all(f"{self._SELECT_BASE} {where}ORDER BY u.id ASC", tuple(params))
        return [self._to_entity(r) for r in rows]

    def find_by_propietario(self, propietario_id: int) -> List[VehiculoEntity]:
        rows = self._db.fetch_all(
            f"{self._SELECT_BASE} WHERE u.propietario_id = %s AND u.activo = TRUE ORDER BY u.id ASC",
            (int(propietario_id),),
        )
        return [self._to_entity(r) for r in rows]

    def find_exhibicion_publica(self) -> List[VehiculoEntity]:
        rows = self._db.fetch_all(
            f"{self._SELECT_BASE} "
            "WHERE u.activo = TRUE AND u.estado_comercial = 'EXHIBICION' "
            "AND (m.id IS NULL OR m.activo = TRUE) ORDER BY u.id ASC"
        )
        return [self._to_entity(r) for r in rows]

    def find_by_modelo(self, modelo_id: int) -> List[VehiculoEntity]:
        rows = self._db.fetch_all(
            f"{self._SELECT_BASE} WHERE u.modelo_id = %s AND u.activo = TRUE ORDER BY u.id ASC",
            (int(modelo_id),),
        )
        return [self._to_entity(r) for r in rows]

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
        try:
            rows = self._db.call_procedure(
                "pa_crear_unidad",
                (
                    nombre.strip(),
                    modelo_id,
                    modelo_texto.strip(),
                    numero_serie.strip() if numero_serie else None,
                    controlador_hw.strip(),
                    descripcion.strip(),
                    estado_comercial.upper(),
                    propietario_id,
                ),
                commit=True,
            )
            new_id = int(rows[0]["id"])
        except Exception as exc:
            raise self.translate_sql_error(exc) from exc
        created = self.find_by_id(new_id)
        if created is None:
            raise RuntimeError("No se pudo recuperar la unidad recién creada.")
        return created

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
        current = self.find_by_id(vehiculo_id)
        if current is None:
            return None
        try:
            self._db.call_procedure(
                "pa_actualizar_unidad",
                (
                    int(vehiculo_id),
                    nombre.strip() if nombre is not None else current.nombre,
                    modelo_id if modelo_id is not None else current.modelo_id,
                    modelo_texto.strip() if modelo_texto is not None else current.modelo_texto,
                    numero_serie if numero_serie is not None else current.numero_serie,
                    controlador_hw.strip() if controlador_hw is not None else current.controlador_hw,
                    descripcion.strip() if descripcion is not None else current.descripcion,
                    estado_comercial.upper() if estado_comercial is not None else current.estado_comercial,
                    bool(activo) if activo is not None else current.activo,
                ),
                commit=True,
            )
        except Exception as exc:
            raise self.translate_sql_error(exc) from exc
        return self.find_by_id(vehiculo_id)

    def assign_owner_atomic(
        self,
        *,
        vehiculo_id: int,
        nuevo_propietario_id: Optional[int],
        nuevo_estado_comercial: Optional[str],
        asignado_por_id: int,
        motivo: str,
    ) -> Tuple[Optional[VehiculoEntity], Optional[int]]:
        """Asigna propietario atómicamente mediante `pa_asignar_propietario_unidad`."""
        try:
            rows = self._db.call_procedure(
                "pa_asignar_propietario_unidad",
                (
                    int(vehiculo_id),
                    nuevo_propietario_id,
                    nuevo_estado_comercial.upper() if nuevo_estado_comercial else None,
                    int(asignado_por_id),
                    motivo.strip()[:255],
                ),
                commit=True,
            )
        except Exception as exc:
            raise self.translate_sql_error(exc) from exc
        if not rows or not int(rows[0].get("encontrada") or 0):
            return None, None
        anterior_raw = rows[0].get("propietario_anterior_id")
        anterior_id = int(anterior_raw) if anterior_raw is not None else None
        return self.find_by_id(vehiculo_id), anterior_id

    def find_owner_history(self, vehiculo_id: int) -> List[TrazabilidadPropietarioEntity]:
        rows = self._db.fetch_all(
            "SELECT t.id, t.vehiculo_id, t.propietario_anterior_id, t.propietario_nuevo_id, "
            "t.asignado_por_id, t.motivo, t.asignado_en, "
            "pa.nombre AS propietario_anterior_nombre, pn.nombre AS propietario_nuevo_nombre, "
            "ad.nombre AS asignado_por_nombre "
            "FROM trazabilidad_propietarios t "
            "LEFT JOIN cuentas_usuario pa ON pa.id = t.propietario_anterior_id "
            "LEFT JOIN cuentas_usuario pn ON pn.id = t.propietario_nuevo_id "
            "LEFT JOIN cuentas_usuario ad ON ad.id = t.asignado_por_id "
            "WHERE t.vehiculo_id = %s ORDER BY t.asignado_en DESC, t.id DESC",
            (int(vehiculo_id),),
        )
        return [
            TrazabilidadPropietarioEntity(
                id=int(r["id"]),
                vehiculo_id=int(r["vehiculo_id"]),
                propietario_anterior_id=r.get("propietario_anterior_id"),
                propietario_nuevo_id=r.get("propietario_nuevo_id"),
                asignado_por_id=r.get("asignado_por_id"),
                motivo=str(r.get("motivo") or ""),
                asignado_en=r.get("asignado_en"),
                propietario_anterior_nombre=r.get("propietario_anterior_nombre"),
                propietario_nuevo_nombre=r.get("propietario_nuevo_nombre"),
                asignado_por_nombre=r.get("asignado_por_nombre"),
            )
            for r in rows
        ]

    def delete_hybrid(self, vehiculo_id: int) -> Tuple[bool, str]:
        """Baja híbrida invocando `pa_eliminar_unidad_hibrida`."""
        rows = self._db.call_procedure("pa_eliminar_unidad_hibrida", (int(vehiculo_id),), commit=True)
        if not rows:
            return False, ""
        modo = str(rows[0].get("modo_baja") or "")
        if modo == "NO_ENCONTRADO" or not modo:
            return False, ""
        return True, modo

    def upsert_telemetry(
        self,
        vehiculo_id: int,
        *,
        ultimo_comando_id: Optional[int] = None,
        hw_en_linea: Optional[bool] = None,
    ) -> None:
        current = self.get_telemetry(vehiculo_id)
        cmd_id = (
            ultimo_comando_id
            if ultimo_comando_id is not None
            else (current.get("ultimo_comando_id") if current else None)
        )
        hw = (
            bool(hw_en_linea)
            if hw_en_linea is not None
            else (bool(current.get("hw_en_linea")) if current else False)
        )
        self._db.call_procedure(
            "pa_actualizar_telemetria_unidad",
            (int(vehiculo_id), cmd_id, hw),
            commit=True,
        )

    def get_telemetry(self, vehiculo_id: int) -> Optional[Dict[str, Any]]:
        rows = self._db.call_procedure("pa_obtener_telemetria_unidad", (int(vehiculo_id),))
        return rows[0] if rows else None

    def count_by_estado(self) -> Dict[str, int]:
        rows = self._db.fetch_all(
            "SELECT estado_comercial, COUNT(*) AS cantidad FROM unidades_iot GROUP BY estado_comercial"
        )
        counts = {"DISPONIBLE": 0, "EXHIBICION": 0, "VENDIDO": 0, "INACTIVO": 0}
        for r in rows:
            est = str(r["estado_comercial"]).upper()
            if est in counts:
                counts[est] = int(r["cantidad"] or 0)
        counts["total"] = sum(counts.values())
        return counts
