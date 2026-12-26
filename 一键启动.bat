@echo off
chcp 65001 >nul
setlocal
set "WMS_PACKAGE_ROOT=%~dp0"
echo 正在启动 WMS-AI 全栈（自动导入数据库 + 后端 + AI + 前端）...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0release\WMS-AI-AllInOne\scripts\start-all.ps1" %*
set "RC=%ERRORLEVEL%"
echo.
if not "%RC%"=="0" echo [启动失败] 退出码=%RC%，请查看上方日志与 logs\ 目录
pause
exit /b %RC%
