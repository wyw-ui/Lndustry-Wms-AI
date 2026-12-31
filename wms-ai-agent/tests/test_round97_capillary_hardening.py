"""第97轮回归真值表：毛细血管断言加固 + 分支定价/Benders + CQR+ACI + 域路由只读 schema。"""
from __future__ import annotations

import ast
import random
import sys
import types
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent import context_projection, domain_router, subagent_attribution  # noqa: E402
from app.audit.api import fingerprint_hash  # noqa: E402
from app.forecast import cqr_aci_replay, sequential_conformal  # noqa: E402
from app.optimization import branch_and_price, lp_dual_pricing, wave_exact  # noqa: E402
from app.optimization.solver_policy import probe_optional_dependency  # noqa: E402


def _cap_raw():
    return {"max_orders": 10, "max_quantity": 10, "max_volume_cm3": 10000, "max_weight_kg": 10000}


def test_lp_dual_tolerance_is_conservative_and_scales_unscaled_dual(monkeypatch):
    assert lp_dual_pricing.DUAL_TOL == 1e-9
    assert lp_dual_pricing.LB_TOL == 1e-9
    assert lp_dual_pricing.PRICING_PRUNE_TOL <= lp_dual_pricing.DUAL_TOL
    cap = wave_exact._cap_items(_cap_raw())
    rows = [{"order_no": f"O{i}", "quantity": 4, "volume_cm3": 1, "weight_kg": 1} for i in range(5)]
    clean, _ = wave_exact._normalize_items(rows, cap)
    # 伪造 π 略超严格可行（Σπ=3.000000001，定价上界 1+5e-10），
    # 合法下界只能按缩放后的 Σπ / max(1, pricing_max) 取整，不得虚抬到 4。
    monkeypatch.setattr(
        lp_dual_pricing, "_exact_pricing",
        lambda *args, **kwargs: {
            "max_value": 1.0 + 5e-10,
            "column": (0, 1, 2),
            "nodes_explored": 1,
            "pricing_exact": True,
        },
    )
    monkeypatch.setattr(
        lp_dual_pricing, "_restricted_lp",
        lambda columns, n, linprog: {
            "status": "ok",
            "dual": [0.6, 0.6, 0.6, 0.6, 0.600000001],
            "primal_support": [list(c) for c in columns[:3]],
            "primal_value": 3.0,
        },
    )
    monkeypatch.setattr(
        lp_dual_pricing, "probe_optional_dependency",
        lambda name, pin, mod: {"status": "available_pinned", "pinned_version": pin},
    )
    fake_scipy = types.ModuleType("scipy")
    fake_opt = types.ModuleType("scipy.optimize")
    fake_opt.linprog = lambda *args, **kwargs: None
    monkeypatch.setitem(sys.modules, "scipy", fake_scipy)
    monkeypatch.setitem(sys.modules, "scipy.optimize", fake_opt)
    out = lp_dual_pricing.enhance_lower_bound_by_lp_dual_pricing(clean, cap, lb=2, ub=5)
    assertion = out["dual_feasibility_assertion"]
    assert out["dual_feasible_proven"] is True
    assert assertion["dual_feasible_within_tol"] is True
    assert assertion["scale_factor"] >= 1.0 + 5e-10
    assert assertion["dual_value_scaled"] < assertion["dual_value_raw"]
    assert assertion["candidate_lb"] == 3
    assert out["lower_bound_after"] == 3
    assert out["optimality_claim"] is False
    assert out["decision_usable"] is False


@pytest.mark.skipif(
    probe_optional_dependency("scipy", "1.15.2", "scipy.optimize")["status"] != "available_pinned",
    reason="白名单固定版本 SciPy 未安装，显式降级",
)
def test_real_scipy_lp_dual_preserves_proven_lower_bound():
    cap = wave_exact._cap_items(_cap_raw())
    rows = [{"order_no": f"O{i}", "quantity": 4, "volume_cm3": 1, "weight_kg": 1} for i in range(5)]
    clean, _ = wave_exact._normalize_items(rows, cap)
    out = lp_dual_pricing.enhance_lower_bound_by_lp_dual_pricing(clean, cap, lb=2, ub=5)
    assert out["lp_relaxation_status"] == "dual_feasible_proven"
    assert out["lp_dual_lower_bound"] == 3
    assert out["dual_feasibility_assertion"]["dual_tolerance"] == 1e-9
    assert out["decision_usable"] is False


