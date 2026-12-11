"""Business identity for AI suggestions — single source of truth.

A suggestion identity answers: "which business object is this suggestion about?"
Repeated analyses of the same business object must produce the SAME identity, even
when the algorithm version, timing, result count, or field completeness differs.

Identity is deliberately built from the BUSINESS SUBJECT only (document number,
material/device/warehouse name, etc.). Algorithm outputs such as recommended
location, strategy codes, scores and reasons are EXCLUDED — otherwise the same
object with a different recommended location would look like two objects.

The exact same rules are mirrored in the frontend (fieldLabels / index.vue) so
that backend de-duplication and frontend display agree.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

# Document numbers take priority: the same material on two documents is two
# different business objects and must not be merged.
DOC_KEYS = (
    "doc_no", "order_no", "wave_no", "task_no", "check_no", "biz_no", "external_no",
    "单号", "订单号", "波次号", "业务单号", "单据编号",
)

# Normalised subject groups: first non-empty candidate wins. Chinese display
# names come before codes/IDs so snapshots with different field completeness
# (some carry sku_id, some only carry "物料") collapse to one identity.
SUBJECT_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("物料", ("物料", "物料名称", "sku_name", "sku_code", "物料编码")),
    ("设备", ("设备名称", "设备", "device_name", "device_code", "设备编码")),
    ("仓库", ("仓库名称", "仓库", "warehouse_name", "warehouse_code", "仓库编码")),
    ("类型", ("type", "类型")),
)
# 仓库参与身份：同一物料在不同仓库是不同业务对象，必须保留多行；
# 用户要求这类拆分必须在列表中明确显示仓库。同仓库跨天仍收敛为一条。

_VOLATILE_KEYS = {
    "as_of", "created_at", "updated_at", "timestamp", "generated_at",
    "algorithm_version", "params_hash", "param_fingerprint", "trace_id", "run_id",
}


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _first_record(content: Any, depth: int = 0) -> dict[str, Any] | None:
    """Pick the representative business record from a tool result.

    Some tools wrap results twice, e.g. reslot produces
    {ok, tool, data: {ok, tool, data: [...], ...}}. Descend through wrapper
    dicts until a real record list is found, so identity is derived from the
    business record rather than the outer envelope.
    """
    if depth > 4 or not isinstance(content, dict):
        return None
    for key in ("data", "suggestions", "rows"):
        arr = content.get(key)
        if isinstance(arr, list) and arr and isinstance(arr[0], dict):
            return arr[0]
        if isinstance(arr, dict):
            nested = _first_record(arr, depth + 1)
            if nested is not None:
                return nested
    # No record list anywhere: the dict itself may be a flat record.
    if any(k in content for k in DOC_KEYS) or any(
        key in content for _, keys in SUBJECT_GROUPS for key in keys
    ):
        return content
    return None


def identity_parts(suggestion_type: str, content: Any) -> dict[str, Any]:
    """Return the structured identity (useful for debugging / display)."""
    first = _first_record(content)
    identity: dict[str, Any] = {}
    if isinstance(first, dict):
        for key in DOC_KEYS:
            value = _text(first.get(key))
            if value:
                identity[key] = value
        if not identity:
            for canon, candidates in SUBJECT_GROUPS:
                for key in candidates:
                    value = _text(first.get(key))
                    if value:
                        identity[canon] = value
                        break
    return {"type": str(suggestion_type or ""), "identity": identity}


def suggestion_identity(suggestion_type: str, content: Any) -> str:
    """Stable identity string for one suggestion."""
    parts = identity_parts(suggestion_type, content)
    if not parts["identity"]:
        # No business subject found: fall back to full stable content so two
        # genuinely different payloads are never merged.
        return json.dumps(
            {"type": parts["type"], "content": _stable_content(content)},
            sort_keys=True, ensure_ascii=False, default=str,
        )
    return json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)


def identity_hash(suggestion_type: str, content: Any) -> str:
    """Short deterministic hash suitable for an indexed DB column."""
    raw = suggestion_identity(suggestion_type, content)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _stable_content(value: Any, depth: int = 0) -> Any:
    if depth > 8:
        return "[deep]"
    if isinstance(value, dict):
        return {
            str(k): _stable_content(v, depth + 1)
            for k, v in value.items()
            if str(k) not in _VOLATILE_KEYS and str(k) != "meta"
        }
    if isinstance(value, list):
        return [_stable_content(v, depth + 1) for v in value[:20]]
    return value
