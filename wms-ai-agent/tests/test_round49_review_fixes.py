"""第 49 轮：历史复审基线剩余 7 项 + 仿真模型假设的代码级硬收口回归。

覆盖：
1. 预测契约 decision_usable / confidence / unpredicted 行（不再静默丢覆盖缺口）
2. forecast_labor 数据不足标 insufficient_data 且 suggested_headcount=null
3. 参数敏感性属性测试（区分「数据太小」与「参数未接进评分」）
4. 权重来源与校准状态外置并在 meta 可见
5. 契约漂移 CI 门禁（改 JSON 未 sync 即失败）
6. 紧急事件绕过 trigger_proactive 冷却
7. 仓库白名单空 = fail-closed；postcheck 缺失 = fail-closed
8. 仿真 model_assumptions 结构化输出与文本可见
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.algorithms.intelligence import forecast_labor, predict_fulfillment_risk
from app.algorithms.params import algorithm_meta, load_algorithm_params
from app.algorithms.forecast_quality import apply_degradation, evaluate_forecast_quality
from app.algorithms.reslot import suggest_reslot
from app.algorithms.slotting import suggest_locations
from app.audit.config import ExecutionConfig, StartupConfigError
from app.audit.executor import ApiExecutor, ExecutionOutcome
from app.domain.models import (
    FulfillmentOrder,
    Location,
    LocationOccupancy,
    OutboundOrder,
    OutboundOrderLine,
    Sku,
    StockMovement,
)
from app.security import Principal, require_auth_for_api_mode
from app.simulation.engine import compare_scenarios, run_simulation
from app.tools.simulation_tools import _summary_simulation

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent


def _movements() -> list[StockMovement]:
    now = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
    # 三个 SKU 在训练期（前 45 天）有规律出库，留出期（后 14 天）爆发；
    # 第四个 SKU 仅在留出期出库，训练期无信号 → 必须显式输出 unpredicted 行。
    rows: list[StockMovement] = []
    for day in range(60, 0, -1):
        occurred = now - timedelta(days=day)
        for sku_id in (1, 2, 3):
            if day % 3 == 0:
                rows.append(
                    StockMovement(
                        id=len(rows) + 1,
                        sku_id=sku_id,
                        sku_code=f"SKU-{sku_id}",
                        quantity=Decimal("10"),
                        occurred_at=occurred,
                        movement_type="SALES_OUT",
                    )
                )
    for sku_id in (1, 2, 3):
        rows.append(
            StockMovement(
                id=len(rows) + 1,
                sku_id=sku_id,
                sku_code=f"SKU-{sku_id}",
                quantity=Decimal("500"),
                occurred_at=now - timedelta(days=2),
                movement_type="SALES_OUT",
            )
        )
    rows.append(
        StockMovement(
            id=len(rows) + 1,
            sku_id=4,
            sku_code="SKU-4",
            quantity=Decimal("485"),
            occurred_at=now - timedelta(days=1),
            movement_type="SALES_OUT",
        )
    )
    return rows


def test_prediction_decision_usable_and_unpredicted_rows() -> None:
    """1.1：结构化 decision_usable 进契约，覆盖缺口 SKU 显式 unpredicted 行。"""
    movements = _movements()
    as_of = max(m.occurred_at for m in movements if m.occurred_at)
    quality = evaluate_forecast_quality(movements, as_of)
    assert quality["status"] == "ok"
    assert quality["degraded"] is True
    assert quality["unpredicted_count"] >= 1
    assert any(row["sku_code"] == "SKU-4" for row in quality["unpredicted_skus"])
    assert all(row["decision_usable"] is False for row in quality["by_sku"])
    # apply_degradation 无论是否降级都逐行定稿 decision_usable/confidence
    degraded = apply_degradation(
        [
            {
                "sku_id": 1,
                "sku_code": "SKU-1",
                "forecast_qty": "100.00",
                "horizon_days": 14,
                "confidence": "unknown",
                "decision_usable": None,
                "unpredicted": False,
            }
        ],
        quality,
        movements,
        as_of,
    )
    assert len(degraded) == 1
    assert degraded[0]["decision_usable"] is False
    assert degraded[0]["confidence"] == "low"
    assert degraded[0]["degraded"] is True
    # 无真实标签时不得声称可用
    no_label = apply_degradation(
        [{"sku_code": "SKU-1", "forecast_qty": "10.00", "horizon_days": 7,
          "confidence": "unknown", "decision_usable": None, "unpredicted": False}],
        {"status": "insufficient", "degraded": False},
        movements,
        as_of,
    )
    assert no_label[0]["decision_usable"] is False
    assert no_label[0]["confidence"] == "unknown"
    # 工具层输出应含 unpredicted 行；此处直接验证工具契约
    from app.tools.intelligence_tools import register_intelligence_tools
    from app.tools.registry import ToolRegistry

    class _Adapter:
        def analysis_movements(self, *args, **kwargs):
            return movements

    registry = register_intelligence_tools(ToolRegistry(), _Adapter())
    payload = asyncio.run(registry.call("forecast_demand", {"days": 14}))
    rows = payload["data"] if isinstance(payload, dict) else payload.data
    assert all("decision_usable" in row and "confidence" in row for row in rows)
    assert any(row.get("unpredicted") is True and row.get("forecast_qty") is None for row in rows)


def test_forecast_labor_insufficient_data_not_zero() -> None:
    """3.10：数据不足不得输出 suggested_headcount=0 误导为「不需要人」。"""
    empty = forecast_labor([], [], days=7)
    assert empty["data_status"] == "insufficient_data"
    assert empty["suggested_headcount"] is None
    assert empty["insufficient_data_reason"] and "不得解读为不需要人" in empty["no_demand_note"]
    now = datetime(2026, 12, 20, 10, 0)
    orders = [FulfillmentOrder(id=1, order_no="O1", created_at=now)]
    ok = forecast_labor(orders, [], days=7, params={"weight_per_order": 0.5})
    assert ok["data_status"] == "ok" and ok["suggested_headcount"] > 0


def test_parameter_sensitivity_properties() -> None:
    """1.3：构造参数必然改变评分/排序的最小用例，证伪「参数没接进评分」。"""
    sku = Sku(id=1, code="S1", name="S1", category_id=7, weight=Decimal("5"),
              length=Decimal("10"), width=Decimal("10"), height=Decimal("10"))
    locs = [
        Location(id=1, code="L-A", warehouse_id=1, row_no=1, col_no=2,
                 status="AVAILABLE", max_weight=Decimal("1000"), max_volume=Decimal("1000000")),
        Location(id=2, code="L-B", warehouse_id=1, row_no=1, col_no=1,
                 status="AVAILABLE", max_weight=Decimal("1000"), max_volume=Decimal("1000000")),
    ]
    occ = [LocationOccupancy(location_id=1, sku_id=2, quantity=Decimal("1"))]
    affinity = {1: {2}}
    freq = {1: Decimal("100")}
    # 注意：affinity 命中必然伴随「库位已被其他物料占用」软否决，TOP1 受安全排序保护；
    # 属性断言参数真实进入评分（score + coi_diagnostic），不把业务软否决误判为参数失灵。
    coi_zero = suggest_locations(sku, locs, occ, strategy="COI", sku_categories={2: 7},
                                 affinity_locations=affinity, order_frequency=freq,
                                 params={"affinity_bonus": 0, "coi_weight": 0})
    high = suggest_locations(sku, locs, occ, strategy="COI", sku_categories={2: 7},
                             affinity_locations=affinity, order_frequency=freq,
                             params={"affinity_bonus": 40, "coi_weight": 0})
    by_code_zero = {row.location_code: row.score for row in coi_zero}
    by_code_high = {row.location_code: row.score for row in high}
    assert by_code_zero["L-A"] != by_code_high["L-A"], "affinity_bonus 必须真实进入评分"
    aff_row = next(row for row in high if row.location_code == "L-A")
    assert any("混放" in risk for risk in aff_row.risks), "软否决保护仍生效"
    coi_high = suggest_locations(sku, locs, occ, strategy="COI", sku_categories={2: 7},
                                 affinity_locations=affinity, order_frequency=freq,
                                 params={"affinity_bonus": 0, "coi_weight": 1000})
    assert coi_zero[0].score != coi_high[0].score, "coi_weight 必须真实进入评分"
    assert coi_high[0].coi_diagnostic["coi_component"] > 0

    now = datetime(2026, 12, 20, 10, 0)
    heavy_sku = Sku(id=1, code="S1", name="S1", weight=Decimal("30"),
                    length=Decimal("10"), width=Decimal("10"), height=Decimal("10"))
    moves = [StockMovement(id=1, sku_id=1, sku_code="S1", quantity=Decimal("10"),
                           occurred_at=now, movement_type="SALES_OUT")]
    # 近而高层 vs 远而低层：layer_penalty 从 0→100 必须翻转重货推荐库位
    rlocs = [
        Location(id=1, code="L-NEAR-HIGH", warehouse_id=1, row_no=1, col_no=1, layer_no=4,
                 status="AVAILABLE", max_weight=Decimal("1000"), max_volume=Decimal("1000000")),
        Location(id=2, code="L-FAR-LOW", warehouse_id=1, row_no=1, col_no=5, layer_no=1,
                 status="AVAILABLE", max_weight=Decimal("1000"), max_volume=Decimal("1000000")),
    ]
    r_low = suggest_reslot(moves, [heavy_sku], rlocs,
                           params={"heavy_weight_kg": 5, "layer_penalty": 0, "asrs_distance_model": "2d", "asrs_uncalibrated_policy": "warn"})
    r_high = suggest_reslot(moves, [heavy_sku], rlocs,
                            params={"heavy_weight_kg": 1000, "layer_penalty": 0, "asrs_distance_model": "2d", "asrs_uncalibrated_policy": "warn"})
    assert [s.reason for s in r_low.suggestions] != [s.reason for s in r_high.suggestions], (
        "heavy_weight_kg 必须改变重货判定与推荐理由"
    )
    p_zero = suggest_reslot(moves, [heavy_sku], rlocs,
                            params={"heavy_weight_kg": 20, "layer_penalty": 0, "asrs_distance_model": "2d", "asrs_uncalibrated_policy": "warn"})
    p_big = suggest_reslot(moves, [heavy_sku], rlocs,
                           params={"heavy_weight_kg": 20, "layer_penalty": 100, "asrs_distance_model": "2d", "asrs_uncalibrated_policy": "warn"})
    assert p_zero.suggestions[0].suggested_location != p_big.suggestions[0].suggested_location, (
        "layer_penalty 必须能翻转重货推荐库位"
    )
    orders = [FulfillmentOrder(id=1, order_no="O1", status=2, priority=1,
                               plan_time=now - timedelta(hours=36), ship_time=now,
                               created_at=now)]
    r12 = predict_fulfillment_risk(orders, params={"high_delay_hours": 12})
    r48 = predict_fulfillment_risk(orders, params={"high_delay_hours": 48})
    assert [x.get("risk_level") for x in r12] != [x.get("risk_level") for x in r48], (
        "high_delay_hours 必须改变延迟风险分级"
    )


def test_weight_calibration_meta_and_config() -> None:
    """2.1：手调权重来源与 calibrated=false 随算法 meta 机器可见。"""
    cfg = load_algorithm_params().get("weight_calibration") or {}
    assert cfg.get("calibrated") is False
    assert cfg.get("source") == "expert_guess"
    assert cfg.get("signoff_required") is True
    meta = algorithm_meta()
    assert meta["weight_calibration"]["calibrated"] is False
    assert meta["weight_calibration"]["source"] == "expert_guess"
    assert "权重未校准" in meta["weight_calibration"]["display_text"]


def test_contract_drift_ci_gate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """4：契约漂移 CI —— 改 JSON 未 sync 即失败。"""
    sys.path.insert(0, str(ROOT / "scripts"))
    import generate_contract_clients as gcc

    r = subprocess.run([sys.executable, str(ROOT / "scripts/generate_contract_clients.py"), "--check"],
                       cwd=ROOT, capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "[contract-drift] PASS" in r.stdout
    drifted = tmp_path / "contract.generated.ts"
    drifted.write_text("// stale\n", encoding="utf-8")
    monkeypatch.setattr(gcc, "OUTPUT", drifted)
    data = json.loads(gcc.CONTRACT.read_text(encoding="utf-8"))
    assert gcc.check_drift(data) == 1
    wf = (REPO / ".github/workflows/ai-agent-ci.yml").read_text(encoding="utf-8")
    assert "generate_contract_clients.py --check" in wf


def test_urgent_event_bypasses_cooldown(monkeypatch: pytest.MonkeyPatch) -> None:
    """2.5：紧急事件绕过 trigger_proactive 冷却，普通事件仍受限。"""
    import app.main as main_mod

    monkeypatch.setenv("AI_EVENT_TRIGGER_COOLDOWN_SECONDS", "3600")
    main_mod._last_proactive_trigger_at = 0.0
    assert main_mod._proactive_trigger_allowed() is True
    assert main_mod._proactive_trigger_allowed() is False
    assert main_mod._proactive_trigger_allowed(bypass_cooldown=True) is True
    assert "urgent: bool" in (ROOT / "app/main.py").read_text(encoding="utf-8")


def test_warehouse_whitelist_empty_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    """2.4：空仓库白名单不再等于服务级全仓。"""
    monkeypatch.setenv("AI_AUTH_MODE", "static")
    monkeypatch.setenv("AI_API_TOKENS", json.dumps({"t": {"roles": ["admin"]}}))
    with pytest.raises(RuntimeError, match="未声明非空 warehouses"):
        require_auth_for_api_mode("api")
    monkeypatch.setenv("AI_API_TOKENS", json.dumps({"t": {"roles": ["admin"], "warehouses": ["WH01"]}}))
    require_auth_for_api_mode("api")
    assert Principal(user="u", roles=frozenset({"read"}), warehouses=()).allows_warehouse("WH01") is False


def test_postcheck_missing_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    """3.5/4：api 模式 postcheck 缺失禁止启动与写库。"""
    monkeypatch.setenv("WMS_API_TOKEN", "dummy")
    cfg = ExecutionConfig.from_yaml(ROOT / "config/execution.api_realtime.yaml")
    cfg.validate_startup()
    raw = cfg.raw
    raw["api"] = dict(raw["api"])
    raw["api"].pop("postcheck", None)
    for spec in (raw["api"].get("endpoints") or {}).values():
        if isinstance(spec, dict):
            spec.pop("postcheck", None)
    broken = ExecutionConfig(mode="api", raw=raw)
    with pytest.raises(StartupConfigError, match="postcheck"):
        broken.validate_startup()
    # 执行器写前拦截：直接构造无 postcheck 的 api 配置，断言不发写请求
    minimal = ExecutionConfig(mode="api", raw={
        "api": {
            "base_url": "http://mock.local",
            "execution_requires_postcheck": True,
            "endpoints": {"suggest_replenishment": {"path": "/write", "http_method": "POST"}},
        },
        "sql": {"enabled": False, "whitelist": {}, "mappings": {}},
    })

    def _must_not_call(*args, **kwargs):
        raise AssertionError("postcheck 缺失时不得发起任何写请求")

    class _EmptyTraceStore:
        def execution_traces(self, suggestion_id):
            return []

    monkeypatch.setattr("app.audit.executor.httpx.request", _must_not_call)
    outcome = ApiExecutor(minimal, _EmptyTraceStore()).execute(
        {"id": 99, "suggestion_type": "suggest_replenishment", "content": {}},
        override_token="test-approver-token",
    )
    assert outcome.status == "failed"
    assert outcome.detail["postcheck_fail_closed"] is True


def test_simulation_model_assumptions_visible() -> None:
    """1.4：仿真模型假设结构化输出且文本可见，禁止把估算当现场承诺。"""
    now = datetime(2026, 12, 20, 10, 0)
    orders = [OutboundOrder(
        id=1, order_no="O1", warehouse_code="WH1", priority=2,
        lines=[OutboundOrderLine(sku_id=1, sku_code="S1", quantity=Decimal("5"),
                                 location_code="L1", location_source="pick_task_detail",
                                 volume_cm3=Decimal("1000"), weight_kg=Decimal("2"))],
    )]
    locations = [Location(id=1, code="L1", warehouse_id=1, row_no=1, col_no=1,
                          status="AVAILABLE", max_weight=Decimal("1000"))]
    result = run_simulation(orders=orders, locations=locations, devices=[], warehouse_code="WH1")
    a = result["model_assumptions"]
    assert a["no_lift"] is True and a["multi_layer_mapf"] is False
    assert a["station_zero_queue"] is True and a["calibrated"] is False
    assert "不得作为现场完工时间承诺" in a["disclaimer"]
    assert "模型假设" in _summary_simulation(result)
    cmp = compare_scenarios(result, result)
    assert cmp["model_assumptions"] == a
