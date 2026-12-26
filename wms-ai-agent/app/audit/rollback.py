"""P3-11 回滚能力矩阵：明确"能回滚什么、靠什么回滚、不能回滚怎么办"。

事实基线：
1. Admin.NET 当前契约中没有任何"反向业务 API"（无 unissue / undoWave / deleteTask 等），
   因此 API 执行器写库后不存在可自动调用的补偿端点，REVERSE_API_BY_TYPE 为空是显式事实，
   不是遗漏；未来若新增反向 API，必须在此登记并通过契约校验。
2. 唯一可自动执行的补偿是「执行前快照 + 白名单列 UPDATE 恢复」，由 AuditStore.rollback 实现；
   它只恢复 existed=true 的行，绝不删除执行前不存在的行（无法证明由本次执行创建）。
3. 无快照、快照含新建行、或反向 API 不存在时，统一标 manual_only，要求人工补偿，
   绝不把"执行失败"宣传成"已自动回滚"。
"""
from __future__ import annotations

import json
from typing import Any, Mapping

ROLLBACK_MATRIX: tuple[dict[str, str], ...] = (
    {
        "mode": "audit_only",
        "condition": "business_write=false",
        "strategy": "not_applicable",
        "implementation": "未写业务库，无需回滚；如需撤销审批用 /cancel",
    },
    {
        "mode": "api",
        "condition": "status in (executed, failed) 且存在执行前快照且快照行全部 existed=true",
        "strategy": "snapshot_update",
        "implementation": "AuditStore.rollback 按 sql.whitelist 白名单列 UPDATE 恢复；不调用反向 API",
    },
    {
        "mode": "api",
        "condition": "status in (executed, failed) 且无快照或快照含 existed=false 行",
        "strategy": "manual_only",
        "implementation": "无反向业务 API，禁止自动删除/猜测补偿；须人工核实单据并走 WMS 正规冲销流程",
    },
    {
        "mode": "sql",
        "condition": "sql.enabled=true（默认禁用）且存在执行前快照",
        "strategy": "snapshot_update",
        "implementation": "同上；sql 执行器默认关闭，生产只允许 api 写库",
    },
    {
        "mode": "any",
        "condition": "status 不在 (executed, failed)",
        "strategy": "not_applicable",
        "implementation": "pending/approved 用 /cancel 撤销审批；rolled_back 禁止重复回滚",
    },
)

# 当前 Admin.NET 契约未提供反向业务 API：键为 suggestion_type，值为反向 contract_ref。
# 新增反向 API 时须在此登记，并在 api-contract.json 中声明对应端点。
REVERSE_API_BY_TYPE: dict[str, str] = {}


def _has_business_write(suggestion: Mapping[str, Any]) -> bool:
    raw = suggestion.get("execution_result")
    if not raw:
        return False
    try:
        payload = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, ValueError):
        return False
    if not isinstance(payload, Mapping):
        return False
    detail = payload.get("detail")
    if not isinstance(detail, Mapping):
        detail = payload
    return detail.get("business_write") is True


def rollback_capability(
    suggestion: Mapping[str, Any],
    execution_config: Any = None,
    snapshot_count: int = 0,
    snapshot_has_new_rows: bool = False,
) -> dict[str, Any]:
    """给出单条建议的回滚能力判定与全量矩阵。"""
    status = str(suggestion.get("status") or "")
    mode = str(
        suggestion.get("execution_mode")
        or (execution_config.mode if execution_config is not None else None)
        or "audit_only"
    )
    business_write = _has_business_write(suggestion)
    reverse_api = REVERSE_API_BY_TYPE.get(str(suggestion.get("suggestion_type") or ""))
    reasons: list[str] = []
    if status not in ("executed", "failed"):
        strategy = "not_applicable"
        reasons.append(f"当前状态 {status or '未知'} 不允许执行后回滚；未执行请用 /cancel")
    elif mode == "audit_only" or not business_write:
        strategy = "not_applicable"
        reasons.append("该建议未发生真实业务写库（business_write=false），无需回滚")
    elif reverse_api:
        strategy = "reverse_api"
        reasons.append(f"已登记反向业务 API：{reverse_api}；实际调用仍须按契约执行并留痕")
    elif snapshot_count > 0 and not snapshot_has_new_rows:
        strategy = "snapshot_update"
        reasons.append(f"存在 {snapshot_count} 份执行前快照且无新建行，可按白名单列 UPDATE 恢复")
    else:
        strategy = "manual_only"
        if snapshot_count == 0:
            reasons.append("无执行前快照，且当前无反向业务 API，禁止猜测性补偿")
        if snapshot_has_new_rows:
            reasons.append("快照含执行前不存在的行，无法证明由本次执行创建，拒绝自动删除")
        reasons.append("须人工核实业务单据并走 WMS 正规冲销/更正流程")

    return {
        "suggestion_id": suggestion.get("id"),
        "status": status,
        "mode": mode,
        "business_write": business_write,
        "available": strategy in ("snapshot_update", "reverse_api"),
        "strategy": strategy,
        "reverse_api": reverse_api,
        "snapshot_count": int(snapshot_count),
        "reasons": reasons,
        "manual_compensation_required": strategy == "manual_only",
        "matrix": list(ROLLBACK_MATRIX),
        "reverse_api_registry": dict(REVERSE_API_BY_TYPE),
    }
