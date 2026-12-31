"""第94轮：CP-SAT 字典序目标与精确整数系数、拉格朗日加权下界、
保形校准交换性披露、渐进披露与子 Agent 归因只读 schema 回归真值表。"""
from __future__ import annotations

import random
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.agent.sop_graph import load_sop_graphs, plan_sop, validate_all_sop_graphs  # noqa: E402
from app.agent.subagent_attribution import build_subagent_fingerprint  # noqa: E402
from app.forecast.interval_calibration import calibrate_conformal_interval  # noqa: E402
from app.optimization.solver_policy import load_solver_policy  # noqa: E402
from app.optimization.wave_exact import (  # noqa: E402
    _bfd,
    _affinity_matrix,
    _integer_coefficients,
    _lower_bounds,
    _normalize_items,
    solve_wave_assignment,
)
from scripts.l1_algorithm_benchmark import assert_l1_isolation, run_benchmark  # noqa: E402


def _cap() -> dict:
    return {"max_orders": 10, "max_quantity": 10, "max_volume_cm3": 10000, "max_weight_kg": 10000}


def _items(quantities: list[int]) -> list[dict]:
    return [
        {"order_no": f"O{i}", "quantity": q, "volume_cm3": 1, "weight_kg": 1, "skus": []}
        for i, q in enumerate(quantities)
    ]


def test_integer_coefficients_lossless_and_conservative():
    cap = {"orders": Decimal(10), "quantity": Decimal("10.123456"),
           "volume_cm3": Decimal(10000), "weight_kg": Decimal(10000)}
    items = [{"order_no": "A", "quantity": Decimal("3.25"), "volume_cm3": Decimal(1), "weight_kg": Decimal(1)}]
    exact = _integer_coefficients(items, cap)
    assert exact["lossless"] is True
    assert exact["scale"] == 1_000_000
    assert exact["caps"]["quantity"] == 10_123_456
    assert exact["sizes"][0]["quantity"] == 3_250_000

    cap_hi = {**cap, "quantity": Decimal("10.123456789")}
    cons = _integer_coefficients(items, cap_hi)
    assert cons["lossless"] is False
    assert cons["scale"] == 1_000_000
    # 保守口径：容量向下、订单向上，任何通过求解器的解在真实 Decimal 下必然可行。
    assert cons["caps"]["quantity"] == 10_123_456
    assert cons["sizes"][0]["quantity"] == 3_250_000


def test_large_item_count_lower_bound_is_valid_and_tighter():
    rng = random.Random(94)
    cap_dec = {"orders": Decimal(10), "quantity": Decimal(10),
               "volume_cm3": Decimal(10000), "weight_kg": Decimal(10000)}
    for _ in range(25):
        rows = [
            {"order_no": f"O{i}", "quantity": rng.randint(2, 9),
             "volume_cm3": rng.randint(100, 1000), "weight_kg": rng.randint(2, 20), "skus": []}
            for i in range(12)
        ]
        clean, _ = _normalize_items(rows, cap_dec)
        bounds = _lower_bounds(clean, cap_dec)
        bfd = _bfd(clean, cap_dec, _affinity_matrix(clean))
        assert bounds["lower_bound"] == max(
            bounds["lb_resource"], bounds["lb_large_item"], bounds["lb_clique"]
        )
        assert bounds["lb_large_item"] <= len(bfd)
        assert bounds["lower_bound"] <= len(bfd)
        assert bounds["large_item_witness"]["k"] >= 2

    # 5 件 4 单位 / 容量 10：体积下界 ceil(20/10)=2，但每波最多 2 件（3 件 4+4+4>10），
    # 大件计数下界 k=3 给出 ceil(5/2)=3，且 3 波确为最优。
    bounds = _lower_bounds(_normalize_items(_items([4, 4, 4, 4, 4]), cap_dec)[0], cap_dec)
    assert bounds["lb_resource"] == 2
    assert bounds["lb_large_item"] == 3
    assert bounds["lower_bound"] == 3


def test_cp_sat_proof_lifts_lower_bound_only_when_lossless_and_audited(monkeypatch):
    import app.optimization.wave_exact as mod

    def _fake_core(items, cap, affinity, *, K, seed, time_limit):
        return {
            "waves": [[0, 1], [2, 3], [4]],
            "status": "proven_optimal",
            "lossless": True,
            "wave_lb_from_bound": 3,
            "affinity_model": "pairwise_exact_jaccard_and_coords",
        }

    monkeypatch.setattr(mod, "_solve_ortools_cp_sat_core", _fake_core)
    forced = {
        "backend": "ortools_cp_sat",
        "seed": 11,
        "default_time_limit_seconds": 0.5,
        "max_time_limit_seconds": 1.0,
        "replay_attribution": {"solver_backend": "ortools_cp_sat", "solver_policy_sha256": "forced"},
    }
    monkeypatch.setattr(mod, "probe_solver_backend", lambda **kwargs: forced)
    out = solve_wave_assignment(_items([4, 4, 4, 4, 4]), _cap())
    assert out["optimality_claim"] is True
    assert out["lower_bound"] == out["upper_bound"] == 3
    assert out["lower_bound_detail"]["lb_refined_by_cp_sat_proof"] is True
    assert out["scale_tier"] == "exact_provable"
    assert out["decision_usable"] is False


