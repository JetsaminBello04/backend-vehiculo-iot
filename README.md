# Backend Plataforma IoT — FastAPI 100 % POO + Amazon RDS MySQL 8 + WebSockets + Voz IA

API REST, canales WebSocket en tiempo real e intérprete multimodal de Voz IA construidos bajo arquitectura **100 % Programación Orientada a Objetos (POO)** con Python, FastAPI, Pydantic v2 y **Amazon RDS MySQL 8** (despliegue objetivo: **AWS EC2 Windows Server + DuckDNS + Caddy HTTPS/WSS**).

> **Desarrollado por Jetsamin Bello Gonzales · Plataforma de Control IoT · 2026**

---

## Arquitectura POO (4 Pilares + Diagrama de Clases)

El código productivo mantiene **una clase principal por archivo**, **sin carpeta `routers/`** y **cero funciones `def` sueltas a nivel de módulo** (verificable por AST):

| Pilar POO | Aplicación concreta |
|---|---|
| **Abstracción** | `ComandoBase(ABC)`, `PoliticaAccesoBase(ABC)`, `ProveedorVozBase(ABC)`, `BaseRepository(ABC)`, `BaseService(ABC)`, `BaseController(ABC)`. |
| **Herencia** | 3 subclases de `ComandoBase`, 3 de `PoliticaAccesoBase`, 2 adaptadores de `ProveedorVozBase`, 9 repositorios de `BaseRepository`, 12 servicios de `BaseService`, 12 controladores de `BaseController` y 10 excepciones de `AppBaseException`. |
| **Encapsulamiento** | Atributos protegidos/privados (`_db`, `_settings`, `_browser_connections`, `_hardware_connections`, `_running_tasks`) expuestos mediante `@property` de solo lectura y transacciones atómicas en repositorios. |
| **Polimorfismo** | `ComandoFactory.crear()` despacha `ComandoParoEmergencia` (`12 DETENER` indeleble y sin rate-limit), `ComandoContinuoBase` o `ComandoPulsoTemporizado`; `FabricaPoliticasAcceso.para_usuario()` resuelve RBAC/BOLA por rol; `RegistroProveedoresVoz` selecciona `AdaptadorGeminiVoz` o `AdaptadorGroqVoz`. |

```mermaid
classDiagram
    direction TB

    class IoTBackendApplication
    class BaseController {
        <<abstract>>
        #_router: APIRouter
        +register_routes()*
    }
    class BaseService {
        <<abstract>>
        +service_name* str
    }
    class BaseRepository {
        <<abstract>>
        #_db: DatabaseManager
        +table_name* str
        +find_by_id(id)*
        +find_all()*
    }
    class ComandoBase {
        <<abstract>>
        +validar_ejecucion()*
        +construir_payload()* dict
    }
    class PoliticaAccesoBase {
        <<abstract>>
        +puede_leer_unidad()* bool
        +puede_operar_unidad()* bool
    }
    class ProveedorVozBase {
        <<abstract>>
        +interpretar_audio()* dict
        +interpretar_texto()* dict
    }

    IoTBackendApplication o-- BaseController
    BaseController --> BaseService
    BaseService --> BaseRepository
    ComandoBase <|-- ComandoParoEmergencia
    ComandoBase <|-- ComandoContinuoBase
    ComandoContinuoBase <|-- ComandoPulsoTemporizado
    PoliticaAccesoBase <|-- PoliticaAdmin
    PoliticaAccesoBase <|-- PoliticaOperador
    PoliticaAccesoBase <|-- PoliticaInvitado
    ProveedorVozBase <|-- AdaptadorGeminiVoz
    ProveedorVozBase <|-- AdaptadorGroqVoz
```

---

## Modelo Relacional (14 Tablas + 29 Procedimientos Almacenados · Exclusivo Amazon RDS MySQL 8)

[database/schema.sql](database/schema.sql) usa motor `InnoDB` y `utf8mb4_unicode_ci`, con **0 cláusulas `DEFINER`**, **0 privilegios `SUPER`**, **0 sentencias `DROP DATABASE`** y **29 procedimientos almacenados `SQL SECURITY INVOKER`** con integridad referencial MySQL 8:

