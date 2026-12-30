from __future__ import annotations

from datetime import datetime
from typing import Any

from ..domain.models import ToolResult
from ..domain.ports import WmsAdapter
from .registry import ToolDefinition, ToolRegistry

_STRING = {"type": "string"}
_INTEGER = {"type": "integer"}


def _string_or_none(value: Any) -> str | None:
    if value is None or value == "":
        return None
    return str(value)


def build_inventory_tools(adapter: WmsAdapter) -> ToolRegistry:
    registry = ToolRegistry()

    def query_inventory(
        sku_code: str | None = None,
        warehouse_code: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        try:
            items = adapter.query_inventory(
                sku_code=_string_or_none(sku_code),
                warehouse_code=_string_or_none(warehouse_code),
                limit=int(limit or 50),
            )
            return ToolResult(
                ok=True,
                tool="query_inventory",
                data=[item.model_dump(mode="json") for item in items],
                count=len(items),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="query_inventory", error=str(exc)).model_dump()

    def inventory_summary(
        sku_code: str | None = None,
        warehouse_code: str | None = None,
    ) -> dict[str, Any]:
        try:
            summary = adapter.inventory_summary(
                sku_code=_string_or_none(sku_code),
                warehouse_code=_string_or_none(warehouse_code),
            )
            return ToolResult(
                ok=True,
                tool="inventory_summary",
                data=summary.model_dump(mode="json"),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="inventory_summary", error=str(exc)).model_dump()

    def stock_movements(
        sku_code: str | None = None,
        since: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        try:
            since_dt: datetime | None = None
            if since:
                since_dt = datetime.fromisoformat(str(since).replace("Z", "+00:00"))
            movements = adapter.stock_movements(
                sku_code=_string_or_none(sku_code),
                since=since_dt,
                limit=int(limit or 50),
            )
            return ToolResult(
                ok=True,
                tool="stock_movements",
                data=[m.model_dump(mode="json") for m in movements],
                count=len(movements),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="stock_movements", error=str(exc)).model_dump()

    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="query_inventory",
            description="按物料编码或物料名称（也支持仓库编码）查询库存明细，返回账面量、冻结量、锁定量与可用量。本工具返回库存明细，不用于计算库存总量；统计总量请使用 inventory_summary。",
            parameters={
                "type": "object",
                "properties": {
                    "sku_code": {**_STRING, "description": "物料编码或物料名称，例如：电机"},
                    "warehouse_code": {**_STRING, "description": "仓库编码，可选"},
                    "limit": {**_INTEGER, "description": "最多返回条数，默认 50"},
                },
                "required": [],
            },
        ),
        query_inventory,
    )
    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="inventory_summary",
            description="按物料或仓库汇总库存，返回物料数、仓库数以及账面/冻结/锁定/可用总量。",
            parameters={
                "type": "object",
                "properties": {
                    "sku_code": {**_STRING, "description": "物料编码或物料名称，可选"},
                    "warehouse_code": {**_STRING, "description": "仓库编码，可选"},
                },
                "required": [],
            },
        ),
        inventory_summary,
    )
    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="stock_movements",
            description="查询物料的库存流水（出入库记录），可按起始时间过滤。",
            parameters={
                "type": "object",
                "properties": {
                    "sku_code": {**_STRING, "description": "物料编码或物料名称，可选"},
                    "since": {**_STRING, "description": "起始时间，ISO 格式，如 2026-10-01T00:00:00，可选"},
                    "limit": {**_INTEGER, "description": "最多返回条数，默认 50"},
                },
                "required": [],
            },
        ),
        stock_movements,
    )
    return registry
