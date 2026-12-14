"""Pruebas de integración REST: salud, auth/refresh/logout, modelos, unidades, comandos y rate limit."""

from typing import Any, Dict

from fastapi.testclient import TestClient


class TestRestApiContracts:
    """Valida los contratos REST principales del backend POO."""

    def _login(self, client: TestClient, email: str, password: str) -> Dict[str, Any]:
        resp = client.post("/api/auth/login", json={"email": email, "password": password})
        assert resp.status_code == 200
        return resp.json()

    def test_health_ok_y_degradado_sanitizado(
        self,
        client: TestClient,
        backend_bundle: Dict[str, Any],
    ) -> None:
        ok = client.get("/api/health")
        assert ok.status_code == 200
        assert ok.json()["status"] == "ok"
        assert ok.json()["database"]["database"] == "rds-mysql"

        backend_bundle["fake_db"].set_healthy(False)
        err = client.get("/api/health")
        assert err.status_code == 200
        data = err.json()
        assert data["status"] == "degraded"
        assert data["database"]["status"] == "error"
        assert "rds.amazonaws.com" not in (data["database"]["detail"] or "")

    def test_auth_providers_login_register_refresh_logout_y_me(self, client: TestClient) -> None:
        providers = client.get("/api/auth/providers")
        assert providers.status_code == 200
        assert providers.json()["google_enabled"] is False

        login = self._login(client, "admin@orchid-iot.local", "AdminOrchid2026!")
        assert login["refresh_token"]
        headers = {"Authorization": f"Bearer {login['access_token']}"}

        me = client.get("/api/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["rol"] == "ADMIN"

        ref = client.post("/api/auth/refresh", json={"refresh_token": login["refresh_token"]})
        assert ref.status_code == 200
        assert ref.json()["access_token"]

        out = client.post(
            "/api/auth/logout",
            json={"refresh_token": login["refresh_token"]},
            headers=headers,
        )
        assert out.status_code == 200

        # El token revocado ya no debe autenticar
        revoked_me = client.get("/api/auth/me", headers=headers)
        assert revoked_me.status_code == 401

        reg = client.post(
            "/api/auth/register",
            json={
                "nombre": "Nueva Propietaria",
                "email": "nueva@orchid-iot.local",
                "password": "ClaveSegura2026!",
                "rol": "ADMIN",  # debe ignorarse
            },
        )
        assert reg.status_code == 201
        assert reg.json()["usuario"]["rol"] == "OPERADOR"

    def test_modelos_capacidades_y_proteccion_detener_12(self, client: TestClient) -> None:
        admin = self._login(client, "admin@orchid-iot.local", "AdminOrchid2026!")
        headers = {"Authorization": f"Bearer {admin['access_token']}"}

        create_m = client.post(
            "/api/modelos",
            json={
                "clave_modelo": "ORQ-MINI-4F",
                "nombre_comercial": "Mini Orquidea 4F",
                "descripcion": "Modelo compacto de prueba",
            },
            headers=headers,
        )
        assert create_m.status_code == 201
        mid = create_m.json()["id"]

        cap = client.post(
            f"/api/modelos/{mid}/capacidades",
            json={
                "codigo_fisico": 12,
                "nombre_base": "Detener",
                "categoria": "EMERGENCIA",
                "admite_pulso": False,
                "habilitado_invitado_base": True,
            },
            headers=headers,
        )
        assert cap.status_code == 201
        cap_id = cap.json()["id"]

        # Prohibido desactivar o eliminar DETENER (12)
        bad_patch = client.patch(
            f"/api/modelos/capacidades/{cap_id}",
            json={
                "codigo_fisico": 12,
                "nombre_base": "Detener",
                "categoria": "EMERGENCIA",
                "admite_pulso": False,
                "habilitado_invitado_base": True,
                "activo": False,
            },
            headers=headers,
        )
        assert bad_patch.status_code == 400
        assert bad_patch.headers.get("X-Error-Code") == "DETENER_PROTEGIDO"

        bad_del = client.delete(f"/api/modelos/capacidades/{cap_id}", headers=headers)
        assert bad_del.status_code == 400

    def test_ejecutar_comandos_multimodales_y_rate_limit_nunca_bloquea_detener(
        self,
        client: TestClient,
        backend_bundle: Dict[str, Any],
    ) -> None:
        admin = self._login(client, "admin@orchid-iot.local", "AdminOrchid2026!")
        headers = {"Authorization": f"Bearer {admin['access_token']}"}

        for origen in ("WEB", "CV", "VOZ", "SENSOR"):
            resp = client.post(
                "/api/vehiculos/1/comandos",
                json={"codigo": 1, "origen": origen, "duracion_ms": 650},
                headers=headers,
            )
            assert resp.status_code == 200
            assert resp.json()["origen"] == origen

        hist_cv = client.get("/api/vehiculos/1/historial?origen=CV", headers=headers)
        assert hist_cv.status_code == 200
        assert hist_cv.json()["total"] == 1

        # Saturar rate limit con comandos normales y confirmar que DETENER (12) pasa siempre
        backend_bundle["backend"].settings._rate_limit_commands_per_min = 3
        backend_bundle["backend"].rate_limiter.reset()
        for _ in range(3):
            assert client.post("/api/vehiculos/1/comandos", json={"codigo": 1, "origen": "WEB"}, headers=headers).status_code == 200
        blocked = client.post("/api/vehiculos/1/comandos", json={"codigo": 1, "origen": "WEB"}, headers=headers)
        assert blocked.status_code == 429

        stop = client.post(
            "/api/vehiculos/1/comandos",
            json={"codigo": 12, "origen": "WEB", "es_emergencia": True},
            headers=headers,
        )
        assert stop.status_code == 200
        assert stop.json()["codigo_fisico"] == 12
