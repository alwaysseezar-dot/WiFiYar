@echo off
cd /d "%~dp0"
title WifiYar - full setup
echo ============================================================
echo  WifiYar full setup. Each step asks first; run again to redo or skip.
echo  Order: 1 app  2 router Wi-Fi + hotspot (hAP ax3)  3 connect router  4 start
echo ============================================================
echo.
choice /C YN /M "Step 1: install the app on this computer (Setup-WifiYar)"
if errorlevel 2 goto step2
call Setup-WifiYar.bat
:step2
echo.
choice /C YN /M "Step 2: configure the hAP ax3 guest/staff Wi-Fi and hotspot (Setup-Network). Needs a factory-default router and a CABLE to ether2-5"
if errorlevel 2 goto step3
call Setup-Network.bat
:step3
echo.
choice /C YN /M "Step 3: connect the router to WifiYar (Setup-Router)"
if errorlevel 2 goto step4
call Setup-Router.bat
:step4
echo.
choice /C YN /M "Step 4: start WifiYar now (Start-WifiYar)"
if errorlevel 2 goto done
call Start-WifiYar.bat
:done
echo.
echo Finished. Panel: http://127.0.0.1:5000/admin/login
pause
