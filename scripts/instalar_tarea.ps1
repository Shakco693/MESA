# Registra la tarea "MesaTradingBTC" en el Programador de tareas de Windows.
# - Arranca al iniciar sesión (MT5 necesita tu sesión de usuario abierta y el terminal XM abierto).
# - Vigía diario 06:55: si el servicio murió, lo relanza (el lock impide duplicados).
# - Reintenta cada minuto si falla.
# Ejecutar:  powershell -ExecutionPolicy Bypass -File scripts\instalar_tarea.ps1
$raiz = Split-Path -Parent $PSScriptRoot
$bat = Join-Path $raiz "scripts\run_mesa.bat"
$accion = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$bat`"" -WorkingDirectory $raiz
$t1 = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$t2 = New-ScheduledTaskTrigger -Daily -At 06:55
$cfg = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
       -RestartInterval (New-TimeSpan -Minutes 1) -RestartCount 999 -ExecutionTimeLimit ([TimeSpan]::Zero) `
       -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName "MesaTradingBTC" -Action $accion -Trigger @($t1, $t2) -Settings $cfg `
    -Principal $principal -Description "Mesa de Trading BTC (magic 7700000)" -Force
Write-Host "Tarea registrada. Iniciar ya:  Start-ScheduledTask -TaskName MesaTradingBTC"
Write-Host "Quitar:                         Unregister-ScheduledTask -TaskName MesaTradingBTC -Confirm:`$false"
