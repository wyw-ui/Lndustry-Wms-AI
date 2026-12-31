"""轨迹级行为风险披露层（只读，不改变编排器行为，不参与复合评分）。

- 解决「单次调用类别分布」无法捕获的问题：已知工具的调用序列是否正从
  query（查询）模式滑向 advisory（建议/仿真）乃至 execution（执行）模式。
- 严格 fail-closed：工具角色采用显式白名单声明；未登记工具一律 unclassified，
  排除出比例计算并披露，绝不猜测归入 query 或 advisory。
- 冷启动抑制：窗口内有效观测不足 min_window_observations 时维度停用，
  不输出趋势信号，避免早期样本给出误导性轨迹结论。
- 与单账号前提一致：只输出只读披露与 blind_spots，不扩大/收紧权限，
  included_in_composite_score 恒为 False，auto_approval_allowed 恒为 False。
"""
from __future__ import annotations

import threading
from collections import Counter
from typing import Any, Iterable, Mapping

QUERY_ROLE = "query"
ADVISORY_ROLE = "advisory"
EXECUTION_ROLE = "execution"
UNCLASSIFIED_ROLE = "unclassified"

# 显式角色真源：新增工具未登记时自动落入 unclassified 并披露，禁止默认归类。
QUERY_TOOLS = frozenset({
    "query_inventory",
    "inventory_summary",
    "stock_movements",
    "list_records",
    "opcua_device_status",
    "opcua_browse_nodes",
    "check_blind_input",
    "check_recheck",
    "trace_reconcile",
    "rollback_checklist",
})

ADVISORY_TOOLS = frozenset({
    "forecast_demand",
    "calibrate_forecast_interval",
    "predict_stockout",
    "suggest_replenishment",
    "suggest_transfer",
    "forecast_labor",
    "detect_anomalies",
    "predict_fulfillment_risk",
    "predict_maintenance",
    "suggest_pick_path",
    "suggest_waves",
    "optimize_wave_assignment",
    "suggest_locations",
    "suggest_reslot",
    "run_simulation",
    "plan_mapf",
    "solve_jobasrp",
    "wms_recommend_putaway",
    "wms_recommend_pick",
})

# 当前工具注册表不提供直接写库/审批执行工具；执行动作走「建议 + 人工审批」外部链路。
EXECUTION_TOOLS = frozenset()

DEFAULT_TRAJECTORY_WINDOW_SECONDS = 900
DEFAULT_MIN_WINDOW_OBSERVATIONS = 6
DEFAULT_TREND_DELTA_THRESHOLD = 0.25
DEFAULT_SOP_STREAK_THRESHOLD = 3
_MAX_WINDOW_RECORDS = 512


def classify_tool_role(name: str, registry: Any = None) -> str:
    """按显式白名单判定工具轨迹角色；未登记或副作用不确定的工具一律 unclassified。"""
    tool = str(name or "").strip()
    if not tool:
        return UNCLASSIFIED_ROLE
    if tool in EXECUTION_TOOLS:
        return EXECUTION_ROLE
    if tool in QUERY_TOOLS:
        return QUERY_ROLE
    if tool in ADVISORY_TOOLS:
        return ADVISORY_ROLE
    # 任何未声明角色或 side_effect_free 非真值的工具都不被乐观归为只读查询。
    try:
        definition = registry.get(tool)
        if not bool(definition.side_effect_free):
            return EXECUTION_ROLE
    except (KeyError, AttributeError, TypeError):
        pass
    return UNCLASSIFIED_ROLE


