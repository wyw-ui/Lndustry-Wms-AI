"""第93轮：组合优化精确求解 + 保形区间校准 + 白名单依赖 + L1 证据隔离回归锁。"""
from __future__ import annotations

import random
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.forecast.interval_calibration import calibrate_conformal_interval, compare_forecast_models  # noqa: E402
from app.optimization.solver_policy import load_solver_policy, probe_solver_backend  # noqa: E402
from app.optimization.wave_exact import (  # noqa: E402
    _audit_constraints,
    _bfd,
    _affinity_matrix,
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


def test_solver_policy_pinned_versions_and_stdlib_fallback():
    probe = probe_solver_backend()
    assert probe["core_paths_stdlib_only"] is True
    expected_backend = (
        "scipy_milp_highs"
        if probe["dependency_probes"]["scipy"]["status"] == "available_pinned"
        else "stdlib_branch_and_bound"
    )
    assert probe["backend"] == expected_backend
    assert probe["dependency_probes"]["ortools"]["status"] == "not_installed"
    assert probe["dependency_probes"]["ortools"]["pinned_version"] == "9.12.4544"
    ortools_spec = load_solver_policy()["optional_dependencies"]["ortools"]
    assert ortools_spec["offline_wheel"] == f"ortools-{ortools_spec['pinned_version']}-cp313-cp313-win_amd64.whl"
    assert ortools_spec["offline_wheel_dependencies"]
    # 第96轮：numpy pin 修正为 2.4.6 以兼容 scipy==1.15.2 (numpy<2.5)；
    # 本地预装 2.5.4 时必须显式报 version_mismatch 并降级，不得静默换口径。
    numpy_probe = probe["dependency_probes"]["numpy"]
    assert numpy_probe["pinned_version"] == "2.4.6"
    if numpy_probe["installed_version"] is not None:
        expected = "available_pinned" if numpy_probe["installed_version"] == "2.4.6" else "version_mismatch"
        assert numpy_probe["status"] == expected
    assert probe["fallback_policy"] == "explicit_degrade_no_optimality_claim"
    assert probe["replay_attribution"]["solver_policy_sha256"]


def test_lower_bound_is_valid_on_random_instances():
    rng = random.Random(7)
    cap = _cap()
    cap_dec = {"orders": Decimal(10), "quantity": Decimal(10), "volume_cm3": Decimal(10000), "weight_kg": Decimal(10000)}
    for _ in range(30):
        qs = [rng.randint(2, 9) for _ in range(10)]
        clean, skipped = _normalize_items(_items(qs), cap_dec)
        assert not skipped
        lb = _lower_bounds(clean, cap_dec)["lower_bound"]
        bfd = _bfd(clean, cap_dec, _affinity_matrix(clean))
        assert lb <= len(bfd)
        solved = solve_wave_assignment(_items(qs), cap)
        assert lb <= solved["wave_count"] <= len(bfd)
        assert solved["constraint_violations"] == []


def test_branch_and_bound_proves_optimality_when_bfd_is_suboptimal():
    qs = [3, 8, 8, 3, 5, 3, 8, 2, 3, 5]
    out = solve_wave_assignment(_items(qs), _cap(), backend="stdlib_branch_and_bound")
    assert out["feasible"] is True
    assert out["status"] == "proven_optimal"
    assert out["optimality_claim"] is True
    assert out["optimality_gap"] == 0.0
    assert out["lower_bound"] == out["upper_bound"] == 6
    detail = out["lower_bound_detail"]
    assert detail["lb_refined_by_lp_dual"] or detail["lb_refined_by_exhaustive_infeasibility"]
    assert out["constraint_violations"] == []
    assert out["decision_usable"] is False
    assert out["release_allowed"] is False


def test_capacity_clique_lower_bound_proves_optimality():
    qs = [6, 6, 6, 6, 6]
    out = solve_wave_assignment(_items(qs), _cap())
    assert out["optimality_claim"] is True
    assert out["lower_bound_detail"]["lb_clique"] == 5
    assert out["wave_count"] == 5


def test_independent_constraint_audit_catches_violations():
    cap_dec = {"orders": Decimal(10), "quantity": Decimal(10), "volume_cm3": Decimal(10000), "weight_kg": Decimal(10000)}
    clean, _ = _normalize_items(_items([6, 6]), cap_dec)
    violations = _audit_constraints([[0, 1], [1]], clean, cap_dec)
    assert any(v["type"] == "CAPACITY_EXCEEDED" and v["field"] == "quantity" for v in violations)
    assert any(v["type"] == "DUPLICATE_ASSIGNMENT" for v in violations)
    assert _audit_constraints([[0]], clean, cap_dec) and any(
        v["type"] == "UNASSIGNED_ORDER" for v in _audit_constraints([[0]], clean, cap_dec)
    )


def test_invalid_capacity_and_self_over_capacity_fail_closed():
    bad = solve_wave_assignment(_items([3]), {"max_orders": 0})
    assert bad["feasible"] is False and bad["status"] == "infeasible_input"
    assert "CAPACITY_UNCALIBRATED" in bad["reason"]
    over = solve_wave_assignment(_items([11]), _cap())
    assert over["feasible"] is False and over["reason"] == "INVALID_OR_SELF_OVER_CAPACITY_ORDER"
    assert over["skipped_orders"][0]["reason"].startswith("SELF_OVER_CAPACITY")


def test_unpinned_or_missing_backend_discloses_degradation():
    policy = {"policy": {"seed": 7, "default_time_limit_seconds": 0.5, "max_time_limit_seconds": 1.0},
              "optional_dependencies": {"ortools": {"pinned_version": "9.11.4210", "import_module": "ortools.sat.python.cp_model", "backend": "ortools_cp_sat"}}}
    out = solve_wave_assignment(_items([3, 3, 4, 4]), _cap(), policy=policy)
    assert out["solver_backend"] == "stdlib_branch_and_bound"
    assert out["seed"] == 7
    assert out["replay_attribution"]["solver_backend"] == "stdlib_branch_and_bound"


def test_ortools_dispatch_is_audited_and_attributed(monkeypatch):
    import app.optimization.wave_exact as mod

    def _fake_ortools(items, cap, affinity, *, K, seed, time_limit):
        return {
            "waves": [[0, 1], [2]],
            "status": "feasible_upper_bound",
            "lossless": True,
            "wave_lb_from_bound": 2,
            "affinity_model": "pairwise_exact_jaccard_and_coords",
        }

    monkeypatch.setattr(mod, "_solve_ortools_cp_sat_core", _fake_ortools)
    forced = {
        "backend": "ortools_cp_sat",
        "seed": 11,
        "default_time_limit_seconds": 0.5,
        "max_time_limit_seconds": 1.0,
        "replay_attribution": {"solver_backend": "ortools_cp_sat", "solver_policy_sha256": "forced"},
    }
    monkeypatch.setattr(mod, "probe_solver_backend", lambda **kwargs: forced)
    out = solve_wave_assignment(_items([3, 4, 5]), _cap())
    assert out["solver_backend"] == "ortools_cp_sat"
    assert out["solver_status"] == "cp_sat_feasible_upper_bound"
    assert out["constraint_violations"] == []
    assert out["replay_attribution"]["solver_backend"] == "ortools_cp_sat"
    assert out["decision_usable"] is False


def test_conformal_interval_accepts_informative_and_rejects_bad_coverage():
    rng = random.Random(42)
    stable = [10.0 + rng.uniform(-0.5, 0.5) for _ in range(120)]
    good = calibrate_conformal_interval(stable)
    assert good["interval_usable"] is True
    assert good["pinball_ratio_to_point"] < 1.0
    assert good["empirical_coverage"] >= good["min_coverage"]
    assert good["decision_usable"] is False
    drifting = [10.0 + 0.15 * i + rng.uniform(-0.5, 0.5) for i in range(120)]
    bad = calibrate_conformal_interval(drifting)
    assert bad["interval_usable"] is False
    assert calibrate_conformal_interval(stable[:20])["interval_usable"] is False


def test_model_comparison_respects_paired_sample_power():
    actual = [9.2 + (0.2 if i % 2 == 0 else -0.2) for i in range(40)]
    big = compare_forecast_models(actual, {"mean": [10.0] * 40, "shifted": [11.0] * 40}, seed=42)
    assert big["statistical_gate_passed"] is True
    assert big["selected_model"] == "mean"
    assert big["decision_usable"] is False
    small = compare_forecast_models(actual[:10], {"mean": [10.0] * 10, "shifted": [10.5] * 10})
    assert small["selected_model"] is None
    assert small["reason"] == "INSUFFICIENT_PAIRED_SAMPLES"


def test_l1_benchmark_isolation_and_no_evidence_pollution():
    report = run_benchmark()
    assert_l1_isolation(report)
    assert report["evidence_layer"] == "L1"
    assert report["decision_usable"] is False
    assert report["release_allowed"] is False
    assert report["upgrade_ready"] is False
    assert report["evidence_chain_eligible"] is False
    assert all(c["constraint_violations"] == 0 for c in report["wave_optimization_cases"])
    assert report["negative_samples"]["uncalibrated_capacity"]["feasible"] is False
    assert report["negative_samples"]["self_over_capacity"]["feasible"] is False
