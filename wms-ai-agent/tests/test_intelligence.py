""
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
    assert result["forecast_labor_hours"] > 0 and result["suggested_headcount"] > 0
    assert "人力当量" in result["headcount_note"]
    empty = forecast_labor([], [], days=7)
    assert empty["avg_orders_per_day"] == 0 and empty["suggested_headcount"] is None
    assert empty["data_status"] == "insufficient_data" and empty["insufficient_data_reason"]


def test_anomalies_detected_and_clean():
    receipts = [InboundReceipt(id=1, order_no="R1", sku_id=1, sku_code="sku1", expect_qty=100, recv_qty=90, order_status=9)]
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
    # 空拣货库位禁止虚构 fallback 路径：不得用 sorted(coords)[:5] 生成假耗时/假距离
    empty = suggest_pick_path(None, locations, [], [])
    assert empty["ok"] is False
    assert empty["stop_count"] == 0
    assert empty["ordered_locations"] == []


def test_warehouse_shortage_not_hidden_by_global_aggregate():
    """跨仓全局总量充足但单仓低于安全库存：必须识别单仓缺口并升级风险/补货量。"""
    from app.algorithms.intelligence import _warehouse_shortage_details

    inv = [
        InventoryItem(sku_id=1, sku_code="sku1", warehouse_id=1, warehouse_code="ck1", available_qty=Decimal("100")),
        InventoryItem(sku_id=1, sku_code="sku1", warehouse_id=2, warehouse_code="ck2", available_qty=Decimal("2")),
    ]
    wh_warnings = [
        StockWarning(id=1, sku_id=1, sku_code="sku1", warehouse_code="ck1", min_stock=Decimal("5")),
        StockWarning(id=2, sku_id=1, sku_code="sku1", warehouse_code="ck2", min_stock=Decimal("10")),
    ]
    details = _warehouse_shortage_details(1, inv, wh_warnings)
    assert len(details) == 1
    assert "ck2" in details[0][0]
    assert details[0][1] == Decimal("8")

    # 单仓场景不触发（无跨仓掩盖问题）
    single = [InventoryItem(sku_id=1, warehouse_id=1, warehouse_code="ck1", available_qty=Decimal("1"))]
    assert _warehouse_shortage_details(1, single, wh_warnings) == []


def test_replenishment_raises_qty_for_single_warehouse_gap():
    """跨仓单仓缺口时补货量至少覆盖最大缺口，trigger 标注。"""
    inv = [
        InventoryItem(sku_id=1, sku_code="sku1", warehouse_id=1, warehouse_code="ck1", available_qty=Decimal("100")),
        InventoryItem(sku_id=1, sku_code="sku1", warehouse_id=2, warehouse_code="ck2", available_qty=Decimal("2")),
    ]
    wh_warnings = [
        StockWarning(id=1, sku_id=1, sku_code="sku1", warehouse_code="ck1", min_stock=Decimal("5")),
        StockWarning(id=2, sku_id=1, sku_code="sku1", warehouse_code="ck2", min_stock=Decimal("10")),
    ]
    forecasts = [{"sku_id": 1, "sku_code": "sku1", "avg_daily_demand": "0.01"}]
    result = suggest_replenishment(forecasts, inv, wh_warnings)
    assert result[0]["trigger"] == "单仓缺口（全局聚合掩盖）"
    assert Decimal(result[0]["suggested_qty"]) >= Decimal("8")
    assert any("ck2" in note for note in result[0].get("warnings", []))


def test_estimated_in_transit_goes_to_warnings():
    """无预约到货日的在途估算走统一 warnings 汇总。"""
    receipts = [
        InboundReceipt(
            id=1, order_no="RK-1", sku_id=1, expect_qty=Decimal("50"),
            recv_qty=Decimal("0"), order_status=1, expect_time=None,
        )
    ]
    forecasts = [{"sku_id": 1, "sku_code": "sku1", "avg_daily_demand": "10"}]
    inv = [InventoryItem(sku_id=1, warehouse_id=1, warehouse_code="ck1", available_qty=Decimal("5"))]
    result = predict_stockout(forecasts, inv, [], receipts=receipts)
    assert result[0].get("warnings")
    assert any("估算" in w for w in result[0]["warnings"])


