"""LLM 推理结果缓存（TTL + LRU，仅缓存确定性首轮 tool_calls）。

只对 temperature=0 且无工具返回结果的"问题 → 工具调用"首轮推理缓存，
避免缓存含实时数据的最终回答。缓存键包含仓库范围/用户，防止跨租户串数据。
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import threading
import time
from collections import OrderedDict
from typing import Any

_ENABLED = os.environ.get("AI_LLM_CACHE_ENABLED", "true").strip().lower() not in {"0", "false", "no", "off"}
_TTL = max(0, int(os.environ.get("AI_LLM_CACHE_TTL_SECONDS", "300")))
_MAX = max(1, int(os.environ.get("AI_LLM_CACHE_MAX_ENTRIES", "256")))
_CACHE: OrderedDict[str, tuple[float, Any]] = OrderedDict()
_LOCK = threading.Lock()


def _key(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None, scope: Any) -> str:
    payload = json.dumps(
        {
            "messages": [
                {"role": m.get("role"), "content": m.get("content")}
                for m in messages
                if m.get("role") in {"system", "user"}
            ],
            # 缓存键必须包含工具描述与参数 schema：只按工具名缓存会让 schema 变更后的
            # 旧 tool_calls 在 TTL 内继续命中，导致新必填参数缺失或误调用。
            "tools": [
                {
                    "name": (t.get("function") or {}).get("name"),
                    "description": (t.get("function") or {}).get("description"),
                    "parameters": (t.get("function") or {}).get("parameters"),
                }
                for t in (tools or []) if isinstance(t, dict)
            ],
            "scope": scope,
        },
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def get(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None, scope: Any) -> Any | None:
    if not _ENABLED or _TTL <= 0:
        return None
    key = _key(messages, tools, scope)
    with _LOCK:
        item = _CACHE.get(key)
        if item is None:
            return None
        expires_at, value = item
        if time.time() > expires_at:
            _CACHE.pop(key, None)
            return None
        _CACHE.move_to_end(key)
        # 返回深拷贝：调用方会原地规范化 arguments、补 tool_call_id，
        # 直接返回缓存引用会让后续同问题请求读到上一次请求改写过的参数。
        return copy.deepcopy(value)


def put(messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None, scope: Any, value: Any) -> None:
    if not _ENABLED or _TTL <= 0:
        return
    key = _key(messages, tools, scope)
    # 写入深拷贝：orchestrator.answer 在 put 之后仍会原地修改 tool_calls；
    # 若只防「读侧」而不防「写侧」，首次写入的缓存条目同样会被污染。
    snapshot = copy.deepcopy(value)
    with _LOCK:
        _CACHE[key] = (time.time() + _TTL, snapshot)
        _CACHE.move_to_end(key)
        while len(_CACHE) > _MAX:
            _CACHE.popitem(last=False)


def clear() -> None:
    with _LOCK:
        _CACHE.clear()


def stats() -> dict[str, Any]:
    with _LOCK:
        return {"enabled": _ENABLED, "ttl_seconds": _TTL, "entries": len(_CACHE), "max_entries": _MAX}
