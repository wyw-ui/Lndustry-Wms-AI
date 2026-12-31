"""SOP 影子强制探测（路径一中间档）与显式强制开关。

- 设计前提：G-1~G-5 未签、生产未运行、真实问法样本为零时，误拦率不可知，
  因此默认 WMS_SOP_ENFORCEMENT=shadow（只探测不阻断），不默认强制。
- 高置信度命中：显式触发词 + 已解析意图工具同时落在 SOP 声明范围内；
  不伪造意图分类器浮点置信度，两路确定性一致才计入影子统计。
- 覆盖偏差披露：输出 trigger_hit_source 与 unmatched_near_miss（意图工具落在 SOP 范围内
  但显式触发词未命中的疑似漏命中负样本），让「标准措辞偏差」可在统计中可见；
  负样本不进入 matched/would_block，也不放宽五条升级闸门。
- 偏离口径：TOOL_OUTSIDE_GRAPH 计入 would_block（强制模式会硬拒绝的类型）；
  REQUIRED_NODE_SKIPPED 只强制披露并设 auto_approval_allowed=false，不硬拒绝；
  auto_approval_allowed 在本系统中恒为 false（任何建议都必须经人工确认，该字段仅作
  机器可读的负向门禁信号，绝不表示存在自动审批许可）；
  并行/串行分组无法从单轮执行轨迹判定，显式标注 not_evaluated，不伪造结论。
- 升级决策由五条闸门和数据触发，不由架构完备性触发；即使 U1~U5 全部满足，
  切 enforce 前仍须满足渐进披露与上下文截断风险前置（EP1/EP2）：只切 enforce
  而不补渐进披露，全量工具结果会把必需节点挤出上下文，使安全增益退化为正确性风险。
"""
from __future__ import annotations

import logging
import os
import threading
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Mapping

from .behavior_drift import tool_category
from .sop_graph import load_sop_graphs

logger = logging.getLogger(__name__)
_ENFORCEMENT_ENV = "WMS_SOP_ENFORCEMENT"
_MODES = ("off", "shadow", "enforce")
_DEFAULT_MODE = "shadow"
_DISCLOSURE = (
    "SOP 影子强制：仅记录「若强制会不会被阻断」，不实际拦截、不改变编排器行为；"
    "跳过必需节点时仅披露且 auto_approval_allowed=false；"
    "auto_approval_allowed 恒为 false，任何建议均须人工确认，不得据此自动放行；"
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
        self.coverage_observations = 0
        self.near_miss = 0
        self.trigger_only = 0
        self.by_sop: Counter[str] = Counter()
        self.by_deviation: Counter[str] = Counter()
        self.by_trigger_source: Counter[str] = Counter()
        self.near_miss_by_sop: Counter[str] = Counter()
        self.near_miss_by_intent_tool: Counter[str] = Counter()
        self.near_miss_by_tool_category: Counter[str] = Counter()
        self.started_at = datetime.now(timezone.utc).isoformat()

    def record_coverage(
        self,
        *,
        source: str,
        near_miss: int,
        trigger_only: int,
        near_miss_details: Iterable[Mapping[str, Any]] = (),
    ) -> None:
        with self.lock:
            self.coverage_observations += 1
            self.by_trigger_source[source] += 1
            self.near_miss += near_miss
            self.trigger_only += trigger_only
            for item in near_miss_details:
                sop_id = str(item.get("sop_id") or "")
                intent_tool = str(item.get("intent_tool") or "")
                if sop_id:
                    self.near_miss_by_sop[sop_id] += 1
                if intent_tool:
                    self.near_miss_by_intent_tool[intent_tool] += 1
                self.near_miss_by_tool_category[tool_category(intent_tool)] += 1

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
                "coverage_observations": self.coverage_observations,
                "near_miss": self.near_miss,
                "trigger_only": self.trigger_only,
                "by_trigger_source": dict(self.by_trigger_source),
                "near_miss_by_sop": dict(self.near_miss_by_sop),
                "near_miss_by_intent_tool": dict(self.near_miss_by_intent_tool),
                "near_miss_by_tool_category": dict(self.near_miss_by_tool_category),
            }


SHADOW_STATS = _ShadowStats()


