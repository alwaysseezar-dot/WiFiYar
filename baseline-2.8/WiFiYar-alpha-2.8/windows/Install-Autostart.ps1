# Registers two Task Scheduler tasks (WifiYar Web, WifiYar Worker) that start at Windows logon,
# run hidden, write logs to the logs\ folder, and restart automatically if they crash.
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$py = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw 'Run setup_windows.ps1 first.' }
$logs = Join-Path $Root 'logs'
New-Item -ItemType Directory -Force -Path $logs | Out-Null

$user = "$env:USERDOMAIN\$env:USERNAME"
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit (New-TimeSpan -Seconds 0)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

function Register-WyTask($name, $script, $extra, $log) {
    $cmd = "& '$Root\windows\$script' $extra *>> '$logs\$log'"
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' `
        -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -Command `"$cmd`"" -WorkingDirectory $Root
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
    Write-Host "Task registered: $name"
}

Register-WyTask 'WifiYar Web'    'Start-Web.ps1'    '-Lan' 'web.log'
Register-WyTask 'WifiYar Worker' 'Start-Worker.ps1' ''     'worker.log'

$start = Read-Host 'Start both tasks now? (y/n)'
if ($start -match '^(y|yes)$') {
    Start-ScheduledTask -TaskName 'WifiYar Web'
    Start-ScheduledTask -TaskName 'WifiYar Worker'
    Write-Host 'Started. Panel: http://127.0.0.1:5000/admin/login'
}
Write-Host ''
Write-Host 'They will start automatically each time this Windows user logs in.'
Write-Host 'If the PC must start with nobody logging in, enable Windows auto-login for this user.'
Write-Host "Logs: $logs"
Write-Host 'Do not also run Start-WifiYar.bat while the tasks are running (port 5000 would be in use).'
