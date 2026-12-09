#!/usr/bin/env bash
# 一键复现（Git Bash）：检查环境 -> 按需拉起本地 Ollama / uvicorn 8100 -> smoke test。
# LLM 后端由 .env 的 LLM_BACKEND/LLM_BASE_URL 决定：
#   - 指向远程 14B（客户机独立部署）时不启动本地 Ollama
#   - 指向本地时才拉起对应端口的 Ollama
# 不会自动建库、不会自动 seed；避免误改数据。
set -euo pipefail

cd "$(dirname "$0")"

# 从 .env 读取单个键（忽略注释）
env_value() {
  local key="$1" line
  while IFS= read -r line; do
    line="$(echo "$line" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
    case "$line" in ''|'#'*) continue ;; esac
    if [ "${line%%=*}" = "$key" ]; then echo "${line#*=}"; return 0; fi
  done < .env
  echo ""
}

LLM_BACKEND_VAL="$(env_value LLM_BACKEND)"
LLM_BASE_URL_VAL="$(env_value LLM_BASE_URL)"
LLM_MODEL_VAL="$(env_value LLM_MODEL)"

needs_local_ollama() {
  case "$LLM_BACKEND_VAL" in
    vllm|openai|openai-compatible) return 1 ;;
  esac
  if [ -z "$LLM_BASE_URL_VAL" ]; then return 0; fi
  case "$LLM_BASE_URL_VAL" in
    *://127.0.0.1:*|*://localhost:*|*://\[::1\]*) return 0 ;;
    *) return 1 ;;
  esac
}

echo "== 1/4 检查环境 =="
python --version || { echo "Python 不可用"; exit 1; }
if (echo > /dev/tcp/127.0.0.1/3306) 2>/dev/null; then
  echo "MySQL 3306: OK"
else
  echo "MySQL 3306: 不可达，请先启动 MySQL84 并确认 admin_wms_biz/admin_wms_biz 已导入"
  exit 1
fi
if [ ! -f .env ]; then
  echo ".env 不存在，请先 cp .env.example .env 并按本机环境填写"
  exit 1
fi

echo "== 2/4 LLM 后端检查 =="
if needs_local_ollama; then
  # 本地模式：从 LLM_BASE_URL（或旧版 OLLAMA_BASE_URL）解析端口，默认 11435。
  LOCAL_LLM_URL="${LLM_BASE_URL_VAL:-$(env_value OLLAMA_BASE_URL)}"
  LOCAL_LLM_PORT="$(echo "$LOCAL_LLM_URL" | sed -n 's#.*:\([0-9][0-9]*\).*#\1#p')"
  LOCAL_LLM_PORT="${LOCAL_LLM_PORT:-11435}"
  if curl -fsS "http://127.0.0.1:${LOCAL_LLM_PORT}/api/version" >/dev/null 2>&1; then
    echo "Ollama ${LOCAL_LLM_PORT}: 已运行"
  elif command -v ollama >/dev/null 2>&1; then
    echo "Ollama ${LOCAL_LLM_PORT}: 未运行，按需启动"
    CUDA_VISIBLE_DEVICES=-1 OLLAMA_HOST="127.0.0.1:${LOCAL_LLM_PORT}" ollama serve > "ollama-${LOCAL_LLM_PORT}.log" 2>&1 &
    for _ in $(seq 1 60); do
      if curl -fsS "http://127.0.0.1:${LOCAL_LLM_PORT}/api/version" >/dev/null 2>&1; then
        echo "Ollama ${LOCAL_LLM_PORT}: 启动成功"
        break
      fi
      sleep 1
    done
    curl -fsS "http://127.0.0.1:${LOCAL_LLM_PORT}/api/version" >/dev/null || { echo "Ollama ${LOCAL_LLM_PORT} 启动失败，查看 ollama-${LOCAL_LLM_PORT}.log"; exit 1; }
  else
    echo "本地 LLM 模式但未找到 ollama 命令，请先安装并按 .env 拉取 ${LLM_MODEL_VAL:-模型}"
    exit 1
  fi
else
  echo "远程 LLM 模式：${LLM_BASE_URL_VAL:-$LLM_BACKEND_VAL} / ${LLM_MODEL_VAL:-默认模型}，跳过本地 Ollama"
  # 远程后端连通性由 AI 服务 /health 在下一步统一验证，这里不重复探测。
fi

echo "== 3/4 按需启动 uvicorn 8100 =="
if curl -fsS http://127.0.0.1:8100/health >/dev/null 2>&1; then
  echo "服务 8100: 已运行"
else
  echo "服务 8100: 未运行，启动 uvicorn"
  python -m uvicorn app.main:app --host 127.0.0.1 --port 8100 > uvicorn-8100.log 2>&1 &
  for _ in $(seq 1 60); do
    if curl -fsS http://127.0.0.1:8100/health >/dev/null 2>&1; then
      echo "服务 8100: 启动成功"
      break
    fi
    sleep 1
  done
  curl -fsS http://127.0.0.1:8100/health >/dev/null || { echo "服务 8100 启动失败，查看 uvicorn-8100.log"; exit 1; }
fi

echo "== 4/4 smoke test =="
echo "--- /health ---"
curl -sS http://127.0.0.1:8100/health
echo
echo "--- /chat 库存查询 ---"
curl -sS -X POST http://127.0.0.1:8100/chat -H 'Content-Type: application/json' \
  --data '{"message":"AI模拟电机 当前可用库存是多少？"}'
echo

echo "提示：本脚本不会建库、不会跑 seed。如需模拟数据请人工执行 python scripts/seed_mock_data.py；清理用 python scripts/clear_mock_data.py。"
