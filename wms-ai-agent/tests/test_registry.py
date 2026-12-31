import asyncio
from datetime import datetime
from typing import Any

from app.domain.models import (
    CheckResult,
    Device,
    FulfillmentOrder,
    InboundReceipt,
    InventoryItem,
    InventorySummary,
    Location,
    LocationOccupancy,
    MaintenanceRecord,
    OutboundOrder,
    Sku,
    StockMovement,
    StockWarning,
    TaskRecord,
    Warehouse,
)
from app.domain.ports import WmsAdapter
from app.tools.inventory_tools import build_inventory_tools
from app.tools.registry import WRITE_TOOL_STUBS


class FakeAdapter(WmsAdapter):
    def query_inventory(self, sku_code=None, warehouse_code=None, limit=50):
        return [
            InventoryItem(
                sku_id=1,
                sku_code=sku_code or "sku1",
                sku_name="电机",
                warehouse_id=2,
                warehouse_code=warehouse_code,
                available_qty=100,
            )
        ]

    def inventory_summary(self, sku_code=None, warehouse_code=None):
        return InventorySummary(total_items=1, total_skus=1, total_warehouses=1)

    def stock_movements(self, sku_code=None, since=None, limit=50):
        return [StockMovement(id=1, sku_id=1, quantity=-5, occurred_at=datetime(2026, 12, 7))]

    def list_warehouses(self):
        return [Warehouse(id=2, code="ck1", name="仓库1")]

    def list_skus(self, sku_code=None, limit=200):
        return [Sku(id=1, code="sku1", name="电机", category_id=7)]

    def list_locations(self, warehouse_code=None, limit=500):
        return [
            Location(id=1, code="L1", warehouse_id=2, row_no=1, col_no=1, status="AVAILABLE")
        ]

    def location_occupancy(self, limit=500):
        return [LocationOccupancy(location_id=1, sku_id=1)]

    def pending_outbound_orders(self, warehouse_code=None, limit=200):
        return [OutboundOrder(id=1, order_no="O1", warehouse_code="ck1")]

    def analysis_movements(self, since=None, limit=2000):
        return []

    def batch_available(self, sku_code):
        return False

    def stock_warnings(self):
        return [StockWarning(id=1, sku_id=1, min_stock=10)]

    def task_records(self, warehouse_code=None, limit=1000):
        return [TaskRecord(id=1, task_no="T1", status=1)]

    def device_records(self):
        return [Device(id=1, code="D1", name="设备1")]

    def maintenance_records(self):
        return [MaintenanceRecord(id=1, record_no="M1", device_id=1)]

    def check_results(self):
        return [CheckResult(id=1, order_no="C1", sku_id=1, book_qty=10, real_qty=9)]

    def inbound_receipts(self):
        return [InboundReceipt(id=1, order_no="R1", sku_id=1, expect_qty=10, recv_qty=9)]

    def fulfillment_orders(self, warehouse_code=None):
        return [FulfillmentOrder(id=1, order_no="O1")]

    def health_check(self):
        return True


def test_registry_registers_only_read_only_tools():
    registry = build_inventory_tools(FakeAdapter())
    assert registry.names() == ["inventory_summary", "query_inventory", "stock_movements"]
    assert all(defn.read_only for defn in registry.definitions())
    assert len(registry.ollama_tools()) == 3
    assert registry.ollama_tools()[0]["type"] == "function"
    assert all(not stub["enabled"] for stub in WRITE_TOOL_STUBS.values())


def test_tool_call_returns_standard_data():
    registry = build_inventory_tools(FakeAdapter())
    result = asyncio.run(registry.call("query_inventory", {"sku_code": "电机"}))
    assert result["ok"] is True
    assert result["count"] == 1
    assert result["data"][0]["sku_name"] == "电机"
    result = asyncio.run(registry.call("inventory_summary", {}))
    assert result["data"]["total_items"] == 1


def test_seven_read_only_tools_are_registered():
    from app.adapters.sql_adapter import SqlAdapter
    from app.tools.algorithm_tools import register_algorithm_tools

    registry = build_inventory_tools(FakeAdapter())
    registry = register_algorithm_tools(registry, SqlAdapter.__new__(SqlAdapter))
    assert len(registry.names()) == 7
    assert all(defn.read_only for defn in registry.definitions())
    assert "optimize_wave_assignment" in registry.names()
    assert "suggest_waves" in registry.names()
    assert "suggest_locations" in registry.names()
    assert "suggest_reslot" in registry.names()


def test_seventeen_read_only_tools_are_registered():
    from app.adapters.sql_adapter import SqlAdapter
    from app.tools.algorithm_tools import register_algorithm_tools
    from app.tools.intelligence_tools import register_intelligence_tools

    registry = build_inventory_tools(FakeAdapter())
    registry = register_intelligence_tools(
        register_algorithm_tools(registry, SqlAdapter.__new__(SqlAdapter)),
        SqlAdapter.__new__(SqlAdapter),
    )
    assert len(registry.names()) == 17
    assert all(defn.read_only for defn in registry.definitions())
    for name in (
        "forecast_demand", "predict_stockout", "suggest_replenishment", "suggest_transfer",
        "forecast_labor", "detect_anomalies", "predict_fulfillment_risk",
        "predict_maintenance", "suggest_pick_path",
    ):
        assert name in registry.names()


def test_pick_path_tool_binds_wave_number_to_wave_locations():
    from app.tools.intelligence_tools import register_intelligence_tools

    class WaveAdapter(FakeAdapter):
        def wave_pick_locations(self, wave_no, limit=500):
            return ["L1"] if wave_no == "W-1" else []

    adapter = WaveAdapter()
    registry = register_intelligence_tools(build_inventory_tools(adapter), adapter)
    result = asyncio.run(registry.call("suggest_pick_path", {"wave_no": "W-1"}))
    assert result["ok"] is True
    assert result["data"]["wave_no"] == "W-1"
    assert result["meta"]["basis"].startswith("指定波次")

    missing = asyncio.run(registry.call("suggest_pick_path", {"wave_no": "W-404"}))
    assert missing["ok"] is False
    assert "未找到波次" in missing["error"]


def test_registry_rejects_missing_required_arguments_in_plain_language():
    from app.tools.registry import ToolDefinition, ToolRegistry

    def demo_handler(sku_code: str) -> dict[str, Any]:
        return {"ok": True, "sku_code": sku_code}

    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="demo_required",
            description="演示必填参数校验",
            parameters={
                "type": "object",
                "properties": {
                    "sku_code": {"type": "string", "description": "物料编码或名称"},
                },
                "required": ["sku_code"],
            },
        ),
        demo_handler,
    )

    try:
        asyncio.run(registry.call("demo_required", {}))
    except ValueError as exc:
        assert "缺少必填信息：物料编码或名称" in str(exc)
    else:
        raise AssertionError("缺少必填参数时应抛出 ValueError")

    assert asyncio.run(registry.call("demo_required", {"sku_code": "sku1"}))["ok"] is True
