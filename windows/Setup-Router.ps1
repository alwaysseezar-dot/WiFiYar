# One-step MikroTik wizard (plain RouterOS API: no SSH, no certificate).
# It asks a few questions, generates the router script + hotspot pages, copies the script to the clipboard so you paste it into
# Winbox (New Terminal) and drag two files into the router, then registers the router in WifiYar and runs the preflight.
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root
. (Join-Path $Root 'windows\Load-Env.ps1')
$py = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw 'Run setup_windows.ps1 first.' }

function Ask($text, $default) {
    $v = Read-Host "$text [$default]"
    if ([string]::IsNullOrWhiteSpace($v)) { return $default } else { return $v.Trim() }
}
# y/n question that insists on a real answer. A key pressed earlier (for example the Enter after a choice prompt in Setup-All.bat)
# is flushed first and an empty answer is never taken as "no".
function Ask-YesNo($text) {
    try { $Host.UI.RawUI.FlushInputBuffer() } catch { Write-Host 'Could not clear the keyboard buffer.' -ForegroundColor DarkGray }
    while ($true) {
        $a = Read-Host $text
        if ($null -eq $a) { return $false }
        if ($a -match '^\s*(y|yes)\s*$') { return $true }
        if ($a -match '^\s*(n|no)\s*$') { return $false }
        Write-Host 'Please type y or n.' -ForegroundColor Yellow
    }
}

Write-Host ''
Write-Host '=== WifiYar MikroTik wizard ===' -ForegroundColor Cyan
Write-Host 'Before this: in Winbox run IP > Hotspot > Hotspot Setup on the customer Wi-Fi interface.'
Write-Host ''

# --- detect this PC's LAN IP ---
$detected = $null
try {
    $detected = (Get-NetIPAddress -AddressFamily IPv4 |
        Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and $_.PrefixOrigin -ne 'WellKnown' } |
        Select-Object -First 1).IPAddress
} catch { }
if (-not $detected) { $detected = '192.168.88.10' }

$gw = $null
try { $gw = (Get-NetRoute -DestinationPrefix '0.0.0.0/0' | Sort-Object RouteMetric | Select-Object -First 1).NextHop } catch { }
if (-not $gw -or $gw -eq '0.0.0.0') { $gw = '192.168.88.1' }
$routerIp = Ask 'Router IP (detected from this computer default gateway)' $gw
$pcIp     = Ask 'IP of THIS computer (must be on the same network as the router)' $detected
$baseUrl  = (Ask 'Portal address customers will open' "http://${pcIp}:5000").TrimEnd('/')
$code     = Ask 'Router code (lowercase letters/digits/-)' 'main'
$hsName   = Ask 'Hotspot server name on the router' 'hotspot1'

$baseUri  = [Uri]$baseUrl
$portalHost = $baseUri.Host
$isIp = $portalHost -match '^\d{1,3}(\.\d{1,3}){3}$'

# --- random API password (letters+digits only, safe to paste anywhere) ---
$chars = (48..57) + (65..90) + (97..122)
$apiPw = -join ($chars | Get-Random -Count 24 | ForEach-Object { [char]$_ })

# --- output folder ---
$out = Join-Path $Root 'router-files'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$utf8 = New-Object System.Text.UTF8Encoding($false)

