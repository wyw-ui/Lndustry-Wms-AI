"""第 56 轮：SAVINGS 与 SEED 同等待遇 + P1-1~P1-5 逐条机器回归。

覆盖：
- P1-1 SAVINGS 自动降级阈值（连续 ≥2 批劣于 AUTO >10% → diagnostic_only）；
  前端默认隐藏/标实验仅诊断、后端每次返回显式 warning；报告单列 SAVINGS vs AUTO。
- P1-2 weights.max_urgent_count / uncovered_weight_mode / weight_floor_applied 可观测，
  跨批 score 禁止直比。
- P1-3 大单量漏单一票否决风险披露与可选上限。
- P1-4 合成数据只证明框架弹性，不是客户精度承诺。
- P1-5 站台零排队 / AGV 不敏感保留项。
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))

from app.algorithms.wave import (  # noqa: E402
    DIAGNOSTIC_WAVE_STRATEGIES,
    PRODUCTION_WAVE_STRATEGIES,
    SAVINGS_DEMOTION_MIN_CONSECUTIVE_BATCHES,
    SAVINGS_DEMOTION_STATUS,
    SAVINGS_DEMOTION_THRESHOLD_PCT,
    evaluate_savings_demotion,
    suggest_waves,
)
from app.analytics.objective import (  # noqa: E402
    compare_objectives,
    compare_wave_strategies,
    wave_objective,
)
from app.domain.models import OutboundOrder  # noqa: E402


def _orders(count: int, urgent: bool = True) -> list[OutboundOrder]:
    base = datetime(2026, 12, 1, 8, 0)
    return [
        OutboundOrder(
            id=i, order_no=f"R56-{i:03d}", warehouse_id=1, warehouse_code="WH1",
            status=2, priority=1,
            plan_time=base + timedelta(minutes=i) if urgent else None,
            lines=[],
        )
        for i in range(1, count + 1)
    ]


def test_p11_savings_demotion_threshold_is_consecutive_and_contract_aligned():
    contract = yaml.safe_load((ROOT / "config/algorithm_contract.yaml").read_text(encoding="utf-8"))
    dem = contract["wave"]["savings_demotion"]
    assert dem["threshold_pct"] == SAVINGS_DEMOTION_THRESHOLD_PCT == 10.0
    assert dem["min_consecutive_batches"] == SAVINGS_DEMOTION_MIN_CONSECUTIVE_BATCHES == 2
    assert dem["status"] == SAVINGS_DEMOTION_STATUS == "diagnostic_only"
    assert dem["business_signoff_required"] is True
    assert "节约步行优先" in dem["scenario_signoff_question"]
    assert set(contract["wave"]["diagnostic_strategies"]) == set(DIAGNOSTIC_WAVE_STRATEGIES)
    assert "SAVINGS" not in PRODUCTION_WAVE_STRATEGIES

    # 60 单 -5.1% 打断连续性；150/300 连续两批 >10% → 降级
    verdict = evaluate_savings_demotion({"60": -5.1, "150": 18.1, "300": 14.4, "500": 6.0})
    assert verdict["demoted"] is True
    assert verdict["status"] == "diagnostic_only"
    assert verdict["recommended_for_default"] is False
    assert verdict["max_consecutive_batches_over_threshold"] == 2
    assert verdict["batches_over_threshold"] == ["150", "300"]
    # 非连续两批不降级
    assert evaluate_savings_demotion({"150": 18.1, "300": 5.0, "500": 14.0})["demoted"] is False
    # 恰好等于阈值不触发（严格大于）
    assert evaluate_savings_demotion({"150": 10.0, "300": 10.1})["demoted"] is False


def test_p11_algorithm_layer_warns_on_every_savings_call():
    waves = suggest_waves(_orders(8), strategy="SAVINGS")
    assert waves
    assert any("仅诊断策略" in w for w in waves[0].warnings)
    assert any("业务签字" in w for w in waves[0].warnings)
    assert any("CLARKE_WRIGHT_SAVINGS" in b for b in waves[0].clustering_basis)


def test_p11_backend_warning_and_scenarios_expose_demotion():
    import asyncio
    from app.main import simulation_scenarios

    scenarios = asyncio.run(simulation_scenarios())
    assert set(scenarios["production_wave_strategies"]) == set(PRODUCTION_WAVE_STRATEGIES)
    assert "SAVINGS" in scenarios["diagnostic_wave_strategies"]
    assert scenarios["savings_demotion"]["demoted"] is True
    assert scenarios["savings_demotion"]["status"] == "diagnostic_only"

    # suggest_waves 工具层：SAVINGS 强制 warning + AUTO 对照 + 禁止自动审批
    from app.tools.algorithm_tools import register_algorithm_tools
    from app.adapters.sql_adapter import SqlAdapter
    from app.tools.registry import ToolRegistry

    class _FakeAdapter(SqlAdapter):
        def __init__(self):
            pass
        def pending_outbound_orders(self, warehouse_code=None):
            return _orders(8)
        def list_locations(self, warehouse_code=None, limit=500):
            return []

    registry = register_algorithm_tools(ToolRegistry(), _FakeAdapter())
    result = asyncio.run(registry.call("suggest_waves", {"strategy": "SAVINGS"}))
    assert result["ok"] is True
    meta = result["meta"]
    assert any("仅诊断策略" in w for w in meta["warnings"])
    assert meta["auto_approve_allowed"] is False
    assert meta["score_comparison"]["savings_demotion"]["demoted"] is True
    assert meta["cross_batch_score_comparison_forbidden"] is True
    assert meta["synthetic_evidence_notice"] == "合成数据只证明框架弹性，不是客户精度承诺"


def test_p12_weights_observable_and_cross_batch_score_blocked():
    orders = _orders(12)
    payload = [{"orders": [{"id": o.id} for o in orders[:6]], "stop_count": 6, "clustering_basis": []}]
    obj = wave_objective(payload, orders, max_orders_per_wave=5, exempt_order_ids=set())
    w = obj["weights"]
    for key in ("max_urgent_count", "uncovered_weight_mode", "weight_floor_applied"):
        assert key in w
    assert w["max_urgent_count"] == 4
    assert w["uncovered_weight_mode"] == "total_urgent"
    assert w["weight_floor_applied"] is False
    assert "weights.max_urgent_count" in obj["unit_note"]

    cmp = compare_wave_strategies(orders)
    assert cmp["weights"]["max_urgent_count"] == 4
    assert cmp["weights"]["uncovered_weight_mode"] == "total_urgent"
    assert cmp["weights"]["weight_floor_applied"] is False
    assert cmp["cross_batch_score_comparison_forbidden"] is True

    # 跨批 weight_floor_applied 不同 → 拒绝动态 score 直比
    base = {"score": 10.0, "weights": {"max_urgent_count": 1, "uncovered_weight_mode": "total_urgent",
                                       "weight_floor_applied": True}}
    cand = {"score": 10.0, "weights": {"max_urgent_count": 1, "uncovered_weight_mode": "total_urgent",
                                       "weight_floor_applied": False}}
    assert compare_objectives(base, cand)["comparable"] is False


def test_p13_large_batch_veto_risk_and_optional_cap():
    orders = _orders(120)
    payload = [{"orders": [{"id": o.id} for o in orders[:5]], "stop_count": 5, "clustering_basis": []}]
    obj = wave_objective(payload, orders, max_orders_per_wave=5, exempt_order_ids=set())
    assert obj["weights"]["large_batch_veto_risk"] is True
    assert "P1-3 大单量漏单一票否决风险" in obj["unit_note"]

    capped = wave_objective(
        payload, orders, max_orders_per_wave=5, exempt_order_ids=set(),
        params={"uncovered_weight_cap": 40.0},
    )
    assert capped["weights"]["uncovered"] == 40.0
    assert capped["weights"]["uncovered_weight_cap_applied"] is True
    assert capped["weights"]["uncovered_weight_raw"] > 40.0


def test_p14_p15_reports_and_frontend_disclose_boundaries():
    synthetic = (ROOT / "docs/当前评测与证据基线.md").read_text(encoding="utf-8")
    backtest = (ROOT / "docs/当前评测与证据基线.md").read_text(encoding="utf-8")
    for token in ("SAVINGS vs AUTO", "自动降级阈值", "total_walk_grid", "split_penalty",
                  "deadline_risk", "merge_penalty", "uncovered",
                  "合成数据只证明框架弹性，不是客户精度承诺", "站台队列", "AGV 台数不敏感"):
        assert token in synthetic, f"合成报告缺少 {token}"
    for token in ("SAVINGS vs AUTO", "weights.max_urgent_count", "uncovered_weight_mode",
                  "weight_floor_applied", "站台", "AGV", "合成数据只证明框架弹性，不是客户精度承诺"):
        assert token in backtest, f"回测报告缺少 {token}"

    raw = json.loads((ROOT / "docs/ai-fulltest/synthetic-stress-2026-12-21.json").read_text(encoding="utf-8"))
    assert raw["savings_demotion"]["demoted"] is True
    assert raw["disclaimer"].startswith("合成数据只证明框架弹性")

    panel = (REPO / "Web/src/views/wms/workbench/rack3d/SimulationPanel.vue").read_text(encoding="utf-8")
    twin = (REPO / "Web/src/views/wms/workbench/digitalTwin/index.vue").read_text(encoding="utf-8")
    guard = (REPO / "Web/src/utils/decisionGuard.ts").read_text(encoding="utf-8")
    assert "showExperimentalStrategies" in panel and "s !== 'SAVINGS'" in panel
    assert "production_wave_strategies" in twin and "实验/仅诊断" in twin
    for field in ("max_urgent_count", "uncovered_weight_mode", "weight_floor_applied"):
        assert field in guard
    assert "合成数据只证明框架弹性，不是客户精度承诺" in guard

    subprocess.run(["node", "scripts/smoke-decision-guard.mjs"], cwd=REPO / "Web", check=True,
                   capture_output=True, text=True)


def test_p05_and_p01_still_hold():
    params = yaml.safe_load((ROOT / "config/algorithm_params.yaml").read_text(encoding="utf-8"))
    assert 9 not in params["fulfillment"]["order_abnormal_statuses"]
    assert 9 in params["fulfillment"]["task_abnormal_statuses"]
    from app.audit.state import ALLOWED_TRANSITIONS, FAILED, PENDING

    assert ALLOWED_TRANSITIONS[FAILED]["retry"] == PENDING
    assert subprocess.run(
        [sys.executable, "scripts/generate_contract_clients.py", "--check"],
        cwd=ROOT, capture_output=True, text=True,
    ).returncode == 0
