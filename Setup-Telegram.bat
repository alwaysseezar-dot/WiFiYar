@echo off
cd /d "%~dp0"
title WifiYar Telegram setup
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows\Setup-Telegram.ps1"
echo.
pause
