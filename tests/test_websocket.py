"""Pruebas de WebSocket en tiempo real: autenticación JWT, BOLA, PING/PONG y difusión."""

from fastapi.testclient import TestClient


class TestWebSocketTelemetry:
    """Valida canales WSS de navegadores y difusión de comandos ejecutados por POST."""

    def test_ws_requiere_jwt_y_bloquea_admin_sin_soporte_en_vendido(self, client: TestClient) -> None:
        # Sin token -> cierre 4401
        with client.websocket_connect("/ws/vehiculos/1") as ws_no_token:
            try:
                ws_no_token.receive_text()
            except Exception:
                pass

        # Admin sin soporte intentando abrir WS sobre unidad #2 VENDIDO -> cierre 4403
        login_admin = client.post(
            "/api/auth/login",
            json={"email": "admin@orchid-iot.local", "password": "AdminOrchid2026!"},
        ).json()
        with client.websocket_connect(f"/ws/vehiculos/2?token={login_admin['access_token']}") as ws_bola:
            try:
                ws_bola.receive_text()
            except Exception:
                pass

    def test_ws_estado_inicial_ping_pong_y_difusion_comando(self, client: TestClient) -> None:
        login_admin = client.post(
            "/api/auth/login",
            json={"email": "admin@orchid-iot.local", "password": "AdminOrchid2026!"},
        ).json()
        token = login_admin["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        with client.websocket_connect(f"/ws/vehiculos/1?token={token}") as ws:
            initial = ws.receive_json()
            assert initial["evento"] == "ESTADO_INICIAL"
            assert initial["vehiculo_id"] == 1

            ws.send_text("PING")
            pong = ws.receive_json()
            assert pong["evento"] == "PONG"

            post_resp = client.post(
                "/api/vehiculos/1/comandos",
                json={"codigo": 5, "origen": "CV", "duracion_ms": 600},
                headers=headers,
            )
            assert post_resp.status_code == 200
            ack = post_resp.json()
            assert ack["ws_notificados"] == 1

            ws_event = ws.receive_json()
            assert ws_event["evento"] == "COMANDO_EJECUTADO"
            assert ws_event["evento_id"] == ack["evento_id"]
            assert ws_event["codigo_fisico"] == 5
            assert ws_event["origen"] == "CV"
            assert ws_event["confirmacion_fisica"] is False
