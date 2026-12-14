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
        row = self._db.fetch_one(f"{self._SELECT_BASE} WHERE u.id = %s", (int(entity_id),))
        return self._to_entity(row) if row else None

    def find_all(
        self,
        *,
        estado_comercial: Optional[str] = None,
        modelo_id: Optional[int] = None,
        solo_activos: Optional[bool] = None,
    ) -> List[VehiculoEntity]:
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
            new_id = self._db.execute(
                "INSERT INTO unidades_iot "
                "(nombre, modelo_id, modelo_texto, numero_serie, controlador_hw, descripcion, "
                "estado_comercial, propietario_id, activo) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, TRUE)",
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
            )
            self._db.execute(
                "INSERT IGNORE INTO telemetria_instantanea (vehiculo_id, ultimo_comando_id, hw_en_linea) "
                "VALUES (%s, NULL, FALSE)",
                (new_id,),
            )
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
            self._db.execute(
                "UPDATE unidades_iot SET nombre = %s, modelo_id = %s, modelo_texto = %s, "
                "numero_serie = %s, controlador_hw = %s, descripcion = %s, "
                "estado_comercial = %s, activo = %s WHERE id = %s",
                (
                    nombre.strip() if nombre is not None else current.nombre,
                    modelo_id if modelo_id is not None else current.modelo_id,
                    modelo_texto.strip() if modelo_texto is not None else current.modelo_texto,
                    numero_serie if numero_serie is not None else current.numero_serie,
                    controlador_hw.strip() if controlador_hw is not None else current.controlador_hw,
                    descripcion.strip() if descripcion is not None else current.descripcion,
                    estado_comercial.upper() if estado_comercial is not None else current.estado_comercial,
                    bool(activo) if activo is not None else current.activo,
                    int(vehiculo_id),
                ),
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
        """Asigna propietario con bloqueo FOR UPDATE, guarda trazabilidad y revoca soportes activos."""
        with self._db.transaction() as conn:
            cursor = conn.cursor(dictionary=True)
            try:
                cursor.execute(
                    "SELECT id, propietario_id FROM unidades_iot WHERE id = %s FOR UPDATE",
                    (int(vehiculo_id),),
                )
                row = cursor.fetchone()
                if not row:
                    return None, None
                anterior_id = (
                    int(row["propietario_id"]) if row.get("propietario_id") is not None else None
                )
                estado_final = (
                    nuevo_estado_comercial.upper()
                    if nuevo_estado_comercial
                    else ("VENDIDO" if nuevo_propietario_id is not None else "DISPONIBLE")
                )
                cursor.execute(
                    "UPDATE unidades_iot SET propietario_id = %s, estado_comercial = %s WHERE id = %s",
                    (nuevo_propietario_id, estado_final, int(vehiculo_id)),
                )
                cursor.execute(
                    "INSERT INTO trazabilidad_propietarios "
                    "(vehiculo_id, propietario_anterior_id, propietario_nuevo_id, asignado_por_id, motivo) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (
                        int(vehiculo_id),
                        anterior_id,
                        nuevo_propietario_id,
                        int(asignado_por_id),
                        motivo.strip()[:255],
                    ),
                )
                cursor.execute(
                    "UPDATE pases_soporte SET estado = 'REVOCADO', revocado_en = CURRENT_TIMESTAMP, "
                    "revocado_por_id = %s WHERE vehiculo_id = %s AND estado = 'ACTIVO'",
                    (int(asignado_por_id), int(vehiculo_id)),
                )
            finally:
                cursor.close()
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
        """Baja lógica si conserva historial/trazabilidad/reservas/soporte; eliminación física si no."""
        if self.find_by_id(vehiculo_id) is None:
            return False, ""
        has_refs = False
        for tbl in (
            "historial_comandos",
            "trazabilidad_propietarios",
            "reservas_exhibicion",
            "pases_soporte",
        ):
            ref = self._db.fetch_one(
                f"SELECT id FROM {tbl} WHERE vehiculo_id = %s LIMIT 1",
                (int(vehiculo_id),),
            )
            if ref:
                has_refs = True
                break
        if has_refs:
            self._db.execute(
                "UPDATE unidades_iot SET activo = FALSE, estado_comercial = 'INACTIVO', "
                "dado_baja_en = COALESCE(dado_baja_en, CURRENT_TIMESTAMP) WHERE id = %s",
                (int(vehiculo_id),),
            )
            return True, "BAJA_LOGICA"
        self._db.execute("DELETE FROM unidades_iot WHERE id = %s", (int(vehiculo_id),))
        return True, "ELIMINACION_FISICA"

    def upsert_telemetry(
        self,
        vehiculo_id: int,
        *,
        ultimo_comando_id: Optional[int] = None,
        hw_en_linea: Optional[bool] = None,
    ) -> None:
        current = self._db.fetch_one(
            "SELECT ultimo_comando_id, hw_en_linea FROM telemetria_instantanea WHERE vehiculo_id = %s",
            (int(vehiculo_id),),
        )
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
        self._db.execute(
            "INSERT INTO telemetria_instantanea (vehiculo_id, ultimo_comando_id, hw_en_linea) "
            "VALUES (%s, %s, %s) "
            "ON DUPLICATE KEY UPDATE ultimo_comando_id = VALUES(ultimo_comando_id), "
            "hw_en_linea = VALUES(hw_en_linea), actualizado_en = CURRENT_TIMESTAMP",
            (int(vehiculo_id), cmd_id, hw),
        )

    def get_telemetry(self, vehiculo_id: int) -> Optional[Dict[str, Any]]:
        return self._db.fetch_one(
            "SELECT t.vehiculo_id, t.ultimo_comando_id, t.hw_en_linea, t.actualizado_en, "
            "c.nombre AS comando_nombre, c.codigo_logico, c.codigo_fisico, c.duracion_ms "
            "FROM telemetria_instantanea t "
            "LEFT JOIN comandos_unidad c ON c.id = t.ultimo_comando_id "
            "WHERE t.vehiculo_id = %s",
            (int(vehiculo_id),),
        )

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
