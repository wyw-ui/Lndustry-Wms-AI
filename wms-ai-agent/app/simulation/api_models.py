"""数字孪生仿真 API 请求模型。"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SimulationScenario(BaseModel):
    wave_strategy: str = Field("AUTO", description="波次策略 AUTO/SKU/CATEGORY/PRIORITY/SAVINGS/SEED")
    routing_strategy: str = Field("NEAREST", description="路径策略 NEAREST/S_SHAPE/RETURN")
    order_multiplier: float = Field(1.0, ge=1, le=10, description="订单量注入倍率")
    breakdown_device: str = Field("", description="停机设备编码；空表示随机占用一台堆垛机")
    breakdown_at_minute: float = Field(0.0, ge=0, description="停机注入时刻（分钟）")
    breakdown_duration_minutes: float = Field(0.0, ge=0, description="停机持续分钟；0 表示不注入")
    device_limit: int = Field(0, ge=0, le=50, description="反事实：只启用 N 台堆垛机；0 表示用真实全部")


class SimulationRunRequest(SimulationScenario):
    warehouse_code: str = Field("", description="仓库编码；空表示全部")
    seed: int = Field(42, description="订单抽样随机种子")


class SimulationCompareRequest(BaseModel):
    warehouse_code: str = Field("", description="仓库编码；空表示全部")
    seed: int = Field(42, description="订单抽样随机种子")
    baseline: SimulationScenario = Field(default_factory=SimulationScenario)
    candidate: SimulationScenario = Field(default_factory=lambda: SimulationScenario(
        wave_strategy="SAVINGS", routing_strategy="S_SHAPE"
    ))
