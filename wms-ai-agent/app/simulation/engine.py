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
# P1-1：生产下拉仅此四种；SAVINGS/SEED 保留在 WAVE_STRATEGIES 仅供离线对照实验。
PRODUCTION_WAVE_STRATEGIES = ("AUTO", "SKU", "CATEGORY", "PRIORITY")
ROUTING_STRATEGIES = ("NEAREST", "S_SHAPE", "RETURN", "OPTIMIZED")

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
    dock_capacity: int = 0,
    dock_queue_model: str = "infinite",
    dock_service_minutes: float = 0.5,
    arrival_model: str = "simultaneous",
    order_arrival_times: dict[str, float] | None = None,
    arrival_rate_per_hour: float = 0.0,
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
    # P2-4：到达时间建模（显式区分真实时间戳 / 泊松 / 数据欠账同时到达）
    arrival_model = str(arrival_model or "simultaneous").strip().lower()
    if arrival_model not in {"simultaneous", "timestamps", "poisson"}:
        arrival_model = "simultaneous"
    # P2-3 / 第 59 轮 P0-E：站台排队由 dock_capacity 唯一决定，dock_queue_model 为派生输出标签。
    # capacity>0 强制 finite（传 infinite 不能绕过有限缓存排队）；capacity=0 强制 infinite（传 finite 不能凭空造排队）。
    dock_capacity = max(0, int(dock_capacity or 0))
    dock_queue_model = "finite" if dock_capacity > 0 else "infinite"
    arrival_note = {
        "simultaneous": "数据层欠账：真实订单 created_at 未映射，任务在仿真 0 分钟同时到达；"
                        "拥堵与等待指标偏保守，建议适配器补 order_arrival_time 映射后重跑",
        "timestamps": "按真实订单 created_at / order_arrival_times 相对基准时刻映射到仿真分钟；"
                      "缺时间戳的订单按 0 分钟并单独披露",
        "poisson": f"按泊松到达率 {arrival_rate_per_hour:g} 单/小时注入到达间隔（仿真假设，非真实时间戳）",
    }[arrival_model]
    dock_note = (
        f"站台/出入库口有限缓存 {dock_capacity} 位（单次占用 {dock_service_minutes:g} 分钟），"
        "站台排队与堆垛机排队共同决定完工时间；容量/服务分钟须现场标定"
        if dock_capacity > 0
        else "站台/出入库口缓冲：零排队、无穷容量接入点；现场若有站台缓存上限，完工时间偏乐观"
    )
    assumptions: list[str] = [
        arrival_note,
        dock_note,
        "设备服务时间取 suggest_pick_path 的估算分钟数，需现场标定格距和速度后才有物理意义",
        "拥堵来自堆垛机资源排队，未叠加路径算法中的拥堵提示（避免重复计算）",
    ]

    coords = _coords(locations)
    effective_orders = _scale_orders(orders, order_multiplier, seed)
    if order_multiplier > 1.0:
        factor = max(1.0, min(float(order_multiplier or 1.0), 10.0))
        copies = int(factor)
        trunc_note = (
            f"；小数倍率按向下取整实际复制 {copies} 份（非 {factor:g} 份），未做小数抽样"
            if abs(factor - copies) > 1e-9 else ""
        )
        assumptions.append(
            f"订单量已按 {order_multiplier:g} 倍注入（复制真实订单并改号，非真实新增订单{trunc_note}）"
        )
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
        "arrival_model": arrival_model,
        "arrival_source": (
            "order_created_at" if arrival_model == "timestamps"
            else ("poisson_assumption" if arrival_model == "poisson" else "data_debt_simultaneous")
        ),
        "dock_queue_model": dock_queue_model,
        "dock_capacity": dock_capacity or None,
        "dock_service_minutes": dock_service_minutes if dock_capacity > 0 else None,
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
        warnings.append(
            "本次只有 1 台堆垛机，停机后无设备可用，仿真未注入停机（避免全部任务无限等待）；"
            "本次返回的完工时间等同无停机场景，不是停机后的结果，详见 scenario.breakdown_injected=false"
        )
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
        # 无真实拣货库位时 suggest_pick_path 返回 ok=False，不产生虚构路径/耗时；
        # 距离与耗时均标记不可用，不把缺省 0 当成「真实 0 分钟」指标。
        duration_reliable = real_pick_count > 0 and path.get("ok") is not False
        distance_reliable = duration_reliable
        if not duration_reliable:
            warnings.append(
                f"仿真波次 {wave.wave_index} 无真实拣货库位，路径距离与耗时不可用，"
                "未计入有效作业时长（不得据此宣称已完成路径仿真）"
            )
        task_specs.append({
            "wave_index": wave.wave_index,
            "wave_no": f"仿真波次{wave.wave_index}",
            "order_numbers": wave.order_numbers,
            "pick_codes": path.get("ordered_locations") or [],
            "duration_minutes": float(path.get("estimated_minutes", {}).get("value", 0.0) or 0.0) if duration_reliable else 0.0,
            "distance_grids": float(path.get("estimated_distance", {}).get("value", 0.0) or 0.0) if distance_reliable else None,
            "distance_reliable": distance_reliable,
            "duration_reliable": duration_reliable,
        })

    # P2-4：为各波次分配到达时刻（真实时间戳 / 泊松 / 同时到达）。
    order_by_no = {order.order_no: order for order in effective_orders}
    created_times = [
        order.created_at for order in effective_orders
        if getattr(order, "created_at", None) is not None
    ]
    base_created = min(created_times) if created_times else None
    arrival_missing = 0
    rng = random.Random(seed)
    for spec in task_specs:
        arrival = 0.0
        if arrival_model == "poisson" and arrival_rate_per_hour > 0:
            arrival = rng.expovariate(arrival_rate_per_hour / 60.0)
        elif arrival_model == "timestamps":
            found = False
            for order_no in spec["order_numbers"]:
                explicit = (order_arrival_times or {}).get(order_no)
                if explicit is not None:
                    arrival = max(0.0, float(explicit))
                    found = True
                    break
                order = order_by_no.get(order_no)
                created = getattr(order, "created_at", None) if order else None
                if created is not None and base_created is not None:
                    arrival = max(0.0, (created - base_created).total_seconds() / 60.0)
                    found = True
                    break
            if not found:
                arrival_missing += 1
        spec["arrival_minute"] = round(arrival, 2)
    if arrival_model == "timestamps" and arrival_missing:
        warnings.append(
            f"{arrival_missing} 个波次缺少 created_at/order_arrival_times，按 0 分钟到达；"
            "请适配器补 order_arrival_time 映射后再评估拥堵"
        )
    data_source["arrival_missing_waves"] = arrival_missing

    env = simpy.Environment()
    machines = simpy.Resource(env, capacity=capacity)
    docks = simpy.Resource(env, capacity=dock_capacity) if dock_capacity > 0 else None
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
        if spec["arrival_minute"] > 0:
            yield env.timeout(spec["arrival_minute"])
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
            dock_wait = 0.0
            if docks is not None:
                dock_arrive = env.now
                with docks.request() as dock_request:
                    yield dock_request
                    dock_wait = env.now - dock_arrive
                    timeline.append({
                        "minute": round(env.now, 2),
                        "event": "站台排队开始",
                        "object": spec["wave_no"],
                        "detail": f"站台排队 {round(dock_wait, 2)} 分钟",
                    })
                    yield env.timeout(max(0.0, float(dock_service_minutes)))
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
                "dock_wait": dock_wait,
                "arrival_minute": spec["arrival_minute"],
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
    # capacity=1 时 breakdown_target 为空且已显式告警未注入停机；
    # 若仍调度 breakdown() 会写入 object="" 的空停机/恢复事件，与 breakdown_injected=false 矛盾。
    if breakdown_duration_minutes and breakdown_duration_minutes > 0 and breakdown_target:
        env.process(breakdown())
    env.run()

    makespan = max((stats["finish"] for stats in task_stats), default=0.0)
    total_wait = sum(stats["wait"] for stats in task_stats)
    total_agv_wait = sum(stats["agv_wait"] for stats in task_stats)
    total_dock_wait = sum(stats["dock_wait"] for stats in task_stats)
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
        "total_dock_wait_minutes": round(total_dock_wait, 2),
        "avg_dock_wait_minutes": round(total_dock_wait / len(task_stats), 2) if task_stats else 0.0,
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
        "durations_reliable": all(spec["duration_reliable"] for spec in task_specs),
        "unreliable_duration_wave_count": sum(
            1 for spec in task_specs if not spec["duration_reliable"]
        ),
        "skipped_orders": len(skipped_out),
        "time_basis": "现场标定（物理分钟）" if meters_per_grid > 0 else "相对估算（未标定格距）",
    }
    timeline.sort(key=lambda item: (item["minute"], item["event"]))
    model_assumptions = {
        # 第 49 轮：仿真模型边界结构化输出，禁止把相对估算当现场完工承诺。
        "no_lift": True,
        "multi_layer_mapf": False,
        "station_zero_queue": dock_capacity <= 0,
        "station_infinite_capacity": dock_capacity <= 0,
        "station_capacity": dock_capacity if dock_capacity > 0 else None,
        "calibrated": meters_per_grid > 0,
        "time_basis": "现场标定（物理分钟）" if meters_per_grid > 0 else "相对估算（未标定格距）",
        "disclaimer": (
            "内部推演模型：不含提升机换层与多层立库 MAPF；"
            + ("站台按有限容量排队" if dock_capacity > 0 else "站台零排队/无穷容量")
            + ("；时间已按现场格距标定" if meters_per_grid > 0 else "；未标定时分钟数仅为相对估算，不得作为现场完工时间承诺")
        ),
    }
    return {
        "meta": algorithm_meta(
            engine="simpy",
            wave_strategy=wave_strategy,
            routing_strategy=routing_strategy,
            seed=seed,
        ),
        "model_assumptions": model_assumptions,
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
            # 结构化标记：请求了停机但实际未注入时（如仅 1 台设备），
            # 结果为"无停机"场景，不能让调用方误读为"停机后"的完工时间。
            "breakdown_injected": bool(breakdown_target),
            "breakdown_requested": breakdown_duration > 0,
            "breakdown_skipped_reason": (
                "仅 1 台堆垛机，停机后无设备可用，未注入停机（结果等同无停机）"
                if breakdown_duration > 0 and not breakdown_target else None
            ),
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
        "model_assumptions": baseline.get("model_assumptions"),
        "diff": diff,
    }
