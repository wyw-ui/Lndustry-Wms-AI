#!/usr/bin/env bash
# 一键复现（Git Bash）：检查环境 -> 按需拉起 Ollama 11435 / uvicorn 8100 -> smoke test。
# 不会自动建库、不会自动 seed；避免误改数据。
set -euo pipefail

cd "$(dirname "$0")"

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

echo "== 2/4 按需启动 Ollama CPU 实例 11435 =="
if curl -fsS http://127.0.0.1:11435/api/version >/dev/null 2>&1; then
  echo "Ollama 11435: 已运行"
else
  if command -v ollama >/dev/null 2>&1; then
    echo "Ollama 11435: 未运行，启动 CPU 实例（CUDA 默认实例在本机失败）"
    CUDA_VISIBLE_DEVICES=-1 OLLAMA_HOST=127.0.0.1:11435 ollama serve > ollama-11435.log 2>&1 &
    for _ in $(seq 1 60); do
      if curl -fsS http://127.0.0.1:11435/api/version >/dev/null 2>&1; then
        echo "Ollama 11435: 启动成功"
        break
      fi
      sleep 1
    done
    curl -fsS http://127.0.0.1:11435/api/version >/dev/null || { echo "Ollama 11435 启动失败，查看 ollama-11435.log"; exit 1; }
  else
    echo "未找到 ollama 命令，请先安装并确认 qwen2.5:3b 模型已拉取"
    exit 1
  fi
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
