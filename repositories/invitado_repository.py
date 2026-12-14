"""Repositorio de reservas exclusivas de exhibición para visitantes invitados."""

from typing import Any, Dict, List, Optional

from core.exceptions import ConflictError
from domain.entities import ReservaExhibicionEntity
from repositories.base_repository import BaseRepository


class InvitadoRepository(BaseRepository):
    """Persiste `reservas_exhibicion` garantizando exclusividad por unidad en EXHIBICION."""

    @property
    def table_name(self) -> str:
        return "reservas_exhibicion"

    @staticmethod
    def _to_entity(row: Dict[str, Any]) -> ReservaExhibicionEntity:
        return ReservaExhibicionEntity(
            id=int(row["id"]),
            vehiculo_id=int(row["vehiculo_id"]),
            usuario_invitado_id=row.get("usuario_invitado_id"),
            identificador_visitante=str(row["identificador_visitante"]),
            estado=str(row["estado"]),
            duracion_seg=int(row["duracion_seg"]),
            inicia_en=row["inicia_en"],
            expira_en=row["expira_en"],
            cerrada_en=row.get("cerrada_en"),
            vehiculo_nombre=row.get("vehiculo_nombre"),
        )

    def expirar_vencidas(self) -> int:
        return self._db.execute(
            "UPDATE reservas_exhibicion "
            "SET estado = 'EXPIRADA', cerrada_en = expira_en "
            "WHERE estado = 'ACTIVA' AND expira_en <= CURRENT_TIMESTAMP"
        )

    def find_by_id(self, entity_id: int) -> Optional[ReservaExhibicionEntity]:
        self.expirar_vencidas()
        row = self._db.fetch_one(
            "SELECT r.*, u.nombre AS vehiculo_nombre "
            "FROM reservas_exhibicion r "
            "LEFT JOIN unidades_iot u ON u.id = r.vehiculo_id "
            "WHERE r.id = %s",
            (int(entity_id),),
        )
        return self._to_entity(row) if row else None

    def find_all(self) -> List[ReservaExhibicionEntity]:
        self.expirar_vencidas()
        rows = self._db.fetch_all(
            "SELECT r.*, u.nombre AS vehiculo_nombre "
            "FROM reservas_exhibicion r "
            "LEFT JOIN unidades_iot u ON u.id = r.vehiculo_id "
            "ORDER BY r.inicia_en DESC, r.id DESC LIMIT 100"
        )
        return [self._to_entity(r) for r in rows]

    def find_activas(self) -> List[ReservaExhibicionEntity]:
        self.expirar_vencidas()
        rows = self._db.fetch_all(
            "SELECT r.*, u.nombre AS vehiculo_nombre "
            "FROM reservas_exhibicion r "
            "LEFT JOIN unidades_iot u ON u.id = r.vehiculo_id "
            "WHERE r.estado = 'ACTIVA' AND r.expira_en > CURRENT_TIMESTAMP "
            "ORDER BY r.expira_en ASC"
        )
        return [self._to_entity(r) for r in rows]

    def find_activa_por_vehiculo(self, vehiculo_id: int) -> Optional[ReservaExhibicionEntity]:
        self.expirar_vencidas()
        row = self._db.fetch_one(
            "SELECT r.*, u.nombre AS vehiculo_nombre "
            "FROM reservas_exhibicion r "
            "LEFT JOIN unidades_iot u ON u.id = r.vehiculo_id "
            "WHERE r.vehiculo_id = %s AND r.estado = 'ACTIVA' AND r.expira_en > CURRENT_TIMESTAMP "
            "ORDER BY r.id DESC LIMIT 1",
            (int(vehiculo_id),),
        )
        return self._to_entity(row) if row else None

    def create_exclusive(
        self,
        *,
        vehiculo_id: int,
        usuario_invitado_id: Optional[int],
        identificador_visitante: str,
        duracion_seg: int,
    ) -> ReservaExhibicionEntity:
        """Reserva de forma atómica invocando `pa_iniciar_reserva_invitado`."""
        try:
            rows = self._db.call_procedure(
                "pa_iniciar_reserva_invitado",
                (
                    int(vehiculo_id),
                    usuario_invitado_id,
                    identificador_visitante.strip()[:80],
                    int(duracion_seg),
                ),
                commit=True,
            )
            reserva_id = int(rows[0]["id"])
        except ConflictError:
            raise
        except Exception as exc:
            errno = getattr(exc, "errno", None)
            if errno == 1644:
                raise ConflictError(
                    "La unidad no se encuentra activa en modo EXHIBICION.",
                    error_code="UNIDAD_NO_EXHIBICION",
                ) from exc
            translated = self.translate_sql_error(exc)
            if isinstance(translated, ConflictError):
                raise ConflictError(
                    "Esta unidad ya está reservada por otro visitante en este momento.",
                    error_code="UNIDAD_OCUPADA_INVITADO",
                ) from exc
            raise translated from exc

        created = self.find_by_id(reserva_id)
        if created is None:
            raise RuntimeError("No se pudo recuperar la reserva recién creada.")
        return created

    def cerrar_reserva(self, reserva_id: int, estado_final: str) -> Optional[ReservaExhibicionEntity]:
        try:
            self._db.call_procedure(
                "pa_cerrar_reserva_invitado",
                (int(reserva_id), estado_final.upper()),
                commit=True,
            )
        except Exception as exc:
            raise self.translate_sql_error(exc) from exc
        return self.find_by_id(reserva_id)
