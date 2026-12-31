"""第98轮复核意见加固回归真值表（L1 机制，不改变现场门禁状态）。"""
from __future__ import annotations

import importlib
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent import domain_router, sop_enforcement  # noqa: E402
from app.forecast import cqr_aci_replay  # noqa: E402
from app.optimization import branch_and_price, node_coupled_branch_and_price, wave_exact  # noqa: E402
from app.optimization.solver_policy import probe_optional_dependency  # noqa: E402


def _cap():
    return wave_exact._cap_items({
        "max_orders": 10, "max_quantity": 10,
        "max_volume_cm3": 10000, "max_weight_kg": 10000,
    })


def _sample_items(n: int = 8):
    cap = _cap()
    rows = [
        {
            "order_no": f"O{i}", "sku": "A" if i % 2 == 0 else "B",
            "quantity": 6 if i % 2 == 0 else 4,
            "volume_cm3": 1, "weight_kg": 1, "coords": (i, 0),
        }
        for i in range(n)
    ]
    clean, _ = wave_exact._normalize_items(rows, cap)
    return clean, wave_exact._affinity_matrix(clean), cap


def test_branch_and_price_never_loses_coverage_on_early_return(monkeypatch):
    """达成全局下界或节点预算耗尽提前返回时，coverage 必须与 improved/ub_after 一致。"""
    clean, aff, cap = _sample_items(6)
    root = [[0, 1], [2, 3], [4, 5]]
    called = {"n": 0}

    def _fake_pack(items, cap_, affinity, *, same_pairs, diff_pairs, cuts):
        # 根节点给 4 波，分支节点给 3 波（= lb）以精准触发提前返回路径。
        if not same_pairs and not diff_pairs:
            return [[0], [1, 2], [3, 4], [5]]
        return root

    monkeypatch.setattr(branch_and_price, "_pack_with_constraints", _fake_pack)
    out = branch_and_price.branch_and_price_upper_bound_probe(
        clean, cap, aff, lb=3, ub=4, max_nodes=4
    )
    assert out["improved"] is True
    assert out["ub_after"] == 3
    assert out["attains_global_lower_bound"] is True
    assert out["coverage"] == root
    assert wave_exact._audit_constraints(out["coverage"], clean, cap) == []

    # 预算耗尽且已改进时同样必须携带 coverage 与质量降级披露。
    def _fake_pack_partial(items, cap_, affinity, *, same_pairs, diff_pairs, cuts):
        if not same_pairs and not diff_pairs:
            return [[0], [1, 2], [3, 4], [5]]
        called["n"] += 1
        if called["n"] == 1:
            return [[0, 1], [2, 3], [4, 5]]
        return [[0], [1, 2], [3, 4], [5]]

    monkeypatch.setattr(branch_and_price, "_pack_with_constraints", _fake_pack_partial)
    out2 = branch_and_price.branch_and_price_upper_bound_probe(
        clean, cap, aff, lb=2, ub=4, max_nodes=1
    )
    assert out2["reason"] == "budget_exhausted"
    assert out2["improved"] is True
    assert out2["ub_after"] == 3
    assert out2["coverage"] is not None
    assert len(out2["coverage"]) == 3
    assert wave_exact._audit_constraints(out2["coverage"], clean, cap) == []
    assert out2["ub_quality_degraded_on_budget_exhaustion"] is True


def test_branch_and_price_discloses_pair_budget_and_quality_degradation():
    clean, aff, cap = _sample_items()
    out = branch_and_price.branch_and_price_upper_bound_probe(clean, cap, aff, lb=4, ub=8)
    assert out["branch_pair_budget"] == branch_and_price.MAX_BRANCH_PAIRS
    assert out["branch_pair_budget_exhausted"] is True
    assert "max_provable_orders" in out["disclosure"]
    assert out["ub_quality_degraded_on_budget_exhaustion"] is (out["ub_after"] > 4)
    assert out["lower_bound_untouched"] is True
    assert out["optimality_claim"] is False
    assert out["decision_usable"] is False


def test_domain_router_explicitly_reports_unmatched_without_default_fallback():
    assert domain_router.route_domain_request("完全不相关的外星文字 xyz")["route_status"] == "unmatched"
    unmatched = domain_router.route_domain_request("完全不相关的外星文字 xyz")
    assert unmatched["unmatched"] is True
    assert unmatched["selected_domain"] is None
    assert unmatched["dedicated_agent_tool_subset"] == []
    assert unmatched["default_domain_fallback"] is False
    assert unmatched["runtime_enforced"] is False

    ambiguous = domain_router.route_domain_request("库存 审批")
    assert ambiguous["route_status"] == "ambiguous"
    assert ambiguous["unmatched"] is True
    assert ambiguous["selected_domain"] is None

    none_allowed = domain_router.route_domain_request("查询库存", allowed_domains=[])
    assert none_allowed["route_status"] == "no_allowed_domains"
    assert none_allowed["unmatched"] is True
    assert none_allowed["dedicated_agent_tool_subset"] == []

    routed = domain_router.route_domain_request("查询库存并推荐波次")
    assert routed["route_status"] == "routed"
    assert routed["unmatched"] is False


