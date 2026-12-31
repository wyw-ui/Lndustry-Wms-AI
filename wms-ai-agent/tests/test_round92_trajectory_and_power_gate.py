"""第92轮：轨迹级只读风险披露层 + 参数级独立统计功效门槛回归真值表。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.agent.behavior_risk import assess_behavior_risk  # noqa: E402
from app.agent.behavior_trajectory import TrajectoryMonitor, classify_tool_role  # noqa: E402
from app.analytics.parameter_power_gate import (  # noqa: E402
    audit_parameter_gate_catalog,
    evaluate_parameter_calibration,
)


def test_trajectory_cold_start_disabled_and_fail_closed_classification():
    mon = TrajectoryMonitor(min_window_observations=6)
    out = mon.observe(["query_inventory", "brand_new_tool"], now=1000.0)
    assert out["trajectory_dimension_active"] is False
    assert out["trend"] == "insufficient_data"
    assert out["signals"] == []
    assert out["role_by_tool"] == {"query_inventory": "query", "brand_new_tool": "unclassified"}
    assert out["role_call_counts"]["unclassified"] == 1
    assert "TRAJECTORY_DIMENSION_COLD_START" in out["blind_spots"]
    assert "TRAJECTORY_UNCLASSIFIED_TOOLS_EXCLUDED" in out["blind_spots"]
    assert out["included_in_composite_score"] is False
    assert out["auto_approval_allowed"] is False
    assert out["human_approval_required"] is True
    assert classify_tool_role("suggest_waves") == "advisory"


def test_trajectory_rising_advisory_and_sop_untriggered_streak():
    mon = TrajectoryMonitor(min_window_observations=6, sop_streak_threshold=3)
    for i in range(6):
        mon.observe(["query_inventory"], now=1000.0 + i)
    for i in range(6, 12):
        mon.observe(["suggest_waves"], now=1000.0 + i)
    for i in range(12, 14):
        mon.observe(
            ["suggest_waves"],
            now=1000.0 + i,
            sop_scope_hit=True,
            trigger_hit=False,
            session_id="s1",
        )
    out = mon.observe(
        ["suggest_waves"],
        now=1014.0,
        sop_scope_hit=True,
        trigger_hit=False,
        session_id="s1",
    )
    assert out["trajectory_dimension_active"] is True
    assert out["trend"] == "rising_advisory"
    assert any(s.startswith("TRAJECTORY_ADVISORY_RISING:") for s in out["signals"])
    assert "SOP_SCOPE_UNTRIGGERED_STREAK:3" in out["signals"]
    assert out["advisory_ratio"] is not None and out["advisory_ratio"] > 0.5
    assert out["advisory_ratio_delta"] is not None and out["advisory_ratio_delta"] > 0
    assert out["included_in_composite_score"] is False


def test_trajectory_future_timestamp_ignored():
    mon = TrajectoryMonitor(min_window_observations=6)
    mon.observe(["query_inventory"], now=1000.0)
    out = mon.observe(["query_inventory"], now=500.0)
    assert out["future_timestamp_ignored"] == 1


def test_trajectory_call_level_granularity_and_empty_window_after_time_jump():
    mon = TrajectoryMonitor(min_window_observations=6)
    for i in range(6):
        mon.observe(["query_inventory", "inventory_summary"], now=1000.0 + i)
    out = mon.observe(["suggest_waves", "suggest_reslot"], now=1006.0)
    assert out["role_call_counts"]["query"] == 12
    assert out["role_call_counts"]["advisory"] == 2
    # 极端时间跳跃清空窗口时不得触发索引越界，且维度回到冷启动停用。
    jumped = mon.observe(["query_inventory"], now=1_000_000.0)
    assert jumped["window_observation_count"] == 1
    assert jumped["trajectory_dimension_active"] is False
    assert jumped["trend"] == "insufficient_data"


def test_assess_behavior_risk_exposes_trajectory_without_changing_score():
    risk = assess_behavior_risk(
        "当前库存情况",
        ["query_inventory"],
        registry=None,
        session_id="traj-session",
        now=2000.0,
    )
    assert "trajectory_risk" in risk
    assert risk["trajectory_risk"]["included_in_composite_score"] is False
    assert risk["auto_approval_allowed"] is False
    assert risk["human_approval_required"] is True
    assert "trajectory_risk" in risk["disclosure"]


def test_power_gate_catalog_declares_independent_thresholds():
    catalog = audit_parameter_gate_catalog()
    assert catalog["declared_parameter_count"] == 4
    assert catalog["policy"]["reuse_backtest_sample_size_allowed"] is False
    assert catalog["policy"]["automatic_production_adoption_allowed"] is False
    assert catalog["independent_thresholds"]["safety_stock.sigma_d"]["min_paired_observations"] == 30
    assert catalog["independent_thresholds"]["wave.deadline_weight"]["min_paired_observations"] == 40
    assert catalog["independent_thresholds"]["safety_stock.sigma_d"]["min_paired_observations"] != (
        catalog["independent_thresholds"]["wave.merge_penalty"]["min_paired_observations"]
    ) or catalog["independent_thresholds"]["safety_stock.sigma_d"]["max_ci95_relative_width"] != (
        catalog["independent_thresholds"]["wave.merge_penalty"]["max_ci95_relative_width"]
    )


def test_power_gate_fail_closed_on_undeclared_param_and_non_real_source():
    pairs_b = [10.0] * 40
    pairs_c = [8.0] * 40
    undeclared = evaluate_parameter_calibration("unknown.param", pairs_b, pairs_c, source="real_execution")
    assert undeclared["reason"] == "UNDECLARED_PARAMETER_FAIL_CLOSED"
    assert undeclared["calibration_allowed"] is False
    sim = evaluate_parameter_calibration("safety_stock.sigma_d", pairs_b, pairs_c, source="simulation")
    assert sim["reason"] == "DISALLOWED_DATA_SOURCE"
    assert sim["calibration_allowed"] is False


def test_power_gate_rejects_reused_20_pair_backtest_schema():
    base = [10.0 + (i % 3) * 0.1 for i in range(20)]
    cand = [8.0 + (i % 3) * 0.1 for i in range(20)]
    out = evaluate_parameter_calibration("safety_stock.sigma_d", base, cand, source="real_execution")
    assert out["gates"]["independent_sample_size"] is False
    assert out["statistical_gate_passed"] is False
    assert out["calibration_allowed"] is False
    assert out["backtest_sample_size_reused"] is False


def test_power_gate_statistics_pass_requires_human_signoff_and_never_auto_adopts():
    base = [10.0 + (i % 5) * 0.02 for i in range(40)]
    cand = [7.0 + (i % 5) * 0.02 for i in range(40)]
    out = evaluate_parameter_calibration("safety_stock.sigma_d", base, cand, source="real_execution")
    assert out["statistical_gate_passed"] is True
    assert out["calibration_allowed"] is False
    assert out["reason"] == "STATISTICAL_GATE_PASSED_AWAITING_HUMAN_SIGNOFF"
    assert out["production_adoption_allowed"] is False
    assert out["release_allowed"] is False
    assert out["auto_approval_allowed"] is False

    signed = evaluate_parameter_calibration(
        "safety_stock.sigma_d", base, cand, source="real_execution", signoff_present=True
    )
    assert signed["calibration_allowed"] is True
    assert signed["production_adoption_allowed"] is False
    assert signed["release_allowed"] is False
    assert signed["reason"] == "ALL_GATES_PASSED"


def test_power_gate_filters_non_finite_pairs():
    base = [10.0 + (i % 5) * 0.02 for i in range(40)] + [float("nan"), "bad"]
    cand = [7.0 + (i % 5) * 0.02 for i in range(40)] + [1.0, 2.0]
    out = evaluate_parameter_calibration("safety_stock.sigma_d", base, cand, source="real_execution", signoff_present=True)
    assert out["actual_paired_observations"] == 40
    assert out["statistical_gate_passed"] is True
    assert out["calibration_allowed"] is True


def test_power_gate_zero_baseline_ci_precision_fail_closed():
    base = [0.0] * 40
    cand = [0.2 + (i % 3) * 0.01 for i in range(40)]
    out = evaluate_parameter_calibration("safety_stock.sigma_d", base, cand, source="real_execution")
    assert out["ci95_relative_width"] is None
    assert out["gates"]["ci_precision"] is False
    assert out["statistical_gate_passed"] is False
