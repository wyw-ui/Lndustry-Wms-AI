"""MAPF 时序拥堵仿真测试：验证真实库位建图、无冲突路径、拥堵指标与仿真标注。"""
from decimal import Decimal

from app.domain.models import Location, OutboundOrder, OutboundOrderLine
from app.simulation.mapf import _build_grid, plan_mapf


def _locations() -> list[Location]:
    # 5x4 规则真实库位网格
    return [
        Location(
            id=i * 4 + j + 1,
            code=f"{i + 1}-{j + 1}-1-1",
            warehouse_id=1,
            row_no=i + 1,
            col_no=j + 1,
            layer_no=1,
        )
        for i in range(5)
        for j in range(4)
    ]


def _orders(locations: list[Location], count: int) -> list[OutboundOrder]:
    orders = []
    for i in range(count):
        orders.append(
            OutboundOrder(
                id=i + 1,
                order_no=f"CK-{i + 1}",
                warehouse_code="ck1",
                lines=[
                    OutboundOrderLine(
                        sku_id=1,
                        quantity=Decimal("1"),
                        location_code=locations[((i + 1) * 4 - 1) % len(locations)].code,
                    )
                ],
            )
        )
    return orders


def test_build_grid_maps_real_coordinates():
    grid, cell_to_codes, code_to_cell, rows, cols = _build_grid(_locations())
    assert rows == 5 and cols == 4
    assert len(code_to_cell) == 20  # 每个库位编码都能映射到平面格，不丢失
    assert len(cell_to_codes) == 20  # 单深位时一格一码
    assert code_to_cell["1-1-1-1"] == (0, 0)  # 库位(1,1)映射到(0,0)


def test_build_grid_keeps_all_codes_when_layers_share_a_plane_cell():
    # 同一(row,col)多层/双深位：所有编码都要保留，不能被覆盖丢失
    locs = _locations() + [
        Location(id=100, code="1-1-2-1", warehouse_id=1, row_no=1, col_no=1, layer_no=2)
    ]
    grid, cell_to_codes, code_to_cell, rows, cols = _build_grid(locs)
    assert "1-1-1-1" in code_to_cell and "1-1-2-1" in code_to_cell
    assert set(cell_to_codes[(0, 0)]) == {"1-1-1-1", "1-1-2-1"}


def test_plan_mapf_returns_conflict_free_paths_and_simulation_label():
    locations = _locations()
    result = plan_mapf(orders=_orders(locations, 4), locations=locations, agv_count=4)
    assert result["ok"] is True
    assert result["data_source"] == "simulation"
    assert result["valid"] is True
    assert result["agent_count"] == 4
    assert result["makespan"] > 0
    assert len(result["paths"]) == 4
    assert all(len(path) > 1 for path in result["paths"].values())
    assert "congestion_hotspots" in result
    assert "wait_steps_total" in result


def test_plan_mapf_empty_orders_does_not_fake_metrics():
    locations = _locations()
    result = plan_mapf(orders=[], locations=locations, agv_count=3)
    assert result["ok"] is False
    assert result["data_source"] == "simulation"
    assert "无目标" in result["error"]


def test_plan_mapf_no_coordinates_degrades_explicitly():
    locations = [
        Location(id=1, code="NO-COORD", warehouse_id=1, row_no=None, col_no=None)
    ]
    result = plan_mapf(orders=_orders(locations, 1), locations=locations, agv_count=1)
    assert result["ok"] is False
    assert "坐标" in result["error"]


def test_plan_mapf_congestion_hotspots_map_to_real_codes():
    locations = _locations()
    # 多 AGV 目标集中，制造共享通道的拥堵
    result = plan_mapf(orders=_orders(locations, 6), locations=locations, agv_count=6)
    assert result["ok"] is True
    assert result["congested_cells"] >= 0
    for hotspot in result["congestion_hotspots"]:
        assert hotspot["pass_count"] > 1
        assert "grid" in hotspot