def enforcement_mode() -> str:
    """读取显式开关；非法值保守回退 shadow，绝不默认 enforce。"""
    raw = os.environ.get(_ENFORCEMENT_ENV, _DEFAULT_MODE).strip().lower()
    return raw if raw in _MODES else _DEFAULT_MODE


def classify_match(
    graph: Mapping[str, Any], question: str, intent_tool: str | None
) -> tuple[bool, bool]:
    """返回 (显式触发词命中, 意图工具落在 SOP 声明范围内)；两路均不伪造置信度。"""
    match = graph.get("match") or {}
    triggers = [str(x).strip() for x in (match.get("explicit_triggers") or []) if str(x).strip()]
    intent_tools = {str(x).strip() for x in (match.get("intent_tools") or [])}
    text = str(question or "")
    trigger_hit = any(trigger in text for trigger in triggers)
    intent_hit = bool(intent_tool) and str(intent_tool).strip() in intent_tools
    return trigger_hit, intent_hit


def _high_confidence_match(graph: Mapping[str, Any], question: str, intent_tool: str | None) -> bool:
    trigger_hit, intent_hit = classify_match(graph, question, intent_tool)
    return trigger_hit and intent_hit


def probe_match_coverage(
    question: str,
    intent_tool: str | None,
    *,
    record: bool = True,
    graphs: Any = None,
) -> dict[str, Any]:
    """披露命中覆盖偏差：trigger_hit_source 与 unmatched_near_miss 负样本。

    - unmatched_near_miss：意图工具落在 SOP 范围内但显式触发词未命中（疑似措辞漏命中）。
    - trigger_only_sops：显式触发词命中但意图工具不在该 SOP 范围内（宽触发词信号）。
    - 仅统计与披露，不改变影子强制的 would_block 与五条升级闸门。
    """
    configured = enforcement_mode()
    if graphs is None:
        _, graphs = load_sop_graphs()
    near_misses: list[dict[str, Any]] = []
    trigger_only: list[dict[str, Any]] = []
    matched_sop: str | None = None
    any_trigger = False
    any_intent_scope = False
    for graph in graphs:
        sop_id = str(graph.get("id") or "")
        triggers = [
            str(x).strip()
            for x in ((graph.get("match") or {}).get("explicit_triggers") or [])
            if str(x).strip()
        ]
        trigger_hit, intent_hit = classify_match(graph, question, intent_tool)
        any_trigger = any_trigger or trigger_hit
        any_intent_scope = any_intent_scope or intent_hit
        if trigger_hit and intent_hit:
            matched_sop = sop_id
        elif intent_hit and not trigger_hit:
            near_misses.append({
                "sop_id": sop_id,
                "reason": "TRIGGER_NOT_HIT",
                "intent_tool": str(intent_tool or ""),
                "explicit_trigger_count": len(triggers),
            })
        elif trigger_hit and not intent_hit:
            trigger_only.append({
                "sop_id": sop_id,
                "reason": "INTENT_TOOL_NOT_IN_SOP",
                "matched_triggers": [t for t in triggers if t in str(question or "")],
                "intent_tool": str(intent_tool or ""),
            })
    if matched_sop is not None:
        source = "explicit_keyword_and_intent_tool"
    elif any_trigger:
        source = "explicit_keyword_only"
    elif any_intent_scope:
        source = "intent_tool_match_only"
    else:
        source = "none"
    if record and configured != "off":
        SHADOW_STATS.record_coverage(
            source=source,
            near_miss=len(near_misses),
            trigger_only=len(trigger_only),
            near_miss_details=near_misses,
        )
        from ..observability import METRICS
        if near_misses:
            METRICS.inc("sop_shadow_near_miss")
        if trigger_only:
            METRICS.inc("sop_shadow_trigger_only")
    return {
        "configured_mode": configured,
        "trigger_hit_source": source,
        "matched_sop": matched_sop,
        "unmatched_near_miss": near_misses,
        "trigger_only_sops": trigger_only,
        "disclosure": (
            "覆盖偏差只读披露：负样本不进入 matched/would_block，也不放宽五条升级闸门；"
            "off 模式不统计覆盖偏差。"
        ),
    }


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
    coverage = probe_match_coverage(question, intent_tool, record=False, graphs=graphs)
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
                "trigger_hit_source": coverage["trigger_hit_source"],
                "unmatched_near_miss": coverage["unmatched_near_miss"],
                "matched_sop": sop_id,
                "deviation_type": "TOOL_OUTSIDE_GRAPH",
                "would_block": True,
                "would_disclose": False,
                "auto_approval_allowed": False,
                "human_approval_required": True,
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
    record: bool = True,
) -> dict[str, Any] | None:
    """只读影子探测：返回 sop_enforcement_probe 或 None（未命中 / off）。

    record=False 专供合成演练/回放使用：绝不写入 SHADOW_STATS 与 METRICS，
    防止合成样本污染 U1 影子运行天数与 ≥50 条真实命中样本口径。
    """
    configured = enforcement_mode()
    if configured == "off":
        return None
    writes = _effective_write_tools(registry)
    effective = "shadow" if (configured == "enforce" and writes) else configured
    _, graphs = load_sop_graphs()
    coverage = probe_match_coverage(question, intent_tool, record=False, graphs=graphs)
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
        if effective == "shadow" and record:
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
            # 必须与 effective_mode 一致：显式 enforce 且注册表无写工具时
            # effective=enforce，写死 shadow 会输出自相矛盾的机器可读状态。
            "enforcement_mode": effective,
            "match_basis": "explicit_trigger_and_intent_tool_agreement",
            "trigger_hit_source": coverage["trigger_hit_source"],
            "unmatched_near_miss": coverage["unmatched_near_miss"],
            "matched_sop": sop_id,
            "deviation_type": deviation,
            "would_block": would_block,
            "would_disclose": required_skipped,
            "auto_approval_allowed": False,
            "human_approval_required": True,
            "recorded_to_shadow_stats": bool(effective == "shadow" and record),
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
    progressive_disclosure_enforced: bool = False,
    context_truncation_risk_disclosed: bool = False,
) -> dict[str, Any]:
    """五条升级闸门 + 渐进披露前置；任一不满足即 ready=False，不伪称通过。"""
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
    enforce_prerequisites = [
        {
            "id": "EP1",
            "rule": "图引导执行已启用渐进披露（主 Agent 仅消费可达子图与节点摘要，非全量工具结果）",
            "met": bool(progressive_disclosure_enforced),
            "observed": {
                "schema_ready_in_code": True,
                "orchestrator_integrated": bool(progressive_disclosure_enforced),
            },
        },
        {
            "id": "EP2",
            "rule": "上下文膨胀导致必需节点被截断的风险已由现场评审并披露",
            "met": bool(context_truncation_risk_disclosed),
            "observed": {"context_truncation_risk_disclosed": bool(context_truncation_risk_disclosed)},
        },
    ]
    return {
        "ready": all(item["met"] for item in conditions)
                 and all(item["met"] for item in enforce_prerequisites),
        "conditions": conditions,
        "enforce_prerequisites": enforce_prerequisites,
        "note": (
            "升级为运行时强制须五条影子闸门全部满足，且 EP1/EP2 渐进披露前置全部满足；"
            "未满足时保持 shadow，禁止默认 enforce，禁止只切 enforce 而不补渐进披露。"
        ),
    }


