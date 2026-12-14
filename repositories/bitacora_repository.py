"""Repositorio de bitácora de auditoría sanitizada con consultas paginadas y filtros."""

import json
from typing import Any, Dict, List, Optional, Tuple

from domain.entities import EventoAuditoriaEntity
from repositories.base_repository import BaseRepository


class BitacoraRepository(BaseRepository):
    """Persiste y consulta `bitacora_auditoria` con paginación y filtrado multicriterio."""

    @property
    def table_name(self) -> str:
        return "bitacora_auditoria"

    @staticmethod
    def _to_entity(row: Dict[str, Any]) -> EventoAuditoriaEntity:
        raw_det = row.get("detalle_json")
        if isinstance(raw_det, str):
            try:
                raw_det = json.loads(raw_det)
            except ValueError:
                pass
        return EventoAuditoriaEntity(
            id=int(row["id"]),
            usuario_id=int(row["usuario_id"]) if row.get("usuario_id") is not None else None,
            rol_actor=str(row.get("rol_actor") or "SISTEMA"),
            accion=str(row["accion"]),
            recurso_tipo=str(row["recurso_tipo"]),
            recurso_id=row.get("recurso_id"),
            resultado=str(row.get("resultado") or "EXITO"),
            detalle_json=raw_det,
            creado_en=row.get("creado_en"),
        )

    def find_by_id(self, entity_id: int) -> Optional[EventoAuditoriaEntity]:
        row = self._db.fetch_one(
            "SELECT id, usuario_id, rol_actor, accion, recurso_tipo, recurso_id, resultado, "
            "detalle_json, creado_en FROM bitacora_auditoria WHERE id = %s",
            (int(entity_id),),
        )
        return self._to_entity(row) if row else None

    def find_all(self) -> List[EventoAuditoriaEntity]:
        _, items = self.find_paginated(limit=50, offset=0)
        return items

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
        serialized = (
            json.dumps(detalle_json, ensure_ascii=False, default=str)
            if detalle_json is not None
            else None
        )
        new_id = self._db.execute(
            "INSERT INTO bitacora_auditoria "
            "(usuario_id, rol_actor, accion, recurso_tipo, recurso_id, resultado, detalle_json) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (
                usuario_id,
                rol_actor.upper(),
                accion.upper()[:80],
                recurso_tipo.upper()[:50],
                str(recurso_id)[:64] if recurso_id is not None else None,
                resultado.upper(),
                serialized,
            ),
        )
        created = self.find_by_id(new_id)
        if created is None:
            raise RuntimeError("No se pudo recuperar el evento de auditoría.")
        return created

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
        clauses: List[str] = []
        params: List[Any] = []
        if fecha_desde:
            clauses.append("creado_en >= %s")
            params.append(fecha_desde.strip())
        if fecha_hasta:
            clauses.append("creado_en <= %s")
            params.append(fecha_hasta.strip())
        if usuario_id is not None:
            clauses.append("usuario_id = %s")
            params.append(int(usuario_id))
        if rol_actor:
            clauses.append("rol_actor = %s")
            params.append(rol_actor.strip().upper())
        if accion:
            clauses.append("accion LIKE %s")
            params.append(f"%{accion.strip().upper()}%")
        if recurso_tipo:
            clauses.append("recurso_tipo = %s")
            params.append(recurso_tipo.strip().upper())
        if resultado:
            clauses.append("resultado = %s")
            params.append(resultado.strip().upper())

        where = f"WHERE {' AND '.join(clauses)} " if clauses else ""
        count_row = self._db.fetch_one(
            f"SELECT COUNT(*) AS total FROM bitacora_auditoria {where}",
            tuple(params),
        )
        total = int((count_row or {}).get("total") or 0)
        safe_limit = max(1, min(200, int(limit)))
        safe_offset = max(0, int(offset))
        rows = self._db.fetch_all(
            "SELECT id, usuario_id, rol_actor, accion, recurso_tipo, recurso_id, resultado, "
            f"detalle_json, creado_en FROM bitacora_auditoria {where}"
            "ORDER BY creado_en DESC, id DESC LIMIT %s OFFSET %s",
            tuple(params + [safe_limit, safe_offset]),
        )
        return total, [self._to_entity(r) for r in rows]
