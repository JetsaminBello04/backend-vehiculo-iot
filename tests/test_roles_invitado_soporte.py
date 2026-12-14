"""Pruebas RBAC/BOLA: Invitados exclusivos, Propietarios, Soporte temporal y Admin Dashboard."""

from typing import Any, Dict

from fastapi.testclient import TestClient


class TestRolesInvitadoSoporte:
    """Verifica aislamiento de roles, BOLA, reservas 409, soporte temporal y auditoría."""

    def _login(self, client: TestClient, email: str, password: str) -> Dict[str, Any]:
        resp = client.post("/api/auth/login", json={"email": email, "password": password})
        assert resp.status_code == 200
        return resp.json()

    def test_bola_y_soporte_temporal_admin_vs_propietario(self, client: TestClient) -> None:
        admin = self._login(client, "admin@orchid-iot.local", "AdminOrchid2026!")
        oper = self._login(client, "operador@orchid-iot.local", "OperadorOrchid2026!")
        otro = self._login(client, "otro@orchid-iot.local", "OtroOrchid2026!")

        h_admin = {"Authorization": f"Bearer {admin['access_token']}"}
        h_oper = {"Authorization": f"Bearer {oper['access_token']}"}
        h_otro = {"Authorization": f"Bearer {otro['access_token']}"}

        # Otro operador no puede ver ni operar unidad #2 (propiedad de operador #2)
        assert client.get("/api/vehiculos/2", headers=h_otro).status_code == 403
        assert client.post("/api/vehiculos/2/comandos", json={"codigo": 1}, headers=h_otro).status_code == 403

        # ADMIN no puede operar unidad #2 VENDIDO sin pase de soporte activo
        blocked_admin = client.post("/api/vehiculos/2/comandos", json={"codigo": 1}, headers=h_admin)
        assert blocked_admin.status_code == 403
        assert blocked_admin.headers.get("X-Error-Code") == "SOPORTE_TEMPORAL_REQUERIDO"

        # Propietario otorga pase temporal de 30 min al ADMIN
        pase_resp = client.post(
            "/api/vehiculos/2/soporte/otorgar",
            json={"motivo": "Diagnóstico de pala", "duracion_min": 30},
            headers=h_oper,
        )
        assert pase_resp.status_code == 201
        pase_id = pase_resp.json()["id"]

        # Ahora ADMIN sí puede operar unidad #2
        assert client.post("/api/vehiculos/2/comandos", json={"codigo": 1}, headers=h_admin).status_code == 200

        # Propietario revoca el pase -> ADMIN vuelve a recibir 403
        assert client.post(f"/api/soporte/{pase_id}/revocar", headers=h_oper).status_code == 200
        assert client.post("/api/vehiculos/2/comandos", json={"codigo": 1}, headers=h_admin).status_code == 403

    def test_flujo_invitado_exclusivo_409_filtrado_comandos_y_cierre(self, client: TestClient) -> None:
        modelos = client.get("/api/publico/modelos")
        assert modelos.status_code == 200
        assert modelos.json()["total"] == 1

        exh = client.get("/api/publico/exhibicion")
        assert exh.status_code == 200
        assert exh.json()["items"][0]["disponible_ahora"] is True

        res1 = client.post(
            "/api/invitados/reservas",
            json={"vehiculo_id": 1, "duracion_seg": 180, "identificador_visitante": "Visitante A"},
        )
        assert res1.status_code == 201
        guest_headers = {"Authorization": f"Bearer {res1.json()['access_token']}"}

        # Segunda reserva simultánea debe devolver 409 Conflict
        res2 = client.post(
            "/api/invitados/reservas",
            json={"vehiculo_id": 1, "duracion_seg": 180, "identificador_visitante": "Visitante B"},
        )
        assert res2.status_code == 409

        # Invitado puede ejecutar código 1 (permitido) y 12 (DETENER), pero NO 14 (Apagar) ni ver historial
        assert client.post("/api/vehiculos/1/comandos", json={"codigo": 1}, headers=guest_headers).status_code == 200
        assert client.post("/api/vehiculos/1/comandos", json={"codigo": 14}, headers=guest_headers).status_code == 403
        assert client.get("/api/vehiculos/1/historial", headers=guest_headers).status_code == 403

        # Cerrar reserva libera la unidad
        assert client.post("/api/invitados/reservas/cerrar", headers=guest_headers).status_code == 200
        exh_after = client.get("/api/publico/exhibicion")
        assert exh_after.json()["items"][0]["disponible_ahora"] is True

    def test_propietario_exhibicion_presets_y_admin_dashboard(self, client: TestClient) -> None:
        admin = self._login(client, "admin@orchid-iot.local", "AdminOrchid2026!")
        oper = self._login(client, "operador@orchid-iot.local", "OperadorOrchid2026!")
        h_admin = {"Authorization": f"Bearer {admin['access_token']}"}
        h_oper = {"Authorization": f"Bearer {oper['access_token']}"}

        # Propietario crea preset temporizado (duracion_ms=650) pero no puede crear comando base
        bad_base = client.post(
            "/api/vehiculos/2/comandos/catalogo",
            json={"nombre": "Base ilegal", "codigo_fisico": 1, "categoria": "DESPLAZAMIENTO"},
            headers=h_oper,
        )
        assert bad_base.status_code == 403

        preset = client.post(
            "/api/vehiculos/2/comandos/catalogo",
            json={
                "nombre": "Avance suave 650ms",
                "codigo_fisico": 1,
                "categoria": "DESPLAZAMIENTO",
                "duracion_ms": 650,
                "permitido_invitado": True,
            },
            headers=h_oper,
        )
        assert preset.status_code == 201
        assert preset.json()["codigo_logico"] >= 100

        # Propietario pasa unidad #2 a EXHIBICION y regresa a VENDIDO
        to_exh = client.post(
            "/api/vehiculos/2/modo-exhibicion",
            json={"habilitar": True, "motivo": "Mostrador"},
            headers=h_oper,
        )
        assert to_exh.status_code == 200
        assert to_exh.json()["estado_comercial"] == "EXHIBICION"

        back_sold = client.post(
            "/api/vehiculos/2/modo-exhibicion",
            json={"habilitar": False},
            headers=h_oper,
        )
        assert back_sold.status_code == 200
        assert back_sold.json()["estado_comercial"] == "VENDIDO"

        # Admin crea unidad clonando 14 capacidades y consulta dashboard + auditoría paginada
        new_u = client.post(
            "/api/vehiculos",
            json={"nombre": "Orquidea Nueva 04", "modelo_id": 1, "estado_comercial": "DISPONIBLE"},
            headers=h_admin,
        )
        assert new_u.status_code == 201
        assert new_u.json()["comandos_clonados"] == 14

        dash = client.get("/api/admin/dashboard", headers=h_admin)
        assert dash.status_code == 200
        assert dash.json()["vehiculos_por_estado"]["total"] == 4

        audit = client.get("/api/admin/auditoria?limit=10&offset=0", headers=h_admin)
        assert audit.status_code == 200
        assert audit.json()["total"] >= 1
