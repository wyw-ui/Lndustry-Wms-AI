"""ROI 指标看板：只统计真实审计数据，无基线时明确为空，绝不编造节省金额。

指标口径：
- 可计算：建议总数、状态分布、类型分布、执行率、缺货风险数、各类建议覆盖量。
- 不可计算（返回 null + reason）：路径节省率、货位优化收益、缺货拦截金额、ROI 金额。
  原因：审计库没有"执行前 vs 执行后"成对基线数据，2 条 execution_result 不足以推断因果节省。
"""
from __future__ import annotations

from collections import Counter
from typing import Any

from ..algorithms.params import algorithm_meta
from ..audit.store import AuditStore


# 需要成对基线（执行前后）才能算收益的指标——当前审计库不具备，明确为空。
_BASELINE_DEPENDENT = {
    "pick_path_saving_pct": "审计库无拣货路径执行前后的成对距离/耗时记录，无法计算节省百分比",
    "wave_distance_saving_pct": "审计库无波次执行前后的成对行走距离记录，无法计算节省百分比",
    "slotting_gain": "审计库无库位优化执行前后的周转/行走对比，无法计算收益",
    "stockout_blocked_value": "审计库无缺货拦截对应的实际成交/损失金额，无法折算金额",
    "roi_amount": "缺少节省金额与投入成本数据，无法计算 ROI 金额",
}


def _content_data(row: dict[str, Any]) -> Any:
    content = row.get("content")
    if not isinstance(content, dict):
        return None
    return content.get("data")


def _as_int(value: Any) -> int | None:
    try:
        if value is None or isinstance(value, bool):
            return None
        return int(float(value))
    except (TypeError, ValueError):
        return None


def compute_roi(store: AuditStore) -> dict[str, Any]:
    rows = store.list(None, 100_000)
    total = len(rows)
    statuses = Counter(str(row.get("status") or "unknown") for row in rows)
    types = Counter(str(row.get("suggestion_type") or "unknown") for row in rows)

    executed = statuses.get("executed", 0)
    rejected = statuses.get("rejected", 0)
    approved = statuses.get("approved", 0)
    pending = statuses.get("pending", 0)
    # 执行率分母 = 已有结论的建议（执行+驳回+已批准），pending 不进分母
    decided = executed + rejected + approved
    exec_rate = round(executed / decided, 4) if decided else None

    # 缺货风险：从 predict_stockout 建议里数高风险物料（字段来自真实 content）
    high_risk_skus: set[str] = set()
    risk_levels: Counter[str] = Counter()
    for row in rows:
        if row.get("suggestion_type") != "predict_stockout":
            continue
        data = _content_data(row)
        if not isinstance(data, list):
            continue
        for item in data:
            if not isinstance(item, dict):
                continue
            level = str(item.get("risk_level") or "")
            if level:
                risk_levels[level] += 1
            if level in {"高", "high", "HIGH", "critical", "CRITICAL"}:
                code = str(item.get("sku_code") or "")
                if code:
                    high_risk_skus.add(code)

    # 期中：真实已执行建议的执行结果条数（不等于节省）
    executed_with_result = sum(
        1 for row in rows
        if row.get("status") == "executed" and row.get("execution_result")
    )

    unavailable = [
        {"metric": key, "value": None, "reason": reason}
        for key, reason in _BASELINE_DEPENDENT.items()
    ]

    return {
        "meta": algorithm_meta(
            board="roi",
            data_source="真实审计库 ai_suggestion",
            rules="只统计真实审计数据；无执行前后成对基线时收益类指标明确为空",
        ),
        "data_source": {
            "audit_table": "ai_suggestion",
            "total_rows": total,
            "execution_result_rows": executed_with_result,
            "has_baseline_pairs": False,
        },
        "available": {
            "total_suggestions": total,
            "status_distribution": dict(statuses),
            "type_distribution": dict(types.most_common()),
            "execution_rate": exec_rate,
            "execution_rate_basis": f"已结论建议 {decided} 条（执行 {executed} / 驳回 {rejected} / 已批准 {approved}）；pending {pending} 不计入分母",
            "executed_count": executed,
            "rejected_count": rejected,
            "pending_count": pending,
            "approved_count": approved,
            "high_risk_stockout_skus": len(high_risk_skus),
            "stockout_risk_level_distribution": dict(risk_levels),
            "actionable_suggestions": executed + approved,
        },
        "unavailable": unavailable,
        "notes": [
            "执行率=已执行/已结论；驳回代表人工判定不建议执行，不等于失败。",
            "缺货风险物料数来自 predict_stockout 建议的真实 content，不代表已拦截的损失金额。",
            "收益类指标需要执行前后成对数据；当前审计库无此基线，故明确为空，不做估算。",
            "看板数据 100% 来自真实审计库，任何数字都可回溯到具体建议 ID。",
        ],
    }