def test_context_projection_has_node_summary_limit_and_preserves_key_fields():
    graph = {
        "id": "sop-97",
        "nodes": [
            {"id": "a", "kind": "tool", "tool": "query_inventory_" + "X" * 3000,
             "pass_criteria_predicate": "ok", "preconditions": "X" * 12000, "inputs": {"sku": "str"}},
            {"id": "b", "kind": "tool", "tool": "suggest_waves"},
        ],
        "edges": [{"from": "a", "to": "b"}],
        "required_node_ids": ["a", "b"],
    }
    proj = context_projection.project_progressive_context(graph, [], {}, summary_char_budget=1000)
    item_a = proj["context_items"][0]
    assert item_a["summary_truncated"] is True
    assert "id" in item_a["key_fields_preserved"]
    assert "tool" in item_a["key_fields_preserved"]
    assert item_a["summary"]["id"] == "a"
    assert str(item_a["summary"]["tool"]).startswith("query_inventory_")
    assert len(str(item_a["summary"]["tool"])) < 1600
    assert proj["summary_char_count"] <= 1000
    assert proj["total_reachable_summary_char_count"] >= proj["summary_char_count"]
    assert 0 < proj["compression_ratio"] <= 1.0
    assert proj["context_truncation_risk_disclosed"] is True
    assert proj["full_tool_results_in_context"] is False
    assert proj["runtime_enforced"] is False
    assert proj["decision_usable"] is False


def test_integer_coefficients_orders_unscaled_and_all_conservative():
    cap = wave_exact._cap_items({
        "max_orders": Decimal("2.5"), "max_quantity": Decimal("10.5"),
        "max_volume_cm3": Decimal("100.25"), "max_weight_kg": Decimal("100.5"),
    })
    items = [
        {"order_no": f"O{i}", "quantity": Decimal("1"), "volume_cm3": Decimal("0.25"),
         "weight_kg": Decimal("0.5")}
        for i in range(6)
    ]
    coeffs = wave_exact._integer_coefficients(items, cap)
    assert coeffs is not None
    assert coeffs["scale"] == 100
    assert coeffs["caps"]["orders"] == 2  # floor(2.5)，未乘 scale
    assert coeffs["rounding_policy"]["orders_constraint"] == "unscaled_floor(capacity_orders)"
    assert coeffs["rounding_policy"]["conservative_invariant_checked"] is True
    for field in ("quantity", "volume_cm3", "weight_kg"):
        assert Decimal(coeffs["caps"][field]) <= cap[field] * coeffs["scale"]
        for i in range(len(items)):
            assert Decimal(coeffs["sizes"][i][field]) >= items[i][field] * coeffs["scale"]
    out = wave_exact.solve_wave_assignment(items, {
        "max_orders": 2.5, "max_quantity": 10.5, "max_volume_cm3": 100.25, "max_weight_kg": 100.5,
    })
    assert out["constraint_violations"] == []
    assert out["wave_count"] == 3 == out["lower_bound"]


@pytest.mark.skipif(
    probe_optional_dependency("ortools", "9.12.4544", "ortools.sat.python.cp_model")["status"]
    != "available_pinned",
    reason="白名单固定版本 OR-Tools 未安装，显式降级",
)
def test_real_cp_sat_decimal_capacity_orders_constraint():
    raw = {"max_orders": 2.5, "max_quantity": 100, "max_volume_cm3": 100.25, "max_weight_kg": 100.5}
    rows = [{"order_no": f"O{i}", "quantity": 1, "volume_cm3": 0.25, "weight_kg": 0.5} for i in range(6)]
    out = wave_exact.solve_wave_assignment(rows, raw)
    assert out["solver_backend"] == "ortools_cp_sat"
    assert out["wave_count"] == 3
    assert out["constraint_violations"] == []
    assert out["optimality_claim"] is True


def test_aci_alpha_direction_and_bound_guard():
    rng = random.Random(42)
    step = [10.0 + rng.uniform(-0.5, 0.5) for _ in range(90)] + [20.0 + rng.uniform(-0.5, 0.5) for _ in range(30)]
    out = sequential_conformal.adaptive_conformal_probe(step)
    assert out["alpha_bound_guard"]["clamped_within_bounds"] is True
    assert out["alpha_min"] >= sequential_conformal.MIN_ALPHA
    assert out["alpha_max"] <= sequential_conformal.MAX_ALPHA
    # 阶跃未覆盖时 α_t 必须下降（放宽区间），而非反向升高收窄区间。
    assert out["alpha_min"] < out["alpha_initial"]
    assert out["decision_usable"] is False


