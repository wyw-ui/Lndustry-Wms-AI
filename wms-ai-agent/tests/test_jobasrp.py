"""JOBASRP 联合建模测试：验证真实输入、联合成本、改进有效性与仿真标注。"""
from decimal import Decimal

from app.domain.models import Location, OutboundOrder, OutboundOrderLine
from app.simulation.jobasrp import solve_jobasrp


def _locations() -> list[Location]:
    return [
        Location(
            id=i * 5 + j + 1,
            code=f"{i + 1}-{j + 1}-1-1",
            warehouse_id=1,
            row_no=i + 1,
            col_no=j + 1,
            layer_no=1,
        )
        for i in range(5)
        for j in range(5)
    ]


def _orders(locations: list[Location], count: int) -> list[OutboundOrder]:
    orders = []
    for i in range(count):
        # 两件/单，制造合批收益空间
        codes = [
            locations[(i * 3) % len(locations)].code,
            locations[(i * 3 + 1) % len(locations)].code,
        ]
        orders.append(
            OutboundOrder(
                id=i + 1,
                order_no=f"CK-{i + 1:04d}",
                warehouse_code="ck1",
                lines=[
                    OutboundOrderLine(sku_id=1, quantity=Decimal("1"), location_code=code)
                    for code in codes
                ],
            )
        )
    return orders


def test_jobasrp_returns_joint_plan_with_simulation_label():
    locations = _locations()
    result = solve_jobasrp(orders=_orders(locations, 8), locations=locations)
    assert result["ok"] is True
    assert result["data_source"] == "simulation"
    assert result["order_count"] == 8
    assert result["batch_count"] >= 1
    assert result["joint_cost"] > 0
    assert len(result["plan"]) == result["batch_count"]
    total_orders = sum(item["order_count"] for item in result["plan"])
    assert total_orders == 8


def test_jobasrp_batching_improves_over_each_order_alone():
    locations = _locations()
    result = solve_jobasrp(orders=_orders(locations, 10), locations=locations, max_batch_size=4)
    assert result["ok"] is True
    # 合批联合成本不应高于单单独批基线
    assert result["joint_cost"] <= result["baseline_cost_each_order_alone"] + 1e-6
    assert result["improvement_pct"] >= 0


def test_jobasrp_preserves_real_order_numbers_and_codes():
    locations = _locations()
    orders = _orders(locations, 6)
    result = solve_jobasrp(orders=orders, locations=locations)
    planned_orders = {no for item in result["plan"] for no in item["order_numbers"]}
    assert planned_orders == {order.order_no for order in orders}
    valid_codes = {loc.code for loc in locations}
    for item in result["plan"]:
        assert set(item["pick_codes"]) <= valid_codes


def test_jobasrp_empty_orders_does_not_fake_result():
    locations = _locations()
    result = solve_jobasrp(orders=[], locations=locations)
    assert result["ok"] is False
    assert result["data_source"] == "simulation"
    assert "无输入" in result["error"]
