@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo == 1/4 检查环境 ==
python --version
if errorlevel 1 (
  echo Python 不可用
  exit /b 1
)
netstat -an | findstr ":3306" | findstr LISTENING >nul
if errorlevel 1 (
  echo MySQL 3306: 不可达，请先启动 MySQL84 并确认业务库已导入
  exit /b 1
) else (
  echo MySQL 3306: OK
)
if not exist .env (
  echo .env 不存在，请先复制 .env.example 并按本机环境填写
  exit /b 1
)

echo == 2/4 按需启动 Ollama CPU 实例 11435 ==
curl -fsS http://127.0.0.1:11435/api/version >nul 2>&1
if not errorlevel 1 (
  echo Ollama 11435: 已运行
) else (
  where ollama >nul 2>&1
  if errorlevel 1 (
    echo 未找到 ollama 命令，请先安装并确认 qwen2.5:3b 模型已拉取
    exit /b 1
  )
  echo Ollama 11435: 未运行，启动 CPU 实例
  set CUDA_VISIBLE_DEVICES=-1
  set OLLAMA_HOST=127.0.0.1:11435
  start "ollama-11435" /B ollama serve > ollama-11435.log 2>&1
  for /L %%i in (1,1,60) do (
    curl -fsS http://127.0.0.1:11435/api/version >nul 2>&1
    if not errorlevel 1 goto ollama_ok
    timeout /t 1 /nobreak >nul
  )
  echo Ollama 11435 启动失败，查看 ollama-11435.log
  exit /b 1
)
:ollama_ok
echo Ollama 11435: OK

echo == 3/4 按需启动 uvicorn 8100 ==
curl -fsS http://127.0.0.1:8100/health >nul 2>&1
if not errorlevel 1 (
  echo 服务 8100: 已运行
) else (
  echo 服务 8100: 未运行，启动 uvicorn
  start "wms-ai-agent" /B python -m uvicorn app.main:app --host 127.0.0.1 --port 8100 > uvicorn-8100.log 2>&1
  for /L %%i in (1,1,60) do (
    curl -fsS http://127.0.0.1:8100/health >nul 2>&1
    if not errorlevel 1 goto service_ok
    timeout /t 1 /nobreak >nul
  )
  echo 服务 8100 启动失败，查看 uvicorn-8100.log
  exit /b 1
)
:service_ok
echo 服务 8100: OK

echo == 4/4 smoke test ==
echo --- /health ---
curl -sS http://127.0.0.1:8100/health
echo.
echo --- /chat 库存查询 ---
curl -sS -X POST http://127.0.0.1:8100/chat -H "Content-Type: application/json" --data "{\"message\":\"AI模拟电机 当前可用库存是多少？\"}"
echo.

echo 提示：本脚本不会建库、不会跑 seed。如需模拟数据请人工执行 python scripts/seed_mock_data.py；清理用 python scripts/clear_mock_data.py。
endlocal
