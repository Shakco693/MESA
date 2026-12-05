@echo off
chcp 65001 >nul
title Mesa de Trading BTC
cd /d "%~dp0"

set PY=C:\Users\USUARIO\AppData\Local\Programs\Python\Python312\python.exe
if not exist "%PY%" set PY=python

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
echo Estado actual:
"%PY%" -m mesa estado
echo.
echo Iniciando servicio: analiza cada hora de 07:00 a 22:00 hora El Salvador.
echo Para detenerlo: cierra esta ventana o pulsa Ctrl+C.
echo.
"%PY%" -m mesa servicio
echo.
echo El servicio se detuvo.
pause