def test_parent_fingerprint_origin_verification_matches_audit_hash():
    fp = {
        "request_id": "req-97",
        "client_ip": "127.0.0.1",
        "user_agent": "pytest",
        "confirmed_at": "2026-12-31T00:00:00+00:00",
        "suggestion_id": 97,
    }
    parent = fingerprint_hash(fp)
    ok = subagent_attribution.verify_parent_fingerprint_against_source(parent, fp)
    assert ok["parent_fingerprint_origin_verified"] is True
    assert ok["source_fingerprint_input_fields"] == list(subagent_attribution.PARENT_FINGERPRINT_INPUT_FIELDS)
    tampered = {**fp, "request_id": "req-forged"}
    bad = subagent_attribution.verify_parent_fingerprint_against_source(parent, tampered)
    assert bad["parent_fingerprint_origin_verified"] is False
    assert bad["reason"] == "PARENT_FINGERPRINT_ORIGIN_MISMATCH"
    assert bad["identity_authorization"] is False
    assert bad["decision_usable"] is False


def test_branch_and_price_benders_cover_never_lifts_lower_bound():
    cap = wave_exact._cap_items(_cap_raw())
    rows = [{"order_no": f"O{i}", "quantity": 6, "volume_cm3": 1, "weight_kg": 1} for i in range(5)]
    clean, _ = wave_exact._normalize_items(rows, cap)
    aff = wave_exact._affinity_matrix(clean)
    cuts = branch_and_price.derive_benders_cover_cuts(clean, cap)
    pair_cuts = [cut for cut in cuts if cut["type"] == "pair_cover"]
    assert pair_cuts
    assert all(idx in range(len(clean)) for cut in pair_cuts for idx in cut["orders"])
    out = branch_and_price.branch_and_price_upper_bound_probe(clean, cap, aff, lb=3, ub=5)
    assert out["lower_bound_untouched"] is True
    assert out["optimality_claim"] is False
    assert out["decision_usable"] is False
    assert out["release_allowed"] is False
    assert out["ub_after"] <= out["ub_before"]
    if out["coverage"] is not None:
        assert wave_exact._audit_constraints(out["coverage"], clean, cap) == []


@pytest.mark.skipif(
    probe_optional_dependency("scipy", "1.15.2", "scipy.optimize")["status"] != "available_pinned",
    reason="白名单固定版本 SciPy 未安装，显式降级",
)
def test_cqr_aci_offline_replay_is_l1_only_and_adapts():
    rng = random.Random(42)
    stable = [10.0 + rng.uniform(-0.5, 0.5) for _ in range(120)]
    out = cqr_aci_replay.cqr_aci_offline_replay(stable)
    assert out["replay_status"] == "cqr_plus_aci_offline_replayed"
    assert out["empirical_coverage"] >= 0.8
    assert out["pinball_ratio_to_fixed_cqr"] is not None
    assert out["alpha_bound_guard"]["clamped_within_bounds"] is True
    assert out["conditional_coverage_guaranteed"] is False
    assert out["interval_usable"] is False
    assert out["decision_usable"] is False
    assert out["release_allowed"] is False


def test_domain_router_tool_subsets_are_real_and_readonly():
    root = Path(__file__).resolve().parents[1]
    real_tools: set[str] = set()
    for path in (root / "app" / "tools").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "ToolDefinition":
                for kw in node.keywords:
                    if kw.arg == "name" and isinstance(kw.value, ast.Constant):
                        real_tools.add(str(kw.value.value))
            if isinstance(node, ast.Tuple) and len(node.elts) >= 2:
                first = node.elts[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str) and first.value.startswith(("forecast_", "suggest_")):
                    real_tools.add(first.value)
    # 动态定义工具由显式名称补充校验。
    real_tools.update({"forecast_demand", "stockout_risk", "replenishment_suggestion", "transfer_suggestion", "suggest_pick_path"})
    for tools in domain_router.DOMAIN_TOOL_SUBSETS.values():
        assert set(tools) <= real_tools
    route = domain_router.route_domain_request("查询库存并推荐波次")
    assert route["selected_domain"] == "collaborative_ops"
    assert route["ambiguous"] is False
    assert route["runtime_enforced"] is False
    assert route["orchestrator_behavior_unchanged"] is True
    assert route["auto_approval_allowed"] is False
    assert route["decision_usable"] is False
    assert route["release_allowed"] is False
