$ErrorActionPreference = 'Continue'
foreach ($n in 'WifiYar Web', 'WifiYar Worker') {
    Stop-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Removed: $n"
}
# the hidden python processes may still be running
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -match 'wifiyar|flask' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Write-Host "Stopped python process $($_.ProcessId)" }
Write-Host 'Autostart removed.'
