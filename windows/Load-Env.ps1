param([string]$EnvFile = (Join-Path (Split-Path $PSScriptRoot -Parent) '.env'))
if (-not (Test-Path $EnvFile)) { throw "Settings file not found: $EnvFile . Run setup_windows.ps1 first." }
# -Encoding UTF8 so non-English values in .env are read correctly on Windows PowerShell 5.1
Get-Content $EnvFile -Encoding UTF8 | ForEach-Object {
    $line = $_.Trim()
    if ($line -and -not $line.StartsWith('#') -and $line.Contains('=')) {
        $idx = $line.IndexOf('=')
        $key = $line.Substring(0, $idx).Trim()
        # a trailing '  # comment' is not part of the value - except for secrets, where ' #'
        # can be part of the secret itself (kept in sync with SECRET_ENV_KEYS in wifiyar/config.py)
        if ($key -in @('SECRET_KEY', 'MASTER_KEY', 'ZARINPAL_MERCHANT_ID', 'ALERT_TELEGRAM_TOKEN', 'TELEGRAM_TOKEN')) {
            $value = $line.Substring($idx + 1).Trim()
        } else {
            $value = ($line.Substring($idx + 1) -replace '\s+#.*$', '').Trim()
        }
        if ($key -match '^[A-Za-z_][A-Za-z0-9_]*$') { [Environment]::SetEnvironmentVariable($key, $value, 'Process') }
    }
}
