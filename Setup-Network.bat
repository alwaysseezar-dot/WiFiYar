@echo off
cd /d "%~dp0"
title WifiYar network setup
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows\Setup-Network.ps1"
echo.
pause
