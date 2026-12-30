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

from .behavior_drift import DRIFT_MONITOR
from .intent_router import injection_check_reason

DEFAULT_NOVELTY_WINDOW_SECONDS = 900
_MAX_SESSION_HISTORY = 512
_DISCLOSURE = (
    "行为风险评分仅作只读披露：组合输入来源、动作可逆性、时间窗口/会话级新工具与分布偏移检验；"
    "冷启动期（分布基线样本不足）新工具信号标记 COLD_START_NOVEL_UNRELIABLE 且不计分，"
    "避免重启后 900s 内所有工具均被视作新工具而污染评分；"
    "单账号共享前提下不是身份授权，不改变执行与人工审批权限。"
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
        self.started_at = time.monotonic()

    def reset(self) -> None:
        with self.lock:
            self.counts.clear()
            self.last_seen.clear()
            self.session_seen.clear()
            self.total_observations = 0
            self.started_at = time.monotonic()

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
    return {
        "risk_level": level,
        "score": score,
        "composite_authorization_score": round(1.0 - score, 4),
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
        "monitor_state": drift_state,
        "auto_approval_allowed": level == "low",
        "disclosure": _DISCLOSURE,
        "identity_note": "单账号共享：本评分不是身份授权，仅作行为分布偏移信号。",
    }
