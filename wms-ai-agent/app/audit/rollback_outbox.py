from __future__ import annotations

import json
import re
from typing import Any, Mapping

# 路径 A 事务性发件箱（见 docs/现场验收checklist.md §14.5.2）：
#   - 业务库本地事务内原子完成「回滚幂等占位 + 快照行回写 + outbox 事件」；
#     uk_suggestion_action(suggestion_id, action) 直接挡住双库崩溃窗口内的重复回滚，
#     避免覆盖期间发生的新业务变更。
#   - 审计库状态更新由至少一次投递完成（回滚请求内同步尝试 + 独立中继补投），
#     审计侧继续以 approval_log(suggestion_id, action='rollback') 幂等兜住重复投递。
#   - 业务库 DDL：release/WMS-AI-AllInOne/database/extra/wms_ai_rollback_outbox.sql。
#     outbox 是 AI 侧在业务库的事务协调表，不是业务数据表，不违反「AI 不直接改业务表」原则。

OUTBOX_TABLE = "wms_ai_rollback_outbox"
ROLLBACK_ACTION = "rollback"
STATUS_PENDING = "pending"
STATUS_DELIVERED = "delivered"
DEFAULT_RELAY_BATCH_SIZE = 50
MAX_RELAY_BATCH_SIZE = 500


def _ident(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        raise ValueError(f"非法 outbox 表名: {name}")
    return f"`{name}`"


def _outbox_cfg(execution_config: Any) -> Mapping[str, Any]:
    raw = getattr(execution_config, "raw", None) or {}
    section = (raw.get("sql") or {}).get("rollback_outbox") or {}
    return section if isinstance(section, Mapping) else {}


def outbox_table_name(execution_config: Any) -> str:
    return _ident(str(_outbox_cfg(execution_config).get("table") or OUTBOX_TABLE))


def relay_batch_size(execution_config: Any) -> int:
    try:
        value = int(_outbox_cfg(execution_config).get("relay_batch_size", DEFAULT_RELAY_BATCH_SIZE))
    except (TypeError, ValueError):
        value = DEFAULT_RELAY_BATCH_SIZE
    return max(1, min(MAX_RELAY_BATCH_SIZE, value))


def is_duplicate_key(exc: BaseException) -> bool:
    """MySQL 1062 唯一键冲突判定；结构化错误号优先，字符串仅作无驱动桩兜底。"""
    try:
        import pymysql

        if isinstance(exc, pymysql.err.IntegrityError):
            return bool(getattr(exc, "args", ()) and exc.args[0] == 1062)
    except Exception:  # noqa: BLE001
        pass
    text = str(exc)
    return "1062" in text or "Duplicate entry" in text


def claim_rollback(
    cursor: Any,
    execution_config: Any,
    suggestion_id: int,
    payload: Mapping[str, Any],
) -> int:
    """在业务库本地事务内写入回滚幂等占位；重复行由唯一键抛错，禁止重复回滚。"""
    cursor.execute(
        f"INSERT INTO {outbox_table_name(execution_config)} "
        "(`suggestion_id`, `action`, `payload_json`, `status`, `attempts`, `created_at`) "
        "VALUES (%s, %s, %s, %s, 0, NOW())",
        (
            suggestion_id,
            ROLLBACK_ACTION,
            json.dumps(dict(payload), ensure_ascii=False, default=str),
            STATUS_PENDING,
        ),
    )
    outbox_id = int(cursor.lastrowid or 0)
    if outbox_id <= 0:
        raise RuntimeError("outbox 幂等占位未返回有效自增主键，禁止继续回写")
    return outbox_id


def update_outbox_payload(
    cursor: Any,
    execution_config: Any,
    outbox_id: int,
    payload: Mapping[str, Any],
) -> None:
    """在同一业务库本地事务内补全 outbox payload（如实际回写的 applied 清单）。

    占位先于快照回写写入，因此 applied 只能在回写完成后补写；
    补写与回写同事务提交，保证崩溃后中继补投能拿到与同步投递一致的审计明细。
    """
    cursor.execute(
        f"UPDATE {outbox_table_name(execution_config)} SET `payload_json` = %s "
        "WHERE `id` = %s AND `status` = %s",
        (json.dumps(dict(payload), ensure_ascii=False, default=str), outbox_id, STATUS_PENDING),
    )


def mark_outbox_attempt(
    cursor: Any,
    execution_config: Any,
    outbox_id: int,
    *,
    delivered: bool = False,
    error: str | None = None,
) -> None:
    """记录投递结果：成功置 delivered，失败保持 pending 供中继补投，attempts 单调递增。"""
    if delivered:
        cursor.execute(
            f"UPDATE {outbox_table_name(execution_config)} "
            "SET `status`=%s, `attempts`=`attempts`+1, `delivered_at`=NOW(), `last_error`=NULL "
            "WHERE `id`=%s",
            (STATUS_DELIVERED, outbox_id),
        )
    else:
        cursor.execute(
            f"UPDATE {outbox_table_name(execution_config)} "
            "SET `attempts`=`attempts`+1, `last_error`=%s "
            "WHERE `id`=%s AND `status`=%s",
            ((error or "")[:4000], outbox_id, STATUS_PENDING),
        )


def list_pending_outbox(
    cursor: Any, execution_config: Any, limit: int | None = None
) -> list[dict[str, Any]]:
    batch = relay_batch_size(execution_config) if limit is None else max(1, min(MAX_RELAY_BATCH_SIZE, int(limit)))
    cursor.execute(
        f"SELECT * FROM {outbox_table_name(execution_config)} "
        "WHERE `status`=%s AND `action`=%s ORDER BY `id` ASC LIMIT %s",
        (STATUS_PENDING, ROLLBACK_ACTION, batch),
    )
    return [dict(row) for row in cursor.fetchall()]


def load_outbox_payload(row: Mapping[str, Any]) -> dict[str, Any]:
    """解析 outbox 行并做严格字段校验，防止任意行被当成回滚事件投递。"""
    if str(row.get("action") or "") != ROLLBACK_ACTION:
        raise ValueError("outbox 行 action 非 rollback，拒绝投递")
    suggestion_id = row.get("suggestion_id")
    if suggestion_id is None:
        raise ValueError("outbox 行缺少 suggestion_id")
    raw = row.get("payload_json")
    payload = json.loads(raw) if isinstance(raw, str) else (raw or {})
    if not isinstance(payload, Mapping):
        raise ValueError("outbox payload_json 格式非法")
    if payload.get("suggestion_id") is not None and str(payload["suggestion_id"]) != str(suggestion_id):
        raise ValueError("outbox payload 与 suggestion_id 不一致")
    return {
        "outbox_id": row.get("id"),
        "suggestion_id": int(suggestion_id),
        "actor": str(payload.get("actor") or ""),
        "note": str(payload.get("note") or ""),
        "from_status": payload.get("from_status"),
        "applied": payload.get("applied") if isinstance(payload.get("applied"), list) else [],
    }
