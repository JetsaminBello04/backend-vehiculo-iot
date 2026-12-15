@echo off
chcp 65001 >nul
setlocal

set "CADDY_DIR=C:\caddy"
set "CADDY_BIN=%CADDY_DIR%\caddy.exe"
set "CADDY_FILE=%CADDY_DIR%\Caddyfile"

echo ============================================================
echo   Proxy HTTPS/WSS Caddy v2 (AWS EC2 Windows Server)
echo   Desarrollado por Jetsamin Bello Gonzales · 2026
echo ============================================================

if not exist "%CADDY_BIN%" (
    echo [ERROR] No se encontro "%CADDY_BIN%".
    echo         Descarga Caddy para Windows amd64 en C:\caddy\caddy.exe
    goto :fail
)

if not exist "%CADDY_FILE%" (
    echo [ERROR] No se encontro "%CADDY_FILE%".
    echo         Copia deploy\Caddyfile a C:\caddy\Caddyfile y configura tu dominio DuckDNS.
    goto :fail
)

findstr /B /C:"[TU_DOMINIO].duckdns.org" "%CADDY_FILE%" >nul 2>&1
if not errorlevel 1 (
    echo [ERROR] Aun existe el marcador [TU_DOMINIO].duckdns.org en "%CADDY_FILE%".
    echo         Reemplazalo por tu subdominio real de DuckDNS antes de iniciar.
    goto :fail
)

cd /d "%CADDY_DIR%"

echo [INFO] Validando Caddyfile...
"%CADDY_BIN%" validate --config "%CADDY_FILE%" --adapter caddyfile
if errorlevel 1 (
    echo [ERROR] Caddyfile invalido. Revisa la sintaxis en "%CADDY_FILE%".
    goto :fail
)

echo [INFO] Iniciando Caddy HTTPS/WSS en vivo (puertos 80 y 443)...
echo [INFO] Presiona Ctrl+C para detener.
echo.
"%CADDY_BIN%" run --config "%CADDY_FILE%" --adapter caddyfile
if errorlevel 1 (
    echo.
    echo [ERROR] Caddy termino con codigo de error %errorlevel%.
    goto :fail
)
exit /b 0

:fail
if /I not "%USERNAME%"=="SYSTEM" if /I not "%~1"=="--no-pause" pause
exit /b 1
