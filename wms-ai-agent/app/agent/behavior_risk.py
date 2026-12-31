"""行为分布偏移监控（路径四）：单账号前提下的复合行为风险评分。

- 不是身份授权：唯一共享账号下所有请求身份相同，本模块只评估行为风险，
  不扩大/收紧权限、不阻断执行、不替代人工审批、不改 release_allowed。
- 四路信号：输入来源（复用纯函数注入检测，不写影子名单）、动作可逆性（工具 side_effect_free）、
  时间窗口/会话级 novel（不再用进程生命周期首次出现）、滑动窗口分布偏移（Pearson 卡方检验）。
- TOOL_FREQUENCY 的长期计数只用于披露与趋势，不直接驱动 novel 评分；
  显式披露 baseline_phase / process_age_seconds / total_observations，避免冷启动期评分不可解释。
- 进程内聚合，重启清零；长期行为分布由外部采集系统负责。
"""
from __future__ import annotations

import threading
import time
from collections import Counter
from typing import Any, Iterable, Mapping

from .behavior_drift import DRIFT_MONITOR, unclassified_tools
from .behavior_trajectory import TRAJECTORY_MONITOR
from .intent_router import injection_check_reason

DEFAULT_NOVELTY_WINDOW_SECONDS = 900
_MAX_SESSION_HISTORY = 512
_DISCLOSURE = (
    "行为风险评分仅作只读披露：组合输入来源、动作可逆性、时间窗口/会话级新工具与分布偏移检验；"
    "冷启动期（分布基线样本不足）新工具信号标记 COLD_START_NOVEL_UNRELIABLE 且不计分，"
    "novel 维度在该期完全失效，用早期样本估计新工具风险会系统性低估；"
    "未登记类别真源的工具被排除出卡方零假设，NO_SHIFT 不代表新工具引入已被检出；"
    "单账号共享前提下不是身份授权，不改变执行与人工审批权限；"
    "另设轨迹级只读披露层（trajectory_risk），观察已知工具调用序列从 query 向 advisory/execution 滑移，"
    "冷启动期停用且未登记工具排除出比例计算，不参与复合评分；"
    "auto_approval_allowed 恒为 false，低风险评分不构成自动审批许可，任何建议仍须人工确认。"
)


