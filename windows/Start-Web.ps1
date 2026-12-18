param([switch]$Lan)
# Usage:  ./windows/Start-Web.ps1        -> panel only on this PC (127.0.0.1)
#         ./windows/Start-Web.ps1 -Lan   -> reachable from the router / phones on your network
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root
. (Join-Path $Root 'windows\Load-Env.ps1')
$py = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw 'Run setup_windows.ps1 first.' }
$bind = if ($Lan) { '0.0.0.0' } else { '127.0.0.1' }
Write-Host "Starting panel on ${bind}:5000"
& $py -m flask --app wsgi:app run --host $bind --port 5000
