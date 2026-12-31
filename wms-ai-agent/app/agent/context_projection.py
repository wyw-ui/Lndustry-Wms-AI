"""渐进披露上下文摘要投影只读原型（第96轮，对应 EP1/EP2 的数据结构预备；第97轮加固压缩比）。

- 主 Agent 上下文按 plan_sop 的可达子图与节点摘要投影：每节点只增长一个摘要，
  不把全量工具结果载入上下文；
- 仅提供可核验的投影结构与截断风险披露，**不改变编排器行为**，
  不创建子 Agent、不执行工具、不启用运行时强制；
- 与 upgrade_readiness 的 EP1/EP2 前置语义一致：EP1 需编排器实际集成，
  EP2 需现场评审上下文截断风险，代码侧原型不代替现场签字。
- 第97轮加固：单节点摘要长度硬上限 + 关键字段优先保留 + 字符计数口径统一 +
  压缩比披露，防止「单节点过长导致上下文膨胀」或「过度压缩丢失关键字段」。
"""
from __future__ import annotations

import json
from typing import Any, Iterable, Mapping

from .sop_graph import plan_sop

DEFAULT_SUMMARY_CHAR_BUDGET = 4000
MAX_NODE_SUMMARY_CHARS = 1600
# 启用期安全字段优先保留：摘要层禁止「美化」掉 blocking / fail_closed / 数据来源与证据哈希。
SAFETY_SUMMARY_FIELDS = (
    "blocking", "fail_closed", "data_source", "evidence_hash",
    "unavailable_policy", "auto_approval_allowed", "requires_confirmation",
)
# 关键字段保留优先级：安全字段与节点标识、状态与执行契约优先，长文本 excerpt 最后截断。
KEY_SUMMARY_FIELDS = SAFETY_SUMMARY_FIELDS + (
    "id",
    "kind",
    "tool",
    "parallel_group",
    "pass_criteria_predicate",
    "inputs",
    "outputs",
    "preconditions_excerpt",
    "pass_criteria_excerpt",
)
CORE_SUMMARY_FIELDS = ("id", "kind", "tool", "parallel_group", "inputs", "outputs")
PROTECTED_SUMMARY_FIELDS = SAFETY_SUMMARY_FIELDS + CORE_SUMMARY_FIELDS


