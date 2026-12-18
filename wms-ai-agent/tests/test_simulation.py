"""数字孪生仿真引擎测试：验证排队、事件注入、反事实对比与数据真实性标注。"""
from decimal import Decimal

from app.domain.models import Device, Location, OutboundOrder, OutboundOrderLine
from app.simulation.engine import (
    WAVE_STRATEGIES,
    compare_scenarios,
    run_simulation,
)


def _order(number: str, location_codes: list[str]) -> OutboundOrder:
    return OutboundOrder(
        id=int(number),
        order_no=number,
        warehouse_code="ck1",
        priority=2,
        lines=[
            OutboundOrderLine(
                sku_id=1,
                sku_code="sku1",
                category_id=7,
                quantity=Decimal("5"),
                location_code=code,
                volume_cm3=Decimal("1000"),
                weight_kg=Decimal("2"),
            )
            for code in location_codes
        ],
    )


def _locations() -> list[Location]:
    return [
        Location(
            id=index + 1,
            code=f"L{index + 1}",
            warehouse_id=1,
            row_no=(index % 5) + 1,
            col_no=(index // 5) + 1,
            layer_no=1,
        )
        for index in range(20)
    ]


def _devices(count: int = 2) -> list[Device]:
    return [
        Device(id=i + 1, code=f"STACKER-{i + 1}", name=f"堆垛机{i + 1}", device_type=1, status=1)
        for i in range(count)
    ]


def test_simulation_marks_empty_real_data_without_faking_metrics():
    result = run_simulation(orders=[], locations=_locations(), devices=_devices())
    assert result["data_source"]["orders"] == "empty"
    assert result["input_summary"]["real_order_count"] == 0
    assert result["metrics"]["task_count"] == 0
    assert result["metrics"]["makespan_minutes"] == 0
    assert any("无待处理出库单" in warning for warning in result["warnings"])


def test_simulation_builds_waves_from_real_snapshot():
    orders = [_order("1", ["L1", "L2"]), _order("2", ["L3", "L4"]), _order("3", ["L5"])]
    result = run_simulation(orders=orders, locations=_locations(), devices=_devices())
    assert result["data_source"]["orders"] == "real_snapshot"
    assert result["metrics"]["task_count"] >= 1
    assert result["metrics"]["wave_count"] >= 1
    assert result["input_summary"]["real_order_count"] == 3
    assert result["timeline"]


def test_order_multiplier_scales_effective_orders_only():
    orders = [_order("1", ["L1"]), _order("2", ["L2"])]
    single = run_simulation(orders=orders, locations=_locations(), devices=_devices(), order_multiplier=1.0)
    doubled = run_simulation(orders=orders, locations=_locations(), devices=_devices(), order_multiplier=2.0)
    assert single["input_summary"]["real_order_count"] == 2
    assert doubled["input_summary"]["real_order_count"] == 2
    assert doubled["input_summary"]["effective_order_count"] == 4
    # 波次策略会把同 SKU 订单合并进同一波次，故 task_count 不一定增加；
    # 应验证波次覆盖的订单数确实随注入倍率增加。
    single_covered = sum(len(w["order_numbers"]) for w in single["waves"])
    doubled_covered = sum(len(w["order_numbers"]) for w in doubled["waves"])
    assert doubled_covered == 4
    assert doubled_covered > single_covered


def test_device_breakdown_is_injected_into_timeline():
    orders = [_order("1", ["L1"]), _order("2", ["L2"]), _order("3", ["L3"])]
    result = run_simulation(
        orders=orders,
        locations=_locations(),
        devices=_devices(count=1),
        breakdown_at_minute=1.0,
        breakdown_duration_minutes=5.0,
    )
    events = [item["event"] for item in result["timeline"]]
    assert "设备停机" in events
    assert "设备恢复" in events
    assert result["scenario"]["breakdown_duration_minutes"] == 5.0


def test_fewer_devices_increase_waiting():
    orders = [_order(str(i + 1), [f"L{i + 1}"]) for i in range(6)]
    many = run_simulation(orders=orders, locations=_locations(), devices=_devices(count=6))
    one = run_simulation(orders=orders, locations=_locations(), devices=_devices(count=1))
    assert one["metrics"]["device_capacity"] == 1
    assert many["metrics"]["device_capacity"] == 6
    assert one["metrics"]["total_wait_minutes"] >= many["metrics"]["total_wait_minutes"]


def test_device_limit_injection_creates_congestion():
    orders = [_order(str(i + 1), [f"L{i + 1}"]) for i in range(6)]
    full = run_simulation(orders=orders, locations=_locations(), devices=_devices(count=6))
    limited = run_simulation(orders=orders, locations=_locations(), devices=_devices(count=6), device_limit=1)
    assert full["metrics"]["device_capacity"] == 6
    assert limited["metrics"]["device_capacity"] == 1
    assert limited["metrics"]["total_wait_minutes"] >= full["metrics"]["total_wait_minutes"]
    assert limited["scenario"]["device_limit"] == 1
    assert any("反事实注入" in item for item in limited["data_source"]["assumptions"])


def test_compare_reports_counterfactual_delta():
    orders = [_order(str(i + 1), [f"L{i + 1}"]) for i in range(6)]
    baseline = run_simulation(orders=orders, locations=_locations(), devices=_devices(), routing_strategy="NEAREST")
    candidate = run_simulation(orders=orders, locations=_locations(), devices=_devices(), routing_strategy="RETURN")
    comparison = compare_scenarios(baseline, candidate)
    assert "total_distance_grids" in comparison["diff"]
    assert comparison["diff"]["total_distance_grids"]["baseline"] == baseline["metrics"]["total_distance_grids"]
    assert comparison["diff"]["total_distance_grids"]["candidate"] == candidate["metrics"]["total_distance_grids"]


def test_all_strategies_are_accepted():
    orders = [_order("1", ["L1", "L2"]), _order("2", ["L3"])]
    for strategy in WAVE_STRATEGIES:
        result = run_simulation(orders=orders, locations=_locations(), devices=_devices(), wave_strategy=strategy)
        assert result["scenario"]["wave_strategy"] == strategy
