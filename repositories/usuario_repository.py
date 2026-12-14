"""Repositorio de cuentas de usuario y lista negra persistente de tokens JWT."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from domain.entities import UsuarioEntity
from repositories.base_repository import BaseRepository


class UsuarioRepository(BaseRepository):
    """Persiste `cuentas_usuario` y `tokens_revocados` en Amazon RDS."""

    @property
    def table_name(self) -> str:
        return "cuentas_usuario"

    @staticmethod
    def _to_entity(row: Dict[str, Any]) -> UsuarioEntity:
        return UsuarioEntity(
            id=int(row["id"]),
            nombre=str(row["nombre"]),
            email=str(row["email"]),
            password_hash=str(row["password_hash"]),
            rol=str(row["rol"]),
            activo=bool(row["activo"]),
            version_token=int(row.get("version_token") or 1),
            creado_en=row.get("creado_en"),
        )

    def find_by_id(self, entity_id: int) -> Optional[UsuarioEntity]:
        row = self._db.fetch_one(
            "SELECT id, nombre, email, password_hash, rol, activo, version_token, creado_en "
            "FROM cuentas_usuario WHERE id = %s",
            (int(entity_id),),
        )
        return self._to_entity(row) if row else None

    def find_all(self) -> List[UsuarioEntity]:
        rows = self._db.fetch_all(
            "SELECT id, nombre, email, password_hash, rol, activo, version_token, creado_en "
            "FROM cuentas_usuario ORDER BY id ASC"
        )
        return [self._to_entity(r) for r in rows]

    def find_by_email(self, email: str) -> Optional[UsuarioEntity]:
        row = self._db.fetch_one(
            "SELECT id, nombre, email, password_hash, rol, activo, version_token, creado_en "
            "FROM cuentas_usuario WHERE LOWER(email) = LOWER(%s)",
            (email.strip(),),
        )
        return self._to_entity(row) if row else None

    def find_system_guest_account(self) -> Optional[UsuarioEntity]:
        row = self._db.fetch_one(
            "SELECT id, nombre, email, password_hash, rol, activo, version_token, creado_en "
            "FROM cuentas_usuario WHERE rol = 'INVITADO' AND activo = TRUE ORDER BY id ASC LIMIT 1"
        )
        return self._to_entity(row) if row else None

    def create(
        self,
        *,
        nombre: str,
        email: str,
        password_hash: str,
        rol: str = "OPERADOR",
        activo: bool = True,
    ) -> UsuarioEntity:
        try:
            new_id = self._db.execute(
                "INSERT INTO cuentas_usuario (nombre, email, password_hash, rol, activo, version_token) "
                "VALUES (%s, %s, %s, %s, %s, 1)",
                (nombre.strip(), email.strip().lower(), password_hash, rol.upper(), bool(activo)),
            )
        except Exception as exc:
            raise self.translate_sql_error(exc) from exc
        created = self.find_by_id(new_id)
        if created is None:
            raise RuntimeError("No se pudo recuperar la cuenta recién creada.")
        return created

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
        actual = self.find_by_id(usuario_id)
        if actual is None:
            return None
        new_ver = actual.version_token + 1 if increment_token_version else actual.version_token
        self._db.execute(
            "UPDATE cuentas_usuario "
            "SET nombre = %s, rol = %s, activo = %s, password_hash = %s, version_token = %s "
            "WHERE id = %s",
            (
                nombre.strip() if nombre is not None else actual.nombre,
                rol.upper() if rol is not None else actual.rol,
                bool(activo) if activo is not None else actual.activo,
                password_hash if password_hash is not None else actual.password_hash,
                new_ver,
                int(usuario_id),
            ),
        )
        return self.find_by_id(usuario_id)

    def revoke_token(
        self,
        *,
        jti: str,
        usuario_id: int,
        tipo_token: str,
        expira_en: datetime,
        motivo: str = "LOGOUT",
    ) -> None:
        exp_utc = (
            expira_en.astimezone(timezone.utc).replace(tzinfo=None)
            if expira_en.tzinfo
            else expira_en
        )
        self._db.execute(
            "INSERT IGNORE INTO tokens_revocados (jti, usuario_id, tipo_token, motivo, expira_en) "
            "VALUES (%s, %s, %s, %s, %s)",
            (jti, int(usuario_id), tipo_token.upper(), motivo[:120], exp_utc),
        )

    def is_token_revoked(self, jti: str) -> bool:
        row = self._db.fetch_one(
            "SELECT id FROM tokens_revocados WHERE jti = %s LIMIT 1",
            (jti,),
        )
        return row is not None

    def count_by_role(self) -> List[Dict[str, Any]]:
        rows = self._db.fetch_all(
            "SELECT rol, COUNT(*) AS total, SUM(CASE WHEN activo = TRUE THEN 1 ELSE 0 END) AS activos "
            "FROM cuentas_usuario GROUP BY rol ORDER BY rol"
        )
        return [
            {
                "rol": str(r["rol"]),
                "total": int(r["total"] or 0),
                "activos": int(r["activos"] or 0),
            }
            for r in rows
        ]
