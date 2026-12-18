# Telegram bot wizard. Asks for the BotFather token (hidden input), the notification group id and the staff mapping,
# then writes TELEGRAM_TOKEN / TELEGRAM_CHAT_IDS / TELEGRAM_STAFF_MAP into .env. The token never leaves this computer.
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root
$envFile = Join-Path $Root '.env'
if (-not (Test-Path $envFile)) { throw 'Run setup_windows.ps1 first (.env not found).' }
$py = Join-Path $Root '.venv\Scripts\python.exe'
$utf8 = New-Object System.Text.UTF8Encoding($false)

function Set-EnvValue($key, $value) {
    $lines = [System.Collections.Generic.List[string]]::new()
    foreach ($l in (Get-Content $envFile -Encoding UTF8)) { $lines.Add($l) }
    $found = $false
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match "^\s*$key\s*=") { $lines[$i] = "$key=$value"; $found = $true; break }
    }
    if (-not $found) { $lines.Add("$key=$value") }
    [System.IO.File]::WriteAllText($envFile, (($lines -join "`r`n") + "`r`n"), $utf8)
}

Write-Host ''
Write-Host '=== WifiYar Telegram wizard ===' -ForegroundColor Cyan
Write-Host 'Get a token from @BotFather first (/newbot). Do not share it with anyone.'
Write-Host ''

# 1) token (hidden)
$sec = Read-Host 'Bot token (hidden, paste then Enter)' -AsSecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
$token = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
$token = $token.Trim()
if ($token -notmatch '^\d+:[A-Za-z0-9_-]{20,}$') { throw 'That does not look like a BotFather token (expected 123456:ABC...).' }
Set-EnvValue 'TELEGRAM_TOKEN' $token

# 2) notification group (optional)
Write-Host ''
Write-Host 'Add the bot to the cashier/manager group, send any message there, then get the group id (looks like -100123456789).'
$chat = (Read-Host 'Group chat id (Enter to skip)').Trim()
if ($chat) { Set-EnvValue 'TELEGRAM_CHAT_IDS' $chat }

# 3) staff list so you can see the IDs
if (Test-Path $py) {
    Write-Host ''
    Write-Host 'Staff in WifiYar (id, username, role):' -ForegroundColor Yellow
    $code = "import sqlite3,os;p=os.environ.get('DB_PATH') or os.path.join('data','wifiyar.db');c=sqlite3.connect(p)`nfor r in c.execute('SELECT id,username,role FROM staff WHERE active=1'):print(' ',r[0],r[1],r[2])"
    try { & $py -c $code } catch { Write-Host '  (could not read the staff list; see the Staff page in the panel)' }
}

# 4) telegram id -> staff id pairs
Write-Host ''
Write-Host 'Each staff member sends /id to the bot to see their numeric Telegram ID.'
$pairs = @()
while ($true) {
    $tg = (Read-Host 'Telegram numeric ID (Enter to finish)').Trim()
    if (-not $tg) { break }
    if ($tg -notmatch '^\d+$') { Write-Host 'Numbers only.' -ForegroundColor Red; continue }
    $sid = (Read-Host 'Staff id from the list above').Trim()
    if ($sid -notmatch '^\d+$') { Write-Host 'Numbers only.' -ForegroundColor Red; continue }
    $pairs += "${tg}:${sid}"
}
if ($pairs.Count -gt 0) { Set-EnvValue 'TELEGRAM_STAFF_MAP' ($pairs -join ',') }

Write-Host ''
Write-Host 'Done. .env updated. Restart the Worker (close its window and run Start-WifiYar.bat again).' -ForegroundColor Green
Write-Host 'Then send /start to the bot in Telegram.'