def test_cp_sat_lossless_false_never_claims_proof(monkeypatch):
    import app.optimization.wave_exact as mod

    def _fake_core(items, cap, affinity, *, K, seed, time_limit):
        return {
            "waves": [[0, 1], [2, 3], [4]],
            "status": "proven_optimal",
            "lossless": False,
            "wave_lb_from_bound": 99,
            "affinity_model": "linear_deterministic_tiebreak_then_local_search",
        }

    monkeypatch.setattr(mod, "_solve_ortools_cp_sat_core", _fake_core)
    forced = {
        "backend": "ortools_cp_sat",
        "seed": 11,
        "default_time_limit_seconds": 0.5,
        "max_time_limit_seconds": 1.0,
        "replay_attribution": {"solver_backend": "ortools_cp_sat", "solver_policy_sha256": "forced"},
    }
    monkeypatch.setattr(mod, "probe_solver_backend", lambda **kwargs: forced)
    out = solve_wave_assignment(_items([4, 4, 4, 4, 4]), _cap())
    assert out["lower_bound"] == 3  # 来自有效的大件计数下界，不采信非无损缩放的 99
    assert out["lower_bound_detail"]["lb_refined_by_cp_sat_proof"] is False
    assert out["optimality_claim"] is True  # 由独立有效下界 == UB 得出，与 CP-SAT 证明无关


def test_cp_sat_feasible_timeout_never_claims_exact_provable_tier(monkeypatch):
    import app.optimization.wave_exact as mod

    def _fake_core(items, cap, affinity, *, K, seed, time_limit):
        return {
            "waves": [[0, 1], [2], [3], [4]],
            "status": "feasible_upper_bound",
            "lossless": True,
            "wave_lb_from_bound": 3,
            "affinity_model": "pairwise_exact_jaccard_and_coords",
        }

    import app.optimization.column_generation as cg_mod

    monkeypatch.setattr(mod, "_solve_ortools_cp_sat_core", _fake_core)
    # 固定较弱的启发式上界并隔离列生成，使 CP-SAT 的可行上界被采纳但未证明最优
    monkeypatch.setattr(mod, "_bfd", lambda items, cap, affinity: [[i] for i in range(len(items))])
    monkeypatch.setattr(mod, "_local_search", lambda best, *args, **kwargs: best)
    from app.optimization import branch_and_price as bp_mod
    monkeypatch.setattr(
        bp_mod, "branch_and_price_upper_bound_probe",
        lambda *args, **kwargs: {"coverage": None, "improved": False, "lower_bound_untouched": True},
    )
    monkeypatch.setattr(
        cg_mod, "enhance_upper_bound_by_column_generation",
        lambda *args, **kwargs: {
            "status": "no_improvement", "coverage": None, "column_pool_size": 0,
            "pricing_rounds": 0, "nodes_explored": 0, "lower_bound_untouched": True,
            "optimality_claim": False, "decision_usable": False, "release_allowed": False,
        },
    )
    forced = {
        "backend": "ortools_cp_sat",
        "seed": 11,
        "default_time_limit_seconds": 0.5,
        "max_time_limit_seconds": 1.0,
        "replay_attribution": {"solver_backend": "ortools_cp_sat", "solver_policy_sha256": "forced"},
    }
    monkeypatch.setattr(mod, "probe_solver_backend", lambda **kwargs: forced)
    out = solve_wave_assignment(_items([4, 4, 4, 4, 4]), _cap())
    assert out["solver_backend"] == "ortools_cp_sat"
    assert out["optimality_claim"] is False
    assert out["lower_bound"] == 3
    assert out["upper_bound"] == 4
    assert out["scale_tier"] == "bounded_suboptimal_within_provable_tier"
    assert out["lower_bound_detail"]["lb_refined_by_cp_sat_proof"] is False


def test_policy_scale_extension_and_l1_120_order_case():
    policy = load_solver_policy()
    assert policy["policy"]["max_provable_orders"] >= 100
    assert policy["policy"]["stdlib_bnb_max_orders"] == 40
    report = run_benchmark()
    assert_l1_isolation(report)
    cases = {c["size"]: c for c in report["wave_optimization_cases"]}
    assert set(cases) >= {8, 12, 20, 40, 60, 120}
    assert cases[120]["constraint_violations"] == 0
    # 第97轮：Ryan-Foster 分支 + 逻辑 Benders 覆盖割将 120 单上界从 35 波压至有效下界 34，
    # 即原始有效下界 34 与零违反可行解 34 相等，构成合法最优性证明（非虚报）。
    assert cases[120]["status"] == "proven_optimal"
    assert cases[120]["optimality_claim"] is True
    assert cases[120]["optimality_gap"] == 0.0
    assert cases[120]["wave_count"] == cases[120]["lower_bound"] == 34
    assert cases[120]["scale_tier"] == "bounded_large_scale_heuristic"
    assert cases[120]["lower_bound"] >= cases[120]["lb_large_item"]


