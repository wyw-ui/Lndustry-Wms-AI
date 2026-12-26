from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class Warehouse(BaseModel):
    id: int
    code: str
    name: str
    type: str | int | None = None


class Zone(BaseModel):
    id: int
    code: str
    name: str
    type: int | None = None
    warehouse_id: int | None = None


class Location(BaseModel):
    id: int
    code: str
    warehouse_id: int
    zone_id: int | None = None
    row_no: int | None = None
    col_no: int | None = None
    layer_no: int | None = None
    location_type: str | None = None
    max_weight: Decimal | None = None
    max_volume: Decimal | None = None
    status: str | None = None
    zone_type: int | None = None


class Sku(BaseModel):
    id: int
    code: str
    name: str
    category_id: int | None = None
    unit: str | None = None
    weight: Decimal | None = None
    length: Decimal | None = None
    width: Decimal | None = None
    height: Decimal | None = None
    shelf_life_days: int | None = None


class InventoryItem(BaseModel):
    sku_id: int
    sku_code: str | None = None
    sku_name: str | None = None
    warehouse_id: int
    warehouse_code: str | None = None
    warehouse_name: str | None = None
    on_hand_qty: Decimal = Decimal("0")
    frozen_qty: Decimal = Decimal("0")
    locked_qty: Decimal = Decimal("0")
    available_qty: Decimal = Decimal("0")
    unit: str | None = None


class InventorySummary(BaseModel):
    total_items: int = 0
    total_skus: int = 0
    total_warehouses: int = 0
    on_hand_qty: Decimal = Decimal("0")
    frozen_qty: Decimal = Decimal("0")
    locked_qty: Decimal = Decimal("0")
    available_qty: Decimal = Decimal("0")


class StockMovement(BaseModel):
    id: int
    sku_id: int
    sku_code: str | None = None
    sku_name: str | None = None
    warehouse_id: int | None = None
    location_code: str | None = None
    movement_type: str | None = None
    direction: int | None = None
    quantity: Decimal = Decimal("0")
    biz_no: str | None = None
    occurred_at: datetime | None = None


class OutboundOrderLine(BaseModel):
    sku_id: int
    sku_code: str | None = None
    sku_name: str | None = None
    category_id: int | None = None
    quantity: Decimal = Decimal("0")
    location_code: str | None = None
    # 库位来源：pick_task_detail=拣货任务明细，container_content=真实库存占用，unavailable=无真实库位
    location_source: str | None = None

    volume_cm3: Decimal = Decimal("0")
    weight_kg: Decimal = Decimal("0")


class OutboundOrder(BaseModel):
    id: int
    order_no: str
    warehouse_id: int | None = None
    warehouse_code: str | None = None
    status: int | None = None
    priority: int | None = None
    plan_time: datetime | None = None
    carrier_code: str | None = None
    lines: list[OutboundOrderLine] = Field(default_factory=list)


class LocationOccupancy(BaseModel):
    location_id: int
    sku_id: int
    quantity: Decimal = Decimal("0")
    locked_quantity: Decimal = Decimal("0")


class WaveSuggestion(BaseModel):
    wave_index: int
    warehouse_code: str | None = None
    order_numbers: list[str] = Field(default_factory=list)
    sku_count: int = 0
    total_quantity: Decimal = Decimal("0")
    total_volume_cm3: Decimal = Decimal("0")
    total_weight_kg: Decimal = Decimal("0")
    clustering_basis: list[str] = Field(default_factory=list)
    priority_distribution: dict[str, int] = Field(default_factory=dict)
    location_status: str = "location_unavailable"
    capacity_status: str = "available"  # available / partial_data / no_data
    warnings: list[str] = Field(default_factory=list)
    requires_confirmation: bool = True
    # P1-1（可选增强）：立库物理约束诊断（堆垛机节拍/巷道均衡/站台容量）。
    # 仅当 capacity 注入 physical 配置时填充，不改 score 主口径。
    physical_diagnostics: dict[str, Any] | None = None


class SlotSuggestion(BaseModel):
    sku_code: str
    location_code: str
    row_no: int | None = None
    col_no: int | None = None
    layer_no: int | None = None
    # 坐标缺失无法计算距离时置 None（不输出 -inf：无穷大不是合法 JSON 数值）
    score: float | None = 0.0
    matched_strategies: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    # P1-1 诊断：COI 策略下软因子的实际贡献量级（非排序改动，供审计 COI 是否被淹没）。
    coi_diagnostic: dict[str, Any] | None = Field(
        default=None,
        description="COI=原始值, coi_component=加权贡献, affinity_bonus=对照量级, negligible=是否被淹没（布尔）",
    )


