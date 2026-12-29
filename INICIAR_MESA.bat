@echo off
chcp 65001 >nul
title Mesa de Trading BTC
cd /d "%~dp0"

REM Cerrar automaticamente cualquier instancia anterior de mesa servicio para evitar lock viejo
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -match 'mesa servicio' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>nul
timeout /t 1 /nobreak >nul

REM Python del PATH (o el lanzador "py"); sin rutas fijas a una computadora concreta.
set "PY="
for %%P in ("python" "py -3") do (
    if not defined PY (
        %%~P -c "import sys" >nul 2>nul
        if not errorlevel 1 set "PY=%%~P"
    )
)
if not defined PY (
    echo [ERROR] No se encontro Python en el PATH ni el lanzador "py".
    echo         Instala Python 3.12 marcando "Add python.exe to PATH" y vuelve a abrir esta ventana.
    echo         Para comprobarlo:  python --version
    pause
    exit /b 1
)

echo ============================================
echo   MESA DE TRADING BTC  (magic 7700000)
echo ============================================

if not exist ".env" (
    echo [ERROR] Falta el archivo .env. Copia .env.example a .env y rellenalo.
    pause
    exit /b 1
)

findstr /b /c:"TELEGRAM_TOKEN=" .env | findstr /r /c:"TELEGRAM_TOKEN=.." >nul
if errorlevel 1 echo [AVISO] TELEGRAM_TOKEN vacio en .env: no llegaran mensajes a Telegram.

tasklist /fi "imagename eq terminal64.exe" | find /i "terminal64.exe" >nul
if errorlevel 1 (
    echo [AVISO] El terminal MT5 no esta abierto. Abrelo y logueate antes de continuar.
    pause
)

echo.
echo Iniciando servicio (XM Global MT5): analiza continuamente los 4 instrumentos.
echo Para detenerlo: cierra esta ventana o pulsa Ctrl+C.
echo.
%PY% -m mesa servicio
echo.
echo El servicio se detuvo.
pause
