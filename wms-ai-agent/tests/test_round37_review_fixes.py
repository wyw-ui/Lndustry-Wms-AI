"""第 37 轮全量收口回归：A8 去季节趋势、A9 补货策略口径、AS/RS 分层距离模型、文档口径。"""

from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from app.algorithms.intelligence import forecast_demand, suggest_replenishment
from app.algorithms.reslot import suggest_reslot
from app.algorithms.slotting import suggest_locations
from app.domain.models import InventoryItem, Location, Sku, StockMovement, StockWarning

DOCS = Path(__file__).resolve().parents[1] / "docs"


def _weekly_series(weeks: int = 3, qty_on_monday: int = 70) -> list[StockMovement]:
    base = datetime(2026, 1, 5)  # Monday
    movements: list[StockMovement] = []
    idx = 1
    for week in range(weeks):
        for day in range(7):
            movements.append(
                StockMovement(
                    id=idx,
                    sku_id=1,
                    sku_code="S1",
                    movement_type="SALES_OUT",
                    direction=2,
                    quantity=qty_on_monday if day == 0 else 0,
                    occurred_at=base + timedelta(days=week * 7 + day),
                )
            )
            idx += 1
    return movements


def test_a8_deseasonalized_trend_removes_phase_alias():
    """每 7 天周一出 70：legacy 误判 -54.5% 且预测 24.55；去季节模式 0% 且预测 70。"""
    movements = _weekly_series()
    as_of = datetime(2026, 1, 5) + timedelta(days=20)
    legacy = forecast_demand(movements, days=7, as_of=as_of, params={"trend_mode": "legacy"})[0]
    deseason = forecast_demand(
        movements, days=7, as_of=as_of, params={"trend_mode": "deseasonalized"}
    )[0]
    assert legacy["trend_pct"] == "-54.5"
    assert legacy["forecast_qty"] == "24.55"
    assert deseason["trend_pct"] == "0.0"
    assert deseason["forecast_qty"] == "70.00"
    diag = deseason["seasonality_diagnostics"]
    assert diag["fallback"] is False and diag["cycle_aligned"] is True
    assert diag["trend_legacy_pct"] == "-54.5"
    assert diag["trend_deseasonalized_pct"] == "0.0"
    # avg_daily_demand 保持原始日均，补货 daily 口径不受影响
    assert deseason["avg_daily_demand"] == "10.00"


def test_a8_deseasonalized_falls_back_when_samples_insufficient():
    movements = _weekly_series(weeks=1)
    row = forecast_demand(
        movements,
        days=7,
        as_of=datetime(2026, 1, 11),
        params={"trend_mode": "deseasonalized", "min_seasonal_samples": 14},
    )[0]
    assert row["seasonality_diagnostics"]["fallback"] is True
    assert "回退" in row["seasonality_diagnostics"]["reason"]


def _replenishment_params(policy: str) -> dict:
    return {
        "safety_stock": {
            "enabled": True,
            "policy": policy,
            "service_level": 0.95,
            "order_cost": 50,
            "holding_rate": 0.2,
            "unit_price": 10,
            "pack_size": 10,
            "moq": 10,
        }
    }


def _replenishment_inventory(available: int = 40):
    forecasts = [{"sku_id": 1, "sku_code": "S1", "avg_daily_demand": "10.00"}]
    inventory = [
        InventoryItem(
            sku_id=1, sku_code="S1", warehouse_id=1, warehouse_code="W1",
            on_hand_qty=available, available_qty=available,
        )
    ]
    warnings = [StockWarning(id=1, sku_id=1, sku_code="S1", warehouse_id=1, warehouse_code="W1", min_stock=20)]
    return forecasts, inventory, warnings


def test_a9_rs_vs_sq_policy_explicit():
    forecasts, inventory, warnings = _replenishment_inventory()
    rs = suggest_replenishment(forecasts, inventory, warnings, lead_time_days=3, params=_replenishment_params("RS"))[0]
    sq = suggest_replenishment(forecasts, inventory, warnings, lead_time_days=3, params=_replenishment_params("sQ"))[0]
    assert rs["safety_stock"]["policy"] == "RS"
    assert sq["safety_stock"]["policy"] == "sQ"
    assert rs["suggested_qty"] == "440.00"
    assert sq["suggested_qty"] == "430.00"
    assert sq["safety_stock"]["reorder_triggered"] is True
    assert sq["safety_stock"]["order_up_to_level"] is None
    assert sq["trigger"] == "达到再订货点，按(s,Q)固定批量订货"
    assert "ROP" in sq["safety_stock"]["formula"]


def test_a9_sq_not_triggered_above_reorder_point():
    forecasts, inventory, warnings = _replenishment_inventory(available=100)
    row = suggest_replenishment(forecasts, inventory, warnings, lead_time_days=3, params=_replenishment_params("sQ"))[0]
    assert row["suggested_qty"] == "0.00"
    assert row["safety_stock"]["reorder_triggered"] is False
    assert row["safety_stock"]["batches_needed"] == 0
    assert row["trigger"] == "库存位置高于再订货点，未触发(s,Q)订货"


