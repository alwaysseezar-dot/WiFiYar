@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run Setup-WifiYar.bat first.
  pause
  exit /b 1
)
start "WifiYar Web" powershell -NoProfile -ExecutionPolicy Bypass -NoExit -File "%~dp0windows\Start-Web.ps1" -Lan
start "WifiYar Worker" powershell -NoProfile -ExecutionPolicy Bypass -NoExit -File "%~dp0windows\Start-Worker.ps1"
echo Panel: http://127.0.0.1:5000/admin/login
echo Keep the two new windows open. Close them to stop WifiYar.
timeout /t 8