- **14 tablas:** `cuentas_usuario`, `tokens_revocados`, `catalogo_modelos`, `capacidades_modelo`, `unidades_iot`, `trazabilidad_propietarios`, `comandos_unidad`, `telemetria_instantanea`, `historial_comandos`, `rutinas_autonomas`, `pasos_rutina`, `reservas_exhibicion` (columna generada `STORED` con bloqueo único por unidad activa), `pases_soporte` y `bitacora_auditoria`.

---

## Catálogo Base de los 14 Códigos Físicos

Alineado 1 a 1 con el firmware del dispositivo, el mando 2D, el Gemelo Digital 3D y las 4 modalidades (`WEB`, `CV`, `SENSOR`, `VOZ`):

| Código | Comando | Categoría | Notas de seguridad / operación |
|---:|---|---|---|
| `1` | Avanzar | `DESPLAZAMIENTO` | Continuo o pulso temporizado (`duracion_ms`) |
| `2` | Retroceder | `DESPLAZAMIENTO` | Continuo o pulso temporizado |
| `3` | Girar izquierda | `DESPLAZAMIENTO` | En Gemelo 3D gira exclusivamente la torreta (`±150°`) |
| `4` | Girar derecha | `DESPLAZAMIENTO` | En Gemelo 3D gira exclusivamente la torreta (`±150°`) |
| `5` | Alzar pala | `MECANISMO` | Movimiento cíclico del brazo/cucharón |
| `6` | Bajar pala | `MECANISMO` | Movimiento cíclico del brazo/cucharón |
| `7` | Diagonal derecha | `DESPLAZAMIENTO` | Giro completo sobre su propio eje en 3D |
| `8` | Diagonal izquierda | `DESPLAZAMIENTO` | Giro completo sobre su propio eje en 3D |
| `9` | Luces | `AUXILIAR` | Alternancia `ON / OFF` |
| `10` | Sonido | `AUXILIAR` | Claxon / alarma acústica `ON / OFF` |
| `11` | Rutina fábrica | `AUXILIAR` | Secuencia demostrativa predefinida |
| `12` | **Detener** | `DESPLAZAMIENTO` | **Indeleble, sin rate-limit y con prioridad `es_emergencia`** |
| `13` | Encender | `AUXILIAR` | Habilita operación del vehículo |
| `14` | Apagar | `AUXILIAR` | Deshabilita operación (doble confirmación en UI) |

---

## Superficie API REST y WebSockets

- **Salud:** `GET /api/health` (latencia real `SELECT 1` contra RDS con errores sanitizados)
- **Autenticación (`/api/auth`):** `GET /providers`, `POST /login`, `POST /register`, `POST /google` (opcional), `POST /refresh`, `POST /logout`, `GET /me`
- **Catálogo Público e Invitados (`/api`):** `GET /publico/modelos`, `GET /publico/exhibicion`, `POST /invitados/reservas`, `GET /invitados/reservas/actual`, `POST /invitados/reservas/cerrar`, `POST /invitados/reservas/{id}/cancelar` *(preservando la sesión de invitado al navegar entre vistas)*
- **Modelos y Capacidades (`/api/modelos`):** CRUD de modelos y CRUD de `/{id}/capacidades` (protegiendo `12 DETENER`)
- **Unidades (`/api/vehiculos`):** CRUD (clona capacidades, baja híbrida), `/{id}/estado`, `/{id}/propietario`, `/{id}/propietarios-historial`, `/{id}/modo-exhibicion`
- **Comandos, Presets e Historial:** `GET/POST /api/vehiculos/{id}/comandos`, `POST /api/vehiculos/{id}/comandos/catalogo`, `PATCH/DELETE /api/vehiculos/comandos/{comando_id}`, `GET /api/vehiculos/{id}/historial`
- **Rutinas Autónomas y Pasos:** CRUD `/api/vehiculos/{id}/rutinas`, `/api/vehiculos/rutinas/{id}/pasos`, `POST .../reordenar`, `POST .../{id}/ejecutar` (`202`) y `POST .../cancelar`
- **Soporte, Usuarios y Administración:** `/api/vehiculos/{id}/soporte*`, `/api/soporte/{id}/revocar`, `/api/usuarios/*`, `GET /api/admin/dashboard`, `GET /api/admin/auditoria`
- **Voz IA Multimodal (`/api/voz`):**
  - `GET /api/voz/salud`: estado y proveedores activos (`gemini` / `groq`) sin exponer llaves.
  - `POST /api/voz/interpretar`: lectura de audio en RAM (`<= 2 MB` / `<= 8 s`) o texto de respaldo; modelo Gemini por defecto **`gemini-3.5-flash-lite`** y Groq **`whisper-large-v3-turbo` + `llama-3.3-70b-versatile`**. Soporta **frases implícitas, opuestos y autocorrecciones** bajo doble validación determinista y **nunca ejecuta el hardware automáticamente** (devuelve propuesta para confirmación explícita del usuario).
