""
from __future__ import annotations

import logging
import os
import re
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
    ""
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
    ""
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


def _apply_guardrails(
    question: str,
    tool: str | None,
    config: dict[str, Any],
    available_tools: list[str],
) -> tuple[str | None, str | None]:
    """Apply deterministic business guardrails after LLM classification.

    The 14B classifier tends to match the phrase "上架库位" to the backend final
    recommendation even when the user supplied a SKU and no inbound order id.
    Guardrails are config-driven so new ambiguities can be fixed without code changes.
    """
    guardrails = config.get("routing_guardrails") or []
    if not isinstance(guardrails, list):
        return tool, None
    text = str(question or "").strip()
    for guardrail in guardrails:
        if not isinstance(guardrail, dict):
            continue
        target = str(guardrail.get("tool") or "").strip()
        if not target or target not in available_tools:
            continue
        all_patterns = guardrail.get("all") or []
        none_patterns = guardrail.get("none") or []
        if not isinstance(all_patterns, list) or not isinstance(none_patterns, list):
            continue
        try:
            if all(re.search(str(pattern), text, re.IGNORECASE) for pattern in all_patterns):
                if any(re.search(str(pattern), text, re.IGNORECASE) for pattern in none_patterns):
                    continue
                return target, str(guardrail.get("name") or "routing_guardrail")
        except re.error as exc:
            _logger.warning("意图护栏正则无效：%s (%s)", guardrail.get("name"), exc)
            continue
    return tool, None


async def resolve_intent(
    question: str,
    client: OllamaClient,
    available_tools: list[str],
) -> dict[str, Any] | None:
    ""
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
    
    answer = raw.strip('`').strip().strip('"').strip("'").strip()
    answer = answer.rstrip('。.！!；;')
    
    tool = answer if answer in available_tools else None
    if tool is None:
        for candidate in available_tools:
            if candidate in raw:
                tool = candidate
                break
    tool, guardrail = _apply_guardrails(question, tool, config, available_tools)
    if tool is None:
        if raw.lower() in {"none", "null", "无", "无关"}:
            return {"tool": None, "raw": raw, "method": "llm-classification", "irrelevant": True}
        _logger.warning(
            "意图分类结果无法匹配工具，保留模型原工具调用：question=%s, raw=%r",
            str(question)[:200],
            raw[:200],
        )
        return None

    return {
        "tool": tool,
        "raw": raw,
        "method": guardrail or "llm-classification",
    }
