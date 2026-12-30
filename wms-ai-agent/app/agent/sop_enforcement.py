"""SOP 影子强制探测（路径一中间档）与显式强制开关。

- 设计前提：G-1~G-5 未签、生产未运行、真实问法样本为零时，误拦率不可知，
  因此默认 WMS_SOP_ENFORCEMENT=shadow（只探测不阻断），不默认强制。
- 高置信度命中：显式触发词 + 已解析意图工具同时落在 SOP 声明范围内；
  不伪造意图分类器浮点置信度，两路确定性一致才计入影子统计。
- 偏离口径：TOOL_OUTSIDE_GRAPH 计入 would_block（强制模式会硬拒绝的类型）；
  REQUIRED_NODE_SKIPPED 只强制披露并设 auto_approval_allowed=false，不硬拒绝；
  并行/串行分组无法从单轮执行轨迹判定，显式标注 not_evaluated，不伪造结论。
- 升级决策由五条闸门和数据触发，不由架构完备性触发。
"""
from __future__ import annotations

import logging
import os
import threading
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping

from .sop_graph import load_sop_graphs

logger = logging.getLogger(__name__)
_ENFORCEMENT_ENV = "WMS_SOP_ENFORCEMENT"
_MODES = ("off", "shadow", "enforce")
_DEFAULT_MODE = "shadow"
_DISCLOSURE = (
    "SOP 影子强制：仅记录「若强制会不会被阻断」，不实际拦截、不改变编排器行为；"
    "跳过必需节点时仅披露且 auto_approval_allowed=false；"
    "任何升级为运行时强制须满足五条闸门并经业务方签字。"
)


class _ShadowStats:
    """进程内累计统计；重启清零，长期留档由外部采集系统按 7 天窗口汇总。"""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.matched = 0
        self.would_block = 0
        self.required_skipped = 0
        self.enforce_blocked = 0
        self.by_sop: Counter[str] = Counter()
        self.by_deviation: Counter[str] = Counter()
        self.started_at = datetime.now(timezone.utc).isoformat()

    def record(self, sop_id: str, *, would_block: bool, required_skipped: bool) -> None:
        with self.lock:
            self.matched += 1
            self.by_sop[sop_id] += 1
            if would_block:
                self.would_block += 1
                self.by_deviation["TOOL_OUTSIDE_GRAPH"] += 1
            if required_skipped:
                self.required_skipped += 1
                self.by_deviation["REQUIRED_NODE_SKIPPED"] += 1

    def record_enforce_blocked(self, sop_id: str) -> None:
        with self.lock:
            self.enforce_blocked += 1
            self.by_deviation["ENFORCE_BLOCKED"] += 1
            self.by_sop[sop_id] += 1

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {
                "started_at": self.started_at,
                "matched": self.matched,
                "would_block": self.would_block,
                "required_skipped": self.required_skipped,
                "enforce_blocked": self.enforce_blocked,
                "would_block_rate": round(self.would_block / self.matched, 4) if self.matched else 0.0,
                "by_sop": dict(self.by_sop),
                "by_deviation": dict(self.by_deviation),
            }


SHADOW_STATS = _ShadowStats()


def enforcement_mode() -> str:
    """读取显式开关；非法值保守回退 shadow，绝不默认 enforce。"""
    raw = os.environ.get(_ENFORCEMENT_ENV, _DEFAULT_MODE).strip().lower()
    return raw if raw in _MODES else _DEFAULT_MODE


def _high_confidence_match(graph: Mapping[str, Any], question: str, intent_tool: str | None) -> bool:
    match = graph.get("match") or {}
    triggers = [str(x).strip() for x in (match.get("explicit_triggers") or []) if str(x).strip()]
    intent_tools = {str(x).strip() for x in (match.get("intent_tools") or [])}
    if not triggers or not intent_tool:
        return False
    return any(trigger in str(question or "") for trigger in triggers) and intent_tool in intent_tools


def _graph_tool_nodes(graph: Mapping[str, Any]) -> dict[str, str]:
    return {
        str(node.get("tool") or "").strip(): str(node.get("id") or "")
        for node in (graph.get("nodes") or [])
        if str(node.get("kind") or "") == "tool" and str(node.get("tool") or "").strip()
    }


def _required_node_ids(graph: Mapping[str, Any]) -> set[str]:
    return {str(x) for x in (graph.get("required_node_ids") or [])}


