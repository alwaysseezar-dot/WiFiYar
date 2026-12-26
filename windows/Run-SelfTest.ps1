# Guided self-test: checks this PC, the router and the portal, asks you to do a few physical steps (join the Wi-Fi, unplug a cable ...)
# and saves ONE report file (passwords removed) that you can send for troubleshooting.
#   ./windows/Run-SelfTest.ps1                  -> everything (sections 0-5)
#   ./windows/Run-SelfTest.ps1 -Sections 0,1    -> only the PC and router checks
#   ./windows/Run-SelfTest.ps1 -Cleanup         -> only remove leftover test users from the router
param([string]$Sections = '0,1,2,3,4,5', [string]$Router = '', [switch]$Cleanup, [switch]$Auto)
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root
. (Join-Path $Root 'windows\Load-Env.ps1')
$py = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw 'Run Setup-WifiYar.bat first.' }
$argList = @('-m', 'wifiyar.cli', 'selftest', '--sections', $Sections)
if ($Cleanup) { $argList += '--cleanup' }
if ($Auto) { $argList += '--auto' }
if ($Router) { $argList += $Router }
& $py @argList
$code = $LASTEXITCODE
$dir = Join-Path $Root 'data\selftest'
if (Test-Path $dir) { Write-Host ('Reports are in: ' + $dir) }
exit $code
