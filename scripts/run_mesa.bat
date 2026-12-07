@echo off
REM Lanza el servicio de la Mesa BTC (lo usa el Programador de tareas).
REM Usa el Python del PATH (o el lanzador "py"); sin rutas fijas a una computadora concreta.
cd /d "%~dp0.."
if not exist "logs" mkdir "logs"

set "PY="
for %%P in ("python" "py -3") do (
    if not defined PY (
        %%~P -c "import sys" >nul 2>nul
        if not errorlevel 1 set "PY=%%~P"
    )
)
if not defined PY (
    echo [ERROR] No se encontro Python en el PATH ni el lanzador "py". >> logs\servicio_stdout.log
    echo         Instala Python 3.12 marcando "Add python.exe to PATH" y comprueba con: python --version >> logs\servicio_stdout.log
    exit /b 9009
)

%PY% -m mesa servicio >> logs\servicio_stdout.log 2>&1
