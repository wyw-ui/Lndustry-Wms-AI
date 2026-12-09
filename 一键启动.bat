@echo off
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0wms-ai-agent\start-all.ps1"
echo.
pause