# --- router script ---
# Walled-garden entries are added only if they are not there yet, so running this wizard again does not pile up duplicates.
function WgLine($menu, $key, $val, $extra) {
    $q = [char]34
    return (':if ([:len [/ip hotspot walled-garden ' + $menu + ' find where ' + $key + '=' + $q + $val + $q + ']] = 0) do={ /ip hotspot walled-garden ' + $menu + ' add ' + $extra + ' ' + $key + '=' + $q + $val + $q + ' comment=' + $q + 'wifiyar' + $q + ' }')
}
$wgList = @()
if ($isIp) {
    $wgList += (WgLine 'ip' 'dst-address' $portalHost 'action=accept')
} else {
    $wgList += (WgLine '' 'dst-host' $portalHost '')
    $wgList += (WgLine 'ip' 'dst-host' $portalHost 'action=accept')
}
foreach ($h in @('payment.zarinpal.com', 'www.zarinpal.com', '*.shaparak.ir')) { $wgList += (WgLine 'ip' 'dst-host' $h 'action=accept') }
$wg = $wgList -join "`n"
$rsc = @"
:if ([:len [/user group find name=wifiyar-api]] = 0) do={ /user group add name=wifiyar-api policy=read,write,api,test }
:if ([:len [/user find name=wifiyar]] = 0) do={ /user add name=wifiyar group=wifiyar-api password="$apiPw" address=$pcIp/32 } else={ /user set [find name=wifiyar] group=wifiyar-api password="$apiPw" address=$pcIp/32 }
/ip service set api disabled=no port=8728 address=$pcIp/32
:do { /ip service set api-ssl disabled=yes } on-error={ }
$wg
:do { /ip dhcp-server lease make-static [find where address=$pcIp dynamic=yes] } on-error={ }
:put "WIFIYAR-IMPORT-OK"
:put ("WIFIYAR-API-DISABLED=" . [/ip service get [find name=api] disabled])
:put ("WIFIYAR-LEASE-STATIC=" . [:len [/ip dhcp-server lease find where address=$pcIp dynamic=no]])
"@
[IO.File]::WriteAllText((Join-Path $out 'router_setup.rsc'), $rsc, $utf8)

# --- hotspot pages ---
foreach ($f in 'login.html', 'alogin.html') {
    $t = [IO.File]::ReadAllText((Join-Path $Root "mikrotik\hotspot\$f"), [Text.Encoding]::UTF8)
    $t = $t.Replace('https://portal.example.com', $baseUrl).Replace('portal.example.com', $portalHost).Replace('ROUTER_CODE', $code)
    [IO.File]::WriteAllText((Join-Path $out $f), $t, $utf8)
}
[IO.File]::WriteAllText((Join-Path $out 'api_password.txt'), $apiPw, $utf8)

# --- set PUBLIC_BASE_URL in .env ---
$envPath = Join-Path $Root '.env'
$lines = @(Get-Content $envPath -Encoding UTF8)
$found = $false
$lines = $lines | ForEach-Object { if ($_ -match '^\s*PUBLIC_BASE_URL\s*=') { $found = $true; "PUBLIC_BASE_URL=$baseUrl" } else { $_ } }
if (-not $found) { $lines += "PUBLIC_BASE_URL=$baseUrl" }
[IO.File]::WriteAllLines($envPath, [string[]]$lines, $utf8)
$env:PUBLIC_BASE_URL = $baseUrl

# --- firewall for the panel port ---
if (Ask-YesNo 'Open Windows Firewall for port 5000 (needs Administrator PowerShell)? (y/n)') {
    try { New-NetFirewallRule -DisplayName 'WifiYar panel 5000' -Direction Inbound -Protocol TCP -LocalPort 5000 -Action Allow | Out-Null; Write-Host 'Firewall rule added.' }
    catch { Write-Host 'Could not add the rule (run PowerShell as Administrator and re-run, or add it manually).' -ForegroundColor Yellow }
}

Write-Host ''
Write-Host 'Files created in:' $out -ForegroundColor Green
Write-Host ''

# --- apply to the router: no SSH and no certificate. Paste one script in Winbox and drag two files (about one minute). ---
$rscPath = Join-Path $out 'router_setup.rsc'
# The router must run the file with /import (one script, one scope); pasting the whole text line by line into the Winbox terminal does not work.
# Only this short one-line command is copied; the script file holds the API password, so the command also deletes it from the router.
$importCmd = ':do { /import file-name=router_setup.rsc } on-error={ }; /file remove router_setup.rsc'
$clip = $false
try { Set-Clipboard -Value $importCmd; $clip = $true } catch { Write-Host 'Could not copy the command to the clipboard.' -ForegroundColor Yellow }
try { Start-Process explorer.exe $out } catch { Write-Host "Open this folder by hand: $out" -ForegroundColor Yellow }
Write-Host 'NOTE: the hotspot itself must already exist on the router (Winbox > IP > Hotspot > Hotspot Setup). This wizard does NOT create the hotspot or the basic network.' -ForegroundColor Yellow
Write-Host ''
Write-Host 'Do these steps in Winbox now (the folder with the files just opened):' -ForegroundColor Cyan
Write-Host ' 1) DRAG router_setup.rsc into the Winbox window Files (the main list, not a sub-folder). Do NOT paste its text.'
if ($clip) { Write-Host ' 2) New Terminal > right-click > Paste > Enter. The one-line import command is already copied. The output must end with WIFIYAR-IMPORT-OK and show no failure line.' }
else { Write-Host (' 2) New Terminal > type exactly: ' + $importCmd + '   The output must end with WIFIYAR-IMPORT-OK.') }
Write-Host ' 3) Winbox > Files > open the hotspot folder and drag login.html and alogin.html into it (replace the old ones).'
Write-Host ''
Read-Host 'Press Enter after you did both steps' | Out-Null
try { Set-Clipboard -Value ' ' } catch { Write-Host 'Clipboard was not cleared: copy any other text (the script held the API password).' -ForegroundColor Yellow }

