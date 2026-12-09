"""9 类预测/预警/异常/路径算法的纯函数单测（正常 + 边界各一例）。"""
from datetime import datetime, timedelta
from decimal import Decimal

from app.algorithms.intelligence import (
    detect_anomalies,
    forecast_demand,
    forecast_labor,
    predict_fulfillment_risk,
    predict_maintenance,
    predict_stockout,
    suggest_pick_path,
    suggest_replenishment,
    suggest_transfer,
)
from app.domain.models import (
    CheckResult,
    Device,
    FulfillmentOrder,
    InboundReceipt,
    InventoryItem,
    Location,
    MaintenanceRecord,
    StockMovement,
    StockWarning,
    TaskRecord,
)

BASE = datetime(2026, 12, 1, 10, 0)


def movements(count=14) -> list[StockMovement]:
    return [
        StockMovement(
            id=i, sku_id=1, sku_code="sku1", sku_name="电机",
            movement_type="SALES_OUT", direction=2, quantity=Decimal("-5"),
            biz_no=f"B{i}", occurred_at=BASE + timedelta(days=i),
        )
        for i in range(count)
    ]


def inventory(qty=Decimal("20"), warehouses=("ck1",)) -> list[InventoryItem]:
    return [
        InventoryItem(
            sku_id=1, sku_code="sku1", sku_name="电机",
            warehouse_id=1 + index, warehouse_code=code,
            available_qty=qty,
        )
        for index, code in enumerate(warehouses)
    ]


def warnings(min_stock=Decimal("30")) -> list[StockWarning]:
    return [StockWarning(id=1, sku_id=1, sku_code="sku1", warehouse_code="ck1", min_stock=min_stock)]


def test_forecast_demand_normal_and_filter():
    result = forecast_demand(movements(), days=7)
    assert result and Decimal(result[0]["forecast_qty"]) > 0
    assert "移动平均" in result[0]["method"]
    assert forecast_demand(movements(), sku_code="NOPE") == []


def test_predict_stockout_risk_and_empty():
    forecasts = forecast_demand(movements(), days=14)
    result = predict_stockout(forecasts, inventory(), warnings())
    assert result[0]["risk_level"] in {"高", "中", "低"}
    assert Decimal(result[0]["days_to_stockout"]) > 0
    assert predict_stockout([], inventory(), warnings()) == []


def test_replenishment_quantity_and_ample_stock():
    forecasts = forecast_demand(movements(), days=14)
    result = suggest_replenishment(forecasts, inventory(), warnings())
    assert Decimal(result[0]["suggested_qty"]) > 0
    ample = suggest_replenishment(forecasts, inventory(Decimal("100000")), warnings())
    assert Decimal(ample[0]["suggested_qty"]) == 0


def test_transfer_suggestion_and_single_warehouse():
    items = inventory(Decimal("20"), ("ck1",))
    items.extend(
        [
            InventoryItem(sku_id=1, sku_code="sku1", warehouse_id=2, warehouse_code="ck2", available_qty=Decimal("300")),
            InventoryItem(sku_id=1, sku_code="sku1", warehouse_id=3, warehouse_code="123", available_qty=Decimal("50")),
        ]
    )
    result = suggest_transfer(items, [TaskRecord(id=1, task_no="T1", status=1)], warnings(Decimal("100")))
    assert result and result[0]["source_warehouse"] == "ck2"
    assert Decimal(result[0]["suggested_qty"]) > 0
    assert suggest_transfer(inventory(), [], warnings()) == []


def test_labor_forecast_and_empty():
    orders = [FulfillmentOrder(id=i, order_no=f"O{i}", created_at=BASE + timedelta(days=i)) for i in range(7)]
    tasks = [TaskRecord(id=i, task_no=f"T{i}", sort_order=2, created_at=BASE) for i in range(7)]
    result = forecast_labor(orders, tasks, days=7)
    assert result["forecast_labor_hours"] > 0 and result["suggested_headcount"] >= 1
    empty = forecast_labor([], [], days=7)
    assert empty["avg_orders_per_day"] == 0 and empty["suggested_headcount"] >= 1


def test_anomalies_detected_and_clean():
    receipts = [InboundReceipt(id=1, order_no="R1", sku_id=1, sku_code="sku1", expect_qty=100, recv_qty=90)]
    checks = [CheckResult(id=1, order_no="C1", sku_id=1, sku_code="sku1", book_qty=50, real_qty=45, item_count=3, input_count=2)]
    tasks = [TaskRecord(id=1, task_no="T1", status=6, abnormal_reason="卡滞")]
    result = detect_anomalies(receipts, checks, tasks)
    assert len(result) >= 4
    assert detect_anomalies([], [], []) == []


def test_fulfillment_risk_delayed_and_on_time():
    order = FulfillmentOrder(
        id=1, order_no="O1", plan_time=BASE, ship_time=BASE + timedelta(hours=30)
    )
    risky = predict_fulfillment_risk([order])
    assert risky[0]["risk_level"] == "高" and risky[0]["delay_hours"] > 24
    on_time = FulfillmentOrder(id=2, order_no="O2", plan_time=BASE, ship_time=BASE)
    assert predict_fulfillment_risk([on_time])[0]["risk_level"] == "低"


def test_maintenance_prediction_and_no_records():
    device = Device(id=1, code="D1", name="设备1", maintain_cycle=30)
    records = [
        MaintenanceRecord(id=1, record_no="M1", device_id=1, report_time=BASE - timedelta(days=60), labor_minutes=60, total_cost=Decimal("100")),
        MaintenanceRecord(id=2, record_no="M2", device_id=1, report_time=BASE - timedelta(days=30), labor_minutes=90, total_cost=Decimal("200")),
    ]
    result = predict_maintenance([device], records)
    assert result[0]["avg_interval_days"] == 30
    assert result[0]["next_maintenance_window"]
    assert predict_maintenance([device], []) == []


def test_pick_path_and_fallback():
    locations = [
        Location(id=i, code=f"L{i}", warehouse_id=1, row_no=i, col_no=i, status="AVAILABLE")
        for i in range(1, 4)
    ]
    result = suggest_pick_path("W1", locations, ["L3", "L1"], [])
    assert result["ordered_locations"] == ["L1", "L3"]
    assert result["estimated_distance"]["value"] > 0
    assert result["estimated_distance"]["unit"] == "坐标格"
    assert result["estimated_minutes"]["unit"] == "分钟"
    fallback = suggest_pick_path(None, locations, [], [])
    assert fallback["stop_count"] >= 1