def test_a9_sq_single_batch_insufficiency_disclosed():
    forecasts, inventory, warnings = _replenishment_inventory(available=0)
    params = _replenishment_params("sQ")
    params["safety_stock"]["order_quantity"] = 10
    row = suggest_replenishment(forecasts, inventory, warnings, lead_time_days=3, params=params)[0]
    assert row["suggested_qty"] == "10.00"
    assert row["safety_stock"]["single_batch_sufficient"] is False
    assert row["safety_stock"]["batches_needed"] >= 5
    assert "单批" in (row["safety_stock"]["policy_note"] or "")


def test_a9_sq_without_batch_falls_back_to_rs():
    forecasts, inventory, warnings = _replenishment_inventory()
    params = _replenishment_params("sQ")
    params["safety_stock"].pop("order_cost", None)
    row = suggest_replenishment(forecasts, inventory, warnings, lead_time_days=3, params=params)[0]
    assert row["safety_stock"]["policy"] == "RS"
    assert "回退" in (row["safety_stock"]["policy_note"] or "")


def _distance_locations() -> list[Location]:
    return [
        Location(id=1, code="K01", warehouse_id=1, row_no=1, col_no=1, layer_no=1, status="AVAILABLE"),
        Location(id=2, code="K02", warehouse_id=1, row_no=2, col_no=2, layer_no=0, status="AVAILABLE"),
    ]


def _reslot_movements() -> list[StockMovement]:
    base = datetime(2026, 12, 1)
    return [
        StockMovement(
            id=i, sku_id=1, sku_code="S1", movement_type="SALES_OUT", direction=2,
            quantity=5, occurred_at=base + timedelta(days=i),
        )
        for i in range(1, 35)
    ]


def test_distance_model_flat_vs_asrs_3d_consistent_across_algorithms():
    sku = Sku(id=1, code="S1", name="物料1", weight=Decimal("1"), length=10, width=10, height=10)
    locations = _distance_locations()
    # 第 59 轮更正：vertical_weight=10.0≠1.0 已被 asrs_distance_guard 推断为 calibrated=true，
    # 本用例只验证「已标定 3D 距离模型 vs 未标定显式 warn 平面诊断回退」的排序语义，
    # 不覆盖未标定默认 fail_closed（见 test_round58 独立用例）。
    params = {"distance_model": "asrs_3d", "vertical_weight": 10.0,
              "layer_height_units": 1.0, "distance_calibrated": True}
    flat_params = {"distance_model": "flat", "asrs_uncalibrated_policy": "warn"}
    flat_slot = suggest_locations(sku, locations, [], params=flat_params)
    asrs_slot = suggest_locations(sku, locations, [], params=params)
    assert flat_slot[0].location_code == "K01"
    assert asrs_slot[0].location_code == "K02"
    assert "ASRS_3D_DISTANCE" in asrs_slot[0].matched_strategies

    flat_reslot = suggest_reslot(_reslot_movements(), [sku], locations, params=flat_params)
    asrs_reslot = suggest_reslot(_reslot_movements(), [sku], locations, params=params)
    assert flat_reslot.suggestions[0].suggested_location == "K01"
    assert asrs_reslot.suggestions[0].suggested_location == "K02"
    assert any("asrs_3d" in note and "标定" in note for note in asrs_reslot.data_quality.notes)


def test_distance_model_missing_layer_and_unknown_value():
    sku = Sku(id=1, code="S1", name="物料1", weight=Decimal("1"), length=10, width=10, height=10)
    locations = _distance_locations()
    locations[0].layer_no = None
    # 第 40 轮 N-3：默认 asrs_missing_layer_policy=fail_closed 排除缺层号库位；
    # 显式 worst_case 时保留保守近似与风险提示路径的回归验证。
    asrs_slot = suggest_locations(
        sku, locations, [],
        params={
            "distance_model": "asrs_3d", "vertical_weight": 10.0, "layer_height_units": 1.0,
            "asrs_missing_layer_policy": "worst_case",
        },
    )
    assert any("层号缺失" in risk for risk in asrs_slot[0].risks) or any(
        "层号缺失" in risk for risk in asrs_slot[1].risks
    )
    asrs_reslot = suggest_reslot(
        _reslot_movements(), [sku], locations,
        params={
            "distance_model": "asrs_3d", "vertical_weight": 10.0,
            "asrs_missing_layer_policy": "worst_case",
        },
    )
    assert any("缺层号" in warning for warning in asrs_reslot.data_quality.warnings)
    unknown_slot = suggest_locations(sku, locations, [], params={"distance_model": "unknown"})
    assert unknown_slot[0].location_code == "K01"
    assert "ASRS_3D_DISTANCE" not in unknown_slot[0].matched_strategies


def test_doc_idempotency_and_data_interface_are_consistent():
    checklist = (DOCS / "现场验收checklist.md").read_text(encoding="utf-8")
    assert "只有 WMS 后端能根治" not in checklist
    assert "AI 侧无法单方面解决" not in checklist
    assert "代码侧已闭环" in checklist
    assumptions = (DOCS / "算法假设与业务确认清单.md").read_text(encoding="utf-8")
    assert "现场数据依赖的最小输入与标定接口" in assumptions
    assert "## 7. 签字栏" in assumptions
