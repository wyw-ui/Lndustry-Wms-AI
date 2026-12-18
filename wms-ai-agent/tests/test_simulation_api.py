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
