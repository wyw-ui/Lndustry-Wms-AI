""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from ..adapters.sql_adapter import SqlAdapter
from ..algorithms.params import (
    algorithm_meta,
    decision_time,
    page_meta,
    reason_code,
    section as algorithm_section,
)
from ..algorithms.intelligence import (
    detect_anomalies,
    forecast_demand,
    forecast_labor,
    predict_fulfillment_risk,
    predict_maintenance,
    predict_stockout,
    suggest_pick_path,
    suggest_replenishment,
    suggest_transfer,
)
from ..domain.models import ToolResult
from .registry import ToolDefinition, ToolRegistry


def _movements(adapter: SqlAdapter, as_of: datetime, weeks: int = 8) -> list[Any]:
    return adapter.analysis_movements(since=as_of - timedelta(weeks=weeks))


def _pick_sku(adapter: SqlAdapter, sku_code: str | None, movements: list[Any]) -> str | None:
    if sku_code:
        return sku_code
    counts: dict[str, int] = {}
    for movement in movements:
        code = movement.sku_code or movement.sku_name
        if code:
            counts[code] = counts.get(code, 0) + 1
    return max(counts, key=counts.get) if counts else None


def register_intelligence_tools(registry: ToolRegistry, adapter: SqlAdapter) -> ToolRegistry:
    def forecast_demand_tool(sku_code: str | None = None, days: int = 7) -> dict[str, Any]:
        try:
            as_of = decision_time()
            movements = _movements(adapter, as_of)
            selected = _pick_sku(adapter, sku_code, movements)
            result = forecast_demand(
                movements, selected, days=int(days if days is not None else 7),
                params=algorithm_section("forecast"),
                as_of=as_of,
            )
            returned = min(len(result), 10)
            return ToolResult(
                ok=True,
                tool="forecast_demand",
                data=result[:10],
                count=len(result),
                meta=page_meta(
                    len(result), returned,
                    sku_filter=selected,
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    reason_code=reason_code(len(result), no_data=not movements),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="forecast_demand", error=str(exc)).model_dump()

    def predict_stockout_tool(
        sku_code: str | None = None, horizon_days: int = 14
    ) -> dict[str, Any]:
        try:
            as_of = decision_time()
            movements = _movements(adapter, as_of)
            selected = _pick_sku(adapter, sku_code, movements)
            forecasts = forecast_demand(
                movements, selected, days=horizon_days,
                params=algorithm_section("forecast"),
                as_of=as_of,
            )
            result = predict_stockout(
                forecasts,
                adapter.query_inventory(limit=200),
                adapter.stock_warnings(),
                horizon_days=int(horizon_days if horizon_days is not None else 14),
                receipts=adapter.inbound_receipts(),
                params=algorithm_section("inbound"),
                as_of=as_of,
            )
            returned = min(len(result), 10)
            return ToolResult(
                ok=True,
                tool="predict_stockout",
                data=result[:10],
                count=len(result),
                meta=page_meta(
                    len(result), returned,
                    sku_filter=selected,
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    source_inventory_limit=200,
                    basis="需求预测 + 可用库存 + 在途入库 + 预警阈值",
                    reason_code=reason_code(len(result), no_data=not movements),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="predict_stockout", error=str(exc)).model_dump()

    def suggest_replenishment_tool(
        sku_code: str | None = None, warehouse_code: str | None = None
    ) -> dict[str, Any]:
        try:
            as_of = decision_time()
            movements = _movements(adapter, as_of)
            selected = _pick_sku(adapter, sku_code, movements)
            forecasts = forecast_demand(
                movements, selected, days=14,
                params=algorithm_section("forecast"),
                as_of=as_of,
            )
            inventory = adapter.query_inventory(
                warehouse_code=warehouse_code or None, limit=200
            )
            result = suggest_replenishment(
                forecasts,
                inventory,
                adapter.stock_warnings(),
                lead_time_days=int(
                    algorithm_section("replenishment").get("lead_time_days", 3)
                ),
                receipts=adapter.inbound_receipts(),
                params=algorithm_section("inbound"),
                as_of=as_of,
            )
            returned = min(len(result), 10)
            all_zero = bool(result) and all(
                Decimal(str(row.get("suggested_qty", 0))) <= 0 for row in result
            )
            return ToolResult(
                ok=True,
                tool="suggest_replenishment",
                data=result[:10],
                count=len(result),
                meta=page_meta(
                    len(result), returned,
                    sku_filter=selected,
                    warehouse_filter=warehouse_code,
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    source_inventory_limit=200,
                    basis="需求预测 + 可用库存 + 同物料在途入库 + 预警阈值",
                    reason_code=reason_code(
                        len(result), no_data=not movements, all_zero=all_zero
                    ),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="suggest_replenishment", error=str(exc)).model_dump()

    def suggest_transfer_tool(sku_code: str | None = None) -> dict[str, Any]:
        try:
            as_of = decision_time()
            movements = _movements(adapter, as_of)
            selected = _pick_sku(adapter, sku_code, movements)
            forecasts = forecast_demand(
                movements, selected, days=14, params=algorithm_section("forecast"), as_of=as_of
            )
            result = suggest_transfer(
                adapter.query_inventory(limit=200),
                adapter.task_records(),
                adapter.stock_warnings(),
                sku_code=sku_code or None,
                forecasts=forecasts,
                params={
                    **algorithm_section("transfer"),
                    "inbound": algorithm_section("inbound"),
                },
                receipts=adapter.inbound_receipts(),
                as_of=as_of,
            )
            returned = min(len(result), 10)
            return ToolResult(
                ok=True,
                tool="suggest_transfer",
                data=result[:10],
                count=len(result),
                meta=page_meta(
                    len(result), returned,
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    source_inventory_limit=200,
                    basis="库存快照 + 同物料在途入库 + 未带物料任务提示",
                    reason_code=reason_code(len(result), no_data=not movements),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="suggest_transfer", error=str(exc)).model_dump()

    def forecast_labor_tool(warehouse_code: str | None = None, days: int = 7) -> dict[str, Any]:
        try:
            as_of = decision_time()
            orders = adapter.fulfillment_orders(warehouse_code or None)
            tasks = adapter.task_records(warehouse_code or None)
            result = forecast_labor(
                orders,
                tasks,
                warehouse_code=warehouse_code or None,
                days=int(days if days is not None else 7),
                params=algorithm_section("labor"),
                as_of=as_of,
            )
            return ToolResult(
                ok=True,
                tool="forecast_labor",
                data=result,
                meta=algorithm_meta(
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    reason_code=reason_code(1, no_data=not orders and not tasks),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="forecast_labor", error=str(exc)).model_dump()

    def detect_anomalies_tool(warehouse_code: str | None = None) -> dict[str, Any]:
        try:
            as_of = decision_time()
            receipts = adapter.inbound_receipts()
            checks = adapter.check_results()
            tasks = adapter.task_records(warehouse_code or None)
            if warehouse_code:
                receipts = [r for r in receipts if r.warehouse_code == warehouse_code]
                checks = [c for c in checks if c.warehouse_code == warehouse_code]
            result = detect_anomalies(
                receipts, checks, tasks, params=algorithm_section("anomaly")
            )
            returned = min(len(result), 30)
            return ToolResult(
                ok=True,
                tool="detect_anomalies",
                data=result[:30],
                count=len(result),
                meta=page_meta(
                    len(result), returned,
                    warehouse_filter=warehouse_code,
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    reason_code=reason_code(
                        len(result), no_data=not (receipts or checks or tasks)
                    ),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="detect_anomalies", error=str(exc)).model_dump()

    def predict_fulfillment_risk_tool(
        order_no: str | None = None, warehouse_code: str | None = None
    ) -> dict[str, Any]:
        try:
            as_of = decision_time()
            orders = adapter.fulfillment_orders(warehouse_code or None)
            if order_no:
                matched = [order for order in orders if order.order_no == order_no]
                warnings: list[str] = []
                if not matched:
                    warnings.append(f"未找到订单 {order_no}，已按全部订单评估")
                    matched = orders
            else:
                matched = orders
                warnings = []
            result = predict_fulfillment_risk(
                matched, params=algorithm_section("fulfillment")
            )
            returned = min(len(result), 20)
            return ToolResult(
                ok=True,
                tool="predict_fulfillment_risk",
                data=result[:20],
                count=len(result),
                meta=page_meta(
                    len(result), returned,
                    warnings=warnings,
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    reason_code=reason_code(len(result), no_data=not orders),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="predict_fulfillment_risk", error=str(exc)).model_dump()

    def predict_maintenance_tool(device_id: str | None = None) -> dict[str, Any]:
        try:
            as_of = decision_time()
            devices = adapter.device_records()
            records = adapter.maintenance_records()
            if device_id:
                filtered = [
                    device
                    for device in devices
                    if str(device.id) == str(device_id) or device.code == device_id
                ]
                warnings: list[str] = []
                if not filtered:
                    warnings.append(f"未找到设备 {device_id}，已按全部设备评估")
                    filtered = devices
                devices = filtered
            else:
                warnings = []
            result = predict_maintenance(
                devices,
                records,
                as_of=as_of,
                params=algorithm_section("maintenance"),
            )
            returned = min(len(result), 10)
            return ToolResult(
                ok=True,
                tool="predict_maintenance",
                data=result[:10],
                count=len(result),
                meta=page_meta(
                    len(result), returned,
                    warnings=warnings,
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    reason_code=reason_code(
                        len(result), no_data=not devices or not records
                    ),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="predict_maintenance", error=str(exc)).model_dump()

    def suggest_pick_path_tool(
        wave_no: str | None = None,
        warehouse_code: str | None = None,
        routing_strategy: str = "NEAREST",
    ) -> dict[str, Any]:
        try:
            as_of = decision_time()
            locations = adapter.list_locations(warehouse_code or None)
            location_codes = {location.id: location.code for location in locations}
            if wave_no:
                wave_codes = adapter.wave_pick_locations(wave_no)
                known_codes = set(location_codes.values())
                pick_codes = [code for code in wave_codes if code in known_codes]
                if not pick_codes:
                    return ToolResult(
                        ok=False,
                        tool="suggest_pick_path",
                        error=f"未找到波次 {wave_no} 的拣货库位明细，请核对波次号，或未创建该波次出库任务",
                    ).model_dump()
                basis = "指定波次拣货库位 + 当前任务快照 + 设备状态"
            else:
                occupancy = adapter.location_occupancy()
                pick_codes = [
                    location_codes[item.location_id]
                    for item in occupancy
                    if item.location_id in location_codes
                ]
                basis = "全仓库位占用 + 当前任务快照 + 设备状态"
            result = suggest_pick_path(
                wave_no,
                locations,
                pick_codes,
                adapter.task_records(warehouse_code or None),
                adapter.device_records(),
                routing_strategy=str(routing_strategy or "NEAREST").upper(),
                params=algorithm_section("pick_path"),
            )
            if result.get("ok") is False:
                return ToolResult(
                    ok=False,
                    tool="suggest_pick_path",
                    error=str(result.get("error") or "拣货路径输入无效"),
                ).model_dump()
            stop_count = int(result.get("stop_count") or 0)
            return ToolResult(
                ok=True,
                tool="suggest_pick_path",
                data=result,
                meta=algorithm_meta(
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    basis=basis,
                    routing_strategy=result.get("routing_strategy"),
                    reason_code=reason_code(1, no_data=stop_count == 0),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="suggest_pick_path", error=str(exc)).model_dump()

    definitions = [
        (
            "forecast_demand",
            "基于近8周出库流水预测未来N天物料需求量、趋势与预估区间；返回具体数字。",
            {"sku_code": "物料编码或名称，可选，不填则自动取流水最活跃的物料", "days": "预测天数，默认7"},
            ["forecast_demand_tool", ("days", int)],
        ),
        (
            "predict_stockout",
            "结合预测需求、当前可用库存与预警阈值计算预计缺货天数和高中低风险等级。",
            {"sku_code": "物料编码或名称，可选", "horizon_days": "预测窗口天数，默认14"},
            ["predict_stockout_tool", ("horizon_days", int)],
        ),
        (
            "suggest_replenishment",
            "按预测需求×补货周期减可用库存计算动态补货量与触发原因，替代固定阈值。",
            {"sku_code": "物料编码或名称，可选", "warehouse_code": "真实仓库编码，可选，禁止编造"},
            ["suggest_replenishment_tool", None],
        ),
        (
            "suggest_transfer",
            "跨仓调拨建议：从有货仓调到缺货仓，数量、源/目标仓与在途口径说明。",
            {"sku_code": "物料编码或名称，可选"},
            ["suggest_transfer_tool", None],
        ),
        (
            "forecast_labor",
            "按历史订单、任务、拣选行预测未来N天人力需求（人时/人数 KPI 卡）。",
            {"warehouse_code": "真实仓库编码，可选，禁止编造", "days": "预测天数，默认7"},
            ["forecast_labor_tool", ("days", int)],
        ),
        (
            "detect_anomalies",
            "聚合入库短收、盘点差异、盘点录入缺失、任务异常，输出异常清单与根因线索。",
            {"warehouse_code": "真实仓库编码，可选，禁止编造"},
            ["detect_anomalies_tool", None],
        ),
        (
            "predict_fulfillment_risk",
            "按计划时间、任务进度与历史履约率识别延迟风险订单并给出升级建议。",
            {"order_no": "订单号，可选", "warehouse_code": "真实仓库编码，可选，禁止编造"},
            ["predict_fulfillment_risk_tool", None],
        ),
        (
            "predict_maintenance",
            "基于维护记录间隔、耗时与成本预测设备下次维护窗口和故障风险。",
            {"device_id": "设备ID或编码，可选"},
            ["predict_maintenance_tool", None],
        ),
        (
            "suggest_pick_path",
            "拣货路径规划，支持NEAREST最近邻/S_SHAPE蛇形/RETURN返回型巷道策略，含距离、耗时与拥堵/设备因子；只读建议。",
            {
                "wave_no": "波次号，可选",
                "warehouse_code": "真实仓库编码，可选，禁止编造",
                "routing_strategy": "路径策略：NEAREST/S_SHAPE/RETURN，默认NEAREST",
            },
            ["suggest_pick_path_tool", None],
        ),
    ]
    handlers = {
        "forecast_demand_tool": forecast_demand_tool,
        "predict_stockout_tool": predict_stockout_tool,
        "suggest_replenishment_tool": suggest_replenishment_tool,
        "suggest_transfer_tool": suggest_transfer_tool,
        "forecast_labor_tool": forecast_labor_tool,
        "detect_anomalies_tool": detect_anomalies_tool,
        "predict_fulfillment_risk_tool": predict_fulfillment_risk_tool,
        "predict_maintenance_tool": predict_maintenance_tool,
        "suggest_pick_path_tool": suggest_pick_path_tool,
    }
    for name, description, properties, handler_spec in definitions:
        required: list[str] = []
        if name == "suggest_locations":
            required = ["sku_code"]
        registry.register(
            ToolDefinition(
                name=name,
                description=description,
                parameters={
                    "type": "object",
                    "properties": {
                        key: {
                            "type": "integer" if key in {"days", "horizon_days"} else "string",
                            "description": value,
                        }
                        for key, value in properties.items()
                    },
                    "required": required,
                },
            ),
            handlers[handler_spec[0]],
        )
    return registry