# --- check that the router API answers (plain API, port 8728) ---
Write-Host "Checking the connection to the router API ($routerIp port 8728)..."
$apiOk = $false
try {
    $client = New-Object Net.Sockets.TcpClient
    $iar = $client.BeginConnect($routerIp, 8728, $null, $null)
    if ($iar.AsyncWaitHandle.WaitOne(6000)) { $client.EndConnect($iar); $apiOk = $true }
    $client.Close()
} catch { Write-Host "Connection test error: $($_.Exception.Message)" -ForegroundColor Red }
if (-not $apiOk) {
    Write-Host 'Cannot reach port 8728 on the router. Check: router_setup.rsc was imported and printed WIFIYAR-IMPORT-OK (Winbox > IP > Services: api enabled, port 8728), the router IP is right, and this computer IP matches the one you typed.' -ForegroundColor Red
    Write-Host 'router-files\router_setup.rsc and api_password.txt were kept (they contain passwords). Running this wizard again recreates and cleans them.' -ForegroundColor Yellow
    exit 1
}
Write-Host 'The router API answers.' -ForegroundColor Green

# --- register router + preflight ---
$env:WY_ROUTER_PW = $apiPw
$registered = $false
try {
    & $py -m wifiyar.cli add-router $code --name $code --host $routerIp --port 8728 --no-tls --username wifiyar --password-env WY_ROUTER_PW --update
    if ($LASTEXITCODE -eq 0) { $registered = $true }
    Write-Host ''
    Write-Host 'Running preflight check...' -ForegroundColor Cyan
    & $py -m wifiyar.cli preflight $code
    Write-Host ''
    Write-Host 'Making sure hotspot speed limits work (FastTrack must skip the guest Wi-Fi)...' -ForegroundColor Cyan
    & $py -m wifiyar.cli router-fasttrack $code --apply
    Write-Host ''
    Write-Host 'NOTE: this simple setup uses the plain RouterOS API: its password travels unencrypted on the LAN. Use it for testing;' -ForegroundColor Yellow
    Write-Host 'for the real cafe use the VPS flow (WireGuard tunnel + api-ssl, see docs/SERVER_INSTALL_FA.md).' -ForegroundColor Yellow
} finally {
    Remove-Item Env:\WY_ROUTER_PW -ErrorAction SilentlyContinue
    # Files that contain passwords: the router script is always removed; the API password file only once the router is registered
    # (until then you may need it to register the router by hand).
    Remove-Item (Join-Path $out 'router_setup.rsc') -Force -ErrorAction SilentlyContinue
    if ($registered) { Remove-Item (Join-Path $out 'api_password.txt') -Force -ErrorAction SilentlyContinue }
}
Write-Host ''
Write-Host 'Next: start the panel with  ./windows/Start-Web.ps1 -Lan  and the worker with  ./windows/Start-Worker.ps1'
Write-Host 'Then connect a phone to the Wi-Fi: the login page should open by itself.'
if ($registered) { Write-Host 'The files that contained passwords (router_setup.rsc, api_password.txt) were deleted from this computer. The API password is stored encrypted in WifiYar.' -ForegroundColor Green }
else { Write-Host 'The router was NOT registered, so router-files\api_password.txt was kept for registering it by hand. Delete that file afterwards.' -ForegroundColor Yellow }