def _project_node_summary(summary: Any, max_chars: int) -> tuple[Any, bool, list[str]]:
    """把单节点摘要压到 max_chars 内，优先保留关键字段；返回 (投影, 是否截断, 保留字段)。"""
    limit = max(1, max_chars)
    if not isinstance(summary, Mapping):
        text = str(summary)
        if len(text) <= limit:
            return summary, False, []
        return text[:limit] + "[TRUNCATED]", True, []
    payload = dict(summary)
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    if len(canonical) <= limit:
        return payload, False, sorted(str(k) for k in payload)

    # 第一轮：按优先级保留字段，长文本字段按剩余预算截断。
    kept: dict[str, Any] = {}
    used = 0
    for key in KEY_SUMMARY_FIELDS:
        if key not in payload:
            continue
        value = payload[key]
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":")) if not isinstance(value, str) else value
        overhead = len(key) + 4
        if used + overhead + len(text) <= limit:
            kept[key] = value
            used += overhead + len(text)
        elif key in ("preconditions_excerpt", "pass_criteria_excerpt") and used + overhead + 24 <= limit:
            remain = limit - used - overhead - len("[TRUNCATED]")
            if remain > 0:
                kept[key] = str(value)[:remain] + "[TRUNCATED]"
                used += overhead + len(kept[key])
    # 核心字段必须存在；若仍未纳入则强制最小投影，并逐字段截断，绝不突破上限。
    for key in PROTECTED_SUMMARY_FIELDS:
        if key not in kept and key in payload:
            fallback: dict[str, Any] = {}
            remain = limit
            for k in PROTECTED_SUMMARY_FIELDS:
                if k not in payload:
                    continue
                value = payload[k]
                text = json.dumps(value, ensure_ascii=False, separators=(",", ":")) if not isinstance(value, str) else value
                overhead = len(k) + 4
                if overhead + len(text) <= remain:
                    fallback[k] = value
                    remain -= overhead + len(text)
                else:
                    avail = remain - overhead - len("[TRUNCATED]")
                    if avail > 0:
                        fallback[k] = str(value)[:avail] + "[TRUNCATED]"
                    break
            kept = fallback
            break
    kept["summary_truncated"] = True
    # 最终长度硬保护：若序列化仍超上限，按最长字段逐级裁剪。
    while len(json.dumps(kept, ensure_ascii=False, separators=(",", ":"))) > limit:
        str_keys = [k for k, v in kept.items() if isinstance(v, str) and len(v) > 0]
        if not str_keys:
            kept = {"id": str(payload.get("id", ""))[:max(1, limit - 40)], "summary_truncated": True}
            break
        longest = max(str_keys, key=lambda k: len(kept[k]))
        kept[longest] = kept[longest][:-max(1, len(kept[longest]) // 4)]
    return kept, True, sorted(str(k) for k in kept if k != "summary_truncated")


def project_progressive_context(
    graph: Mapping[str, Any],
    executed_nodes: Iterable[str],
    tool_results: Mapping[str, Any] | None = None,
    *,
    summary_char_budget: int = DEFAULT_SUMMARY_CHAR_BUDGET,
    node_summary_char_limit: int = MAX_NODE_SUMMARY_CHARS,
) -> dict[str, Any]:
    """返回渐进披露上下文投影；全量工具结果被显式排除并记录风险。"""
    plan = plan_sop(graph, executed_nodes)
    summaries = plan.get("node_summaries") or {}
    reachable = list(plan.get("reachable_subgraph", {}).get("node_ids") or [])
    results = dict(tool_results or {})
    budget = max(1, summary_char_budget)
    # 单节点摘要上限同时受总预算约束：即使首个节点也不得突破 summary_char_budget。
    node_limit = max(1, min(node_summary_char_limit, budget - 32))
    projected: dict[str, tuple[Any, bool, list[str]]] = {
        nid: _project_node_summary(summaries.get(nid, ""), node_limit)
        for nid in reachable
    }
    included: list[str] = []
    used = 0
    for nid in reachable:
        size = len(json.dumps(projected[nid][0], ensure_ascii=False, separators=(",", ":")))
        if used + size > budget and included:
            break
        included.append(nid)
        used += size
    exceeded = len(included) < len(reachable)
    total_chars = sum(
        len(json.dumps(projected[nid][0], ensure_ascii=False, separators=(",", ":")))
        for nid in reachable
    )
    items = [
        {
            "node_id": nid,
            "status": "ready" if nid in plan.get("ready_nodes", []) else "reachable",
            "summary": projected[nid][0],
            "summary_truncated": projected[nid][1],
            "key_fields_preserved": projected[nid][2],
        }
        for nid in included
    ]
    truncated_nodes = [nid for nid in included if projected[nid][1]]
    return {
        "sop_id": plan.get("sop_id"),
        "context_growth_unit": "one_summary_per_node",
        "full_tool_results_in_context": False,
        "included_node_ids": included,
        "excluded_node_ids": reachable[len(included):] if exceeded else [],
        "context_items": items,
        "excluded_tool_result_count": len(results),
        "excluded_tool_result_keys": sorted(str(key) for key in results),
        "summary_char_count": used,
        "total_reachable_summary_char_count": total_chars,
        "summary_char_budget": summary_char_budget,
        "node_summary_char_limit": node_limit,
        "summary_truncated_node_ids": truncated_nodes,
        "key_fields_preserved_policy": list(KEY_SUMMARY_FIELDS),
        "compression_ratio": round(used / total_chars, 6) if total_chars > 0 else None,
        "context_budget_exceeded": exceeded,
        "context_truncation_risk_disclosed": exceeded or bool(truncated_nodes),
        "ep1_orchestrator_integrated": False,
        "ep2_site_review_required": True,
        "orchestrator_behavior_unchanged": True,
        "runtime_enforced": False,
        "auto_approval_allowed": False,
        "decision_usable": False,
        "release_allowed": False,
        "upgrade_ready": False,
        "evidence_chain_eligible": False,
        "requires_confirmation": True,
        "disclosure": (
            "只读渐进披露投影：主 Agent 仅消费可达子图与每节点摘要，全量工具结果不入上下文；"
            "单节点摘要受长度上限与关键字段保留策略约束；"
            "本原型不接入编排器，EP1 集成与 EP2 现场截断风险评审分别需要工程落地与业务专家签字。"
        ),
    }
