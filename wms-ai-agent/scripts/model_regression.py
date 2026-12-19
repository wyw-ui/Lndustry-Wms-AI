# -*- coding: utf-8 -*-
"""模型升级回归：把固定问法发给真实 LLM，统计工具选择命中率。

用法：
  LLM_BASE_URL=http://192.168.3.23:11435 LLM_MODEL=qwen2.5:14b \
    python scripts/model_regression.py

只发业务问法 + 工具 schema，不写任何 WMS 业务表。命中率低于矩阵
settings.min_tool_hit_rate 时退出码为 1，可用于 CI 或换模型验收。
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.agent.llm_client import create_llm_client  # noqa: E402
from app.agent.orchestrator import SYSTEM_PROMPT  # noqa: E402

MATRIX_PATH = ROOT / "config" / "model_regression_matrix.yaml"
INTENT_PATH = ROOT / "config" / "intent_examples.yaml"


def _tool_catalog() -> list[dict[str, object]]:
    """从 intent_examples.yaml 的键构造最小工具 schema，只用于让模型选择工具名。"""
    data = yaml.safe_load(INTENT_PATH.read_text(encoding="utf-8")) or {}
    tools = data.get("tools") or {}
    catalog = []
    for name in tools.keys():
        catalog.append({
            "type": "function",
            "function": {
                "name": name,
                "description": f"仓储业务能力：{name}",
                "parameters": {"type": "object", "properties": {}},
            },
        })
    return catalog


async def main() -> int:
    matrix = yaml.safe_load(MATRIX_PATH.read_text(encoding="utf-8")) or {}
    cases = matrix.get("cases") or []
    settings = matrix.get("settings") or {}
    min_rate = float(settings.get("min_tool_hit_rate", 0.85))
    timeout = float(settings.get("request_timeout_seconds", 120))

    base_url = os.environ.get("LLM_BASE_URL", "").strip()
    model = os.environ.get("LLM_MODEL", "qwen2.5:14b").strip()
    backend = os.environ.get("LLM_BACKEND", "ollama").strip().lower()
    if not base_url:
        print("请先设置 LLM_BASE_URL（例如 http://192.168.3.23:11435）")
        return 2

    client = create_llm_client(SimpleNamespace(
        llm_backend=backend,
        llm_base_url=base_url,
        llm_model=model,
        llm_api_key=os.environ.get("LLM_API_KEY", ""),
        ollama_timeout_seconds=timeout,
        ollama_base_url=base_url,
        ollama_model=model,
        llm_num_ctx=int(os.environ.get("LLM_NUM_CTX", "8192")),
    ))

    catalog = _tool_catalog()
    hits = 0
    total = len(cases)
    print(f"模型回归：{model} @ {base_url}（{backend}），共 {total} 条")
    for case in cases:
        question = str(case.get("question") or "")
        expected = str(case.get("expected_tool") or "")
        try:
            response = await client.chat(
                [{"role": "system", "content": SYSTEM_PROMPT},
                 {"role": "user", "content": question}],
                tools=catalog,
                options={"temperature": 0},
            )
            message = response.get("message") or {}
            calls = message.get("tool_calls") or []
            picked = str((calls[0].get("function") or {}).get("name") or "") if calls else ""
        except Exception as exc:  # noqa: BLE001
            picked = f"ERROR:{type(exc).__name__}"
        ok = picked == expected
        hits += int(ok)
        mark = "OK " if ok else "MISS"
        print(f"[{mark}] {question} -> {picked or '(无工具调用)'} (期望 {expected})")

    rate = hits / total if total else 0.0
    print(f"命中率：{hits}/{total} = {rate:.0%}，门槛 {min_rate:.0%}")
    return 0 if rate >= min_rate else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
