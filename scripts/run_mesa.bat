@echo off
REM Lanza el servicio de la Mesa BTC (lo usa el Programador de tareas).
cd /d "%~dp0.."
"C:\Users\USUARIO\AppData\Local\Programs\Python\Python312\python.exe" -m mesa servicio >> logs\servicio_stdout.log 2>&1