class _ToolFrequency:
    """长期计数 + 时间窗口/会话 novelty；长期计数不直接驱动 novel 评分。"""

    def __init__(self, novelty_window_seconds: int = DEFAULT_NOVELTY_WINDOW_SECONDS) -> None:
        self.lock = threading.Lock()
        self.counts: Counter[str] = Counter()
        self.last_seen: dict[str, float] = {}
        self.session_seen: dict[str, set[str]] = {}
        self.novelty_window_seconds = novelty_window_seconds
        self.total_observations = 0
        self.risk_assessments = 0
        self.cold_start_assessments = 0
        self.novel_suppressed_assessments = 0
        self.novel_evaluated_assessments = 0
        self.started_at = time.monotonic()

    def reset(self) -> None:
        with self.lock:
            self.counts.clear()
            self.last_seen.clear()
            self.session_seen.clear()
            self.total_observations = 0
            self.risk_assessments = 0
            self.cold_start_assessments = 0
            self.novel_suppressed_assessments = 0
            self.novel_evaluated_assessments = 0
            self.started_at = time.monotonic()

    def record_novel_coverage(self, *, cold_start: bool, novel: bool) -> None:
        """量化 novel 维度覆盖度：冷启动期该维度完全失效，仅披露不改评分。"""
        with self.lock:
            self.risk_assessments += 1
            if cold_start:
                self.cold_start_assessments += 1
                if novel:
                    self.novel_suppressed_assessments += 1
                    from ..observability import METRICS
                    METRICS.inc("behavior_cold_start_novel_suppressed")
            elif novel:
                self.novel_evaluated_assessments += 1

    def observe(
        self,
        names: Iterable[str],
        *,
        now: float | None = None,
        session_id: str | None = None,
        window_seconds: int | None = None,
    ) -> list[str]:
        current = time.time() if now is None else now
        window = self.novelty_window_seconds if window_seconds is None else window_seconds
        cleaned = sorted({str(name).strip() for name in names if str(name).strip()})
        novel: list[str] = []
        with self.lock:
            sid = str(session_id).strip() if session_id else ""
            if sid and sid not in self.session_seen:
                if len(self.session_seen) >= _MAX_SESSION_HISTORY:
                    self.session_seen.pop(next(iter(self.session_seen)))
                self.session_seen[sid] = set()
            seen_in_session = self.session_seen.get(sid, set()) if sid else set()
            for name in cleaned:
                seen_in_window = (
                    name in self.last_seen and 0 <= current - self.last_seen[name] <= window
                )
                seen_in_session_flag = bool(sid) and name in seen_in_session
                if not seen_in_window and not seen_in_session_flag:
                    novel.append(name)
                self.counts[name] += 1
                self.total_observations += 1
                self.last_seen[name] = current
                if sid:
                    seen_in_session.add(name)
        return novel

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {
                "distinct_tools": len(self.counts),
                "total_observations": self.total_observations,
                "process_age_seconds": round(max(0.0, time.monotonic() - self.started_at), 3),
                "novelty_window_seconds": self.novelty_window_seconds,
                "tracked_sessions": len(self.session_seen),
                "risk_assessments": self.risk_assessments,
                "cold_start_assessments": self.cold_start_assessments,
                "novel_suppressed_assessments": self.novel_suppressed_assessments,
                "novel_evaluated_assessments": self.novel_evaluated_assessments,
                "novel_dimension_active_ratio": (
                    round(
                        (self.risk_assessments - self.cold_start_assessments)
                        / self.risk_assessments,
                        4,
                    )
                    if self.risk_assessments
                    else 0.0
                ),
            }


TOOL_FREQUENCY = _ToolFrequency()


