"""Controlador REST multimodal de interpretación de voz IA (`/api/voz/*`)."""

from typing import Optional

from fastapi import File, Form, Header, Request, UploadFile

from controllers.base_controller import BaseController
from schemas.voz_schema import VozInterpretacionResponseSchema, VozSaludResponseSchema
from services.auth_service import AuthService
from services.voz_ia_service import VozIAService


class VozController(BaseController):
    """Expone diagnóstico de proveedores IA e interpretación de audio/texto sin ejecutar hardware."""

    def __init__(self, voz_service: VozIAService, auth_service: AuthService) -> None:
        super().__init__(prefix="/api/voz", tags=["Voz IA Multimodal"])
        self._voz_service: VozIAService = voz_service
        self._auth: AuthService = auth_service
        self.register_routes()

    def register_routes(self) -> None:
        self._router.add_api_route(
            "/salud",
            self.salud,
            methods=["GET"],
            response_model=VozSaludResponseSchema,
            summary="Estado de proveedores de voz IA configurados y límites",
        )
        self._router.add_api_route(
            "/interpretar",
            self.interpretar,
            methods=["POST"],
            response_model=VozInterpretacionResponseSchema,
            summary="Interpreta audio en RAM o texto devolviendo propuesta JSON doblemente validada",
        )

    def salud(self) -> dict:
        return self._voz_service.obtener_salud()

    async def interpretar(
        self,
        request: Request,
        authorization: Optional[str] = Header(default=None, alias="Authorization"),
        audio: Optional[UploadFile] = File(default=None),
        proveedor: str = Form(default="gemini"),
        vehiculo_id: int = Form(default=1, ge=1),
        duracion_seg: Optional[float] = Form(default=None),
        texto_respaldo: Optional[str] = Form(default=None),
    ) -> dict:
        usuario = self.require_user(self._auth, authorization)
        client_ip = request.client.host if request.client else "127.0.0.1"
        return await self._voz_service.interpretar(
            usuario=usuario,
            vehiculo_id=vehiculo_id,
            proveedor=proveedor,
            audio=audio,
            texto_respaldo=texto_respaldo,
            duracion_seg=duracion_seg,
            client_ip=client_ip,
        )
