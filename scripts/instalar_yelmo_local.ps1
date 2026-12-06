# Instalacion (una sola vez) del run local de Yelmo en un PC Windows con IP espanola.
#
#   git clone https://github.com/mastermel210498-hub/cartelera-madrid.git
#   cd cartelera-madrid
#   powershell -ExecutionPolicy Bypass -File scripts\instalar_yelmo_local.ps1
#
# Crea .venv, instala el paquete + Chromium de Playwright, prueba Yelmo SIN tocar el repo
# y registra la tarea programada "Cartelera Yelmo" (lunes a viernes, 12:00; si el PC esta
# apagado a esa hora, se lanza al encenderlo). Despues, lanza una vez a mano
# scripts\yelmo_local.ps1 para que Git guarde las credenciales de GitHub.

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

if (-not (Get-Command git.exe -ErrorAction SilentlyContinue)) { throw 'Falta Git for Windows (https://git-scm.com/download/win)' }

Write-Output '== Entorno virtual'
if (-not (Test-Path '.venv\Scripts\python.exe')) {
    if (Get-Command py.exe -ErrorAction SilentlyContinue) { & py.exe -3 -m venv .venv }
    else { & python.exe -m venv .venv }
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear .venv (hace falta Python 3.11 o superior)' }
}
$py = Join-Path $repo '.venv\Scripts\python.exe'
& $py -c "import sys; assert sys.version_info >= (3, 11), sys.version"
if ($LASTEXITCODE -ne 0) { throw 'Hace falta Python 3.11 o superior' }

Write-Output '== Dependencias'
& $py -m pip install --upgrade pip
& $py -m pip install -e ".[browser]"
if ($LASTEXITCODE -ne 0) { throw 'pip install fallo' }
& $py -m playwright install chromium
if ($LASTEXITCODE -ne 0) { throw 'playwright install fallo' }

Write-Output '== Prueba de Yelmo (escribe en una carpeta temporal, no en el repo)'
$env:TZ = 'Europe/Madrid'
$env:PYTHONUTF8 = '1'
$prueba = Join-Path $env:TEMP 'cartelera-prueba-yelmo'
& $py -m cartelera -c yelmo -d 2 -o $prueba --solo-datos
Write-Output "Mira arriba el estado de Yelmo: si 'sesiones' es 0, Yelmo tambien bloquea esta IP."

Write-Output '== Tarea programada'
$script = Join-Path $repo 'scripts\yelmo_local.ps1'
$accion = New-ScheduledTaskAction -Execute 'powershell.exe' -WorkingDirectory $repo `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`""
$cuando = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday, Tuesday, Wednesday, Thursday, Friday -At '12:00'
$ajustes = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
Register-ScheduledTask -TaskName 'Cartelera Yelmo' -Action $accion -Trigger $cuando -Settings $ajustes `
    -Description 'carteleramadrid.es: scrapea Yelmo desde este PC y hace push de docs/data' -Force | Out-Null
Write-Output "Tarea 'Cartelera Yelmo' registrada (L-V 12:00)."
Write-Output 'Ultimo paso: ejecuta una vez a mano  powershell -ExecutionPolicy Bypass -File scripts\yelmo_local.ps1'
