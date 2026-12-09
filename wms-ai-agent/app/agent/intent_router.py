"""语义意图识别：用 LLM 分类把用户问题匹配到最合适的工具。

设计目标（回应用户反馈"不能每个问法都要我反馈后改代码"）：
- 不再用关键词硬编码猜意图（关键词永远列不全）。
- 不再让 3B 模型在 function calling 里既选工具又填参数（它对同义问法识别不稳定）。
- 改为独立的"意图分类"小任务：只让模型从工具清单里选一个最匹配的工具名，
  输出受控、任务单一，3B 模型即可稳定完成（实测 8/8）。
- 工具清单与典型问法来自 config/intent_examples.yaml，扩展只加样例、不改代码。

为什么不用 embedding：
- 本地 nomic-embed-text 对中文短句向量严重塌缩（"货位优化建议"与"哪台机器快坏了"
  相似度 0.9979，"库存总量"与"哪台机器"达 1.0），无法区分中文意图。
- LLM 分类输出受控、可解释，中文理解也更好。
"""
from __future__ import annotations

import logging
import os
import threading
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

from .ollama_client import OllamaClient, message_content

_logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_CONFIG = _PROJECT_ROOT / "config" / "intent_examples.yaml"
_CONFIG_ENV = "WMS_INTENT_CONFIG"

# 配置缓存：(mtime_ns, size) -> config
_CACHE: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}
_LOCK = threading.Lock()

_INTENT_SYSTEM = (
    "你是 WMS 仓储助手的意图分类器。"
    "根据用户问题，从给定工具清单中选出最合适的一个工具名，只输出工具名本身，不要解释、不要加标点。"
    "若问题与仓储无关或无法判断，输出 none。"
)


def _config_path() -> Path:
    raw = os.environ.get(_CONFIG_ENV, "").strip()
    if raw:
        path = Path(raw).expanduser()
        return path if path.is_absolute() else _PROJECT_ROOT / path
    return _DEFAULT_CONFIG


def _load_config() -> dict[str, Any] | None:
    """按 mtime+size 缓存加载配置；失败返回 None（降级为不做意图纠正）。"""
    path = _config_path()
    key = str(path)
    try:
        stat = path.stat()
    except OSError:
        with _LOCK:
            _CACHE.pop(key, None)
        return None
    stamp = (stat.st_mtime_ns, stat.st_size)
    with _LOCK:
        cached = _CACHE.get(key)
        if cached is not None and cached[0] == stamp:
            return cached[1]
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) if yaml is not None else None
    except Exception as exc:
        _logger.warning("意图样例库加载失败，跳过意图纠正: %s (%s)", path, exc)
        with _LOCK:
            _CACHE.pop(key, None)
        return None
    if not isinstance(data, dict) or not isinstance(data.get("tools"), dict):
        _logger.warning("意图样例库缺少 tools 段，跳过意图纠正: %s", path)
        with _LOCK:
            _CACHE.pop(key, None)
        return None
    with _LOCK:
        _CACHE[key] = (stamp, data)
    return data


def _build_prompt(config: dict[str, Any], question: str, available_tools: list[str]) -> str:
    """构造分类 prompt：工具清单 + 每个工具的典型问法（来自配置）。

    展示条数由 config/intent_examples.yaml 的 settings.max_examples_per_tool 决定，
    默认 20。3B 时代硬编码 6 条，切 14B 后发现会把后加的区分样例截掉，
    导致"每个仓库各有多少库存"被误判为明细查询，故改为配置驱动。
    """
    settings = config.get("settings") or {}
    try:
        limit = max(1, int(settings.get("max_examples_per_tool", 20)))
    except (TypeError, ValueError):
        limit = 20
    descriptions = config.get("tool_descriptions") or {}
    lines = ["工具清单（工具名：职责说明；典型问法）："]
    for tool_name, examples in config.get("tools", {}).items():
        if tool_name not in available_tools or not isinstance(examples, list):
            continue
        samples = "、".join(str(e).strip() for e in examples[:limit] if str(e).strip())
        desc = str(descriptions.get(tool_name) or "").strip()
        lines.append(f"- {tool_name}" + (f"（{desc}）" if desc else "") + f": {samples}")
    lines.append(f"\n用户问题：{question}")
    lines.append("最匹配的工具名（只输出工具名）：")
    return "\n".join(lines)


async def resolve_intent(
    question: str,
    client: OllamaClient,
    available_tools: list[str],
) -> dict[str, Any] | None:
    """用 LLM 分类识别用户意图，返回最匹配的工具。

    返回 None 表示无法识别（配置缺失/模型异常），调用方应跳过纠正。
    """
    config = _load_config()
    if not config:
        return None

    prompt = _build_prompt(config, question, available_tools)
    try:
        response = await client.chat(
            [
                {"role": "system", "content": _INTENT_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            options={"temperature": 0},
        )
    except Exception as exc:
        _logger.warning("意图分类 LLM 调用失败，跳过纠正: %s", exc)
        return None

    raw = message_content(response).strip()
    # 模型可能输出 ``query_inventory``、工具名+句号、或一小段解释，做容错提取
    answer = raw.strip('`').strip().strip('"').strip("'").strip()
    answer = answer.rstrip('。.！!；;')
    # 优先精确匹配；否则从输出里找第一个出现的合法工具名
    tool = answer if answer in available_tools else None
    if tool is None:
        for candidate in available_tools:
            if candidate in raw:
                tool = candidate
                break
    if tool is None:
        return None

    return {
        "tool": tool,
        "raw": raw,
        "method": "llm-classification",
    }
