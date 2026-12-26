"""现场事件接入：扫码 / 库存变动 / 任务完成。

事件只写入 AI 审计库（不写业务表），并可选择触发一次主动建议巡检。
所有事件都带 event_id 做幂等去重，重复上报不产生重复建议。
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime
from typing import Any, Mapping

logger = logging.getLogger(__name__)

ALLOWED_TYPES = frozenset({"scan", "inventory_change", "task_complete", "agv_complete"})


def normalize_event(payload: Mapping[str, Any]) -> dict[str, Any]:
    event_type = str(payload.get("event_type") or "").strip().lower()
    if event_type not in ALLOWED_TYPES:
        raise ValueError(f"不支持的事件类型 {event_type!r}，允许: {', '.join(sorted(ALLOWED_TYPES))}")
    event_id = str(payload.get("event_id") or "").strip()
    raw = json.dumps(dict(payload), ensure_ascii=False, sort_keys=True, default=str)
    if not event_id:
        event_id = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
    return {
        "event_id": event_id,
        "event_type": event_type,
        "warehouse_code": str(payload.get("warehouse_code") or "").strip(),
        "sku_code": str(payload.get("sku_code") or "").strip(),
        "location_code": str(payload.get("location_code") or "").strip(),
        "task_no": str(payload.get("task_no") or "").strip(),
        "occurred_at": str(payload.get("occurred_at") or datetime.now().isoformat(timespec="seconds")),
        "payload": dict(payload),
        "received_at": datetime.now().isoformat(timespec="seconds"),
    }


def event_identity(event: Mapping[str, Any]) -> str:
    return hashlib.sha256(
        f"{event.get('event_type')}:{event.get('event_id')}".encode("utf-8")
    ).hexdigest()
