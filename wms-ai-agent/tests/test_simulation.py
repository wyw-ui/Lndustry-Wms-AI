"""数字孪生仿真引擎测试：验证排队、事件注入、反事实对比与数据真实性标注。"""
from decimal import Decimal

from app.domain.models import Device, Location, OutboundOrder, OutboundOrderLine
from app.simulation.engine import (
    WAVE_STRATEGIES,
    compare_scenarios,
    run_simulation,
)


def _order(
    number: str, location_codes: list[str], location_source: str | None = None
) -> OutboundOrder:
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
                location_source=location_source,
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


def test_device_breakdown_targets_a_specific_device_code():
    orders = [_order(str(i + 1), [f"L{i + 1}"]) for i in range(6)]
    result = run_simulation(
        orders=orders,
        locations=_locations(),
        devices=_devices(count=3),
        breakdown_device="STACKER-2",
        breakdown_at_minute=1.0,
        breakdown_duration_minutes=5.0,
    )
    events = [item["event"] for item in result["timeline"]]
    assert "设备停机" in events
    assert "设备恢复" in events
    assert result["data_source"]["breakdown_device_resolved"] == "STACKER-2"
    assert result["metrics"]["breakdown_device"] == "STACKER-2"
    # 资源槽按全量设备创建；停机期间并发由 down_devices 控制，恢复后不永久降容。
    assert result["metrics"]["effective_device_capacity"] == 3
    assert result["metrics"]["breakdown_planning_capacity"] == 2
    assert any(
        item["event"] == "设备停机" and item["object"] == "STACKER-2"
        for item in result["timeline"]
    )
    assert not any(
        item["event"] == "开始" and 1 <= item["minute"] <= 6 and "STACKER-2" in item["detail"]
        for item in result["timeline"]
    )


def test_device_limit_really_slices_active_device_list():
    result = run_simulation(
        orders=[_order("1", ["L1"])],
        locations=_locations(),
        devices=_devices(count=5),
        device_limit=2,
    )
    assert result["data_source"]["active_device_codes"] == ["STACKER-1", "STACKER-2"]
    assert result["metrics"]["device_capacity"] == 2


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


def test_virtual_agv_count_changes_transport_queueing():
    orders = [_order(str(i + 1), [f"L{i + 1}"]) for i in range(6)]
    common = dict(orders=orders, locations=_locations(), devices=_devices(count=6))
    one_agv = run_simulation(**common, virtual_agv_count=1)
    four_agv = run_simulation(**common, virtual_agv_count=4)
    assert one_agv["metrics"]["virtual_agv_count"] == 1
    assert one_agv["data_source"]["agv_is_virtual"] is True
    assert one_agv["metrics"]["total_agv_wait_minutes"] >= four_agv["metrics"]["total_agv_wait_minutes"]
    assert any(item["event"] == "AGV搬运开始" for item in one_agv["timeline"])
    assert any("虚拟 AGV" in item for item in one_agv["data_source"]["assumptions"])
    assert run_simulation(**common)["metrics"]["total_agv_wait_minutes"] == 0


def test_schedule_exposes_device_and_agv_assignments_for_twin_replay():
    orders = [_order(str(i + 1), [f"L{i + 1}"]) for i in range(6)]
    result = run_simulation(
        orders=orders, locations=_locations(), devices=_devices(count=6), virtual_agv_count=2
    )
    schedule = result["schedule"]
    assert len(schedule) == result["metrics"]["task_count"]
    assert all(item["device_code"] for item in schedule)
    assert all(item["pick_codes"] for item in schedule)
    agv_ids = {item["agv_id"] for item in schedule if item["agv_id"]}
    assert agv_ids and agv_ids <= {"AGV-1", "AGV-2"}
    assert all(
        item["arrive_minute"] <= item["start_minute"] <= item["stacker_finish_minute"] <= item["finish_minute"]
        for item in schedule
    )


def test_compare_reports_counterfactual_delta():
    orders = [_order(str(i + 1), [f"L{i + 1}"]) for i in range(6)]
    baseline = run_simulation(orders=orders, locations=_locations(), devices=_devices(), routing_strategy="NEAREST")
    candidate = run_simulation(orders=orders, locations=_locations(), devices=_devices(), routing_strategy="RETURN")
    comparison = compare_scenarios(baseline, candidate)
    assert "total_distance_grids" in comparison["diff"]
    assert comparison["diff"]["total_distance_grids"]["baseline"] == baseline["metrics"]["total_distance_grids"]
    assert comparison["diff"]["total_distance_grids"]["candidate"] == candidate["metrics"]["total_distance_grids"]


def test_stock_location_backfill_is_traceable_and_distance_is_computed():
    orders = [
        _order("1", ["L1"], "pick_task_detail"),
        _order("2", ["L5"], "container_content"),
    ]
    result = run_simulation(orders=orders, locations=_locations(), devices=_devices())
    assert result["data_source"]["distance_reliable"] is True
    assert result["data_source"]["location_source_counts"]["pick_task_detail"] == 1
    assert result["data_source"]["location_source_counts"]["container_content"] == 1
    assert result["metrics"]["total_distance_grids"] is not None
    assert any("真实库存占用库位补位" in warning for warning in result["warnings"])


def test_order_without_any_traceable_location_keeps_distance_null():
    result = run_simulation(
        orders=[_order("1", [None], "unavailable")],
        locations=_locations(),
        devices=_devices(),
    )
    assert result["data_source"]["distance_reliable"] is False
    assert result["metrics"]["total_distance_grids"] is None
    assert any("没有可追溯库位" in warning for warning in result["warnings"])


def test_runtime_calibration_turns_relative_metrics_into_physical_units():
    orders = [_order("1", ["L1", "L10"], "pick_task_detail")]
    common = dict(orders=orders, locations=_locations(), devices=_devices())
    uncalibrated = run_simulation(**common)
    calibrated = run_simulation(
        **common,
        calibration={
            "meters_per_grid": 2.5,
            "walk_speed_m_per_min": 50,
            "pick_minutes_per_stop": 1,
        },
    )
    assert uncalibrated["metrics"]["total_distance_meters"] is None
    assert uncalibrated["data_source"]["calibration"]["calibrated"] is False
    assert calibrated["data_source"]["calibration"]["calibrated"] is True
    assert calibrated["data_source"]["calibration"]["source"] == "runtime_override"
    assert calibrated["metrics"]["total_distance_meters"] > 0
    assert calibrated["metrics"]["time_basis"].startswith("现场标定")


def test_all_strategies_are_accepted():
    orders = [_order("1", ["L1", "L2"]), _order("2", ["L3"])]
    for strategy in WAVE_STRATEGIES:
        result = run_simulation(orders=orders, locations=_locations(), devices=_devices(), wave_strategy=strategy)
        assert result["scenario"]["wave_strategy"] == strategy
