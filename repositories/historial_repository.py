"""Repositorio de historial operativo de comandos ejecutados."""

from typing import Any, Dict, List, Optional

from domain.entities import HistorialComandoEntity
from repositories.base_repository import BaseRepository


class HistorialRepository(BaseRepository):
    """Persiste `historial_comandos` con soporte de origen multimodal y duración."""

    @property
    def table_name(self) -> str:
        return "historial_comandos"

    @staticmethod
    def _to_entity(row: Dict[str, Any]) -> HistorialComandoEntity:
        return HistorialComandoEntity(
            id=int(row["id"]),
            vehiculo_id=int(row["vehiculo_id"]),
            comando_id=int(row["comando_id"]) if row.get("comando_id") is not None else None,
            usuario_id=int(row["usuario_id"]) if row.get("usuario_id") is not None else None,
            codigo_fisico=int(row["codigo_fisico"]),
            origen=str(row.get("origen") or "WEB"),
            estado=str(row.get("estado") or "ACEPTADO"),
            duracion_ms=row.get("duracion_ms"),
            creado_en=row.get("creado_en"),
            nombre_comando=row.get("nombre_comando"),
            codigo_logico=row.get("codigo_logico"),
        )

    def find_by_id(self, entity_id: int) -> Optional[HistorialComandoEntity]:
        row = self._db.fetch_one(
            "SELECT h.id, h.vehiculo_id, h.comando_id, h.usuario_id, h.codigo_fisico, "
            "h.origen, h.estado, h.duracion_ms, h.creado_en, "
            "c.nombre AS nombre_comando, c.codigo_logico "
            "FROM historial_comandos h "
            "LEFT JOIN comandos_unidad c ON c.id = h.comando_id "
            "WHERE h.id = %s",
            (int(entity_id),),
        )
        return self._to_entity(row) if row else None

    def find_all(self) -> List[HistorialComandoEntity]:
        rows = self._db.fetch_all(
            "SELECT h.id, h.vehiculo_id, h.comando_id, h.usuario_id, h.codigo_fisico, "
            "h.origen, h.estado, h.duracion_ms, h.creado_en, "
            "c.nombre AS nombre_comando, c.codigo_logico "
            "FROM historial_comandos h "
            "LEFT JOIN comandos_unidad c ON c.id = h.comando_id "
            "ORDER BY h.creado_en DESC, h.id DESC LIMIT 100"
        )
        return [self._to_entity(r) for r in rows]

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
        new_id = self._db.execute(
            "INSERT INTO historial_comandos "
            "(vehiculo_id, comando_id, usuario_id, codigo_fisico, origen, estado, duracion_ms) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (
                int(vehiculo_id),
                comando_id,
                usuario_id,
                int(codigo_fisico),
                origen.strip().upper()[:40],
                estado.strip().upper()[:40],
                duracion_ms,
            ),
        )
        created = self.find_by_id(new_id)
        if created is None:
            raise RuntimeError("No se pudo recuperar el registro de historial.")
        return created

    def find_by_vehiculo(
        self,
        vehiculo_id: int,
        *,
        limit: int = 25,
        origen: Optional[str] = None,
    ) -> List[HistorialComandoEntity]:
        params: List[Any] = [int(vehiculo_id)]
        extra = ""
        if origen:
            extra = "AND UPPER(h.origen) = %s "
            params.append(origen.strip().upper())
        params.append(max(1, min(100, int(limit))))
        rows = self._db.fetch_all(
            "SELECT h.id, h.vehiculo_id, h.comando_id, h.usuario_id, h.codigo_fisico, "
            "h.origen, h.estado, h.duracion_ms, h.creado_en, "
            "c.nombre AS nombre_comando, c.codigo_logico "
            "FROM historial_comandos h "
            "LEFT JOIN comandos_unidad c ON c.id = h.comando_id "
            f"WHERE h.vehiculo_id = %s {extra}"
            "ORDER BY h.creado_en DESC, h.id DESC LIMIT %s",
            tuple(params),
        )
        return [self._to_entity(r) for r in rows]

    def find_latest_by_vehiculo(self, vehiculo_id: int) -> Optional[HistorialComandoEntity]:
        items = self.find_by_vehiculo(vehiculo_id, limit=1)
        return items[0] if items else None

    def count_all(self) -> int:
        row = self._db.fetch_one("SELECT COUNT(*) AS total FROM historial_comandos")
        return int((row or {}).get("total") or 0)
