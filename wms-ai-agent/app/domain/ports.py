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
    pass


class WmsAdapter(ABC):

    @abstractmethod
    def query_inventory(
        self,
        sku_code: str | None = None,
        warehouse_code: str | None = None,
        limit: int = 50,
    ) -> list[InventoryItem]:
        ...

    @abstractmethod
    def inventory_summary(
        self,
        sku_code: str | None = None,
        warehouse_code: str | None = None,
    ) -> InventorySummary:
        ...

    @abstractmethod
    def stock_movements(
        self,
        sku_code: str | None = None,
        since: datetime | None = None,
        limit: int = 50,
    ) -> list[StockMovement]:
        ...

    @abstractmethod
    def list_warehouses(self) -> list[Warehouse]:
        ...

    @abstractmethod
    def list_skus(self, sku_code: str | None = None, limit: int = 200) -> list[Sku]:
        ...

    @abstractmethod
    def list_locations(self, warehouse_code: str | None = None, limit: int = 500) -> list[Location]:
        ...

    @abstractmethod
    def location_occupancy(self, limit: int = 500) -> list[LocationOccupancy]:
        ...

    def wave_pick_locations(self, wave_no: str, limit: int = 500) -> list[str]:
        return []

    @abstractmethod
    def pending_outbound_orders(
        self, warehouse_code: str | None = None, limit: int = 200
    ) -> list[OutboundOrder]:
        ...

    @abstractmethod
    def analysis_movements(
        self, since: datetime | None = None, limit: int = 2000
    ) -> list[StockMovement]:
        ...

    @abstractmethod
    def batch_available(self, sku_code: str) -> bool:
        ...

    @abstractmethod
    def stock_warnings(self) -> list[StockWarning]:
        ...

    @abstractmethod
    def task_records(self, warehouse_code: str | None = None, limit: int = 1000) -> list[TaskRecord]:
        ...

    @abstractmethod
    def device_records(self) -> list[Device]:
        ...

    @abstractmethod
    def maintenance_records(self) -> list[MaintenanceRecord]:
        ...

    @abstractmethod
    def check_results(self) -> list[CheckResult]:
        ...

    @abstractmethod
    def inbound_receipts(self) -> list[InboundReceipt]:
        ...

    @abstractmethod
    def fulfillment_orders(self, warehouse_code: str | None = None) -> list[FulfillmentOrder]:
        ...

    @abstractmethod
    def health_check(self) -> bool:
        ...

    
    # def adjust_inventory(...): raise NotImplementedError
