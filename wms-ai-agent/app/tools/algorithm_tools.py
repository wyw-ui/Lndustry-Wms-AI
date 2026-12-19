""
from __future__ import annotations

from collections import defaultdict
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
from ..algorithms.reslot import suggest_reslot
from ..algorithms.slotting import suggest_locations
from ..algorithms.wave import suggest_waves
from ..domain.models import ToolResult
from .registry import ToolRegistry, ToolDefinition


def _anchor(locations: list[Any]) -> tuple[tuple[float, float], str]:
    picking = [
        location
        for location in locations
        if location.zone_type == 2
        and location.row_no is not None
        and location.col_no is not None
    ]
    if picking:
        anchor = (
            sum(float(location.row_no) for location in picking) / len(picking),
            sum(float(location.col_no) for location in picking) / len(picking),
        )
        return anchor, "拣货区库区中心作为拣货口锚点"
    return (0.0, 0.0), "拣货口锚点缺失，取仓库坐标原点(0,0)近似"


def _affinity_from_movements(movements: list[Any], sku_locations: dict[int, str]) -> dict[int, set[str]]:
    ""
    cooccurrence: dict[str, set[int]] = defaultdict(set)
    for movement in movements:
        if movement.biz_no:
            cooccurrence[movement.biz_no].add(movement.sku_id)
    related: dict[int, set[int]] = defaultdict(set)
    for sku_ids in cooccurrence.values():
        if len(sku_ids) < 2:
            continue
        for sku_id in sku_ids:
            related[sku_id].update(sku_ids - {sku_id})
    affinity: dict[int, set[str]] = defaultdict(set)
    for sku_id, related_ids in related.items():
        for related_id in related_ids:
            code = sku_locations.get(related_id)
            if code:
                affinity[sku_id].add(code)
    return dict(affinity)


def _frequency_from_movements(movements: list[Any], days: int = 56) -> dict[int, Decimal]:
    ""
    counts: dict[int, int] = defaultdict(int)
    for movement in movements:
        if (movement.movement_type == "SALES_OUT" or movement.direction in {2, -1}) and movement.quantity:
            counts[movement.sku_id] += 1
    span = max(1, days)
    return {sku_id: Decimal(count) / Decimal(span) for sku_id, count in counts.items()}


