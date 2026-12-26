"""数字孪生仿真 API 请求模型。"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SimulationScenario(BaseModel):
    wave_strategy: str = Field("AUTO", description="波次策略 AUTO/SKU/CATEGORY/PRIORITY/SAVINGS/SEED")
    routing_strategy: str = Field("NEAREST", description="路径策略 NEAREST/S_SHAPE/RETURN")
    # 现场标定：0 表示沿用 algorithm_params.yaml，>0 表示本次场景运行时覆盖
    meters_per_grid: float = Field(0.0, ge=0, le=100, description="现场标定的每格米数；0=未标定")
    walk_speed_m_per_min: float = Field(0.0, ge=0, le=1000, description="现场标定的行走速度米/分钟；0=用配置值")
    pick_minutes_per_stop: float = Field(0.0, ge=0, le=120, description="现场标定的每点拣选分钟；0=用配置值")
    order_multiplier: float = Field(1.0, ge=1, le=10, description="订单量注入倍率")
    breakdown_device: str = Field("", description="停机设备编码；空表示随机占用一台堆垛机")
    breakdown_at_minute: float = Field(0.0, ge=0, description="停机注入时刻（分钟）")
    breakdown_duration_minutes: float = Field(0.0, ge=0, description="停机持续分钟；0 表示不注入")
    device_limit: int = Field(0, ge=0, le=50, description="反事实：只启用 N 台堆垛机；0 表示用真实全部")
    virtual_agv_count: int = Field(0, ge=0, le=20, description="注入虚拟 AGV 台数；真实设备库无 AGV 时仅作仿真假设")
    # P2-3/P2-4：站台有限缓存与到达时间建模（默认保持既有基线口径）
    dock_capacity: int = Field(0, ge=0, le=100, description="站台缓存位数；0=无穷容量（基线假设）")
    dock_service_minutes: float = Field(0.5, ge=0, le=60, description="单任务站台占用分钟；仅 dock_capacity>0 时生效")
    arrival_model: str = Field("simultaneous", description="到达模型 simultaneous/timestamps/poisson")
    arrival_rate_per_hour: float = Field(0.0, ge=0, le=10000, description="泊松到达率（单/小时）；仅 arrival_model=poisson 时生效")


class SimulationRunRequest(SimulationScenario):
    warehouse_code: str = Field("", description="仓库编码；空表示全部")
    seed: int = Field(42, description="订单抽样随机种子")


class SimulationCompareRequest(BaseModel):
    warehouse_code: str = Field("", description="仓库编码；空表示全部")
    seed: int = Field(42, description="订单抽样随机种子")
    baseline: SimulationScenario = Field(default_factory=SimulationScenario)
    candidate: SimulationScenario = Field(default_factory=lambda: SimulationScenario(
        wave_strategy="AUTO", routing_strategy="S_SHAPE"
    ))