def _parse_utc_timestamp(raw: Any) -> datetime | None:
    """严格解析 UTC ISO 时间戳；naive 或非法格式一律返回 None（fail-closed）。"""
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        parsed = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def validate_external_window_summary(
    external_summary: Mapping[str, Any],
    *,
    current_stats: Mapping[str, Any] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """校验外部 7 天窗口汇总与进程内统计的重启断层；只读，不点亮任何升级/决策门禁。

    进程内 _ShadowStats 重启清零，不能冒充 7 天窗口；外部汇总必须满足：
    1) 显式标注来源与 UTC 起止时间，窗口 >= 7 天；
    2) 覆盖当前进程启动时刻（否则存在未汇总的进程段）；
    3) 汇总 matched >= 当前进程内 matched（否则判重启断层或汇总过期）；
    4) 误拦率必须来自人工复核标注，不得直接把 would_block_rate 当作误拦率。
    """
    reasons: list[str] = []
    status = "rejected"
    reference_now = now or datetime.now(timezone.utc)
    if reference_now.tzinfo is None:
        reference_now = reference_now.replace(tzinfo=timezone.utc)
    started = _parse_utc_timestamp(external_summary.get("started_at"))
    ended = _parse_utc_timestamp(external_summary.get("ended_at"))
    if started is None or ended is None:
        reasons.append("INVALID_OR_MISSING_UTC_WINDOW")
    elif ended <= started:
        reasons.append("INVERTED_WINDOW")
    elif ended - started < timedelta(days=7):
        reasons.append("INSUFFICIENT_7D_WINDOW")
    elif ended > reference_now + timedelta(minutes=5):
        reasons.append("FUTURE_WINDOW_END")
    if external_summary.get("source") != "external_7d_aggregation":
        reasons.append("NOT_EXTERNAL_7D_AGGREGATION")
    ext_matched = external_summary.get("matched")
    if not isinstance(ext_matched, int) or isinstance(ext_matched, bool) or ext_matched < 0:
        reasons.append("INVALID_EXTERNAL_MATCHED_COUNT")
    if "human_reviewed_false_block_rate" not in external_summary:
        reasons.append("FALSE_BLOCK_RATE_REQUIRES_HUMAN_REVIEW")
    discontinuity = False
    if current_stats is not None:
        proc_started = _parse_utc_timestamp(current_stats.get("started_at"))
        proc_matched = current_stats.get("matched")
        if isinstance(ext_matched, int) and isinstance(proc_matched, int):
            if ext_matched < proc_matched:
                discontinuity = True
                reasons.append("PROCESS_RESTART_DISCONTINUITY_OR_STALE_SUMMARY")
        if started is not None and ended is not None and proc_started is not None:
            if not (started <= proc_started <= ended):
                discontinuity = True
                reasons.append("PROCESS_START_OUTSIDE_EXTERNAL_WINDOW")
    if not reasons:
        status = "validated"
    return {
        "window_validation_status": status,
        "reasons": reasons,
        "restart_discontinuity_detected": discontinuity,
        "external_7d_window_required": True,
        "external_review_required": True,
        "decision_usable": False,
        "upgrade_ready": False,
        "release_allowed": False,
        "note": (
            "进程内 _ShadowStats 重启清零，长期统计须由外部采集系统按 7 天 UTC 窗口汇总；"
            "本校验仅拒绝断层/过期/误拦率口径错误的汇总，不替代人工复核与 U1~U5 签字。"
        ),
    }


def shadow_report(**readiness_kwargs: Any) -> dict[str, Any]:
    """按周误拦率报告的进程内真值源；长期留档由外部采集系统汇总。"""
    stats = SHADOW_STATS.snapshot()
    matched = stats["matched"]
    near_miss = stats["near_miss"]
    intent_scope_total = matched + near_miss
    ratio = round(near_miss / matched, 4) if matched else None
    share = round(near_miss / intent_scope_total, 4) if intent_scope_total else 0.0
    if intent_scope_total < 50:
        bias_level = "INSUFFICIENT_SAMPLES"
    elif (ratio is not None and ratio > 1.0) or share > 0.5:
        bias_level = "HIGH"
    elif (ratio is not None and ratio > 0.2) or share > 0.2:
        bias_level = "MODERATE"
    else:
        bias_level = "LOW"
    by_sop = stats["near_miss_by_sop"]
    by_tool = stats["near_miss_by_intent_tool"]
    by_category = stats["near_miss_by_tool_category"]
    category_total = sum(by_category.values())
    query_like_share = (
        round(by_category.get("query", 0) / category_total, 4) if category_total else None
    )
    quality_breakdown = {
        "by_sop": by_sop,
        "by_intent_tool": by_tool,
        "by_tool_category": by_category,
        "query_like_share": query_like_share,
        "quality_note": (
            "potential_hit_increment_upper_bound 是「若放宽触发词」的潜在命中数量上限，"
            "不是质量上限：query_like_share 所示的查询类 near_miss 可能只是提及工具名的查询请求，"
            "而非应强制走图的执行意图；放宽触发词前须人工复核质量构成，不得据数量上限自动放宽。"
        ),
    }
    proc_started = _parse_utc_timestamp(stats["started_at"])
    uptime_seconds = (
        round(max(0.0, (datetime.now(timezone.utc) - proc_started).total_seconds()), 2)
        if proc_started is not None else None
    )
    return {
        "window": "process_lifetime",
        "external_aggregation_required": True,
        "restart_discontinuity": {
            "process_started_at": stats["started_at"],
            "process_uptime_seconds": uptime_seconds,
            "process_lifetime_reset_on_restart": True,
            "external_window_span_days": 7,
            "external_window_validation_function": "validate_external_window_summary",
            "rejection_rules": [
                "INVALID_OR_MISSING_UTC_WINDOW",
                "INSUFFICIENT_7D_WINDOW",
                "PROCESS_RESTART_DISCONTINUITY_OR_STALE_SUMMARY",
                "PROCESS_START_OUTSIDE_EXTERNAL_WINDOW",
                "FALSE_BLOCK_RATE_REQUIRES_HUMAN_REVIEW",
            ],
            "note": (
                "进程内统计重启清零，不得把 process_lifetime 的 matched 直接等同 7 天窗口样本；"
                "外部汇总须经 validate_external_window_summary 校验且误拦率由人工复核标注，"
                "否则重启断层会被误读为连续影子运行并破坏 U1 样本口径。"
            ),
        },
        "configured_mode": enforcement_mode(),
        "stats": stats,
        "match_coverage": {
            "coverage_observations": stats["coverage_observations"],
            "near_miss": near_miss,
            "trigger_only": stats["trigger_only"],
            "by_trigger_source": stats["by_trigger_source"],
            "near_miss_to_matched_ratio": ratio,
            "near_miss_share_of_intent_matches": share,
            "coverage_bias_estimate": {
                "level": bias_level,
                "near_miss_to_matched_ratio": ratio,
                "near_miss_share_of_intent_matches": share,
                "potential_hit_increment_upper_bound": near_miss,
                "sample_sufficiency_threshold": 50,
                "near_miss_quality_breakdown": quality_breakdown,
                "note": (
                    "覆盖偏差量化仅用于升级决策的样本偏差披露：potential_hit_increment_upper_bound "
                    "是「若放宽触发词」的潜在命中数量上限，不是质量上限也不是可自动放宽的规则；"
                    "质量构成见 near_miss_quality_breakdown；matched=0 时比率返回 None，不伪称 0 偏差。"
                ),
            },
            "note": (
                "覆盖偏差由 /chat 与 /chat/stream 的 sop_match_coverage 累计；"
                "near_miss 是意图工具落在 SOP 范围内但显式触发词未命中的疑似漏命中负样本，"
                "不进入 matched/would_block，也不放宽五条升级闸门。"
            ),
        },
        "roadmap_dependencies": {
            "path1_graph_execution": {
                "status": "deferred_until_shadow_data",
                "prerequisite": "U1~U5 全部满足，且人工复核影子误拦率 ≤5%",
                "required_parallel_work": [
                    "渐进披露：主 Agent 上下文仅增长子 Agent 结构化摘要，防止强制图路径变长导致必需节点被截断",
                    "子 Agent 并行与持久会话：每个子 Agent 结论须携带会话指纹以与单账号共享审计流归因",
                    "显式人工跳过 SOP 路径且使用记入审计（U5，单账号下唯一人工兜底）",
                ],
            },
            "path3_online_calibration": {
                "status": "evaluation_only",
                "trigger": "不是 8 周后自动启动，而是由参数级统计功效门槛通过触发",
                "prerequisite": "每个拟学习参数定义独立统计功效门槛，通过后才允许进入生产决策",
                "not_reusable": (
                    "decision_usable 的 sample_size>=30 仅针对回放报告 schema，"
                    "不可复用于 σ_d/σ_LT、波次权重或库位评分系数的学习"
                ),
            },
        },
        "upgrade_readiness": upgrade_readiness(**readiness_kwargs),
        "note": (
            "进程内聚合，重启清零；按周影子强制误拦率须由外部采集系统按 7 天窗口汇总，"
            "且误拦判定需人工复核标注，不得把 would_block 直接等同于误拦。"
        ),
    }
