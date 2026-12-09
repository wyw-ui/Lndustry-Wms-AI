from decimal import Decimal

from app.domain.models import InventoryItem, InventorySummary, StockMovement, ToolResult


def test_inventory_item_defaults_and_round_trip():
    item = InventoryItem(
        sku_id=1,
        sku_code="sku1",
        sku_name="电机",
        warehouse_id=2,
        warehouse_code="ck1",
        on_hand_qty=Decimal("100.0000"),
        available_qty=Decimal("85.0000"),
    )
    assert item.frozen_qty == Decimal("0")
    assert item.locked_qty == Decimal("0")
    data = item.model_dump(mode="json")
    assert data["sku_name"] == "电机"
    assert data["available_qty"] == "85.0000"


def test_summary_and_movement_models():
    summary = InventorySummary(total_items=3, total_skus=2, total_warehouses=1)
    assert summary.available_qty == Decimal("0")
    movement = StockMovement(id=1, sku_id=2, quantity=Decimal("-5"))
    assert movement.movement_type is None
    result = ToolResult(ok=True, tool="query_inventory", count=1, data=[])
    assert result.model_dump()["ok"] is True
