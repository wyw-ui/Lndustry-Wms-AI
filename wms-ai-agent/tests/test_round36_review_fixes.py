"""第 36 轮深度算法/Agent 审查的可闭环项回归测试。

覆盖：TSB 初值、间歇需求 MASE/bias、巷道路径距离口径、aisle_axis 统一、
统计基线滚动留出、重排目标互斥与置信度量纲、数值-实体绑定防幻觉、异常脱敏。
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from app.agent.orchestrator import Orchestrator
from app.agent.render import has_hallucinated_binding
from app.algorithms.intelligence import detect_anomalies, suggest_pick_path, suggest_transfer
from app.algorithms.intermittent import (
    mean_baseline,
    method_comparison_matrix,
    tsb,
)
from app.algorithms.reslot import input_quality_confidence, suggest_reslot
from app.algorithms.wave import _physical_diagnostics
from app.domain.models import (
    Location,
    OutboundOrder,
    OutboundOrderLine,
    Sku,
    StockMovement,
    TaskRecord,
)


# ---------- A1/A2 间歇需求 ----------

def test_tsb_does_not_systematically_underestimate_on_short_windows():
    smooth = [5, 5, 6, 5, 5, 5, 6, 5, 5, 5, 6, 5, 5, 5]
    intermittent = [0, 5, 0, 0, 6, 0, 0, 0, 4, 0, 5, 0, 0, 6]
    for series in (smooth, intermittent):
        baseline = mean_baseline(series)
        pred = tsb(series)
        assert abs(pred - baseline) / baseline < 0.15  # 修复前低估约 47%-49%
    assert tsb(smooth, init_p=0.2) != tsb(smooth)


def test_method_comparison_matrix_exposes_bias_and_mase():
    series = {
        "S1": [5, 5, 6, 5, 5, 5, 6, 5, 5, 5, 6, 5, 5, 5],
        "I1": [0, 5, 0, 0, 6, 0, 0, 0, 4, 0, 5, 0, 0, 6],
    }
    matrix = method_comparison_matrix(series)
    assert matrix["status"] == "ok"
    assert "WMAPE" in matrix["note"] and "bias_pct" in matrix["note"] and "MASE" in matrix["note"]
    for payload in matrix["by_classification"].values():
        assert "best_by_mase" in payload and "routed_bias_pct" in payload
        for row in payload["methods"].values():
            assert "bias_pct" in row and "mase" in row


# ---------- A3/A4 路径与巷道 ----------

def _grid_locations() -> list[Location]:
    return [
        Location(id=i, code=f"K{i}", warehouse_id=1, row_no=r, col_no=c)
        for i, (r, c) in enumerate([(1, 1), (1, 2), (2, 1), (2, 2)], start=1)
    ]


def test_aisle_route_counts_anchor_and_uses_same_metric_as_nearest():
    locations = _grid_locations()
    nearest = suggest_pick_path("W1", locations, ["K2", "K3", "K4"], [], routing_strategy="NEAREST")
    s_shape = suggest_pick_path("W1", locations, ["K2", "K3", "K4"], [], routing_strategy="S_SHAPE")
    ret = suggest_pick_path("W1", locations, ["K2", "K3", "K4"], [], routing_strategy="RETURN")
    # 修复前 S_SHAPE=2.0（漏算锚点到首点，虚减 53%），现与 NEAREST 同口径可比
    assert s_shape["estimated_distance"]["value"] == nearest["estimated_distance"]["value"]
    assert ret["estimated_distance"]["value"] > nearest["estimated_distance"]["value"]
    assert "锚点起算" in s_shape["method"]


def test_aisle_axis_config_unifies_pick_path_and_physical_diagnostics():
    locations = _grid_locations()
    orders = [
        OutboundOrder(
            id=i, order_no=f"O{i}",
            lines=[OutboundOrderLine(sku_id=i, location_code=code)],
        )
        for i, code in enumerate(["K1", "K4"], start=1)
    ]
    coords = {loc.code: (float(loc.row_no), float(loc.col_no)) for loc in locations}
    diag_default = _physical_diagnostics(orders, coords, {"enabled": True})
    assert diag_default["aisle_axis"] == "row"
    assert any("默认轴不一致" in w for w in diag_default["warnings"])
    diag_unified = _physical_diagnostics(orders, coords, {"enabled": True, "aisle_axis": "col"})
    assert diag_unified["aisle_axis"] == "col"
    assert diag_unified["aisle_count"] == 2
    path_col = suggest_pick_path("W1", locations, ["K2", "K3"], [], routing_strategy="S_SHAPE")
    path_row = suggest_pick_path("W1", locations, ["K2", "K3"], [], routing_strategy="S_SHAPE",
                                 params={"aisle_axis": "row"})
    assert path_col["aisle_axis"] == "col" and path_row["aisle_axis"] == "row"
    assert path_col["ordered_locations"] == ["K3", "K2"]
    assert path_row["ordered_locations"] == ["K2", "K3"]


# ---------- A5 统计基线 ----------

def test_statistical_baseline_rolling_mode_detects_multiple_outliers():
    base = datetime(2026, 12, 1)
    minutes = [5] * 20 + [500, 5, 480, 5, 460]
    tasks = [
        TaskRecord(id=i + 1, task_no=f"T{i}", status=3, created_at=base,
                   finish_time=base + timedelta(minutes=value))
        for i, value in enumerate(minutes)
    ]
    cfg = {"statistical_baseline": {
        "enabled": True, "min_samples": 10, "duration_pct": 0.95,
        "mode": "rolling", "baseline_window": 10,
    }}
    findings = [f for f in detect_anomalies([], [], tasks, params=cfg)
                if f["type"] == "任务耗时异常（统计基线）"]
    assert len(findings) == 3
    assert all("滚动基线" in f["clue"] for f in findings)
    in_batch = [f for f in detect_anomalies([], [], tasks, params={
        "statistical_baseline": {"enabled": True, "min_samples": 10, "duration_pct": 0.95, "mode": "in_batch"}
    }) if f["type"] == "任务耗时异常（统计基线）"]
    assert len(in_batch) == 1 and "同批内" in in_batch[0]["clue"]


# ---------- A6/A7 重排 ----------

def test_reslot_does_not_recommend_same_target_to_multiple_skus():
    base = datetime(2026, 12, 1)
    skus = [Sku(id=i, code=f"SKU-{i}", name=f"物料{i}", weight=Decimal("1")) for i in range(1, 6)]
    locations = [
        Location(id=i, code=f"K{i:02d}", warehouse_id=1, row_no=1, col_no=i, status="AVAILABLE")
        for i in range(1, 5)
    ]
    movements = [
        StockMovement(id=i, sku_id=i, sku_code=f"SKU-{i}", movement_type="SALES_OUT",
                      direction=2, quantity=5, occurred_at=base + timedelta(days=i % 20))
        for i in range(1, 6)
    ]
    result = suggest_reslot(movements, skus, locations, top_n=5)
    targets = [s.suggested_location for s in result.suggestions]
    assert len(targets) == len(set(targets))  # 修复前 4 个 SKU 全部撞 K01
    assert any("未提供库位真实占用" in w for w in result.data_quality.warnings)
    assert any("撞同一库位" in n for n in result.data_quality.notes)


def test_input_quality_confidence_uses_sku_ratio_when_provided():
    legacy = input_quality_confidence(56, 100, 5, True)
    sku_scoped = input_quality_confidence(56, 100, 5, True, sku_missing_weight_ratio=1.0)
    assert sku_scoped < legacy and sku_scoped == 0.7


# ---------- G1/G2 Agent 护栏 ----------

def test_hallucinated_binding_detects_label_swap():
    executed = [{"result": {"data": [
        {"sku_code": "SKU-A1", "available_qty": "100"},
        {"sku_code": "SKU-B2", "available_qty": "25"},
    ]}}]
    assert has_hallucinated_binding("SKU-A1 可用 25 件", executed) is True
    assert has_hallucinated_binding("SKU-A1 可用 100 件", executed) is False
    assert has_hallucinated_binding("SKU-A1 可用 25 件", executed, allowed_text="SKU-A1 可用 25 件") is False


def test_tool_exception_details_are_redacted_before_llm():
    async def failing_call(_name: str, _arguments: dict) -> dict:
        raise RuntimeError("SELECT secret_col FROM hidden_table at C:\\secret\\path")

    registry = SimpleNamespace(call=failing_call)
    orchestrator = Orchestrator(client=None, registry=registry)
    call = {"id": "c1", "function": {"name": "query_inventory", "arguments": {}}}
    executed = asyncio.run(orchestrator._execute([call]))
    error = executed[0]["result"]["error"]
    assert "hidden_table" not in error and "secret" not in error
    assert "RuntimeError" in error


# ---------- A10/A11/A12 口径一致性 ----------

def test_transfer_uses_first_warning_like_replenishment():
    from app.domain.models import InventoryItem, StockWarning

    inventory = [
        InventoryItem(id=1, sku_id=1, sku_code="SKU-1", warehouse_id=1,
                      warehouse_code="WH1", available_qty=Decimal("100")),
        InventoryItem(id=2, sku_id=1, sku_code="SKU-1", warehouse_id=2,
                      warehouse_code="WH2", available_qty=Decimal("5")),
    ]
    warnings = [
        StockWarning(id=1, sku_id=1, warehouse_code="WH1", min_stock=Decimal("10")),
        StockWarning(id=2, sku_id=1, warehouse_code="WH2", min_stock=Decimal("50")),
    ]
    rows = suggest_transfer(inventory, [], warnings)
    # 仓级预警按目标仓取值（不是 fallback）
    assert rows and rows[0]["threshold_min_stock"] == "50"
    fallback_warnings = [
        StockWarning(id=1, sku_id=1, min_stock=Decimal("10")),
        StockWarning(id=2, sku_id=1, min_stock=Decimal("50")),
    ]
    fallback_rows = suggest_transfer(inventory, [], fallback_warnings)
    # 与 suggest_replenishment 一致：同 SKU 多条预警取首条
    assert fallback_rows and fallback_rows[0]["threshold_min_stock"] == "10"


def test_coi_negligible_is_bool():
    from app.algorithms.slotting import suggest_locations
    from app.domain.models import Sku

    sku = Sku(id=1, code="SKU-1", name="物料1",
              length=10, width=10, height=10, weight=Decimal("1"))
    locations = [
        Location(id=i, code=f"K{i}", warehouse_id=1, row_no=i, col_no=1,
                 layer_no=1, max_weight=Decimal("100"), max_volume=Decimal("100000"))
        for i in range(1, 3)
    ]
    rows = suggest_locations(sku, locations, [], strategy="COI",
                             order_frequency={1: Decimal("10")})
    assert rows and isinstance(rows[0].coi_diagnostic["negligible"], bool)


def test_degradation_aggregates_by_sku_id_not_sku_code():
    from app.algorithms.forecast_quality import apply_degradation
    from app.domain.models import StockMovement

    as_of = datetime(2026, 12, 25)
    movements = [
        StockMovement(id=1, sku_id=1, sku_code="SAME", movement_type="SALES_OUT",
                      direction=2, quantity=10, occurred_at=as_of - timedelta(days=1)),
        StockMovement(id=2, sku_id=2, sku_code="SAME", movement_type="SALES_OUT",
                      direction=2, quantity=2, occurred_at=as_of - timedelta(days=1)),
    ]
    results = [
        {"sku_id": 1, "sku_code": "SAME", "horizon_days": 7, "forecast_qty": "999"},
        {"sku_id": 2, "sku_code": "SAME", "horizon_days": 7, "forecast_qty": "999"},
    ]
    degraded = apply_degradation(results, {"degraded": True}, movements, as_of)
    assert Decimal(degraded[0]["avg_daily_demand"]) == Decimal("0.36")
    assert Decimal(degraded[1]["avg_daily_demand"]) == Decimal("0.07")
    assert "单日峰值" in degraded[0]["method_display"]
