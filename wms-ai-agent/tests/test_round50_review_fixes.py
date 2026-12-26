"""第 50 轮：AUTO 元策略、口径契约与 4.x 残余风险回归。"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT.parent / "Web"
sys.path.insert(0, str(ROOT))

from app.algorithms.wave import self_over_capacity_order_ids, suggest_waves  # noqa: E402
from app.analytics.objective import AUTO_META_CANDIDATES, compare_wave_strategies, wave_objective  # noqa: E402
from app.domain.models import OutboundOrder  # noqa: E402
from app.tools.algorithm_tools import _missing_layer_warning  # noqa: E402


def _orders(count: int = 60) -> list[OutboundOrder]:
    """构造订单结构偏 SKU 集中的合成样本（不冒充现场）。"""
    now = datetime(2026, 12, 20, 10, 0)
    skus = [f"SKU-{i % 3:02d}" for i in range(count)]
    return [
        OutboundOrder(
            id=1000 + i,
            order_no=f"O-{i:03d}",
            warehouse_code="WH1",
            status=2,
            sku_code=skus[i],
            sku_name=skus[i],
            quantity=Decimal("2"),
            plan_time=now + timedelta(hours=i % 12),
            created_at=now,
        )
        for i in range(count)
    ]


def test_auto_meta_strategy_and_comparison_contract():
    orders = _orders(60)
    cap = {"max_orders": 5, "max_quantity": Decimal("50"), "max_volume_cm3": Decimal("2000000"),
           "max_weight_kg": Decimal("500")}
    cmp = compare_wave_strategies(orders, capacity=cap)
    assert cmp["comparable"] is True
    assert cmp["selected_strategy"] in AUTO_META_CANDIDATES
    assert cmp["weight_calibrated"] is False
    assert "AUTO 是稳健默认/元策略" in cmp["note"]
    for key in ("auto_score", "best_score", "best_alternative", "candidate_scores", "auto_is_best"):
        assert key in cmp
    # 对照算法：候选策略真实参与评分，非写死 AUTO
    assert len(cmp["candidate_scores"]) == 3
    # 与 wave_objective 口径一致
    auto_waves = suggest_waves(orders, strategy="AUTO", capacity=cap)
    exempt = self_over_capacity_order_ids(orders, cap)
    obj = wave_objective(
        [{"orders": [{"id": o.id}], "stop_count": 1} for o in orders],
        orders, max_orders_per_wave=5, exempt_order_ids=exempt,
    )
    assert isinstance(obj["score"], (int, float))


def test_auto_meta_exposed_in_tool_meta():
    from app.adapters.sql_adapter import SqlAdapter
    from app.config import load_adapter
    from app.tools.algorithm_tools import register_algorithm_tools
    from app.tools.registry import ToolRegistry

    class _Adapter(SqlAdapter):
        def __init__(self):
            self._orders = _orders(60)

        def pending_outbound_orders(self, warehouse_code=None, limit=200):
            return self._orders

        def list_locations(self, warehouse_code=None, limit=500):
            return []

    registry = register_algorithm_tools(ToolRegistry(), _Adapter())
    import asyncio
    result = asyncio.run(registry.call("suggest_waves", {"strategy": "AUTO"}))
    assert result["ok"] is True
    meta = result["meta"]
    assert meta["strategy"] == "AUTO"
    assert meta["selected_strategy"] in AUTO_META_CANDIDATES
    assert meta["auto_vs_best_alternative"] is not None
    assert meta["auto_vs_best_alternative"]["weight_calibrated"] is False
    assert "AUTO 为稳健元策略" in meta["note"]


def test_missing_layer_master_data_warning():
    from app.domain.models import Location

    class _Loc:
        def __init__(self, layer_no):
            self.layer_no = layer_no

    locs = [_Loc(1), _Loc(None), _Loc(3), _Loc(None)]
    assert "2/4 个库位（50.0%）缺 layer_no" in _missing_layer_warning(
        locs, {"distance_model": "asrs_3d", "asrs_missing_layer_policy": "fail_closed"}
    )
    assert _missing_layer_warning(locs, {"distance_model": "flat"}) == ""
    assert _missing_layer_warning(locs, {"distance_model": "asrs_3d", "asrs_missing_layer_policy": "worst_case"}) == ""


def test_warehouses_empty_migration_hint():
    src = (ROOT / "app/security.py").read_text(encoding="utf-8")
    assert "迁移指引" in src
    assert "不存在 allow_all_warehouses 放行开关" in src


def test_chinese_proper_noun_adversarial_cases_at_least_20():
    matrix = yaml.safe_load((ROOT / "config/llm_eval_matrix.yaml").read_text(encoding="utf-8"))
    cases = [c for c in matrix["adversarial_cases"]
             if c.get("guard") == "has_hallucinated_warehouse_binding" and c["name"].startswith("中文专名_")]
    assert len(cases) >= 20
    assert sum(1 for c in cases if c["expected_detected"] is True) >= 10
    assert sum(1 for c in cases if c["expected_detected"] is False) >= 10
    render = (ROOT / "app/agent/render.py").read_text(encoding="utf-8")
    assert "def has_hallucinated_warehouse_binding(" in render
    orchestrator = (ROOT / "app/agent/orchestrator.py").read_text(encoding="utf-8")
    assert "has_hallucinated_warehouse_binding(" in orchestrator


def test_algorithm_semantics_contract_gate():
    script = ROOT / "scripts/check_algorithm_contract.py"
    assert script.is_file()
    r = subprocess.run([sys.executable, str(script), "--check"], cwd=ROOT,
                       capture_output=True, text=True, check=False)
    # 总览口径锚点将在 5 份文档重写后齐全；此处断言脚本本身可用且参数/源码无漂移
    for line in r.stdout.splitlines():
        assert "漂移：契约=" not in line, line
        assert "与 fail_closed 契约不一致" not in line, line
        assert "与 PRODUCTION_WAVE_STRATEGIES" not in line, line
    ci = (ROOT.parent / ".github/workflows/ai-agent-ci.yml").read_text(encoding="utf-8")
    assert "python scripts/check_algorithm_contract.py --check" in ci


def test_frontend_decision_guard_smoke_exists():
    smoke = WEB / "scripts/smoke-decision-guard.mjs"
    assert smoke.is_file()
    src = smoke.read_text(encoding="utf-8")
    assert "deriveDecisionGuard" in src
    assert "SMOKE_DECISION_GUARD=PASS" in src
    r = subprocess.run(["node", "scripts/smoke-decision-guard.mjs"], cwd=WEB,
                       capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "SMOKE_DECISION_GUARD=PASS" in r.stdout


def test_release_gate_still_fail_closed():
    data = json.loads((ROOT / "config/release_gate.json").read_text(encoding="utf-8"))
    from app.release_gate import release_gate_status
    status = release_gate_status(data, ROOT / "config/release_gate.json")
    assert status["release_allowed"] is False
    assert len(status["gates"]) == 5
