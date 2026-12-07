# Run local de Yelmo. Yelmo (CloudFront) devuelve 403 a las IPs de GitHub Actions, asi que
# esta cadena se scrapea desde un PC con IP espanola y se hace push solo de docs/data.
# Las paginas estaticas (y AdSense) las sigue generando Actions en su siguiente run.
#
# Lo lanza la tarea programada "Cartelera Yelmo" (L-V 12:00), que crea
# scripts\instalar_yelmo_local.ps1. Log: %LOCALAPPDATA%\cartelera\yelmo_AAAA-MM-DD.log
#
# TEMPORAL: ahora corre en el portatil de RTVE; pasara al PC personal.

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$logDir = Join-Path $env:LOCALAPPDATA 'cartelera'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir ('yelmo_{0:yyyy-MM-dd}.log' -f (Get-Date))
Start-Transcript -Path $log -Append | Out-Null

function Invoke-Git {
    & git.exe @args
    if ($LASTEXITCODE -ne 0) { throw "git $($args -join ' ') fallo (codigo $LASTEXITCODE)" }
}

$codigo = 0
try {
    Set-Location $repo
    $env:TZ = 'Europe/Madrid'
    $env:PYTHONUNBUFFERED = '1'
    $env:PYTHONUTF8 = '1'
    $py = Join-Path $repo '.venv\Scripts\python.exe'

    # Partir de lo ultimo publicado (el clon es solo para esto)
    Invoke-Git pull --rebase --autostash -X theirs

    # Solo las cadenas locales (Yelmo, Berlanga, Verdi, Cinesa) y solo datos: las demas conservan lo que publico Actions
    & $py -m cartelera -c yelmo,berlanga,verdi,cinesa -o docs/data --solo-datos --git-pull
    if ($LASTEXITCODE -ne 0) { throw "cartelera fallo (codigo $LASTEXITCODE)" }

    Invoke-Git add docs/data
    & git.exe diff --cached --quiet
    if ($LASTEXITCODE -eq 0) {
        Write-Output 'Sin cambios en los datos'
    } else {
        Invoke-Git commit -m ('datos: yelmo (local) {0:yyyy-MM-dd HH:mm}' -f (Get-Date))
        Invoke-Git pull --rebase --autostash -X theirs  # si Actions toco los mismos JSON, gana este run
        Invoke-Git push
    }
} catch {
    Write-Output "ERROR: $_"
    $codigo = 1
} finally {
    Stop-Transcript | Out-Null
}
exit $codigo