def test_external_7d_window_validation_detects_restart_discontinuity():
    now = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
    start = now - timedelta(days=8)
    end = now - timedelta(hours=1)
    proc_start = (now - timedelta(days=2)).isoformat()
    current = {"started_at": proc_start, "matched": 60}
    valid = {
        "source": "external_7d_aggregation",
        "started_at": start.isoformat(),
        "ended_at": end.isoformat(),
        "matched": 120,
        "human_reviewed_false_block_rate": 0.02,
    }
    ok = sop_enforcement.validate_external_window_summary(valid, current_stats=current, now=now)
    assert ok["window_validation_status"] == "validated"
    assert ok["restart_discontinuity_detected"] is False
    assert ok["decision_usable"] is False
    assert ok["upgrade_ready"] is False

    stale = {**valid, "matched": 10}
    bad = sop_enforcement.validate_external_window_summary(stale, current_stats=current, now=now)
    assert bad["window_validation_status"] == "rejected"
    assert bad["restart_discontinuity_detected"] is True
    assert "PROCESS_RESTART_DISCONTINUITY_OR_STALE_SUMMARY" in bad["reasons"]

    short = {**valid, "started_at": (now - timedelta(days=3)).isoformat()}
    assert "INSUFFICIENT_7D_WINDOW" in sop_enforcement.validate_external_window_summary(
        short, current_stats=current, now=now
    )["reasons"]

    outside = {**valid, "started_at": (now - timedelta(days=10)).isoformat(),
               "ended_at": (now - timedelta(days=3)).isoformat()}
    out_res = sop_enforcement.validate_external_window_summary(outside, current_stats=current, now=now)
    assert "PROCESS_START_OUTSIDE_EXTERNAL_WINDOW" in out_res["reasons"]
    assert out_res["restart_discontinuity_detected"] is True

    no_human = {k: v for k, v in valid.items() if k != "human_reviewed_false_block_rate"}
    assert "FALSE_BLOCK_RATE_REQUIRES_HUMAN_REVIEW" in sop_enforcement.validate_external_window_summary(
        no_human, current_stats=current, now=now
    )["reasons"]

    report = sop_enforcement.shadow_report()
    assert report["restart_discontinuity"]["process_lifetime_reset_on_restart"] is True
    assert report["restart_discontinuity"]["external_window_span_days"] == 7
    assert report["restart_discontinuity"]["external_window_validation_function"] == (
        "validate_external_window_summary"
    )


def test_readonly_prototypes_importable_without_optional_dependencies():
    """CI 可导入性冒烟：路径/命名漂移不得静默发生，且不依赖 SciPy/OR-Tools。"""
    for name in (
        "app.forecast.cqr_aci_replay",
        "app.agent.domain_router",
        "app.optimization.branch_and_price",
        "app.optimization.node_coupled_branch_and_price",
    ):
        assert importlib.import_module(name) is not None
    assert cqr_aci_replay.cqr_aci_offline_replay.__name__ == "cqr_aci_offline_replay"


def test_node_coupled_branch_and_price_boundary_and_l1_behavior():
    clean, aff, cap = _sample_items()
    out = node_coupled_branch_and_price.node_coupled_branch_and_price_probe(
        clean, cap, aff, lb=1, ub=8
    )
    assert out["global_lower_bound_untouched"] is True
    assert out["global_lower_bound_before"] == out["global_lower_bound_after"] == 1
    assert out["ub_adopted_by_solver"] is False
    assert out["optimality_claim"] is False
    assert out["decision_usable"] is False
    assert out["release_allowed"] is False
    assert out["upgrade_ready"] is False
    assert out["evidence_chain_eligible"] is False
    scipy_ok = probe_optional_dependency("scipy", "1.15.2", "scipy.optimize")["status"] == "available_pinned"
    if not scipy_ok:
        assert out["replay_status"] == "unavailable_missing_dependency"
        assert out["node_reports"] == []
        return
    assert out["replay_status"] == "node_coupled_l1_diagnostic_only"
    assert out["nodes_explored"] > 0
    for node in out["node_reports"]:
        assert node["constraint_violations"] == 0
        assert node["global_lower_bound_untouched"] is True
        if node["dual_feasible_proven"]:
            assert node["node_lb_diagnostic"] is not None
            assert node["node_lb_diagnostic"] <= node["node_ub_diagnostic"]
