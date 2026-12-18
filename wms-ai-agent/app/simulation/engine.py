"""数字孪生仿真引擎（SimPy 离散事件）。

设计边界（不可越界）：
1. 输入订单/库位/设备必须来自调用方传入的真实快照；引擎内部不造业务数据。
2. 拥堵由 SimPy 的资源排队真实产生，不再叠加 suggest_pick_path 的拥堵提示，避免双重计算。
3. 所有仿真假设写入 data_source.assumptions；真实库无数据时明确返回 empty，绝不伪装成跑出了结果。
4. 本模块是内部测试台，不进入客户侧 AI Copilot 回答。
"""
from __future__ import annotations

import random
from typing import Any

import simpy

from ..algorithms.intelligence import suggest_pick_path
from ..algorithms.params import algorithm_meta, load_algorithm_params
from ..algorithms.wave import suggest_waves
from ..domain.models import Device, Location, OutboundOrder

WAVE_STRATEGIES = ("AUTO", "SKU", "CATEGORY", "PRIORITY", "SAVINGS", "SEED")
ROUTING_STRATEGIES = ("NEAREST", "S_SHAPE", "RETURN")


def _coords(locations: list[Location]) -> dict[str, tuple[float, float]]:
    result: dict[str, tuple[float, float]] = {}
    for location in locations:
        if location.row_no is not None and location.col_no is not None:
            result[location.code] = (float(location.row_no), float(location.col_no))
    return result


def _pick_codes(order: OutboundOrder, coords: dict[str, tuple[float, float]]) -> list[str]:
    codes: list[str] = []
    for line in order.lines:
        code = (line.location_code or "").strip()
        if code and code in coords:
            codes.append(code)
    return codes


def _scale_orders(orders: list[OutboundOrder], multiplier: float, seed: int) -> list[OutboundOrder]:
    """订单量注入：按倍率复制订单并改号，使同一批真实订单可重放。1.0 不复制。"""
    factor = max(1.0, min(float(multiplier or 1.0), 10.0))
    if factor <= 1.0 or not orders:
        return list(orders)
    rng = random.Random(seed)
    scaled: list[OutboundOrder] = []
    copies = int(factor)
    for index in range(copies):
        for order in orders:
            if index == 0:
                scaled.append(order)
                continue
            cloned = order.model_copy(deep=True)
            cloned.id = order.id + index * 1_000_000
            cloned.order_no = f"{order.order_no}#仿真{index + 1}"
            scaled.append(cloned)
    rng.shuffle(scaled)
    return scaled


