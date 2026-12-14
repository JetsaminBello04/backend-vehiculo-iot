@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ============================================================
echo   Iniciando Backend FastAPI IoT (Puerto 8000)
echo ============================================================

if not exist ".env" (
    echo [AVISO] No se encontro el archivo .env en esta carpeta.
    echo         Copia .env.example a .env y configura tu endpoint y credenciales de Amazon RDS MySQL 8.
    echo.
)

if not exist ".venv\Scripts\python.exe" (
    echo [INFO] Creando entorno virtual .venv e instalando dependencias...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] No se pudo crear el entorno virtual con Python.
        pause
        exit /b 1
    )
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Fallo la instalacion de requirements.txt.
        pause
        exit /b 1
    )
)

echo Swagger UI : http://127.0.0.1:8000/docs
echo Health API : http://127.0.0.1:8000/api/health
echo Presiona Ctrl+C para detener el servidor.
echo.

".venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
if errorlevel 1 (
    echo.
    echo [ERROR] El servidor backend termino con errores.
    pause
    exit /b 1
)
