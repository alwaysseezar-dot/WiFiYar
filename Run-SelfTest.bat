@echo off
cd /d "%~dp0"
title WifiYar self-test
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows\Run-SelfTest.ps1"
echo.
pause
