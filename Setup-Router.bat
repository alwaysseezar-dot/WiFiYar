@echo off
cd /d "%~dp0"
title WifiYar MikroTik setup
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows\Setup-Router.ps1"
echo.
pause