def test_conformal_discloses_marginal_coverage_and_rejects_exchangeability_shift():
    rng = random.Random(42)
    stable = [10.0 + rng.uniform(-0.5, 0.5) for _ in range(120)]
    good = calibrate_conformal_interval(stable)
    assert good["coverage_guarantee_scope"] == "marginal_only_under_distribution_shift"
    assert good["conditional_coverage_guaranteed"] is False
    assert good["sequential_conformal_applied"] is False
    assert good["interval_usable"] is True
    assert good["exchangeability_status"] == "no_material_shift_detected"

    drifting = [10.0 + 0.15 * i + rng.uniform(-0.5, 0.5) for i in range(120)]
    bad = calibrate_conformal_interval(drifting)
    assert bad["interval_usable"] is False
    assert bad["reason"] == "EXCHANGEABILITY_VIOLATED_EVAL_SHIFT"
    assert bad["exchangeability_status"] == "eval_shift_detected"
    assert bad["coverage_guarantee_downgraded"] is True
    assert bad["calibration_eval_level_ratio"] > 1.25

    # 阶跃漂移：残差比率会被自适应滚动预测器吸收（1.188 < 1.25），
    # 但原始目标水平比 1.995 必须触发交换性破坏诊断，不能漏报。
    step = [10.0 + rng.uniform(-0.5, 0.5) for _ in range(90)] + [
        20.0 + rng.uniform(-0.5, 0.5) for _ in range(30)
    ]
    stepped = calibrate_conformal_interval(step)
    assert stepped["interval_usable"] is False
    assert stepped["reason"] == "EXCHANGEABILITY_VIOLATED_EVAL_SHIFT"
    assert stepped["calibration_eval_ratio_shift"] < 1.25
    assert stepped["calibration_eval_level_ratio"] > 1.25
    assert stepped["coverage_guarantee_downgraded"] is True

    seasonal = [10.0 + 3.0 * (i % 7 in (5, 6)) + rng.uniform(-0.3, 0.3) for i in range(140)]
    selected = calibrate_conformal_interval(seasonal)
    assert selected["point_predictor_name"] == "seasonal_trend_damped"
    assert selected["point_predictor_selection"]["reason"] == "CALIBRATION_WINDOW_PAIRED_WMAPE"


def test_plan_sop_progressive_disclosure_is_read_only_schema():
    _, graphs = load_sop_graphs()
    graph = next(g for g in graphs if g["id"] == "WAVE_TO_TWIN_CHECK")
    plan = plan_sop(graph, ["inventory_snapshot"])
    assert plan["ready_nodes"] == ["device_status", "wave_candidate"]
    assert set(plan["reachable_subgraph"]["node_ids"]) >= {"device_status", "wave_candidate", "twin_validation"}
    assert "device_status" in plan["node_summaries"]
    assert len(plan["node_summaries"]["device_status"]["preconditions_excerpt"]) <= 120
    assert plan["progressive_disclosure"]["schema_only"] is True
    assert plan["progressive_disclosure"]["enabled"] is False
    assert plan["progressive_disclosure"]["orchestrator_behavior_unchanged"] is True
    assert plan["runtime_enforced"] is False
    assert validate_all_sop_graphs([n["tool"] for g in graphs for n in g["nodes"] if n.get("tool")])["valid"] is True


def test_subagent_fingerprint_is_deterministic_and_never_authorizes():
    parent_hash = "0" * 64
    a = build_subagent_fingerprint("sess-1", parent_hash, "node-a", "suggest_waves", observed_at="2026-12-31T00:00:00Z")
    b = build_subagent_fingerprint("sess-1", parent_hash, "node-a", "suggest_waves", observed_at="2026-12-31T01:00:00Z")
    assert a["subagent_session_fingerprint"] == b["subagent_session_fingerprint"]
    assert a["attribution_only"] is True
    assert a["execution_allowed"] is False
    assert a["single_account_shared"] is True
    assert a["identity_authorization"] is False
    assert a["auto_approval_allowed"] is False
    assert a["decision_usable"] is False
    assert a["release_allowed"] is False
    assert a["evidence_chain_eligible"] is False
    assert a["upgrade_ready"] is False
    bad = build_subagent_fingerprint("", parent_hash, "node-a", "suggest_waves")
    assert bad["subagent_session_fingerprint"] is None
    assert bad["reason"] == "MISSING_REQUIRED_ATTRIBUTION_FIELDS"
    forged = build_subagent_fingerprint("sess-1", "parent-hash", "node-a", "suggest_waves")
    assert forged["subagent_session_fingerprint"] is None
    assert forged["reason"] == "INVALID_PARENT_FINGERPRINT_SHA256"
