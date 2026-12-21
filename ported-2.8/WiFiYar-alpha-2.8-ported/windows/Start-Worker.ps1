$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root
. (Join-Path $Root 'windows\Load-Env.ps1')
$py = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw 'Run setup_windows.ps1 first.' }
& $py -m wifiyar.cli worker
