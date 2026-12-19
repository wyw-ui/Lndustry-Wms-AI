"""第十三轮审查意见成立项回归：按真实源码逐条验证修复。"""
from datetime import datetime, timedelta
from decimal import Decimal

from app.algorithms.intelligence import (
    _in_transit_summary,
    detect_anomalies,
    forecast_demand,
    predict_stockout,
    suggest_pick_path,
    suggest_transfer,
)
from app.algorithms.slotting import suggest_locations
from app.algorithms.wave import suggest_waves
from app.domain.models import (
    CheckResult,
    InboundReceipt,
    InventoryItem,
    Location,
    Sku,
    StockMovement,
    TaskRecord,
)

BASE = datetime(2026, 12, 19, 10, 0)


def _movement(mid: int, day: datetime, qty: Decimal) -> StockMovement:
    return StockMovement(
        id=mid,
        sku_id=1,
        sku_code="SKU-1",
        movement_type="SALES_OUT",
        direction=2,
        quantity=qty,
        occurred_at=day,
    )


def test_season_period_14_uses_all_slots():
    movements = [
        _movement(
            index + 1,
            BASE - timedelta(days=27 - index),
            Decimal("5") if (index % 14) >= 7 else Decimal("1"),
        )
        for index in range(28)
    ]
    rows = forecast_demand(
        movements,
        days=7,
        params={"seasonal_period_days": 14, "min_seasonal_samples": 14},
    )
    assert rows
    missing = set(rows[0]["seasonal_missing_slots"])
    assert not {7, 8, 9, 10, 11, 12, 13}.intersection(missing)
    assert "14日季节基线" in rows[0]["method"]


def test_explicit_zero_days_are_season_samples_not_neutral():
    movements = []
    mid = 1
    for index in range(21):
        day = BASE - timedelta(days=20 - index)
        qty = Decimal("0") if day.weekday() >= 5 else Decimal("5")
        movements.append(_movement(mid, day, qty))
        mid += 1
    rows = forecast_demand(
        movements,
        days=7,
        params={"seasonal_period_days": 7, "min_seasonal_samples": 14},
    )
    assert rows
    assert not {5, 6}.intersection(set(rows[0]["seasonal_missing_slots"]))


def test_in_transit_is_counted_by_arrival_bucket():
    receipts = [
        InboundReceipt(
            id=1, order_no="R-3", sku_id=1, expect_qty=Decimal("10"),
            recv_qty=Decimal("0"), order_status=1,
            expect_time=BASE + timedelta(days=3),
        ),
        InboundReceipt(
            id=2, order_no="R-10", sku_id=1, expect_qty=Decimal("20"),
            recv_qty=Decimal("0"), order_status=1,
            expect_time=BASE + timedelta(days=10),
        ),
    ]
    params = {"in_transit_statuses": [1, 2]}
    summary = _in_transit_summary(receipts, params, as_of=BASE)
    assert [bucket["arrival_days"] for bucket in summary[1]["buckets"]] == [3, 10]

    rows = predict_stockout(
        [{"sku_id": 1, "sku_code": "SKU-1", "avg_daily_demand": "10"}],
        [InventoryItem(sku_id=1, warehouse_id=1, available_qty=Decimal("50"))],
        [],
        horizon_days=14,
        receipts=receipts,
        params=params,
        as_of=BASE,
    )
    assert rows[0]["effective_available_qty"] == "60.00"
    assert "10.00件在可售期内到货" not in rows[0]["in_transit_note"]
    assert "仅 10.00 件" in rows[0]["in_transit_note"]


def test_pick_path_rejects_all_invalid_codes():
    locations = [
        Location(id=1, code="A-01", warehouse_id=1, row_no=1, col_no=1),
        Location(id=2, code="A-02", warehouse_id=1, row_no=1, col_no=2),
    ]
    result = suggest_pick_path("W-1", locations, ["INVALID-1", "INVALID-2"], [])
    assert result["ok"] is False
    assert result["stop_count"] == 0
    assert "均无可用坐标" in result["error"]


def test_transfer_task_note_states_global_scope():
    inventory = [
        InventoryItem(sku_id=1, sku_code="SKU-1", warehouse_id=1,
                      warehouse_code="W1", available_qty=Decimal("100")),
        InventoryItem(sku_id=1, sku_code="SKU-1", warehouse_id=2,
                      warehouse_code="W2", available_qty=Decimal("1")),
    ]
    tasks = [TaskRecord(id=1, task_no="T-999", status=1, target_warehouse_id=2)]
    rows = suggest_transfer(
        inventory, tasks, [], sku_code="SKU-1",
        forecasts=[{"sku_id": 1, "avg_daily_demand": "1"}],
        params={"lead_time_days": 3},
    )
    assert rows
    assert "全局在途任务前3条" in rows[0]["in_transit_basis"]
    assert "与当前物料无关" in rows[0]["in_transit_basis"]


def test_slotting_does_not_claim_fefo_ordering_and_uses_full_distance():
    sku = Sku(id=1, code="SKU-1", name="测试", weight=Decimal("1"), shelf_life_days=30)
    locations = [
        Location(id=1, code="NEAR", warehouse_id=1, row_no=1, col_no=1,
                 max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE"),
        Location(id=2, code="FAR", warehouse_id=1, row_no=1, col_no=200,
                 max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE"),
    ]
    rows = suggest_locations(sku, locations, [], has_batch=True)
    assert all("FEFO" not in row.matched_strategies for row in rows)
    assert all(any("未按效期排序" in risk for risk in row.risks) for row in rows)
    assert rows[0].score > rows[1].score


def test_anomalies_are_not_silently_capped_in_algorithm_layer():
    checks = [
        CheckResult(
            id=index + 1, order_no=f"C-{index}", sku_id=1, sku_code="SKU-1",
            book_qty=Decimal("10"), real_qty=Decimal("9"), item_count=1, input_count=1,
        )
        for index in range(60)
    ]
    rows = detect_anomalies([], checks, [])
    assert len(rows) == 60


def test_skipped_out_has_no_intermediate_duplicates():
    orders = []
    for index in range(6):
        from app.domain.models import OutboundOrder, OutboundOrderLine
        orders.append(OutboundOrder(
            id=index + 1,
            order_no=f"O-{index}",
            warehouse_code="W1",
            priority=1,
            lines=[OutboundOrderLine(
                sku_id=1, sku_code="SKU-1", quantity=Decimal("60"),
                location_code="A-01", volume_cm3=Decimal("1"), weight_kg=Decimal("1"),
            )],
        ))
    skipped: list[dict[str, object]] = []
    suggest_waves(orders, {"A-01": (1.0, 1.0)}, skipped_out=skipped)
    keys = [(row["order_no"], row["reason"]) for row in skipped]
    assert len(keys) == len(set(keys))
