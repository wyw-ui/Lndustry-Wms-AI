"""行为分布偏移监控（路径四）：单账号前提下的复合行为风险评分。

- 不是身份授权：唯一共享账号下所有请求身份相同，本模块只评估行为风险，
  不扩大/收紧权限、不阻断执行、不替代人工审批、不改 release_allowed。
- 三路信号：输入来源（复用纯函数注入检测，不写影子名单）、动作可逆性（工具 side_effect_free）、
  行为异常（进程内首次出现的工具调用 + 意图分歧）。
- 进程内聚合，重启清零；长期行为分布由外部采集系统负责。
"""
from __future__ import annotations

import threading
from collections import Counter
from typing import Any, Iterable, Mapping

from .intent_router import injection_check_reason


class _ToolFrequency:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.counts: Counter[str] = Counter()

    def observe(self, names: Iterable[str]) -> list[str]:
        cleaned = sorted({str(name).strip() for name in names if str(name).strip()})
        novel: list[str] = []
        with self.lock:
            for name in cleaned:
                if self.counts[name] == 0:
                    novel.append(name)
                self.counts[name] += 1
        return novel

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            return {"distinct_tools": len(self.counts), "total_observations": sum(self.counts.values())}


TOOL_FREQUENCY = _ToolFrequency()
_DISCLOSURE = (
    "行为风险评分仅作只读披露：组合输入来源、动作可逆性与行为异常信号；"
    "单账号共享前提下不是身份授权，不改变执行与人工审批权限。"
)


def assess_behavior_risk(
    question: str,
    tool_names: Iterable[str],
    *,
    registry: Any = None,
    intent: Mapping[str, Any] | None = None,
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

    novel = TOOL_FREQUENCY.observe(names)
    if novel:
        score += 0.20
        signals.append("NOVEL_TOOL_PATTERN:" + ",".join(novel))
    if (intent or {}).get("disagreement"):
        score += 0.15
        signals.append("INTENT_DISAGREEMENT")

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
    return {
        "risk_level": level,
        "score": score,
        "composite_authorization_score": round(1.0 - score, 4),
        "signals": signals,
        "input_source": "injection_suspected" if injection_reason else "normal",
        "action_reversibility": "write_or_uncertain" if write_tools else "read_only",
        "novel_tools": novel,
        "auto_approval_allowed": level == "low",
        "disclosure": _DISCLOSURE,
        "identity_note": "单账号共享：本评分不是身份授权，仅作行为分布偏移信号。",
    }
