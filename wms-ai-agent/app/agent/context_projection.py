"""渐进披露上下文摘要投影只读原型（第96轮，对应 EP1/EP2 的数据结构预备）。

- 主 Agent 上下文按 plan_sop 的可达子图与节点摘要投影：每节点只增长一个摘要，
  不把全量工具结果载入上下文；
- 仅提供可核验的投影结构与截断风险披露，**不改变编排器行为**，
  不创建子 Agent、不执行工具、不启用运行时强制；
- 与 upgrade_readiness 的 EP1/EP2 前置语义一致：EP1 需编排器实际集成，
  EP2 需现场评审上下文截断风险，代码侧原型不代替现场签字。
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

from .sop_graph import plan_sop

DEFAULT_SUMMARY_CHAR_BUDGET = 4000


def project_progressive_context(
    graph: Mapping[str, Any],
    executed_nodes: Iterable[str],
    tool_results: Mapping[str, Any] | None = None,
    *,
    summary_char_budget: int = DEFAULT_SUMMARY_CHAR_BUDGET,
) -> dict[str, Any]:
    """返回渐进披露上下文投影；全量工具结果被显式排除并记录风险。"""
    plan = plan_sop(graph, executed_nodes)
    summaries = plan.get("node_summaries") or {}
    reachable = list(plan.get("reachable_subgraph", {}).get("node_ids") or [])
    results = dict(tool_results or {})
    budget = max(1, summary_char_budget)
    included: list[str] = []
    used = 0
    for nid in reachable:
        size = len(str(summaries.get(nid, "")))
        if used + size > budget and included:
            break
        included.append(nid)
        used += size
    summary_text = "\n".join(str(summaries.get(nid, "")) for nid in reachable)
    exceeded = len(included) < len(reachable)
    items = [
        {
            "node_id": nid,
            "status": "ready" if nid in plan.get("ready_nodes", []) else "reachable",
            "summary": summaries.get(nid, {}),
        }
        for nid in included
    ]
    return {
        "sop_id": plan.get("sop_id"),
        "context_growth_unit": "one_summary_per_node",
        "full_tool_results_in_context": False,
        "included_node_ids": included,
        "excluded_node_ids": reachable[len(included):] if exceeded else [],
        "context_items": items,
        "excluded_tool_result_count": len(results),
        "excluded_tool_result_keys": sorted(str(key) for key in results),
        "summary_char_count": len(summary_text),
        "summary_char_budget": summary_char_budget,
        "context_budget_exceeded": exceeded,
        "context_truncation_risk_disclosed": exceeded,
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
            "本原型不接入编排器，EP1 集成与 EP2 现场截断风险评审分别需要工程落地与业务专家签字。"
        ),
    }
