"""第96轮回归真值表：LP 松弛对偶定价、CQR 只读原型、渐进披露上下文投影与白名单兼容。"""
from __future__ import annotations

import math
import sys
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.context_projection import project_progressive_context  # noqa: E402
from app.forecast.conformal_quantile_regression import (  # noqa: E402
    conformal_quantile_regression_probe,
)
from app.optimization import lp_dual_pricing as lp  # noqa: E402
from app.optimization import wave_exact as w  # noqa: E402
from app.optimization.solver_policy import (  # noqa: E402
    load_solver_policy,
    probe_optional_dependency,
)


def _cap() -> dict[str, Decimal]:
    return w._cap_items(
        {"max_orders": 10, "max_quantity": 10, "max_volume_cm3": 10000, "max_weight_kg": 10000}
    )


def _five_by_four() -> list[dict[str, object]]:
    return [
        {"order_no": f"O{i}", "quantity": 4, "volume_cm3": 1, "weight_kg": 1}
        for i in range(5)
    ]


def _scipy_available() -> bool:
    spec = (load_solver_policy().get("optional_dependencies") or {}).get("scipy") or {}
    return probe_optional_dependency(
        "scipy", str(spec.get("pinned_version") or ""), str(spec.get("import_module") or "scipy.optimize")
    )["status"] == "available_pinned"


def test_exact_pricing_rejects_non_dual_feasible_vector():
    """精确定价发现 Σπ>1 的可行列时，调用方必须拒绝抬升下界。"""
    cap = _cap()
    clean, _ = w._normalize_items(_five_by_four(), cap)
    weights = [lp._weights(item, cap) for item in clean]
    pi = [1.0] * len(clean)
    pricing = lp._exact_pricing(pi, weights, node_budget=5000, deadline=math.inf)
    assert pricing["pricing_exact"] is True
    assert pricing["max_value"] > 1.0 + lp.DUAL_TOL
    # 最大 Σπ 的可行列必然满足容量约束（两件 4 单位 ≤ 10）。
    assert len(pricing["column"]) == 2
    assert w._resource_ok(list(pricing["column"]), clean, cap)


def test_lp_dual_lower_bound_lift_requires_global_dual_feasibility(monkeypatch):
    monkeypatch.setattr(
        lp, "probe_optional_dependency",
        lambda *a, **k: {"package": "scipy", "status": "available_pinned",
                         "pinned_version": "1.15.2", "installed_version": "1.15.2"},
    )
    cap = _cap()
    clean, _ = w._normalize_items(_five_by_four(), cap)
    noop_linprog = lambda *a, **k: None  # noqa: E731
    monkeypatch.setitem(sys.modules, "scipy", type("S", (), {})())
    monkeypatch.setitem(sys.modules, "scipy.optimize", type("O", (), {"linprog": noop_linprog})())
    out = lp.enhance_lower_bound_by_lp_dual_pricing(clean, cap, lb=2, ub=5, deadline=math.inf)
    assert out["dual_feasible_proven"] is False
    assert out["lp_dual_lower_bound"] is None
    assert out["lower_bound_after"] == 2
    assert out["solver_dependency"]["status"] == "available_pinned"


def test_lp_dual_lower_bound_never_exceeds_upper_bound():
    cap = _cap()
    clean, _ = w._normalize_items(_five_by_four(), cap)
    out = lp.enhance_lower_bound_by_lp_dual_pricing(clean, cap, lb=2, ub=2, deadline=math.inf)
    assert out["lp_relaxation_status"] == "no_gap_to_close"
    assert out["dual_feasible_proven"] is False


@pytest.mark.skipif(not _scipy_available(), reason="白名单固定版本 SciPy 未安装，显式降级路径已由上方测试覆盖")
def test_real_scipy_lp_dual_lifts_lower_bound_and_passes_audit():
    """真实 SciPy 1.15.2：5 件 4 单位/容量 10 的 LP 对偶下界 2.5 ⇒ 整数下界 3。"""
    cap_raw = {"max_orders": 10, "max_quantity": 10, "max_volume_cm3": 10000, "max_weight_kg": 10000}
    clean, _ = w._normalize_items(_five_by_four(), _cap())
    out = lp.enhance_lower_bound_by_lp_dual_pricing(clean, _cap(), lb=2, ub=5, deadline=math.inf)
    assert out["lp_relaxation_status"] == "dual_feasible_proven"
    assert out["pricing_exact"] is True
    assert out["lp_dual_value"] is not None and 2.4 <= out["lp_dual_value"] <= 2.6
    assert out["lp_dual_lower_bound"] == 3
    assert out["reduced_cost_min"] >= -lp.DUAL_TOL
    solved = w.solve_wave_assignment(_five_by_four(), cap_raw, time_limit_seconds=4.0)
    assert solved["status"] == "proven_optimal"
    assert solved["wave_count"] == 3
    assert solved["lower_bound"] == 3
    assert solved["constraint_violations"] == []
    assert solved["decision_usable"] is False


