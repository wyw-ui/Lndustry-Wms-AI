"""仿真 API 路由测试：用假适配器注入真实-shaped 快照，验证端点契约。"""
import asyncio
from decimal import Decimal
from types import SimpleNamespace

from app.domain.models import Device, Location, OutboundOrder, OutboundOrderLine
from app.main import (
    simulation_compare,
    simulation_run,
    simulation_scenarios,
)
from app.simulation.api_models import (
    SimulationCompareRequest,
    SimulationRunRequest,
    SimulationScenario,
)


def _fake_request(adapter: object, history=None) -> SimpleNamespace:
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(
        adapter=adapter,
        simulation_history=history,
    )))


def _adapter() -> object:
    orders = [
        OutboundOrder(
            id=i + 1,
            order_no=f"CK{i + 1}",
            warehouse_code="ck1",
            priority=2,
            lines=[
                OutboundOrderLine(
                    sku_id=1, sku_code="sku1", quantity=Decimal("5"),
                    location_code=f"L{i + 1}", volume_cm3=Decimal("1000"), weight_kg=Decimal("2"),
                )
            ],
        )
        for i in range(4)
    ]
    locations = [
        Location(id=i + 1, code=f"L{i + 1}", warehouse_id=1, row_no=(i % 5) + 1, col_no=(i // 5) + 1)
        for i in range(10)
    ]
    devices = [
        Device(id=1, code="STACKER-1", name="堆垛机1", status=1, warehouse_code="ck1"),
        Device(id=2, code="STACKER-2", name="堆垛机2", status=1, warehouse_code="ck1"),
    ]
    return SimpleNamespace(
        pending_outbound_orders=lambda warehouse_code=None, limit=200: orders,
        list_locations=lambda warehouse_code=None, limit=500: locations,
        device_records=lambda: devices,
    )


def test_scenarios_endpoint_lists_strategies():
    data = asyncio.run(simulation_scenarios())
    assert data["engine"] == "simpy"
    assert "SAVINGS" in data["wave_strategies"]
    assert "S_SHAPE" in data["routing_strategies"]


def test_run_endpoint_uses_adapter_snapshot():
    from app.main import simulation_history, simulation_result
    from app.simulation.history import SimulationHistory

    payload = SimulationRunRequest(warehouse_code="ck1", wave_strategy="SKU", routing_strategy="RETURN")
    history = SimulationHistory()
    data = asyncio.run(simulation_run(payload, _fake_request(_adapter(), history)))
    assert data.get("run_id")  # 结果带回放 id

    # 用 run_id 能取回同一份结果
    replay = asyncio.run(simulation_result(data["run_id"], _fake_request(_adapter(), history)))
    assert replay["payload"]["scenario"]["wave_strategy"] == "SKU"

    # history 列表可见
    listed = asyncio.run(simulation_history(_fake_request(_adapter(), history)))
    assert listed["count"] == 1
    assert listed["items"][0]["run_id"] == data["run_id"]
    assert data["data_source"]["orders"] == "real_snapshot"
    assert data["input_summary"]["real_order_count"] == 4
    assert data["scenario"]["wave_strategy"] == "SKU"
    assert data["scenario"]["routing_strategy"] == "RETURN"
    assert "meta" in data and "timeline" in data


def test_compare_endpoint_returns_counterfactual():
    payload = SimulationCompareRequest(
        warehouse_code="ck1",
        baseline=SimulationScenario(wave_strategy="AUTO", routing_strategy="NEAREST"),
        candidate=SimulationScenario(wave_strategy="SEED", routing_strategy="S_SHAPE"),
    )
    data = asyncio.run(simulation_compare(payload, _fake_request(_adapter())))
    assert data["baseline"]["scenario"]["wave_strategy"] == "AUTO"
    assert data["candidate"]["scenario"]["wave_strategy"] == "SEED"
    assert "total_distance_grids" in data["comparison"]["diff"]


def test_run_endpoint_without_adapter_returns_503():
    from fastapi import HTTPException

    payload = SimulationRunRequest()
    try:
        asyncio.run(simulation_run(payload, _fake_request(None)))
    except HTTPException as exc:
        assert exc.status_code == 503
    else:
        raise AssertionError("期望 503，但未抛出")


def test_twin_mapf_endpoint_uses_real_snapshot_and_labels_simulation():
    from app.main import twin_mapf, TwinMapfRequest

    payload = TwinMapfRequest(warehouse_code="ck1", agv_count=3)
    data = asyncio.run(twin_mapf(payload, _fake_request(_adapter())))
    assert data["data_source"] == "simulation"
    assert data["ok"] is True
    assert data["agent_count"] == 3
    assert data["valid"] is True
    assert len(data["paths"]) == 3


def test_twin_jobasrp_endpoint_uses_real_snapshot_and_labels_simulation():
    from app.main import twin_jobasrp, TwinJobasrpRequest

    payload = TwinJobasrpRequest(warehouse_code="ck1", max_batch_size=2)
    data = asyncio.run(twin_jobasrp(payload, _fake_request(_adapter())))
    assert data["data_source"] == "simulation"
    assert data["ok"] is True
    assert data["order_count"] == 4
    assert data["batch_count"] >= 1


def test_twin_agv_endpoint_assign_status_cancel():
    from app.main import twin_agv, TwinAgvCommand

    assigned = asyncio.run(twin_agv(TwinAgvCommand(
        command="assign", agv_id="AGV-9", target="1-2-4-1", task_no="TWIN-TASK-9")))
    assert assigned["ok"] is True
    assert assigned["source"] == "simulation"
    status = asyncio.run(twin_agv(TwinAgvCommand(command="status", agv_id="AGV-9")))
    assert status["count"] == 1
    cancelled = asyncio.run(twin_agv(TwinAgvCommand(command="cancel", task_no="TWIN-TASK-9")))
    assert cancelled["ok"] is True


def test_twin_agv_endpoint_rejects_incomplete_assign():
    import asyncio as _asyncio
    from app.main import twin_agv, TwinAgvCommand
    from fastapi import HTTPException
    try:
        _asyncio.run(twin_agv(TwinAgvCommand(command="assign", agv_id="AGV-1")))
    except HTTPException:
        return
    raise AssertionError("assign 缺参数应返回 400")


def test_twin_vision_endpoint_rejects_unknown_scene():
    from app.main import twin_vision, TwinVisionInput

    data = asyncio.run(twin_vision(TwinVisionInput(image_path="x.png", scene="bogus")))
    assert data["ok"] is False


def test_calibration_rejects_out_of_range_values():
    """现场标定异常大值被硬护栏拒绝，沿用默认值并写 warning。"""
    from app.simulation.engine import run_simulation

    adapter = _adapter()
    orders = adapter.pending_outbound_orders()
    locations = adapter.list_locations()
    devices = adapter.device_records()
    result = run_simulation(
        orders=orders, locations=locations, devices=devices,
        calibration={
            "meters_per_grid": 99999.0,   # 超过 100
            "walk_speed_m_per_min": 2.0,   # 合法
            "pick_minutes_per_stop": -5.0,  # 非正
        },
    )
    ds = result["data_source"]["calibration"]
    rejected = " ".join(ds.get("rejected") or [])
    assert "meters_per_grid" in rejected
    assert "pick_minutes_per_stop" in rejected
    assert "walk_speed_m_per_min" not in rejected
    assert any("现场标定参数被拒绝" in w for w in result.get("warnings", []))
    # 合法的 walk_speed 被采用
    assert ds["walk_speed_m_per_min"] == 2.0


def test_simulation_assumptions_disclose_station_buffer():
    """站台缓冲未建模必须在 assumptions 明确披露，不能让完工时间看起来无条件可信。"""
    from app.simulation.engine import run_simulation

    adapter = _adapter()
    result = run_simulation(orders=adapter.pending_outbound_orders(), locations=adapter.list_locations(), devices=adapter.device_records())
    assumptions = " ".join(result["data_source"]["assumptions"])
    assert "站台" in assumptions
    assert "未建模" in assumptions or "零排队" in assumptions


def test_calibration_rejects_plausible_but_unphysical_value():
    """看起来合理但超出物理上界的值（格距 50m）被拒，防止「合理但错误」的标定污染仿真。"""
    from app.simulation.engine import run_simulation

    adapter = _adapter()
    result = run_simulation(
        orders=adapter.pending_outbound_orders(),
        locations=adapter.list_locations(),
        devices=adapter.device_records(),
        calibration={"meters_per_grid": 50.0},
    )
    rejected = " ".join(result["data_source"]["calibration"].get("rejected") or [])
    assert "meters_per_grid" in rejected
