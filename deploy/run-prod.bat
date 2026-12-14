@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0\.."

echo ============================================================
echo   Backend IoT Produccion (Windows Server + Caddy + RDS)
echo   Desarrollado por Jetsamin Bello Gonzales · 2026
echo ============================================================

if not exist ".env" (
    echo [ERROR] Falta el archivo .env en la raiz de backend-vehiculo-iot.
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] No se encontro .venv\Scripts\python.exe. Crea el entorno virtual primero.
    exit /b 1
)

REM --workers 1 es obligatorio para preservar estado compartido en memoria de WebSockets,
REM rutinas asincronas y limitador de tasa.
".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1 --proxy-headers --forwarded-allow-ips="127.0.0.1"
