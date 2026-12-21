@echo off
cd /d "%~dp0"
title WifiYar setup
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_windows.ps1"
echo.
pause
