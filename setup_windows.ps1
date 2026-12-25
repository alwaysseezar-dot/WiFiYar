$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
Set-Location $Root

# --- find Python ---
$py = Get-Command py -ErrorAction SilentlyContinue
if ($py) { $python = 'py'; $pyArgs = @('-3') } else {
    $py = Get-Command python -ErrorAction SilentlyContinue
    if (-not $py) { throw 'Python is not installed. Install Python 3.11 or newer from python.org and enable "Add Python to PATH".' }
    $python = 'python'; $pyArgs = @()
}

# --- virtualenv + dependencies ---
if (-not (Test-Path '.venv\Scripts\python.exe')) { & $python @pyArgs -m venv .venv }
$venvPython = Join-Path $Root '.venv\Scripts\python.exe'
& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -r requirements-lock.txt

# --- .env ---
if (-not (Test-Path '.env')) {
    Copy-Item '.env.example' '.env'
    Write-Host '.env file created. Put your Telegram token inside it later.'
}
. (Join-Path $Root 'windows\Load-Env.ps1')

# --- database ---
& $venvPython -m wifiyar.cli migrate
& $venvPython -m wifiyar.cli init --branch-code main --branch-name Main

# --- owner account ---
# y/n question that insists on a real answer: a key pressed earlier (for example the Enter after the choice prompt in Setup-All.bat)
# is flushed first, and an empty answer is never taken as "no" (that is what used to skip the owner step instantly).
function Ask-YesNo($q) {
    try { $Host.UI.RawUI.FlushInputBuffer() } catch { Write-Host 'Could not clear the keyboard buffer.' -ForegroundColor DarkGray }
    while ($true) {
        $a = Read-Host $q
        if ($null -eq $a) { return $false }
        if ($a -match '^\s*(y|yes)\s*$') { return $true }
        if ($a -match '^\s*(n|no)\s*$') { return $false }
        Write-Host 'Please type y or n.' -ForegroundColor Yellow
    }
}
Write-Host ''
Write-Host 'Create the main owner account. Skip this step if you already created one.'
if (Ask-YesNo 'Create owner account now? (y/n)') {
    $username = Read-Host 'Owner username (press Enter for "owner")'
    if ([string]::IsNullOrWhiteSpace($username)) { $username = 'owner' }

    Write-Host 'Password must be at least 12 characters. Typing shows * characters.'
    while ($true) {
        $sec1 = Read-Host 'Password' -AsSecureString
        $sec2 = Read-Host 'Repeat password' -AsSecureString
        $p1 = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec1))
        $p2 = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec2))
        if ($p1 -ne $p2) { Write-Host 'Passwords do not match. Try again.' -ForegroundColor Yellow; continue }
        if ($p1.Length -lt 12) { Write-Host 'Password is too short (minimum 12 characters). Try again.' -ForegroundColor Yellow; continue }
        break
    }
    $env:WIFIYAR_OWNER_PW = $p1
    try {
        & $venvPython -m wifiyar.cli create-owner $username --name 'Owner' --password-env WIFIYAR_OWNER_PW
    } finally {
        Remove-Item Env:\WIFIYAR_OWNER_PW -ErrorAction SilentlyContinue
    }
}

Write-Host ''
Write-Host 'Done. Run windows\Start-Web.ps1 (panel) and windows\Start-Worker.ps1 (bot / background jobs) in two separate PowerShell windows.'
Write-Host 'Panel address: http://127.0.0.1:5000'