class TrajectoryMonitor:
    """滑动窗口轨迹观察器；只做只读披露，不阻断、不评分、不写状态机。"""

    def __init__(
        self,
        *,
        window_seconds: int = DEFAULT_TRAJECTORY_WINDOW_SECONDS,
        min_window_observations: int = DEFAULT_MIN_WINDOW_OBSERVATIONS,
        trend_delta_threshold: float = DEFAULT_TREND_DELTA_THRESHOLD,
        sop_streak_threshold: int = DEFAULT_SOP_STREAK_THRESHOLD,
    ) -> None:
        self.lock = threading.Lock()
        self.window_seconds = max(1, int(window_seconds))
        self.min_window_observations = max(2, int(min_window_observations))
        self.trend_delta_threshold = float(trend_delta_threshold)
        self.sop_streak_threshold = max(2, int(sop_streak_threshold))
        self.records: list[dict[str, Any]] = []
        self.future_timestamp_ignored = 0
        self.assessments = 0
        self.active_assessments = 0

    def reset(self) -> None:
        with self.lock:
            self.records.clear()
            self.future_timestamp_ignored = 0
            self.assessments = 0
            self.active_assessments = 0

    def observe(
        self,
        names: Iterable[str],
        *,
        now: float,
        registry: Any = None,
        session_id: str | None = None,
        sop_scope_hit: bool = False,
        trigger_hit: bool = False,
        intent_disagreement: bool = False,
        window_seconds: int | None = None,
    ) -> dict[str, Any]:
        """记录一次请求的工具调用序列，并输出当前窗口的轨迹披露。"""
        # 显式调用级粒度：同一请求内多次 advisory 调用必须计多次，不按角色去重。
        role_calls = [classify_tool_role(name, registry) for name in names]
        sid = str(session_id).strip() if session_id else ""
        window = self.window_seconds if window_seconds is None else max(1, int(window_seconds))
        record = {
            "ts": float(now),
            "roles": tuple(role_calls),
            "session_id": sid,
            "sop_scope_hit": bool(sop_scope_hit),
            "trigger_hit": bool(trigger_hit),
            "intent_disagreement": bool(intent_disagreement),
        }
        with self.lock:
            # 未来时间戳 = 已有记录时间晚于当前观测时刻，按早期样本纪律计数并丢弃越界记录。
            if any(item["ts"] > float(now) for item in self.records):
                self.future_timestamp_ignored += 1
            self.records.append(record)
            self.records = [
                item for item in self.records
                if 0.0 <= float(now) - item["ts"] <= window
            ]
            if len(self.records) > _MAX_WINDOW_RECORDS:
                self.records = self.records[-_MAX_WINDOW_RECORDS:]
            self.assessments += 1

            counts: Counter[str] = Counter()
            for item in self.records:
                counts.update(item["roles"])
            classified = counts[QUERY_ROLE] + counts[ADVISORY_ROLE] + counts[EXECUTION_ROLE]
            active = len(self.records) >= self.min_window_observations and classified > 0
            if active:
                self.active_assessments += 1

            def _ratio(items: list[dict[str, Any]]) -> float | None:
                q = sum(i["roles"].count(QUERY_ROLE) for i in items)
                a = sum(i["roles"].count(ADVISORY_ROLE) for i in items)
                return (a / (a + q)) if (a + q) > 0 else None

            advisory_ratio = _ratio(self.records)
            ordered = sorted(self.records, key=lambda item: item["ts"])
            ratio_delta = None
            if ordered:
                mid = ordered[len(ordered) // 2]["ts"]
                older = [i for i in ordered if i["ts"] < mid]
                newer = [i for i in ordered if i["ts"] >= mid]
                older_ratio, newer_ratio = _ratio(older), _ratio(newer)
                if active and older_ratio is not None and newer_ratio is not None:
                    ratio_delta = round(newer_ratio - older_ratio, 4)
            if ratio_delta is None:
                trend = "insufficient_data"
            elif ratio_delta >= self.trend_delta_threshold:
                trend = "rising_advisory"
            elif ratio_delta <= -self.trend_delta_threshold:
                trend = "falling_advisory"
            else:
                trend = "stable"

            session_items = [i for i in ordered if not sid or i["session_id"] == sid]
            streak = 0
            max_streak = 0
            for item in session_items:
                if item["sop_scope_hit"] and not item["trigger_hit"]:
                    streak += 1
                    max_streak = max(max_streak, streak)
                else:
                    streak = 0

            signals: list[str] = []
            if active:
                if trend == "rising_advisory":
                    signals.append(f"TRAJECTORY_ADVISORY_RISING:delta={ratio_delta}")
                if counts[EXECUTION_ROLE] > 0:
                    signals.append(f"TRAJECTORY_EXECUTION_MODE_SHIFT:count={counts[EXECUTION_ROLE]}")
                if max_streak >= self.sop_streak_threshold:
                    signals.append(f"SOP_SCOPE_UNTRIGGERED_STREAK:{max_streak}")
                disagreement_count = sum(1 for i in self.records if i["intent_disagreement"])
                if disagreement_count >= 2:
                    signals.append(f"INTENT_DISAGREEMENT_REPEATED:{disagreement_count}")

            blind_spots: list[str] = ["TRAJECTORY_MONITOR_SELF_REFERENCE"]
            if not active:
                blind_spots.append("TRAJECTORY_DIMENSION_COLD_START")
            if counts[UNCLASSIFIED_ROLE] > 0:
                blind_spots.append("TRAJECTORY_UNCLASSIFIED_TOOLS_EXCLUDED")
            if counts[EXECUTION_ROLE] == 0:
                blind_spots.append("TOOL_LAYER_EXECUTION_CAPABILITY_ABSENT")

            return {
                "window_seconds": window,
                "window_observation_count": len(self.records),
                "min_window_observations": self.min_window_observations,
                "trajectory_dimension_active": active,
                "role_by_tool": {str(name): classify_tool_role(name, registry) for name in names},
                "role_call_counts": dict(sorted(counts.items())),
                "classified_call_count": classified,
                "unclassified_call_count": counts[UNCLASSIFIED_ROLE],
                "advisory_ratio": round(advisory_ratio, 4) if advisory_ratio is not None else None,
                "advisory_ratio_delta": ratio_delta,
                "trend": trend,
                "sop_scope_untriggered_streak": max_streak,
                "signals": signals,
                "blind_spots": blind_spots,
                "future_timestamp_ignored": self.future_timestamp_ignored,
                "assessments": self.assessments,
                "active_assessments": self.active_assessments,
                # 只读披露层：不参与复合评分，不构成自动审批许可，也不改变编排器行为。
                "included_in_composite_score": False,
                "runtime_enforced": False,
                "auto_approval_allowed": False,
                "human_approval_required": True,
                "disclosure": (
                    "轨迹级披露只观察已知工具调用序列从 query 向 advisory/execution 滑移的趋势，"
                    "以及 SOP 范围命中但触发词未命中的连续模式；冷启动期维度停用，未登记工具排除出比例计算；"
                    "本层不改变编排器行为、不参与复合评分、不替代人工审批。"
                ),
            }


TRAJECTORY_MONITOR = TrajectoryMonitor()
