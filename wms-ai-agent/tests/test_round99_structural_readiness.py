"""第99轮：三项结构性上限的代码侧可选预备回归真值表。

- 节点耦合式 Branch-and-Price 可选主求解器（默认关闭、完备性状态机、预算降级）；
- CQR+ACI 可选区间后端（默认关闭、统计功效与稀疏尺度双门禁、interval_usable 恒假）；
- EP1 编排器可选消费数据通路（默认 off、双闸门、LLM messages 不变）。
"""
from __future__ import annotations

import math
import random
from pathlib import Path

import pytest

from app.agent import ep1_context_channel
from app.forecast.cqr_aci_backend import cqr_aci_interval_backend
from app.optimization import wave_exact
from app.optimization.exact_node_coupled_bnp import solve_waves_with_optional_bnp_coupling
from app.optimization.solver_policy import probe_optional_dependency

ROOT = Path(__file__).resolve().parents[1]


def _scipy_available() -> bool:
    return probe_optional_dependency("scipy", "1.15.2", "scipy.optimize")["status"] == "available_pinned"


def _fractional_case():
    cap = wave_exact._cap_items({
        "max_orders": 2, "max_quantity": 12,
        "max_volume_cm3": 10000, "max_weight_kg": 10000,
    })
    rows = [
        {"order_no": f"O{i}", "sku": "A", "quantity": 6, "volume_cm3": 1, "weight_kg": 1, "coords": (i, 0)}
        for i in range(3)
    ]
    clean, _ = wave_exact._normalize_items(rows, cap)
    return clean, cap, wave_exact._affinity_matrix(clean)


def test_policy_defaults_keep_all_three_optional_preparations_disabled():
    text = (ROOT / "config" / "algorithm_solver_policy.yaml").read_text(encoding="utf-8")
    assert "node_coupled_exact_bnp:\n    enabled: false" in text
    assert "cqr_aci_interval_backend:\n    enabled: false" in text


def test_node_coupled_bnp_default_disabled_never_claims_optimality():
    items, cap, affinity = _fractional_case()
    out = solve_waves_with_optional_bnp_coupling(items, cap, affinity, lb=1, ub=3)
    assert out["coupling_mode"] == "disabled"
    assert out["proof_status"] == "disabled_by_policy"
    assert out["global_lower_bound_untouched"] is True
    assert out["optimality_claim"] is False
    assert out["ub_adopted_by_solver"] is False
    assert out["decision_usable"] is False
    assert out["release_allowed"] is False


@pytest.mark.skipif(not _scipy_available(), reason="需要白名单固定版本 scipy==1.15.2（HiGHS）")
def test_node_coupled_bnp_proves_complete_branch_tree_with_zero_violations():
    items, cap, affinity = _fractional_case()
    out = solve_waves_with_optional_bnp_coupling(
        items, cap, affinity, lb=1, ub=3,
        policy={"node_coupled_exact_bnp": {"enabled": True, "max_nodes": 64}},
    )
    assert out["proof_status"] == "proven_optimal"
    assert out["nodes_explored"] >= 3
    assert out["pruned_by_bound"] >= 2
    assert out["global_lower_bound_after"] == 2
    assert out["optimality_claim"] is True
    assert out["ub_adopted_by_solver"] is True
    assert out["strict_improvement"] is True
    assert wave_exact._audit_constraints(out["best_waves"], list(items), cap) == []
    assert out["decision_usable"] is False and out["release_allowed"] is False


@pytest.mark.skipif(not _scipy_available(), reason="需要白名单固定版本 scipy==1.15.2（HiGHS）")
def test_node_coupled_bnp_budget_exhaustion_never_lifts_lower_bound():
    items, cap, affinity = _fractional_case()
    out = solve_waves_with_optional_bnp_coupling(
        items, cap, affinity, lb=1, ub=3,
        policy={"node_coupled_exact_bnp": {"enabled": True, "max_nodes": 1}},
    )
    assert out["proof_status"] == "proof_incomplete_budget_exhausted"
    assert out["open_nodes_at_exit"] >= 1
    assert out["global_lower_bound_untouched"] is True
    assert out["global_lower_bound_after"] == 1
    assert out["optimality_claim"] is False
    assert out["ub_adopted_by_solver"] is False