def test_predict_stockout_conservative_when_arrival_days_none(monkeypatch):
    """上游违约返回 arrival_days=None 时保守不计入在途，不把未知到货当立即到货。"""
    import app.algorithms.intelligence as intel

    def broken_summary(_receipts, _params, as_of=None):
        return {1: {"qty": Decimal("100"), "arrival_days": None, "docs": [], "estimated_count": 1}}

    monkeypatch.setattr(intel, "_in_transit_summary", broken_summary)
    forecasts = [{"sku_id": 1, "sku_code": "sku1", "avg_daily_demand": "10"}]
    inv = [InventoryItem(sku_id=1, warehouse_id=1, warehouse_code="ck1", available_qty=Decimal("5"))]
    result = intel.predict_stockout(forecasts, inv, [])
    # 现货仅 5 件、日均 10 → 0.5 天可支撑；100 件在途因到货未知不计入 → 不变成 10.5 天
    assert Decimal(result[0]["effective_available_qty"]) == Decimal("5")
    assert Decimal(result[0]["days_to_stockout"]) == Decimal("0.5")
    assert "到货时间未知" in result[0]["in_transit_note"]


def test_replenishment_transfer_hint_on_cross_warehouse_gap():
    """跨仓失衡时给出先调拨后补货引导，避免抬全局补货量加剧总库存过剩。"""
    inv = [
        InventoryItem(sku_id=1, sku_code="sku1", warehouse_id=1, warehouse_code="ck1", available_qty=Decimal("100")),
        InventoryItem(sku_id=1, sku_code="sku1", warehouse_id=2, warehouse_code="ck2", available_qty=Decimal("2")),
    ]
    wh_warnings = [
        StockWarning(id=1, sku_id=1, sku_code="sku1", warehouse_code="ck1", min_stock=Decimal("5")),
        StockWarning(id=2, sku_id=1, sku_code="sku1", warehouse_code="ck2", min_stock=Decimal("10")),
    ]
    forecasts = [{"sku_id": 1, "sku_code": "sku1", "avg_daily_demand": "0.01"}]
    result = suggest_replenishment(forecasts, inv, wh_warnings)
    assert "suggest_transfer" in result[0].get("transfer_hint", "")


def test_replenishment_conservative_when_arrival_days_none(monkeypatch):
    """补货侧与 predict_stockout 口径统一：到货日未知时保守不计入在途（宁多补货）。"""
    import app.algorithms.intelligence as intel

    def broken_summary(_receipts, _params, as_of=None):
        return {1: {"qty": Decimal("100"), "arrival_days": None, "docs": [], "estimated_count": 1}}

    monkeypatch.setattr(intel, "_in_transit_summary", broken_summary)
    forecasts = [{"sku_id": 1, "sku_code": "sku1", "avg_daily_demand": "10"}]
    inv = [InventoryItem(sku_id=1, warehouse_id=1, warehouse_code="ck1", available_qty=Decimal("5"))]
    result = intel.suggest_replenishment(forecasts, inv, [])
    # 现货 5 + 在途 100 若计入则 effective=105；未知到货保守不计入 → effective=5
    assert Decimal(result[0]["effective_available_qty"]) == Decimal("5")
    assert Decimal(result[0]["in_transit_qty"]) == Decimal("100")


def test_maintenance_risk_unknown_when_under_two_timed_records():
    """P1-3：带时间记录 <2 次时 interval 退化为配置周期，风险强制未知，不用假数据出真结论。"""
    from datetime import timedelta

    device = Device(id=1, code="D1", name="设备1", maintain_cycle=30)
    one_record = [
        MaintenanceRecord(id=1, record_no="M1", device_id=1, report_time=BASE - timedelta(days=100), labor_minutes=60, total_cost=Decimal("100")),
    ]
    row = predict_maintenance([device], one_record, as_of=BASE)[0]
    assert row["risk_level"] == "未知"
    assert "不足2次" in row["risk_basis"]
    assert row["avg_interval_days"] == 30

    # 两条有效记录则 interval 为真实平均间隔，风险基准切换到真实间隔。
    two_records = one_record + [
        MaintenanceRecord(id=2, record_no="M2", device_id=1, report_time=BASE - timedelta(days=5), labor_minutes=60, total_cost=Decimal("100")),
    ]
    row2 = predict_maintenance([device], two_records, as_of=BASE)[0]
    assert row2["risk_level"] != "未知"
    assert "真实平均间隔" in row2["risk_basis"]