def _effective_write_tools(registry: Any) -> list[str]:
    """SOP 图内绑定工具中非 side_effect_free 的工具；写操作 SOP 在 enforce 下降级 shadow。"""
    if registry is None:
        return ["<registry_unavailable>"]
    _, graphs = load_sop_graphs()
    writes: set[str] = set()
    for graph in graphs:
        for node in (graph.get("nodes") or []):
            if str(node.get("kind") or "") != "tool":
                continue
            name = str(node.get("tool") or "").strip()
            try:
                free = bool(registry.get(name).side_effect_free)
            except (KeyError, AttributeError):
                free = False
            if not free:
                writes.add(name)
    return sorted(writes)


def make_enforce_guard(registry: Any) -> Any | None:
    """仅在显式 enforce 且所有 SOP 绑定工具均为只读时返回执行前守卫；否则 None。"""
    mode = enforcement_mode()
    if mode == "off":
        logger.info("SOP 运行时强制开关: off（不探测、不阻断）")
        return None
    if mode == "shadow":
        logger.info("SOP 运行时强制开关: shadow（只探测不阻断）")
        return None
    writes = _effective_write_tools(registry)
    if writes:
        logger.warning(
            "SOP 运行时强制开关: enforce 降级为 shadow，原因=SOP 含非只读工具 %s（写操作误阻断代价过高）",
            ",".join(writes),
        )
        return None
    logger.warning(
        "SOP 运行时强制开关: enforce 已显式启用（WMS_SOP_ENFORCEMENT=enforce；"
        "仅拒绝高置信度命中 SOP 的图外工具，不拒绝跳过必需节点）"
    )
    return enforce_tool_call_guard


def enforce_tool_call_guard(
    question: str,
    tool_calls: list[dict[str, Any]],
    intent: Mapping[str, Any] | None,
    *,
    registry: Any = None,
) -> dict[str, Any] | None:
    """执行前强制守卫：仅拒绝高置信度命中 SOP 的图外工具，返回明确 deviation_type 与 sop_node。"""
    if enforcement_mode() != "enforce":
        return None
    if _effective_write_tools(registry):
        return None
    intent_tool = str((intent or {}).get("tool") or "")
    called = [
        str((call.get("function") or {}).get("name") or "")
        for call in tool_calls
        if isinstance(call, dict)
    ]
    _, graphs = load_sop_graphs()
    for graph in graphs:
        if not _high_confidence_match(graph, question, intent_tool):
            continue
        allowed = _graph_tool_nodes(graph)
        outside = [name for name in called if name and name not in allowed]
        if not outside:
            return None
        sop_id = str(graph.get("id") or "")
        from ..observability import METRICS
        METRICS.inc("sop_enforce_blocked")
        SHADOW_STATS.record_enforce_blocked(sop_id)
        return {
            "answer": (
                f"SOP 强制门禁阻断：本次高置信度命中 {sop_id}，"
                f"调用了图外工具 {', '.join(outside)}（节点：{sop_id}/outside_tool）；"
                "如需人工跳过 SOP，请走显式跳过路径并确保留痕，禁止自动放行。"
            ),
            "probe": {
                "configured_mode": "enforce",
                "effective_mode": "enforce",
                "enforcement_mode": "enforce",
                "match_basis": "explicit_trigger_and_intent_tool_agreement",
                "matched_sop": sop_id,
                "deviation_type": "TOOL_OUTSIDE_GRAPH",
                "would_block": True,
                "would_disclose": False,
                "auto_approval_allowed": False,
                "sop_node": f"{sop_id}/outside_tool",
                "outside_tools": outside,
                "missing_required_nodes": [],
                "evaluated_deviations": ["TOOL_OUTSIDE_GRAPH", "REQUIRED_NODE_SKIPPED"],
                "not_evaluated": ["PARALLEL_GROUP_VIOLATION: 执行轨迹不含并发信息"],
                "disclosure": _DISCLOSURE,
            },
        }
    return None


