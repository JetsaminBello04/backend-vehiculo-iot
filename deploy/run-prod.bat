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
    goto :fail
)

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] No se encontro .venv\Scripts\python.exe. Crea el entorno virtual primero.
    goto :fail
)

echo [INFO] Iniciando FastAPI + Uvicorn en http://127.0.0.1:8000 (detras de Caddy)...
echo [INFO] Logs HTTP/WSS en vivo. Presiona Ctrl+C para detener.
echo.

REM --workers 1 es obligatorio para preservar estado compartido en memoria de WebSockets,
REM rutinas asincronas y limitador de tasa.
".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1 --proxy-headers --forwarded-allow-ips="127.0.0.1" --log-level info --access-log
if errorlevel 1 (
    echo.
    echo [ERROR] Uvicorn termino con codigo de error %errorlevel%.
    goto :fail
)
exit /b 0

:fail
if /I not "%USERNAME%"=="SYSTEM" if /I not "%~1"=="--no-pause" pause
exit /b 1