def assess_behavior_risk(
    question: str,
    tool_names: Iterable[str],
    *,
    registry: Any = None,
    intent: Mapping[str, Any] | None = None,
    session_id: str | None = None,
    now: float | None = None,
    novelty_window_seconds: int | None = None,
    sop_scope_hit: bool = False,
    trigger_hit: bool = False,
    trajectory_window_seconds: int | None = None,
) -> dict[str, Any]:
    """计算复合行为风险评分；任何异常只披露与计数，绝不自动放行或阻断。"""
    names = [str(name) for name in tool_names if str(name)]
    signals: list[str] = []
    score = 0.0

    injection_reason = injection_check_reason(question)
    if injection_reason:
        score += 0.70
        signals.append(f"INPUT_SOURCE_SUSPECT:{injection_reason}")

    write_tools: list[str] = []
    for name in names:
        try:
            free = bool(registry.get(name).side_effect_free)
        except (KeyError, AttributeError):
            free = False
        if not free:
            write_tools.append(name)
    if write_tools:
        score += 0.35
        signals.append("ACTION_IRREVERSIBLE_OR_UNCERTAIN:" + ",".join(sorted(set(write_tools))))

    window = (
        TOOL_FREQUENCY.novelty_window_seconds
        if novelty_window_seconds is None
        else novelty_window_seconds
    )
    novel = TOOL_FREQUENCY.observe(
        names, now=now, session_id=session_id, window_seconds=window
    )
    drift = DRIFT_MONITOR.observe(names, now=now)
    cold_start = drift["baseline_phase"] == "cold_start"
    TOOL_FREQUENCY.record_novel_coverage(cold_start=cold_start, novel=bool(novel))
    novel_score_contribution = 0.0 if (cold_start or not novel) else 0.20
    if novel and cold_start:
        signals.append("COLD_START_NOVEL_UNRELIABLE:" + ",".join(novel))
    elif novel:
        score += 0.20
        signals.append("NOVEL_TOOL_PATTERN:" + ",".join(novel))
    if (intent or {}).get("disagreement"):
        score += 0.15
        signals.append("INTENT_DISAGREEMENT")

    if drift["significant"]:
        score += 0.25
        signals.append(
            f"DISTRIBUTION_SHIFT:chi2={drift['chi2_statistic']}>{drift['chi2_critical']}"
        )

    # 轨迹级风险披露（只读层）：不参与复合评分、不改变编排器行为，
    # 仅补充「调用序列从 query 滑向 advisory/execution」与 SOP 范围未触发连续模式。
    trajectory = TRAJECTORY_MONITOR.observe(
        names,
        now=time.time() if now is None else now,
        registry=registry,
        session_id=session_id,
        sop_scope_hit=sop_scope_hit,
        trigger_hit=trigger_hit,
        intent_disagreement=bool((intent or {}).get("disagreement")),
        window_seconds=trajectory_window_seconds,
    )

    score = min(1.0, round(score, 4))
    if score >= 0.7:
        level = "high"
    elif score >= 0.2:
        level = "elevated"
    else:
        level = "low"
    if level != "low":
        from ..observability import METRICS
        METRICS.inc("behavior_risk_elevated")
    freq = TOOL_FREQUENCY.snapshot()
    drift_state = DRIFT_MONITOR.snapshot()
    novelty_scope = f"rolling_{window}s" + ("+session" if session_id else "")
    try:
        registry_unclassified = unclassified_tools(registry.names())  # type: ignore[attr-defined]
    except (AttributeError, TypeError):
        registry_unclassified = []
    blind_spots = list(drift["blind_spots"])
    if cold_start:
        blind_spots.append("COLD_START_NOVEL_DIMENSION_DISABLED")
    dimension_coverage = {
        "novel_dimension": "disabled_cold_start" if cold_start else "active",
        "distribution_chi2_dimension": "disabled_cold_start" if cold_start else "active",
        "unclassified_excluded_from_chi2": bool(drift["unclassified_tools_in_request"]),
        "classified_call_coverage": drift["classified_call_coverage"],
        "cold_start_assessments": freq["cold_start_assessments"],
        "novel_suppressed_assessments": freq["novel_suppressed_assessments"],
        "novel_evaluated_assessments": freq["novel_evaluated_assessments"],
        "novel_dimension_active_ratio": freq["novel_dimension_active_ratio"],
        "registry_unclassified_tools": registry_unclassified,
        "early_sample_risk_note": (
            "冷启动期 novel 维度完全失效（所有新工具信号均不计分），"
            "若用早期样本估计「新工具导致的风险」会系统性低估；"
            "该期评分仅由输入来源与动作可逆性等维度驱动。"
            if cold_start
            else "稳定期 novel 维度已启用；未分类工具仍被排除出卡方零假设，见 blind_spots。"
        ),
        "blind_spots": blind_spots,
    }
    return {
        "risk_level": level,
        "score": score,
        # 命名避免「授权分数」误导：单账号下该值只是风险评分的补数，不构成任何授权。
        "composite_risk_inverse": round(1.0 - score, 4),
        "signals": signals,
        "input_source": "injection_suspected" if injection_reason else "normal",
        "action_reversibility": "write_or_uncertain" if write_tools else "read_only",
        "novel_tools": novel,
        "novelty_scope": novelty_scope,
        "novel_score_contribution": novel_score_contribution,
        "novel_suppressed_by_cold_start": bool(novel and cold_start),
        "baseline_phase": drift["baseline_phase"],
        "baseline_cold_start": drift["baseline_phase"] == "cold_start",
        "process_age_seconds": freq["process_age_seconds"],
        "total_observations": freq["total_observations"],
        "distribution_drift": drift,
        "trajectory_risk": trajectory,
        "monitor_state": drift_state,
        "dimension_coverage": dimension_coverage,
        "monitoring_blind_spots": blind_spots,
        # 恒为 false：低风险评分只是只读信号，绝不表示可跳过人工审批。
        "auto_approval_allowed": False,
        "human_approval_required": True,
        "disclosure": _DISCLOSURE,
        "identity_note": "单账号共享：本评分不是身份授权，仅作行为分布偏移信号。",
    }