def probe_sop_enforcement(
    question: str,
    executed_tools: Iterable[str],
    *,
    intent_tool: str | None = None,
    registry: Any = None,
) -> dict[str, Any] | None:
    """只读影子探测：返回 sop_enforcement_probe 或 None（未命中 / off）。"""
    configured = enforcement_mode()
    if configured == "off":
        return None
    writes = _effective_write_tools(registry)
    effective = "shadow" if (configured == "enforce" and writes) else configured
    _, graphs = load_sop_graphs()
    called = [str(name) for name in executed_tools if str(name)]
    for graph in graphs:
        if not _high_confidence_match(graph, question, intent_tool):
            continue
        sop_id = str(graph.get("id") or "")
        allowed = _graph_tool_nodes(graph)
        executed_nodes = {allowed[name] for name in called if name in allowed}
        outside = [name for name in called if name not in allowed]
        required_ids = _required_node_ids(graph)
        required_tool_nodes = {
            str(node.get("id") or "")
            for node in (graph.get("nodes") or [])
            if str(node.get("id") or "") in required_ids and str(node.get("kind") or "") == "tool"
        }
        gate_nodes = sorted(required_ids - required_tool_nodes)
        missing = sorted(required_tool_nodes - executed_nodes)
        deviation = "TOOL_OUTSIDE_GRAPH" if outside else ("REQUIRED_NODE_SKIPPED" if missing else None)
        would_block = bool(outside)
        required_skipped = bool(missing)
        if effective == "shadow":
            SHADOW_STATS.record(sop_id, would_block=would_block, required_skipped=required_skipped)
            from ..observability import METRICS
            METRICS.inc("sop_shadow_matched")
            if would_block:
                METRICS.inc("sop_shadow_would_block")
            if required_skipped:
                METRICS.inc("sop_shadow_required_skipped")
        return {
            "configured_mode": configured,
            "effective_mode": effective,
            "enforcement_mode": "shadow",
            "match_basis": "explicit_trigger_and_intent_tool_agreement",
            "matched_sop": sop_id,
            "deviation_type": deviation,
            "would_block": would_block,
            "would_disclose": required_skipped,
            "auto_approval_allowed": not (would_block or required_skipped),
            "sop_node": (
                f"{sop_id}/outside_tool" if outside
                else (f"{sop_id}/{missing[0]}" if missing else None)
            ),
            "outside_tools": outside,
            "missing_required_nodes": missing,
            "evaluated_deviations": ["TOOL_OUTSIDE_GRAPH", "REQUIRED_NODE_SKIPPED(tool_nodes_only)"],
            "not_evaluated": [
                "PARALLEL_GROUP_VIOLATION: 执行轨迹不含并发信息",
                "GATE_NODES_NOT_IN_TRACE:" + ",".join(gate_nodes) if gate_nodes else "GATE_NODES_NOT_IN_TRACE:none",
            ],
            "disclosure": _DISCLOSURE,
        }
    return None


def upgrade_readiness(
    *,
    shadow_days: int = 0,
    false_block_rate: float | None = None,
    match_rules_signed_off: bool = False,
    g4_or_g5_signed: bool = False,
    human_skip_path_audited: bool = False,
) -> dict[str, Any]:
    """五条升级闸门；任一不满足即 ready=False，不伪称通过。"""
    stats = SHADOW_STATS.snapshot()
    conditions = [
        {
            "id": "U1",
            "rule": "影子强制运行 ≥2 周且真实请求命中 SOP 样本 ≥50 条",
            "met": shadow_days >= 14 and stats["matched"] >= 50,
            "observed": {"shadow_days": shadow_days, "matched_samples": stats["matched"]},
        },
        {
            "id": "U2",
            "rule": "影子误拦率 ≤5%（would_block=true 但人工复核认为本应放行）",
            "met": false_block_rate is not None and false_block_rate <= 0.05,
            "observed": {"human_reviewed_false_block_rate": false_block_rate},
        },
        {
            "id": "U3",
            "rule": "SOP 命中规则经客户业务专家签字确认",
            "met": bool(match_rules_signed_off),
            "observed": {"signed_off": bool(match_rules_signed_off)},
        },
        {
            "id": "U4",
            "rule": "G-4 或 G-5 至少一项已签（真实业务数据或真实问法样本背书）",
            "met": bool(g4_or_g5_signed),
            "observed": {"g4_or_g5_signed": bool(g4_or_g5_signed)},
        },
        {
            "id": "U5",
            "rule": "存在显式人工跳过 SOP 路径且使用记入审计",
            "met": bool(human_skip_path_audited),
            "observed": {"audited_skip_path": bool(human_skip_path_audited)},
        },
    ]
    return {
        "ready": all(item["met"] for item in conditions),
        "conditions": conditions,
        "note": "升级为运行时强制须五条全部满足；未满足时保持 shadow，禁止默认 enforce。",
    }


def shadow_report(**readiness_kwargs: Any) -> dict[str, Any]:
    """按周误拦率报告的进程内真值源；长期留档由外部采集系统汇总。"""
    return {
        "window": "process_lifetime",
        "external_aggregation_required": True,
        "configured_mode": enforcement_mode(),
        "stats": SHADOW_STATS.snapshot(),
        "upgrade_readiness": upgrade_readiness(**readiness_kwargs),
        "note": (
            "进程内聚合，重启清零；按周影子强制误拦率须由外部采集系统按 7 天窗口汇总，"
            "且误拦判定需人工复核标注，不得把 would_block 直接等同于误拦。"
        ),
    }
