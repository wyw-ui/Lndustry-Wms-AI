@echo off
chcp 65001 >nul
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

echo == 2/4 LLM 后端检查 ==
set LLM_BACKEND_VAL=
set LLM_BASE_URL_VAL=
for /F "usebackq tokens=1,* delims==" %%A in (".env") do (
  if "%%A"=="LLM_BACKEND" set LLM_BACKEND_VAL=%%B
  if "%%A"=="LLM_BASE_URL" set LLM_BASE_URL_VAL=%%B
)
set NEED_LOCAL=1
if /I "%LLM_BACKEND_VAL%"=="vllm" set NEED_LOCAL=0
if /I "%LLM_BACKEND_VAL%"=="openai" set NEED_LOCAL=0
if /I "%LLM_BACKEND_VAL%"=="openai-compatible" set NEED_LOCAL=0
if defined LLM_BASE_URL_VAL (
  echo %LLM_BASE_URL_VAL% | findstr /C:"127.0.0.1" >nul || echo %LLM_BASE_URL_VAL% | findstr /C:"localhost" >nul || set NEED_LOCAL=0
)
if "%NEED_LOCAL%"=="0" (
  echo 远程 LLM 模式：%LLM_BASE_URL_VAL% ，跳过本地 Ollama
  goto llm_done
)
set OLLAMA_PORT=11435
if defined LLM_BASE_URL_VAL (
  for /F "tokens=1,2 delims=:" %%A in ("%LLM_BASE_URL_VAL%") do (
    if not "%%B"=="" set OLLAMA_PORT=%%B
  )
  set OLLAMA_PORT=!OLLAMA_PORT:/=!
)
curl -fsS http://127.0.0.1:!OLLAMA_PORT!/api/version >nul 2>&1
if not errorlevel 1 (
  echo Ollama !OLLAMA_PORT!: 已运行
) else (
  where ollama >nul 2>&1
  if errorlevel 1 (
    echo 本地 LLM 模式但未找到 ollama 命令，请先安装并按 .env 拉取模型
    exit /b 1
  )
  echo Ollama !OLLAMA_PORT!: 未运行，按需启动
  set CUDA_VISIBLE_DEVICES=-1
  set OLLAMA_HOST=127.0.0.1:!OLLAMA_PORT!
  start "ollama-!OLLAMA_PORT!" /B ollama serve > ollama-!OLLAMA_PORT!.log 2>&1
  for /L %%i in (1,1,60) do (
    curl -fsS http://127.0.0.1:!OLLAMA_PORT!/api/version >nul 2>&1
    if not errorlevel 1 goto ollama_ok
    timeout /t 1 /nobreak >nul
  )
  echo Ollama !OLLAMA_PORT! 启动失败，查看 ollama-!OLLAMA_PORT!.log
  exit /b 1
)
:ollama_ok
echo Ollama !OLLAMA_PORT!: OK
:llm_done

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
