"""Pruebas de integración de Voz IA Multimodal (`/api/voz/salud` y `/api/voz/interpretar`)."""

from typing import Any, Dict

from fastapi.testclient import TestClient


class TestVozIAEndpoints:
    """Valida diagnóstico de proveedores, límites 2 MB / 8 s, MIME y doble validación determinista."""

    def _login_admin(self, client: TestClient) -> Dict[str, str]:
        resp = client.post(
            "/api/auth/login",
            json={"email": "admin@orchid-iot.local", "password": "AdminOrchid2026!"},
        )
        assert resp.status_code == 200
        return {"Authorization": f"Bearer {resp.json()['access_token']}"}

    def test_voz_salud_reporta_proveedores_y_limites(self, client: TestClient) -> None:
        resp = client.get("/api/voz/salud")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["providers"]["gemini"]["configured"] is True
        assert data["providers"]["groq"]["configured"] is False
        assert data["limits"]["max_audio_seconds"] == 8

    def test_voz_interpretar_texto_valido_y_rechazo_determinista(
        self,
        client: TestClient,
        backend_bundle: Dict[str, Any],
    ) -> None:
        headers = self._login_admin(client)

        ok_resp = client.post(
            "/api/voz/interpretar",
            data={"proveedor": "gemini", "vehiculo_id": "1", "texto_respaldo": "Avanza"},
            headers=headers,
        )
        assert ok_resp.status_code == 200
        ok_data = ok_resp.json()
        assert ok_data["valido"] is True
        assert ok_data["codigo"] == 1
        assert ok_data["duracion_ms"] == 700

        # Simular alucinación del modelo aceptando una orden negada -> el validador debe rechazarla
        backend_bundle["fake_gemini"].set_next_raw(
            {
                "valido": True,
                "transcripcion": "No avances",
                "codigo": 1,
                "duracion_ms": 700,
                "motivo_rechazo": None,
            }
        )
        rej_resp = client.post(
            "/api/voz/interpretar",
            data={"proveedor": "gemini", "vehiculo_id": "1", "texto_respaldo": "No avances"},
            headers=headers,
        )
        assert rej_resp.status_code == 200
        assert rej_resp.json()["valido"] is False
        assert rej_resp.json()["codigo"] is None

    def test_voz_valida_duracion_mime_y_tamano_audio(self, client: TestClient) -> None:
        headers = self._login_admin(client)

        too_long = client.post(
            "/api/voz/interpretar",
            data={"proveedor": "gemini", "vehiculo_id": "1", "duracion_seg": "12"},
            files={"audio": ("nota.webm", b"OggS1234", "audio/webm")},
            headers=headers,
        )
        assert too_long.status_code == 422

        bad_mime = client.post(
            "/api/voz/interpretar",
            data={"proveedor": "gemini", "vehiculo_id": "1", "duracion_seg": "2"},
            files={"audio": ("script.exe", b"MZ1234", "application/octet-stream")},
            headers=headers,
        )
        assert bad_mime.status_code == 422

        valid_audio = client.post(
            "/api/voz/interpretar",
            data={"proveedor": "gemini", "vehiculo_id": "1", "duracion_seg": "2.5"},
            files={"audio": ("comando.webm", b"WEBM_FAKE_BYTES", "audio/webm;codecs=opus")},
            headers=headers,
        )
        assert valid_audio.status_code == 200
        assert valid_audio.json()["valido"] is True
