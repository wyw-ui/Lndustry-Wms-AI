@echo off
chcp 65001 >nul
setlocal
set "WMS_PACKAGE_ROOT=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop-all.ps1" %*
echo.
pause
exit /b 0