@pytest.mark.skipif(not _scipy_available(), reason="白名单固定版本 SciPy 未安装")
def test_real_scipy_cqr_probe_never_authorizes():
    import random

    rng = random.Random(42)
    series = [10.0 + rng.uniform(-0.5, 0.5) for _ in range(120)]
    out = conformal_quantile_regression_probe(series)
    assert out["cqr_applied"] is True
    assert out["quantile_regressor_applied"] is True
    assert out["conditional_coverage_guaranteed"] is False
    assert out["finite_sample_conditional_coverage"] is False
    assert out["split_conformal_module_unchanged"] is True
    assert out["aci_module_unchanged"] is True
    assert out["interval_usable"] is False
    assert out["decision_usable"] is False
    assert out["release_allowed"] is False
    assert out["upgrade_ready"] is False
    assert out["evidence_chain_eligible"] is False
    assert out["requires_confirmation"] is True


def test_cqr_degrades_explicitly_without_scipy(monkeypatch):
    monkeypatch.setattr(
        "app.forecast.conformal_quantile_regression.probe_optional_dependency",
        lambda *a, **k: {"package": "scipy", "status": "not_installed", "pinned_version": "1.15.2"},
    )
    out = conformal_quantile_regression_probe([10.0 + (i % 5) for i in range(120)])
    assert out["cqr_applied"] is False
    assert out["quantile_regressor_status"] == "unavailable_missing_dependency"
    assert out["interval_usable"] is False
    assert out["decision_usable"] is False


def test_progressive_context_projection_excludes_full_results_and_discloses_truncation():
    graph = {
        "id": "sop-96",
        "required_node_ids": ["a", "b", "c"],
        "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "c"}],
        "nodes": [
            {"id": "a", "kind": "query", "tool": "query_inventory", "preconditions": "x" * 80},
            {"id": "b", "kind": "execution", "tool": "suggest_waves", "pass_criteria": "y" * 80},
            {"id": "c", "kind": "gate", "tool": "confirm_human", "preconditions": "z" * 80},
        ],
    }
    proj = project_progressive_context(
        graph, [], {"a": {"rows": list(range(1000))}, "raw_sql": "SELECT * FROM inventory"}
    )
    assert proj["full_tool_results_in_context"] is False
    assert proj["excluded_tool_result_count"] == 2
    assert "a" in proj["included_node_ids"] and "c" in proj["included_node_ids"]
    assert "rows" not in str(proj["context_items"])
    assert proj["orchestrator_behavior_unchanged"] is True
    assert proj["runtime_enforced"] is False
    assert proj["ep1_orchestrator_integrated"] is False
    assert proj["ep2_site_review_required"] is True
    for key in ("auto_approval_allowed", "decision_usable", "release_allowed", "upgrade_ready", "evidence_chain_eligible"):
        assert proj[key] is False

    tight = project_progressive_context(graph, [], {}, summary_char_budget=80)
    assert tight["context_budget_exceeded"] is True
    assert tight["context_truncation_risk_disclosed"] is True
    assert len(tight["included_node_ids"]) < len(tight["excluded_node_ids"]) + len(tight["included_node_ids"])


def test_solver_policy_whitelist_is_internally_compatible():
    cfg = load_solver_policy()
    deps = cfg["optional_dependencies"]
    scipy_spec = deps["scipy"]
    numpy_spec = deps["numpy"]
    ortools_deps = deps["ortools"]["offline_wheel_dependencies"]
    assert scipy_spec["pinned_version"] == "1.15.2"
    assert numpy_spec["pinned_version"] == "2.4.6"
    assert "numpy==2.4.6" in ortools_deps
    assert numpy_spec["offline_wheel"] == "numpy-2.4.6-cp313-cp313-win_amd64.whl"
    # 回应复核意见：9.11.4210 在 Python 3.13 无 wheel，已修正为 9.12.4544。
    assert deps["ortools"]["pinned_version"] == "9.12.4544"
    assert deps["ortools"]["offline_wheel"] == "ortools-9.12.4544-cp313-cp313-win_amd64.whl"
    # 规模口径真源：400 为 CP-SAT 白名单上限，40 为纯标准库分支定界上限。
    assert cfg["policy"]["max_provable_orders"] == 400
    assert cfg["policy"]["stdlib_bnb_max_orders"] == 40
    # SciPy 1.15.2 的 Requires-Dist 约束 numpy<2.5；2.4.6 满足且提供 cp313 wheel。
    assert int(numpy_spec["pinned_version"].split(".")[1]) < 5


def test_upgrade_readiness_consumes_ep1_ep2_in_ready(monkeypatch):
    import app.agent.sop_enforcement as se

    monkeypatch.setattr(se.SHADOW_STATS, "snapshot", lambda: {"matched": 80})
    all_u = dict(
        shadow_days=14, false_block_rate=0.0, match_rules_signed_off=True,
        g4_or_g5_signed=True, human_skip_path_audited=True,
    )
    blocked = se.upgrade_readiness(**all_u)
    assert all(c["met"] for c in blocked["conditions"])
    assert blocked["ready"] is False
    assert {p["id"] for p in blocked["enforce_prerequisites"]} == {"EP1", "EP2"}
    unlocked = se.upgrade_readiness(
        **all_u, progressive_disclosure_enforced=True, context_truncation_risk_disclosed=True
    )
    assert unlocked["ready"] is True
