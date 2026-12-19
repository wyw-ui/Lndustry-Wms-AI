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

# 现场标定参数的物理合理上限（防异常大值污染仿真分钟数）。
# 取值为立库场景的物理上界：密集库格距 0.8-1.5m，托盘库 1-2m；高速 AGV ≤120m/min、
# 人工拣选 ≤60m/min；单点拣选 30-120 秒。上限留一倍余量覆盖特殊设备，但拒绝明显失真值。
CALIBRATION_LIMITS: dict[str, float] = {
    "meters_per_grid": 10.0,       # 覆盖大型托盘库；超过 10m 不是常规库位格距
    "walk_speed_m_per_min": 180.0,  # 覆盖高速 AGV；约 10.8km/h
    "pick_minutes_per_stop": 15.0,  # 覆盖批量拣货 15 分钟
}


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
    calibration: dict[str, Any] | None = None,
    virtual_agv_count: int = 0,
) -> dict[str, Any]:
    """跑一个仿真场景。orders/locations/devices 必须是真实快照，不能由本函数生成。"""
    params = load_algorithm_params()
    # 现场标定运行时覆盖：0/未提供表示沿用 algorithm_params.yaml，不写回配置文件。
    pick_params = dict(params.get("pick_path") or {})
    applied_calibration: dict[str, float] = {}
    rejected_calibration: list[str] = []
    for key in ("meters_per_grid", "walk_speed_m_per_min", "pick_minutes_per_stop"):
        raw = (calibration or {}).get(key)
        if raw is None:
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError):
            rejected_calibration.append(f"{key} 非数值")
            continue
        limit = CALIBRATION_LIMITS.get(key)
        if value <= 0:
            rejected_calibration.append(f"{key} 必须大于 0")
            continue
        if limit is not None and value > limit:
            rejected_calibration.append(f"{key}={value:g} 超过合理上限 {limit:g}")
            continue
        pick_params[key] = value
        applied_calibration[key] = value
    assumptions: list[str] = [
        "任务在仿真 0 分钟同时到达（真实订单缺少到达时间字段）",
        "站台/出入库口缓冲：真实数据无站台队列与缓存位字段，仿真将站台视为零排队、无穷容量接入点，"
        "仅堆垛机资源排队产生拥堵；现场若存在站台缓存位上限或月台排队，本仿真未建模，"
        "完工时间可能偏乐观，接真实设备信号后需补充站台缓冲约束再标定",
        "设备服务时间取 suggest_pick_path 的估算分钟数，需现场标定格距和速度后才有物理意义",
        "拥堵来自堆垛机资源排队，未叠加路径算法中的拥堵提示（避免重复计算）",
    ]

    coords = _coords(locations)
    effective_orders = _scale_orders(orders, order_multiplier, seed)
    if order_multiplier > 1.0:
        assumptions.append(f"订单量已按 {order_multiplier:g} 倍注入（复制真实订单并改号，非真实新增订单）")
    agv_count = max(0, min(int(virtual_agv_count or 0), 20))
    if agv_count:
        assumptions.append(
            f"注入 {agv_count} 台虚拟 AGV（真实设备库无 AGV 设备）；"
            "搬运占作业时长 40% 为仿真假设，不代表真实 AGV 调度能力"
        )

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
        "calibration": {
            "meters_per_grid": float(pick_params.get("meters_per_grid", 0) or 0),
            "walk_speed_m_per_min": float(pick_params.get("walk_speed_m_per_min", 60) or 60),
            "pick_minutes_per_stop": float(pick_params.get("pick_minutes_per_stop", 2) or 2),
            "source": "runtime_override" if applied_calibration else "algorithm_params.yaml",
            "calibrated": float(pick_params.get("meters_per_grid", 0) or 0) > 0,
        },
    }
    warnings: list[str] = []
    if rejected_calibration:
        warnings.append(
            "现场标定参数被拒绝（超出合理范围已忽略，沿用默认值）："
            + "；".join(rejected_calibration)
        )
    data_source["calibration"]["rejected"] = rejected_calibration
    if not data_source["calibration"]["calibrated"]:
        warnings.append(
            "现场格距未标定，米数与完工分钟仅为相对估算；"
            "在仿真面板填入每格米数、行走速度和每点拣选分钟后重跑即可得到物理口径"
        )
    if not orders:
        warnings.append("真实库无待处理出库单，仿真不会造数；请先在 WMS 建单后再测")
    if not coords:
        warnings.append("库位缺少行列坐标，路径距离无法估算")

    # 数据质量关口：订单必须带真实拣货库位，否则 suggest_pick_path 会 fallback 到
    # 编码最前的库位（坐标可能重合），算出看似正常但失真的距离。此处显式拦截。
    located_order_count = sum(1 for order in effective_orders if _pick_codes(order, coords))
    source_counts = {"pick_task_detail": 0, "container_content": 0, "unavailable": 0, "unknown": 0}
    for order in effective_orders:
        for line in order.lines:
            code = (line.location_code or "").strip()
            if not code or code not in coords:
                continue
            source = line.location_source or "unknown"
            if source in source_counts:
                source_counts[source] += 1
    missing_order_count = len(effective_orders) - located_order_count
    if effective_orders and located_order_count == 0:
        warnings.append(
            "真实出库单及对应物料都没有可追溯库位（无拣货任务、无库存占用），"
            "路径距离不可用；请先在 WMS 建库存或生成拣货任务后再测"
        )
    elif missing_order_count:
        warnings.append(
            f"{missing_order_count}/{len(effective_orders)} 张订单没有可追溯库位，"
            "这些订单的路径距离不参与汇总"
        )
    if source_counts["container_content"]:
        warnings.append(
            f"{source_counts['container_content']} 条订单明细用真实库存占用库位补位"
            "（尚未生成拣货任务）；来源可追溯，但不是拣货任务实际指定库位"
        )
    data_source["orders_with_pick_location"] = located_order_count
    data_source["location_source_counts"] = source_counts
    data_source["distance_reliable"] = located_order_count == len(effective_orders) and bool(coords)

    if not running_devices:
        warnings.append("真实库无运行中设备，按 1 台虚拟堆垛机推演（这是仿真假设，不是真实设备）")
        data_source["devices"] = "assumed_1_virtual"
        running_devices = [
            Device(id=0, code="VIRTUAL-STACKER-1", name="虚拟堆垛机1", device_type=1, status=1)
        ]

    # 反事实注入：限制启用设备数时，真实切分设备列表，而不是只改资源槽数量。
    limit = max(0, int(device_limit or 0))
    active_devices = running_devices[:limit] if limit > 0 else list(running_devices)
    if not active_devices:
        active_devices = [running_devices[0]]
    capacity = len(active_devices)
    if limit > 0:
        assumptions.append(
            f"反事实注入：仿真只启用 {capacity} 台堆垛机（真实运行中 {len(running_devices)} 台）；"
            "这是假设场景，不代表真实排班"
        )

    # 停机按具体设备编码生效：该设备停机期间不分配新任务，其余设备照常。
    breakdown_duration = max(0.0, float(breakdown_duration_minutes or 0.0))
    breakdown_target = ""
    if breakdown_duration > 0 and capacity > 1:
        requested = str(breakdown_device or "").strip()
        matched = next((item for item in active_devices if item.code == requested), None)
        if requested and matched is None:
            warnings.append(
                f"停机设备编码 {requested} 不在本次启用的真实设备中；"
                f"已改按 {active_devices[0].code} 注入，请核对设备编码"
            )
        breakdown_target = matched.code if matched else active_devices[0].code
    elif breakdown_duration > 0:
        warnings.append("本次只有 1 台堆垛机，停机后无设备可用，仿真不注入停机（避免全部任务无限等待）")
    # 停机期间的实际并发由 down_devices 控制；资源槽保持全量设备数，
    # 避免 SimPy Resource 容量固定导致设备恢复后仍被永久降容。
    effective_capacity = max(1, capacity - (1 if breakdown_target else 0))
    assumptions.append(
        "停机按具体设备编码生效：停机期间该设备不分配新任务，恢复后重新参与；"
        "资源槽按全量设备数创建，实际并发由可用设备集合控制"
    )
    data_source["active_device_codes"] = [item.code for item in active_devices]
    data_source["breakdown_device_resolved"] = breakdown_target or None
    device_type_counts: dict[str, int] = {}
    for item in active_devices:
        key = str(item.device_type)
        device_type_counts[key] = device_type_counts.get(key, 0) + 1
    data_source["active_device_types"] = device_type_counts
    data_source["agv_is_virtual"] = agv_count > 0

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
            params=pick_params,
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
    # 用 Store 管理具体 AGV 编号，保证同一编号不会被两个任务同时占用
    agv_store = simpy.Store(env, capacity=agv_count) if agv_count else None
    if agv_store is not None:
        for index in range(agv_count):
            agv_store.put(f"AGV-{index + 1}")
    device_busy = {item.code: False for item in active_devices}
    # 停机是未来事件：到达 breakdown_at_minute 前目标设备仍应参与任务分配。
    down_devices: set[str] = set()
    timeline: list[dict[str, Any]] = []
    task_stats: list[dict[str, Any]] = []

    def pick_task(spec: dict[str, Any]) -> Any:
        arrive = env.now
        with machines.request() as request:
            yield request
            # 请求到资源后，再落到一台具体设备编码上；停机设备不参与分配。
            selected = ""
            while not selected:
                selected = next(
                    (
                        item.code for item in active_devices
                        if not device_busy.get(item.code) and item.code not in down_devices
                    ),
                    "",
                )
                if not selected:
                    yield env.timeout(0.1)
            device_busy[selected] = True
            start = env.now
            timeline.append({
                "minute": round(start, 2),
                "event": "开始",
                "object": spec["wave_no"],
                "detail": (
                    f"占用 {selected}，等待 {round(start - arrive, 2)} 分钟，"
                    f"停留 {len(spec['pick_codes'])} 个库位"
                ),
            })
            stacker_minutes = spec["duration_minutes"] * (0.6 if agv_store else 1.0)
            yield env.timeout(stacker_minutes)
            stacker_finish = env.now
            device_busy[selected] = False
            agv_wait = 0.0
            agv_id = ""
            if agv_store is not None:
                arrive_agv = env.now
                agv_id = yield agv_store.get()
                agv_id = str(agv_id)
                agv_wait = env.now - arrive_agv
                timeline.append({
                    "minute": round(env.now, 2),
                    "event": "AGV搬运开始",
                    "object": spec["wave_no"],
                    "detail": f"{agv_id} 排队 {round(agv_wait, 2)} 分钟",
                })
                yield env.timeout(spec["duration_minutes"] * 0.4)
                yield agv_store.put(agv_id)
                timeline.append({
                    "minute": round(env.now, 2),
                    "event": "AGV搬运完成",
                    "object": spec["wave_no"],
                    "detail": f"{agv_id} 释放，搬运完成",
                })
            finish = env.now
            timeline.append({
                "minute": round(finish, 2),
                "event": "完成",
                "object": spec["wave_no"],
                "detail": f"{selected} 作业耗时 {round(spec['duration_minutes'], 2)} 分钟",
            })
            task_stats.append({
                "wave_no": spec["wave_no"],
                "device_code": selected,
                "agv_id": agv_id,
                "arrive": arrive,
                "start": start,
                "stacker_finish": stacker_finish,
                "finish": finish,
                "wait": start - arrive,
                "agv_wait": agv_wait,
                "duration": spec["duration_minutes"],
                "order_numbers": list(spec["order_numbers"]),
                "pick_codes": list(spec["pick_codes"]),
            })

    def breakdown() -> Any:
        yield env.timeout(max(0.0, float(breakdown_at_minute or 0.0)))
        down_devices.add(breakdown_target)
        timeline.append({
            "minute": round(env.now, 2),
            "event": "设备停机",
            "object": breakdown_target,
            "detail": f"注入停机 {breakdown_duration:g} 分钟；期间不分配新任务",
        })
        yield env.timeout(breakdown_duration)
        down_devices.discard(breakdown_target)
        timeline.append({
            "minute": round(env.now, 2),
            "event": "设备恢复",
            "object": breakdown_target,
            "detail": "停机结束，恢复任务分配",
        })

    for spec in task_specs:
        env.process(pick_task(spec))
    if breakdown_duration_minutes and breakdown_duration_minutes > 0:
        env.process(breakdown())
    env.run()

    makespan = max((stats["finish"] for stats in task_stats), default=0.0)
    total_wait = sum(stats["wait"] for stats in task_stats)
    total_agv_wait = sum(stats["agv_wait"] for stats in task_stats)
    total_busy = sum(stats["duration"] for stats in task_stats)
    reliable_distances = [s["distance_grids"] for s in task_specs if s["distance_grids"] is not None]
    total_distance = sum(reliable_distances) if reliable_distances else None
    meters_per_grid = float(pick_params.get("meters_per_grid", 0) or 0)
    if total_distance == 0 and all(len(spec["pick_codes"]) <= 1 for spec in task_specs):
        warnings.append(
            "本次每个波次都只落在一个真实库位，路径距离为 0 是真实结果（不是算法失效）；"
            "换用单波次跨多个库位的订单后可观察路径差异"
        )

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
        "effective_device_capacity": capacity,
        "breakdown_planning_capacity": effective_capacity,
        "virtual_agv_count": agv_count,
        "total_agv_wait_minutes": round(total_agv_wait, 2),
        "avg_agv_wait_minutes": round(total_agv_wait / len(task_stats), 2) if task_stats else 0.0,
        "breakdown_device": breakdown_target or None,
        "skipped_orders": len(skipped_out),
        "time_basis": "现场标定（物理分钟）" if meters_per_grid > 0 else "相对估算（未标定格距）",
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
            "active_device_count": len(active_devices),
        },
        "scenario": {
            "wave_strategy": wave_strategy,
            "routing_strategy": routing_strategy,
            "order_multiplier": order_multiplier,
            "breakdown_device": breakdown_device,
            "breakdown_at_minute": breakdown_at_minute,
            "breakdown_duration_minutes": breakdown_duration_minutes,
            "device_limit": limit,
            "virtual_agv_count": agv_count,
            "seed": seed,
            "calibration": applied_calibration or None,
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
        # 调度明细：供独立数字孪生页按时间轴回放每个波次占用的设备/AGV与库位路径
        "schedule": [
            {
                "wave_no": stats["wave_no"],
                "order_numbers": stats["order_numbers"],
                "device_code": stats["device_code"],
                "agv_id": stats["agv_id"],
                "arrive_minute": round(stats["arrive"], 2),
                "start_minute": round(stats["start"], 2),
                "stacker_finish_minute": round(stats["stacker_finish"], 2),
                "finish_minute": round(stats["finish"], 2),
                "wait_stacker_minutes": round(stats["wait"], 2),
                "wait_agv_minutes": round(stats["agv_wait"], 2),
                "duration_minutes": round(stats["duration"], 2),
                "pick_codes": stats["pick_codes"],
            }
            for stats in sorted(task_stats, key=lambda item: item["start"])
        ],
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