def run_simulation(
    *,
    orders: list[OutboundOrder],
    locations: list[Location],
    devices: list[Device],
    warehouse_code: str = "",
    wave_strategy: str = "AUTO",
    routing_strategy: str = "NEAREST",
    order_multiplier: float = 1.0,
    breakdown_device: str = "",
    breakdown_at_minute: float = 0.0,
    breakdown_duration_minutes: float = 0.0,
    device_limit: int = 0,
    seed: int = 42,
) -> dict[str, Any]:
    """跑一个仿真场景。orders/locations/devices 必须是真实快照，不能由本函数生成。"""
    params = load_algorithm_params()
    assumptions: list[str] = [
        "任务在仿真 0 分钟同时到达（真实订单缺少到达时间字段）",
        "设备服务时间取 suggest_pick_path 的估算分钟数，需现场标定格距和速度后才有物理意义",
        "拥堵来自堆垛机资源排队，未叠加路径算法中的拥堵提示（避免重复计算）",
    ]

    coords = _coords(locations)
    effective_orders = _scale_orders(orders, order_multiplier, seed)
    if order_multiplier > 1.0:
        assumptions.append(f"订单量已按 {order_multiplier:g} 倍注入（复制真实订单并改号，非真实新增订单）")

    running_devices = [
        device for device in devices
        if device.status == 1 and (not warehouse_code or device.warehouse_code == warehouse_code)
    ]
    if warehouse_code:
        effective_orders = [
            order for order in effective_orders
            if not order.warehouse_code or order.warehouse_code == warehouse_code
        ]

    data_source: dict[str, Any] = {
        "orders": "real_snapshot" if orders else "empty",
        "locations": "real_snapshot" if locations else "empty",
        "devices": "real_snapshot" if devices else "empty",
        "warehouse_code": warehouse_code or "全部仓库",
        "assumptions": assumptions,
    }
    warnings: list[str] = []
    if not orders:
        warnings.append("真实库无待处理出库单，仿真不会造数；请先在 WMS 建单后再测")
    if not coords:
        warnings.append("库位缺少行列坐标，路径距离无法估算")

    # 数据质量关口：订单必须带真实拣货库位，否则 suggest_pick_path 会 fallback 到
    # 编码最前的库位（坐标可能重合），算出看似正常但失真的距离。此处显式拦截。
    located_order_count = sum(1 for order in effective_orders if _pick_codes(order, coords))
    if effective_orders and located_order_count == 0:
        warnings.append(
            "真实出库单均未绑定拣货库位（拣货任务未生成或未分配库位），"
            "路径距离不可用；请先在 WMS 生成拣货任务后再测，当前距离指标标记为不可信"
        )
    elif located_order_count < len(effective_orders):
        warnings.append(
            f"{len(effective_orders) - located_order_count}/{len(effective_orders)} 张订单未绑定拣货库位，"
            "这些订单的路径距离不可用"
        )
    data_source["orders_with_pick_location"] = located_order_count
    data_source["distance_reliable"] = located_order_count == len(effective_orders) and bool(coords)

    if not running_devices:
        warnings.append("真实库无运行中设备，按 1 台虚拟堆垛机推演（这是仿真假设，不是真实设备）")
        data_source["devices"] = "assumed_1_virtual"

    # 反事实注入：限制启用设备数，用于测试“少开设备会不会堵”
    limit = max(0, int(device_limit or 0))
    if limit > 0:
        capacity = min(limit, max(1, len(running_devices)))
        assumptions.append(
            f"反事实注入：仿真只启用 {capacity} 台堆垛机（真实运行中 {len(running_devices)} 台）；"
            "这是假设场景，不代表真实排班"
        )
    else:
        capacity = max(1, len(running_devices))

    skipped_out: list[dict[str, Any]] = []
    waves = suggest_waves(
        effective_orders,
        coords,
        strategy=wave_strategy,
        capacity=params.get("wave"),
        skipped_out=skipped_out,
    )

    task_specs: list[dict[str, Any]] = []
    for wave in waves:
        order_by_no = {order.order_no: order for order in effective_orders}
        pick_codes: list[str] = []
        for order_no in wave.order_numbers:
            order = order_by_no.get(order_no)
            if order is not None:
                pick_codes.extend(_pick_codes(order, coords))
        real_pick_count = len(pick_codes)
        path = suggest_pick_path(
            wave_no=f"仿真波次{wave.wave_index}",
            locations=locations,
            pick_codes=pick_codes,
            tasks=[],
            devices=running_devices,
            routing_strategy=routing_strategy,
            params=params.get("pick_path"),
        )
        # 无真实拣货库位时，suggest_pick_path 会 fallback 到编码最前的库位，
        # 其距离是假的。标记该波次距离不可用，不把 fallback 结果当成真实指标。
        distance_reliable = real_pick_count > 0
        task_specs.append({
            "wave_index": wave.wave_index,
            "wave_no": f"仿真波次{wave.wave_index}",
            "order_numbers": wave.order_numbers,
            "pick_codes": path.get("ordered_locations") or [],
            "duration_minutes": float(path.get("estimated_minutes", {}).get("value", 0.0) or 0.0),
            "distance_grids": float(path.get("estimated_distance", {}).get("value", 0.0) or 0.0) if distance_reliable else None,
            "distance_reliable": distance_reliable,
        })

    env = simpy.Environment()
    machines = simpy.Resource(env, capacity=capacity)
    timeline: list[dict[str, Any]] = []
    task_stats: list[dict[str, Any]] = []

    def pick_task(spec: dict[str, Any]) -> Any:
        arrive = env.now
        with machines.request() as request:
            yield request
            start = env.now
            timeline.append({
                "minute": round(start, 2),
                "event": "开始",
                "object": spec["wave_no"],
                "detail": f"占用堆垛机，等待 {round(start - arrive, 2)} 分钟，停留 {len(spec['pick_codes'])} 个库位",
            })
            yield env.timeout(spec["duration_minutes"])
            finish = env.now
            timeline.append({
                "minute": round(finish, 2),
                "event": "完成",
                "object": spec["wave_no"],
                "detail": f"作业耗时 {round(spec['duration_minutes'], 2)} 分钟",
            })
            task_stats.append({
                "wave_no": spec["wave_no"],
                "arrive": arrive,
                "start": start,
                "finish": finish,
                "wait": start - arrive,
                "duration": spec["duration_minutes"],
            })

    def breakdown() -> Any:
        yield env.timeout(max(0.0, float(breakdown_at_minute or 0.0)))
        with machines.request() as request:
            yield request
            timeline.append({
                "minute": round(env.now, 2),
                "event": "设备停机",
                "object": breakdown_device or "堆垛机",
                "detail": f"注入停机 {float(breakdown_duration_minutes or 0):g} 分钟",
            })
            yield env.timeout(max(0.0, float(breakdown_duration_minutes or 0.0)))
            timeline.append({
                "minute": round(env.now, 2),
                "event": "设备恢复",
                "object": breakdown_device or "堆垛机",
                "detail": "停机结束，资源释放",
            })

    for spec in task_specs:
        env.process(pick_task(spec))
    if breakdown_duration_minutes and breakdown_duration_minutes > 0:
        env.process(breakdown())
    env.run()

    makespan = max((stats["finish"] for stats in task_stats), default=0.0)
    total_wait = sum(stats["wait"] for stats in task_stats)
    total_busy = sum(stats["duration"] for stats in task_stats)
    reliable_distances = [s["distance_grids"] for s in task_specs if s["distance_grids"] is not None]
    total_distance = sum(reliable_distances) if reliable_distances else None
    meters_per_grid = float(params.get("pick_path", {}).get("meters_per_grid", 0) or 0)

    metrics = {
        "wave_count": len(waves),
        "task_count": len(task_specs),
        "makespan_minutes": round(makespan, 2),
        "total_wait_minutes": round(total_wait, 2),
        "avg_wait_minutes": round(total_wait / len(task_stats), 2) if task_stats else 0.0,
        "max_wait_minutes": round(max((s["wait"] for s in task_stats), default=0.0), 2),
        "device_utilization": round(total_busy / (capacity * makespan), 4) if makespan > 0 else 0.0,
        "total_distance_grids": round(total_distance, 2) if total_distance is not None else None,
        "total_distance_meters": (
            round(total_distance * meters_per_grid, 2)
            if total_distance is not None and meters_per_grid > 0 else None
        ),
        "device_capacity": capacity,
        "skipped_orders": len(skipped_out),
    }
    timeline.sort(key=lambda item: (item["minute"], item["event"]))
    return {
        "meta": algorithm_meta(
            engine="simpy",
            wave_strategy=wave_strategy,
            routing_strategy=routing_strategy,
            seed=seed,
        ),
        "data_source": data_source,
        "warnings": warnings,
        "input_summary": {
            "real_order_count": len(orders),
            "effective_order_count": len(effective_orders),
            "location_count": len(locations),
            "device_count": len(devices),
            "running_device_count": len(running_devices),
        },
        "scenario": {
            "wave_strategy": wave_strategy,
            "routing_strategy": routing_strategy,
            "order_multiplier": order_multiplier,
            "breakdown_device": breakdown_device,
            "breakdown_at_minute": breakdown_at_minute,
            "breakdown_duration_minutes": breakdown_duration_minutes,
            "device_limit": limit,
            "seed": seed,
        },
        "metrics": metrics,
        "waves": [
            {
                "wave_index": spec["wave_index"],
                "order_numbers": spec["order_numbers"],
                "pick_location_count": len(spec["pick_codes"]),
                "duration_minutes": round(spec["duration_minutes"], 2),
                "distance_grids": round(spec["distance_grids"], 2) if spec["distance_grids"] is not None else None,
            }
            for spec in task_specs
        ],
        "timeline": timeline,
    }


def compare_scenarios(baseline: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    """生成反事实对比：回答“如果换一种策略，距离/耗时会少多少”。"""
    keys = ("task_count", "makespan_minutes", "total_wait_minutes", "avg_wait_minutes",
            "total_distance_grids", "total_distance_meters", "device_utilization")
    diff: dict[str, Any] = {}
    for key in keys:
        left = baseline["metrics"].get(key)
        right = candidate["metrics"].get(key)
        if isinstance(left, (int, float)) and isinstance(right, (int, float)):
            delta = round(right - left, 4)
            pct = round((delta / left) * 100, 2) if left else None
            diff[key] = {"baseline": left, "candidate": right, "delta": delta, "delta_pct": pct}
        else:
            diff[key] = {"baseline": left, "candidate": right, "delta": None, "delta_pct": None}
    return {
        "baseline_scenario": baseline["scenario"],
        "candidate_scenario": candidate["scenario"],
        "data_source": baseline["data_source"],
        "diff": diff,
    }
