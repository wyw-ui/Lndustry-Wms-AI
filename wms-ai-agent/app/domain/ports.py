"""适配器端口（抽象接口）。

Agent 与 Tools 只依赖这些标准概念方法，不依赖任何具体数据库结构。
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from .models import (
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


class AdapterError(RuntimeError):
    """适配器执行失败。"""


class WmsAdapter(ABC):
    """WMS 只读查询端口。"""

    @abstractmethod
    def query_inventory(
        self,
        sku_code: str | None = None,
        warehouse_code: str | None = None,
        limit: int = 50,
    ) -> list[InventoryItem]:
        """按物料编码/名称、仓库编码查询库存。"""

    @abstractmethod
    def inventory_summary(
        self,
        sku_code: str | None = None,
        warehouse_code: str | None = None,
    ) -> InventorySummary:
        """按条件汇总库存。"""

    @abstractmethod
    def stock_movements(
        self,
        sku_code: str | None = None,
        since: datetime | None = None,
        limit: int = 50,
    ) -> list[StockMovement]:
        """查询库存流水。"""

    @abstractmethod
    def list_warehouses(self) -> list[Warehouse]:
        """列出仓库。"""

    @abstractmethod
    def list_skus(self, sku_code: str | None = None, limit: int = 200) -> list[Sku]:
        """列出物料主数据（含尺寸、重量、保质期）。"""

    @abstractmethod
    def list_locations(self, warehouse_code: str | None = None, limit: int = 500) -> list[Location]:
        """列出候选库位（含坐标、容量、库区类型）。"""

    @abstractmethod
    def location_occupancy(self, limit: int = 500) -> list[LocationOccupancy]:
        """列出库位当前占用（只读快照）。"""

    @abstractmethod
    def pending_outbound_orders(
        self, warehouse_code: str | None = None, limit: int = 200
    ) -> list[OutboundOrder]:
        """列出待成波出库单及其明细。"""

    @abstractmethod
    def analysis_movements(
        self, since: datetime | None = None, limit: int = 2000
    ) -> list[StockMovement]:
        """批量读取库存流水，用于热度/共现分析。"""

    @abstractmethod
    def batch_available(self, sku_code: str) -> bool:
        """物料是否存在批次记录（FEFO 可用性判断）。"""

    @abstractmethod
    def stock_warnings(self) -> list[StockWarning]:
        """列出库存预警阈值。"""

    @abstractmethod
    def task_records(self, warehouse_code: str | None = None, limit: int = 1000) -> list[TaskRecord]:
        """列出作业任务快照。"""

    @abstractmethod
    def device_records(self) -> list[Device]:
        """列出设备档案。"""

    @abstractmethod
    def maintenance_records(self) -> list[MaintenanceRecord]:
        """列出设备维护记录。"""

    @abstractmethod
    def check_results(self) -> list[CheckResult]:
        """列出盘点差异明细。"""

    @abstractmethod
    def inbound_receipts(self) -> list[InboundReceipt]:
        """列出入库实收差异。"""

    @abstractmethod
    def fulfillment_orders(self, warehouse_code: str | None = None) -> list[FulfillmentOrder]:
        """列出履约订单及任务进度。"""

    @abstractmethod
    def health_check(self) -> bool:
        """数据源连通性检查。"""

    # 写操作端口：本阶段 deliberately 不实现、不注册、不启用。
    # def adjust_inventory(...): raise NotImplementedError