class DataQuality(BaseModel):
    sample_days: int = 0
    movement_count: int = 0
    # 已弃用（保留一个版本兼容旧报表/第三方读取）：值等同 data_completeness，不得解读为推荐正确率。
    confidence: str = Field(
        default="low",
        description="[已弃用] 等同 data_completeness，仅反映数据完整度，不是推荐正确率。",
    )
    # 数据完整度：仅反映样本跨度与流水规模，不代表推荐正确性。
    data_completeness: str = Field(
        default="low",
        description="输入数据完整度（样本天数+流水规模），不是推荐正确率；推荐正确性须现场按业务规则逐条验收。",
    )
    # 输入数据质量置信度：0~1 经验分档，只是输入充分度，不是推荐正确率或统计置信度。
    input_quality_confidence: float = Field(
        default=0.0,
        description="输入数据质量置信度（经验分档，随样本规模与缺重量比例变化）："
                    "不是推荐正确率、不是历史命中率、不是统计置信区间；"
                    "推荐正确率须现场按『重品不上高层』等规则逐条验收。",
    )
    # 已弃用别名（保留一个版本兼容旧报表）：与 input_quality_confidence 同值，禁止解读为推荐正确率。
    recommendation_confidence: float = Field(
        default=0.0,
        description="[已弃用] 请使用 input_quality_confidence；本字段是输入数据质量置信度，不是推荐正确率。",
    )
    # 第 57 轮 P1-G：旧字段机器可读弃用标记，防止 0 建议 + 1.00 被误读为「推荐可信」
    deprecated: bool = Field(
        default=True,
        description="旧字段 confidence / recommendation_confidence 已弃用（true）；前端不得渲染旧字段",
    )
    deprecated_fields: list[str] = Field(
        default_factory=lambda: ["confidence", "recommendation_confidence"],
        description="已弃用字段清单；仅保留一个版本兼容旧报表",
    )
    interpretation_warning: str = Field(
        default=(
            "input_quality_confidence 是输入数据质量经验分档，不是推荐正确率或统计置信度；"
            "0 建议 + 1.00 仅表示输入数据完整但样本不足/无满足规则的建议，"
            "须现场按业务规则逐条验收"
        ),
        description="0 建议 + 1.00 的强提示，UI 必须展示",
    )
    warnings: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class ReSlotSuggestion(BaseModel):
    sku_code: str
    current_location: str | None = None
    suggested_location: str | None = None
    reason: str = ""
    expected_gain: str = ""


class ReSlotResult(BaseModel):
    suggestions: list[ReSlotSuggestion] = Field(default_factory=list)
    data_quality: DataQuality = Field(default_factory=DataQuality)
    anchor_assumption: str = ""


class StockWarning(BaseModel):
    id: int
    sku_id: int
    sku_code: str | None = None
    sku_name: str | None = None
    warehouse_id: int | None = None
    warehouse_code: str | None = None
    min_stock: Decimal = Decimal("0")
    max_stock: Decimal | None = None
    status: int | None = None


class TaskRecord(BaseModel):
    id: int
    task_no: str
    warehouse_id: int | None = None
    warehouse_code: str | None = None
    order_id: int | None = None
    status: int | None = None
    abnormal_reason: str | None = None
    executor_name: str | None = None
    finish_time: datetime | None = None
    source_warehouse_id: int | None = None
    target_warehouse_id: int | None = None
    target_location_id: int | None = None
    target_row_no: int | None = None
    target_col_no: int | None = None
    target_layer_no: int | None = None
    sort_order: int | None = None
    created_at: datetime | None = None


class Device(BaseModel):
    id: int
    code: str
    name: str
    device_type: int | None = None
    warehouse_id: int | None = None
    warehouse_code: str | None = None
    status: int | None = None
    maintain_cycle: int | None = None
    last_maintain_time: datetime | None = None


class MaintenanceRecord(BaseModel):
    id: int
    record_no: str
    device_id: int
    device_code: str | None = None
    maintenance_type: int | None = None
    title: str | None = None
    report_time: datetime | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    labor_minutes: int = 0
    total_cost: Decimal = Decimal("0")
    status: int | None = None


class CheckResult(BaseModel):
    id: int
    order_no: str
    warehouse_code: str | None = None
    sku_id: int
    sku_code: str | None = None
    sku_name: str | None = None
    location_code: str | None = None
    book_qty: Decimal = Decimal("0")
    real_qty: Decimal | None = None
    item_count: int = 0
    input_count: int = 0
    status: int | None = None
    finish_time: datetime | None = None


class InboundReceipt(BaseModel):
    id: int
    order_no: str
    warehouse_code: str | None = None
    order_status: int | None = None
    expect_time: datetime | None = None
    sku_id: int
    sku_code: str | None = None
    sku_name: str | None = None
    expect_qty: Decimal = Decimal("0")
    recv_qty: Decimal = Decimal("0")


class FulfillmentOrder(BaseModel):
    id: int
    order_no: str
    warehouse_code: str | None = None
    status: int | None = None
    priority: int | None = None
    plan_time: datetime | None = None
    ship_time: datetime | None = None
    carrier_code: str | None = None
    created_at: datetime | None = None
    task_status: int | None = None
    task_finish_time: datetime | None = None
    abnormal_reason: str | None = None


class ToolResult(BaseModel):
    ok: bool
    tool: str
    data: list[dict] | dict | None = None
    count: int | None = None
    error: str | None = None
    meta: dict = Field(default_factory=dict)
