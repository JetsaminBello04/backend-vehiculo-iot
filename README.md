# Backend Plataforma IoT — FastAPI 100 % POO + Amazon RDS MySQL 8 + WebSockets + Voz IA

API REST, canales WebSocket en tiempo real e intérprete multimodal de Voz IA construidos bajo arquitectura **100 % Programación Orientada a Objetos (POO)** con Python 3.14, FastAPI, Pydantic v2 y **Amazon RDS MySQL 8** (despliegue objetivo: **AWS EC2 Windows Server + DuckDNS + Caddy**).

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

## Modelo Relacional (14 Tablas · Exclusivo Amazon RDS MySQL 8)

[database/schema.sql](database/schema.sql) usa motor `InnoDB` y `utf8mb4_unicode_ci`, con **0 cláusulas `DEFINER`**, **0 privilegios `SUPER`** y **0 sentencias `DROP DATABASE`**:
`cuentas_usuario`, `tokens_revocados`, `catalogo_modelos`, `capacidades_modelo`, `unidades_iot`, `trazabilidad_propietarios`, `comandos_unidad`, `telemetria_instantanea`, `historial_comandos`, `rutinas_autonomas`, `pasos_rutina`, `reservas_exhibicion` (columna generada `STORED` con bloqueo único por unidad activa), `pases_soporte` y `bitacora_auditoria`.

---

## Superficie API REST y WebSockets

- **Salud:** `GET /api/health` (latencia real `SELECT 1` contra RDS con errores sanitizados)
- **Autenticación (`/api/auth`):** `GET /providers`, `POST /login`, `POST /register`, `POST /google` (opcional), `POST /refresh`, `POST /logout`, `GET /me`
- **Catálogo Público e Invitados (`/api`):** `GET /publico/modelos`, `GET /publico/exhibicion`, `POST /invitados/reservas`, `GET /invitados/reservas/actual`, `POST /invitados/reservas/cerrar`, `POST /invitados/reservas/{id}/cancelar`
- **Modelos y Capacidades (`/api/modelos`):** CRUD de modelos y CRUD de `/{id}/capacidades` (protegiendo `12 DETENER`)
- **Unidades (`/api/vehiculos`):** CRUD (clona capacidades, baja híbrida), `/{id}/estado`, `/{id}/propietario`, `/{id}/propietarios-historial`, `/{id}/modo-exhibicion`
- **Comandos, Presets e Historial:** `GET/POST /api/vehiculos/{id}/comandos`, `POST /api/vehiculos/{id}/comandos/catalogo`, `PATCH/DELETE /api/vehiculos/comandos/{comando_id}`, `GET /api/vehiculos/{id}/historial`
- **Rutinas Autónomas y Pasos:** CRUD `/api/vehiculos/{id}/rutinas`, `/api/vehiculos/rutinas/{id}/pasos`, `POST .../reordenar`, `POST .../{id}/ejecutar` (`202`) y `POST .../cancelar`
- **Soporte, Usuarios y Administración:** `/api/vehiculos/{id}/soporte*`, `/api/soporte/{id}/revocar`, `/api/usuarios/*`, `GET /api/admin/dashboard`, `GET /api/admin/auditoria`
- **Voz IA Multimodal:** `GET /api/voz/salud`, `POST /api/voz/interpretar` (lectura en RAM `<= 2 MB` / `<= 8 s`, doble validación determinista, nunca ejecuta hardware)
- **WebSockets:**
  - Navegadores / Gemelo 3D: `WSS /ws/vehiculos/{id}?token=<JWT>` (`4401`/`4403`/`4404`/`4410`)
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
   - Copia `.env.example` a `.env`, genera `JWT_SECRET` y `HARDWARE_WS_TOKEN` con `python -c "import secrets; print(secrets.token_urlsafe(48))"`, apunta `DB_SSL_CA=C:/certs/rds-global-bundle.pem` y configura `CORS_ORIGINS=https://[USUARIO_GITHUB].github.io`.
   - `GOOGLE_CLIENT_ID`, `GEMINI_API_KEY` y `GROQ_API_KEY` pueden dejarse vacíos sin afectar el arranque.
5. **Arranque persistente con Task Scheduler + Caddy:**
   - Crea una tarea en **Task Scheduler** (*At startup*, *Run whether user is logged on or not*) ejecutando `deploy\run-prod.bat`.
   - Configura `deploy\Caddyfile` con tu subdominio `[TU_DOMINIO].duckdns.org` apuntando a la **Elastic IP** de tu EC2 y registra `caddy.exe run --config C:\caddy\Caddyfile` como servicio/tarea en segundo plano. *(Si no usas Elastic IP, programa `deploy\duckdns-update.ps1` cada 5 minutos con variables de entorno).*
6. **Pruebas locales cómodas:** usa `iniciar-backend.bat` o ejecuta `.\.venv\Scripts\python.exe -m pytest -v`.