- **WebSockets:**
  - Navegadores / Gemelo 3D: `WSS /ws/vehiculos/{id}?token=<JWT>` (código `4401` token inválido, `4403` sin permiso/pase revocado, `4404` unidad inexistente, `4410` reserva expirada)
  - Hardware físico (ESP32/ESP8266): `WSS /ws/dispositivos/{id}?token=<HARDWARE_WS_TOKEN>`

---

## Despliegue en AWS EC2 Windows Server + Amazon RDS + Caddy

1. **Security Groups en AWS:**
   - **EC2 Windows Server:** permite entrada TCP `80` (ACME/HTTP), `443` (HTTPS/WSS) y `3389` (RDP restringido a tu IP). Mantén `8000` cerrado al exterior.
   - **Amazon RDS MySQL 8:** permite entrada TCP `3306` **exclusivamente desde el Security Group de la EC2** (nunca `0.0.0.0/0`).
2. **Windows Defender Firewall (en la EC2):**
   ```powershell
   New-NetFirewallRule -DisplayName "Caddy HTTP 80" -Direction Inbound -Protocol TCP -LocalPort 80 -Action Allow
   New-NetFirewallRule -DisplayName "Caddy HTTPS 443" -Direction Inbound -Protocol TCP -LocalPort 443 -Action Allow
   ```
3. **Certificado TLS oficial de Amazon RDS e importación del esquema:**
   ```powershell
   New-Item -ItemType Directory -Force -Path C:\certs | Out-Null
   Invoke-WebRequest -Uri "https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem" -OutFile "C:\certs\rds-global-bundle.pem"
   mysql --host="[TU-INSTANCIA].xxxxxxxx.[REGION].rds.amazonaws.com" --port=3306 --user=admin -p --ssl-mode=VERIFY_IDENTITY --ssl-ca="C:/certs/rds-global-bundle.pem" < database/schema.sql
   ```
   Crea el usuario dedicado `iot_app` con privilegios mínimos (`GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON vehiculo_iot.* TO 'iot_app'@'%'` + `REQUIRE SSL`) y cambia de inmediato las contraseñas semilla.
4. **Entorno virtual y `.env`:**
   - Copia `.env.example` a `.env`, genera `JWT_SECRET` y `HARDWARE_WS_TOKEN` con `python -c "import secrets; print(secrets.token_urlsafe(48))"`, apunta `DB_SSL_CA=C:/certs/rds-global-bundle.pem` y configura `CORS_ORIGINS=https://[USUARIO_GITHUB].github.io` (los orígenes se normalizan automáticamente en minúsculas).
   - `GOOGLE_CLIENT_ID`, `GEMINI_API_KEY` y `GROQ_API_KEY` pueden dejarse vacíos sin afectar el arranque (`GEMINI_MODEL=gemini-3.5-flash-lite`).
5. **Arranque en producción (FastAPI + Caddy + DuckDNS):**
   - **Backend (`deploy\run-prod.bat`):** valida rutas de Windows Server, habilita logs en consola y arranca Uvicorn en `127.0.0.1:8000` (listo para **Task Scheduler** *At startup*).
   - **Proxy HTTPS/WSS (`deploy\run-caddy.bat` + `deploy\Caddyfile`):** valida que no exista el placeholder de dominio, verifica sintaxis del `Caddyfile` en `C:\caddy\Caddyfile` y ejecuta Caddy en puertos `80`/`443` con salida en consola.
   - *(Si la instancia no usa Elastic IP, programa `deploy\duckdns-update.ps1` cada 5 minutos mediante variables de entorno).*
6. **Pruebas en entorno local:**
   ```powershell
   .\iniciar-backend.bat
   # o suite automatizada de pruebas:
   .\.venv\Scripts\python.exe -m pytest -v
   ```
