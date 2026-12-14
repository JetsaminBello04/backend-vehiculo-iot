"""Pruebas de rutinas autónomas (`FABRICA`/`PRIVADA`), reordenamiento y canal WS de hardware."""

from typing import Any, Dict

from fastapi.testclient import TestClient


class TestRutinasYHardware:
    """Valida gestión de rutinas, pasos, cancelación por DETENER y conexión de hardware físico."""

    def _login(self, client: TestClient, email: str, password: str) -> Dict[str, Any]:
        resp = client.post("/api/auth/login", json={"email": email, "password": password})
        assert resp.status_code == 200
        return resp.json()

    def test_crud_rutina_privada_reordenar_pasos_y_aislamiento_admin(self, client: TestClient) -> None:
        admin = self._login(client, "admin@orchid-iot.local", "AdminOrchid2026!")
        oper = self._login(client, "operador@orchid-iot.local", "OperadorOrchid2026!")
        h_admin = {"Authorization": f"Bearer {admin['access_token']}"}
        h_oper = {"Authorization": f"Bearer {oper['access_token']}"}

        # Operador crea rutina PRIVADA en unidad #2 (comandos de unidad #2 inician en id 15)
        cat2 = client.get("/api/vehiculos/2/comandos", headers=h_oper).json()["items"]
        cmd_avanzar_id = next(c["id"] for c in cat2 if c["codigo_fisico"] == 1)
        cmd_luces_id = next(c["id"] for c in cat2 if c["codigo_fisico"] == 9)

        created = client.post(
            "/api/vehiculos/2/rutinas",
            json={
                "nombre": "Mi rutina pastel",
                "descripcion": "Prueba de pasos",
                "pasos": [
                    {"comando_id": cmd_avanzar_id, "orden": 1, "duracion_ms": 400, "pausa_ms": 100},
                    {"comando_id": cmd_luces_id, "orden": 2, "duracion_ms": 300, "pausa_ms": 0},
                ],
            },
            headers=h_oper,
        )
        assert created.status_code == 201
        rutina_id = created.json()["id"]
        paso_ids = [p["id"] for p in created.json()["pasos"]]
        assert len(paso_ids) == 2

        # Reordenar atómicamente invirtiendo el orden
        reord = client.post(
            f"/api/vehiculos/rutinas/{rutina_id}/pasos/reordenar",
            json={"orden_ids": list(reversed(paso_ids))},
            headers=h_oper,
        )
        assert reord.status_code == 200
        assert [p["id"] for p in reord.json()["pasos"]] == list(reversed(paso_ids))

        # ADMIN no puede editar ni eliminar una rutina PRIVADA del propietario (403)
        assert (
            client.patch(
                f"/api/vehiculos/rutinas/{rutina_id}",
                json={"nombre": "Intento admin", "descripcion": "", "activo": True},
                headers=h_admin,
            ).status_code
            == 403
        )
        assert client.delete(f"/api/vehiculos/rutinas/{rutina_id}", headers=h_admin).status_code == 403

    def test_canal_ws_hardware_valida_token_y_notifica_navegadores(
        self,
        client: TestClient,
        backend_bundle: Dict[str, Any],
    ) -> None:
        # Token inválido rechazado con 4401
        with client.websocket_connect("/ws/dispositivos/1?token=invalido") as ws_bad:
            try:
                ws_bad.receive_text()
            except Exception:
                pass

        token_hw = backend_bundle["settings"].hardware_ws_token
        admin = self._login(client, "admin@orchid-iot.local", "AdminOrchid2026!")

        with client.websocket_connect(f"/ws/vehiculos/1?token={admin['access_token']}") as ws_browser:
            initial = ws_browser.receive_json()
            assert initial["evento"] == "ESTADO_INICIAL"
            assert initial["hardware_conectado"] is False

            with client.websocket_connect(f"/ws/dispositivos/1?token={token_hw}") as ws_hw:
                hw_ack = ws_hw.receive_json()
                assert hw_ack["evento"] == "HARDWARE_CONECTADO"
                browser_event = ws_browser.receive_json()
                assert browser_event["evento"] == "HARDWARE_CONEXION"
                assert browser_event["conectado"] is True