def register_algorithm_tools(registry: ToolRegistry, adapter: SqlAdapter) -> ToolRegistry:
    ""

    def suggest_waves_tool(
        warehouse_code: str | None = None,
        max_orders_per_wave: int = 5,
        strategy: str = "AUTO",
        local_search_iterations: int = 0,
    ) -> dict[str, Any]:
        try:
            as_of = decision_time()
            requested = warehouse_code or None
            orders = adapter.pending_outbound_orders(warehouse_code=requested)
            warnings: list[str] = []
            if not orders and requested:
                orders = adapter.pending_outbound_orders(warehouse_code=None)
                warnings.append(f"仓库编码 {requested} 未匹配到待成波订单，已按全部仓库查询")
            locations = adapter.list_locations(warehouse_code=None)
            coords = {
                location.code: (float(location.row_no), float(location.col_no))
                for location in locations
                if location.row_no is not None and location.col_no is not None
            }
            capacity = algorithm_section("wave")
            skipped: list[dict[str, Any]] = []
            suggestions = suggest_waves(
                orders,
                location_coords=coords,
                max_orders_per_wave=max_orders_per_wave,
                strategy=str(strategy or "AUTO").upper(),
                capacity=capacity,
                local_search_iterations=int(local_search_iterations or 0),
                skipped_out=skipped,
            )
            if skipped:
                needs_split = any("人工拆单" in str(row.get("reason", "")) for row in skipped)
                suffix = "含单订单自身超容量，需人工拆单" if needs_split else "已拆到后续波次"
                warnings.append(f"{len(skipped)} 条订单因容量硬约束未并入当前波次，{suffix}")
            return ToolResult(
                ok=True,
                tool="suggest_waves",
                data=[item.model_dump(mode="json") for item in suggestions],
                count=len(suggestions),
                meta=page_meta(
                    len(suggestions), len(suggestions),
                    requires_confirmation=True,
                    note="只读建议草稿，需人工确认后才可在业务系统成波",
                    orders_considered=len(orders),
                    strategy=str(strategy or "AUTO").upper(),
                    skipped_orders=skipped[:20],
                    warnings=warnings,
                    as_of=as_of.isoformat(),
                    reason_code=reason_code(len(suggestions), no_data=not orders),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="suggest_waves", error=str(exc)).model_dump()

    def suggest_locations_tool(
        sku_code: str,
        quantity: int = 1,
        strategy: str = "AUTO",
        top_n: int = 5,
        warehouse_code: str | None = None,
    ) -> dict[str, Any]:
        try:
            as_of = decision_time()
            skus = adapter.list_skus(sku_code=sku_code, limit=5)
            if not skus:
                return ToolResult(
                    ok=True,
                    tool="suggest_locations",
                    data=[],
                    count=0,
                    meta=algorithm_meta(
                        warning=f"未找到物料 {sku_code}",
                        as_of=as_of.isoformat(),
                        reason_code="no_data",
                    ),
                ).model_dump()
            sku = skus[0]
            locations = adapter.list_locations(warehouse_code=warehouse_code or None)
            occupancy = adapter.location_occupancy()
            all_skus = adapter.list_skus(limit=500)
            anchor, anchor_note = _anchor(locations)
            location_codes = {location.id: location.code for location in locations}
            sku_locations: dict[int, str] = {}
            for item in occupancy:
                code = location_codes.get(item.location_id)
                if code:
                    sku_locations.setdefault(item.sku_id, code)
            movements = adapter.analysis_movements(
                since=as_of - timedelta(weeks=8)
            )
            affinity = _affinity_from_movements(movements, sku_locations)
            frequency = _frequency_from_movements(movements)
            rejected: list[dict[str, Any]] = []
            suggestions = suggest_locations(
                sku,
                locations,
                occupancy,
                quantity=int(quantity or 1),
                strategy=str(strategy or "AUTO").upper(),
                top_n=int(top_n or 5),
                anchor=anchor,
                has_batch=adapter.batch_available(sku.code),
                sku_categories={item.id: item.category_id for item in all_skus},
                affinity_locations=affinity,
                order_frequency=frequency,
                params=algorithm_section("slotting"),
                rejected_out=rejected,
            )
            return ToolResult(
                ok=True,
                tool="suggest_locations",
                data=[item.model_dump(mode="json") for item in suggestions],
                count=len(suggestions),
                meta=page_meta(
                    len(suggestions), len(suggestions),
                    anchor_assumption=anchor_note,
                    requires_confirmation=True,
                    note="只读建议，不上架、不回写库位",
                    strategy=str(strategy or "AUTO").upper(),
                    rejected_locations=rejected[:20],
                    warnings=[
                        f"{len(rejected)} 个库位因超重/超容积/状态不可用被一票否决"
                    ] if rejected else [],
                    as_of=as_of.isoformat(),
                    reason_code=reason_code(
                        len(suggestions), no_data=not locations, all_zero=bool(rejected) and not suggestions
                    ),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="suggest_locations", error=str(exc)).model_dump()

    def suggest_reslot_tool(
        warehouse_code: str | None = None,
        top_n: int = 5,
        weeks: int = 8,
    ) -> dict[str, Any]:
        try:
            as_of = decision_time()
            since = as_of - timedelta(weeks=int(weeks or 8))
            movements = adapter.analysis_movements(since=since)
            
            locations = adapter.list_locations(warehouse_code=warehouse_code or None)
            if warehouse_code and not locations:
                locations = adapter.list_locations()
            skus = adapter.list_skus(limit=500)
            anchor, anchor_note = _anchor(locations)
            occupancy = adapter.location_occupancy()
            location_codes = {location.id: location.code for location in locations}
            sku_locations: dict[int, str] = {}
            for item in occupancy:
                code = location_codes.get(item.location_id)
                if code:
                    sku_locations.setdefault(item.sku_id, code)
            result = suggest_reslot(
                movements,
                skus,
                locations,
                top_n=int(top_n or 5),
                anchor=anchor,
                anchor_note=anchor_note,
                sku_locations=sku_locations,
                sku_categories={sku.id: sku.category_id for sku in skus},
                params=algorithm_section("reslot"),
            )
            return ToolResult(
                ok=True,
                tool="suggest_reslot",
                data=result.model_dump(mode="json"),
                meta=algorithm_meta(
                    requires_confirmation=True,
                    note="只读建议，需人工复核后再移库",
                    as_of=as_of.isoformat(),
                    reason_code=reason_code(1, no_data=not movements),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="suggest_reslot", error=str(exc)).model_dump()

    registry.register(
        ToolDefinition(
            name="suggest_waves",
            description="为待成波出库订单生成波次组合建议（同仓、SKU重合、同类目、优先级、就近库位、容量硬约束）；支持AUTO/SAVINGS/SEED策略；只读草稿，需人工确认。",
            parameters={
                "type": "object",
                "properties": {
                    "warehouse_code": {"type": "string", "description": "真实仓库编码；未明确指定时不要填写，禁止编造"},
                    "max_orders_per_wave": {"type": "integer", "description": "每波最多订单数，默认5"},
                    "strategy": {"type": "string", "description": "策略：AUTO/SKU/CATEGORY/PRIORITY/SAVINGS/SEED，默认AUTO"},
                    "local_search_iterations": {"type": "integer", "description": "SEED策略的SHIFT局部搜索迭代次数，默认0"},
                },
                "required": [],
            },
        ),
        suggest_waves_tool,
    )
    registry.register(
        ToolDefinition(
            name="suggest_locations",
            description="为指定物料推荐候选库位（NEAREST/COI、承重容积硬否决、同类聚集、关联规则；批次效期仅提示、未接入到期排序）；只读建议，不上架。",
            parameters={
                "type": "object",
                "properties": {
                    "sku_code": {"type": "string", "description": "物料编码或名称"},
                    "quantity": {"type": "integer", "description": "数量，默认1"},
                    "strategy": {"type": "string", "description": "策略：AUTO/NEAREST/WEIGHT/VOLUME/CATEGORY/COI，默认AUTO"},
                    "top_n": {"type": "integer", "description": "返回条数，默认5"},
                    "warehouse_code": {"type": "string", "description": "真实仓库编码；未明确指定时不要填写，禁止编造"},
                },
                "required": ["sku_code"],
            },
        ),
        suggest_locations_tool,
    )
    registry.register(
        ToolDefinition(
            name="suggest_reslot",
            description="基于近8周流水做热度ABC与共现分析，给出货位调整建议及物理距离/综合得分双指标收益；只读。",
            parameters={
                "type": "object",
                "properties": {
                    "warehouse_code": {"type": "string", "description": "真实仓库编码；未明确指定时不要填写，禁止编造"},
                    "top_n": {"type": "integer", "description": "建议条数，默认5"},
                    "weeks": {"type": "integer", "description": "分析窗口周数，默认8"},
                },
                "required": [],
            },
        ),
        suggest_reslot_tool,
    )
    return registry