def test_cqr_aci_backend_default_off_and_power_and_sparsity_gates():
    rng = random.Random(42)
    series = [10.0 + rng.uniform(-0.5, 0.5) for _ in range(120)]
    off = cqr_aci_interval_backend(series)
    assert off["backend_status"] == "disabled_by_default"
    assert off["interval_usable"] is False
    assert off["decision_usable"] is False
    for origin in ("synthetic", "simulated", "rehearsal", "offline_sample", "unknown"):
        r = cqr_aci_interval_backend(series, enabled=True, dataset_origin=origin)
        assert r["backend_status"] == "blocked_by_statistical_power_gate"
        assert r["interval_usable"] is False
    short = cqr_aci_interval_backend(series[:30], enabled=True, dataset_origin="real_execution")
    assert short["reason"] == "INSUFFICIENT_REAL_DAYS_LT_8_WEEKS"
    sparse = cqr_aci_interval_backend([0.0] * 80 + [1000.0] * 2, enabled=True, dataset_origin="real_execution")
    assert sparse["backend_status"] == "blocked_by_sparsity_guard"


@pytest.mark.skipif(not _scipy_available(), reason="需要白名单固定版本 scipy==1.15.2")
def test_cqr_aci_backend_replay_still_refuses_interval_usable():
    rng = random.Random(42)
    series = [10.0 + rng.uniform(-0.5, 0.5) for _ in range(120)]
    out = cqr_aci_interval_backend(series, enabled=True, dataset_origin="real_execution")
    assert out["backend_status"] == "replayed_l1_only"
    assert out["replay_status"] == "cqr_plus_aci_offline_replayed"
    assert out["interval_usable"] is False
    assert out["decision_usable"] is False
    assert out["release_allowed"] is False
    assert out["conditional_coverage_guaranteed"] is False


def test_ep1_channel_default_off_and_dual_gates():
    assert ep1_context_channel.ep1_context_channel([]) is None
    invalid = ep1_context_channel.ep1_context_channel([], env={"WMS_EP1_CONTEXT_CHANNEL": "bogus"})
    assert invalid["channel_status"] == "invalid_mode_fail_closed"
    assert invalid["orchestrator_messages_unchanged"] is True
    blocked = ep1_context_channel.ep1_context_channel(
        [], env={"WMS_EP1_CONTEXT_CHANNEL": "consume_summary"}
    )
    assert blocked["channel_status"] == "blocked_by_config_gate"
    assert blocked["orchestrator_context_consumed"] is False


@pytest.mark.parametrize("mode", ["observe_only", "consume_summary"])
def test_ep1_channel_projection_never_changes_orchestrator_messages(mode):
    cfg = {"ep1_context_channel": {"enabled": True}}
    out = ep1_context_channel.ep1_context_channel(
        [], env={"WMS_EP1_CONTEXT_CHANNEL": mode}, config=cfg
    )
    assert out["channel_status"] == "optional_channel_ready_l1_only"
    assert out["effective_mode"] == mode
    assert out["projection"]["full_tool_results_in_context"] is False
    assert out["orchestrator_messages_unchanged"] is True
    assert out["orchestrator_context_consumed"] is False
    assert out["ep1_orchestrator_integrated"] is False
    assert out["runtime_enforced"] is False
    assert out["production_adoption_allowed"] is False
    assert out["decision_usable"] is False and out["release_allowed"] is False


def test_forecast_demand_meta_exposes_disabled_backend_without_changing_data():
    from app.tools.intelligence_tools import register_intelligence_tools
    from app.tools.registry import ToolRegistry

    class _FakeAdapter:
        def analysis_movements(self, **kwargs):
            return []

        def query_inventory(self, **kwargs):
            return []

    import asyncio

    registry = register_intelligence_tools(ToolRegistry(), _FakeAdapter())
    out = asyncio.run(registry.call("forecast_demand", {"sku_code": None, "days": 7}))
    assert out["ok"] is True
    backend = out["meta"]["cqr_aci_interval_backend"]
    assert backend["backend_status"] == "disabled_by_default"
    assert backend["interval_usable"] is False
    assert out["meta"]["forecast_quality"]["status"] == "insufficient"
