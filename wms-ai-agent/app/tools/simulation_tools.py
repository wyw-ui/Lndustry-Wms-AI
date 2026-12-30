"""仿真与路径算法的只读 AI 工具入口。

边界（不可越界）：
1. 三个工具全部是软件仿真（data_source=simulation），不写入 WMS 业务表，不下发真实设备。
2. 输入快照来自真实适配器；无真实数据时明确说明，不造数、不返回伪指标。
3. 返回精简的中文摘要（meta.final_answer），客户看不到工具名、英文字段和代码。
4. 不加入 SUGGESTION_TOOLS：仿真结果不是可审批的业务建议，不写建议中心。
"""
from __future__ import annotations

from typing import Any

from ..adapters.sql_adapter import SqlAdapter
from ..algorithms.params import algorithm_meta
from ..domain.models import ToolResult
from ..simulation.engine import run_simulation
from ..simulation.jobasrp import solve_jobasrp
from ..simulation.mapf import plan_mapf
from .registry import ToolDefinition, ToolRegistry


def _snapshot(adapter: SqlAdapter, warehouse_code: str) -> dict[str, Any]:
    """读取真实快照；空仓库编码表示全部仓库。"""
    code = (warehouse_code or "").strip() or None
    return {
        "orders": adapter.pending_outbound_orders(warehouse_code=code, limit=200),
        "locations": adapter.list_locations(warehouse_code=code, limit=500),
        "devices": adapter.device_records(),
    }


def _num(value: Any, suffix: str = "") -> str:
    if value is None or isinstance(value, bool):
        return "不可用"
    if isinstance(value, (int, float)):
        return f"{value:g}{suffix}"
    return f"{value}{suffix}"


def _summary_simulation(result: dict[str, Any]) -> str:
    metrics = result.get("metrics") or {}
    inp = result.get("input_summary") or {}
    util = metrics.get("device_utilization")
    util_text = f"{float(util) * 100:.1f}%" if isinstance(util, (int, float)) else "不可用"
    dist_text = _num(metrics.get("total_distance_grids"), " 格")
    meters = metrics.get("total_distance_meters")
    if isinstance(meters, (int, float)):
        dist_text += f"（约 {meters:g} 米）"
    return "\n".join([
        "仿真已完成（软件推演，不写入业务系统、不下发真实设备）。",
        (
            f"读取真实快照：出库单 {inp.get('real_order_count', 0)} 张、"
            f"库位 {inp.get('location_count', 0)} 个、"
            f"运行中设备 {inp.get('running_device_count', 0)} 台。"
        ),
        (
            f"推演结果：形成 {metrics.get('wave_count', 0)} 个波次、"
            f"{metrics.get('task_count', 0)} 项任务；"
            f"完工耗时 {_num(metrics.get('makespan_minutes'), ' 分钟')}，"
            f"平均等待 {_num(metrics.get('avg_wait_minutes'), ' 分钟')}，"
            f"堆垛机利用率 {util_text}。"
        ),
        (
            f"时间口径：{metrics.get('time_basis') or '相对估算'}；"
            f"拣货行走距离：{dist_text}。"
        ),
        *(
            [f"模型假设：{assumptions['disclaimer']}"]
            if (assumptions := result.get("model_assumptions")) and assumptions.get("disclaimer") else []
        ),
    ])


def _summary_mapf(result: dict[str, Any]) -> str:
    if not result.get("ok"):
        return (
            f"AGV 路径仿真未完成：{result.get('error') or '未知原因'}。"
            "本次未下发真实设备，也未返回伪拥堵指标。"
        )
    lines = [
        "AGV 路径仿真已完成（软件推演，非真实 AGV 遥测，不下发真实设备）。",
        (
            f"按真实库位建立网格 {result.get('grid_size')}，"
            f"注入 {result.get('agent_count', 0)} 台虚拟 AGV 并求得无冲突路径；"
            f"完成周期 {result.get('makespan', 0)} 步，总代价 {result.get('sum_of_costs', 0)} 步。"
        ),
        (
            f"拥堵格 {result.get('congested_cells', 0)} 个，"
            f"等待步数合计 {result.get('wait_steps_total', 0)} 步。"
        ),
    ]
    hotspots = result.get("congestion_hotspots") or []
    codes: list[str] = []
    for hotspot in hotspots[:3]:
        for code in hotspot.get("location_codes") or []:
            if code not in codes:
                codes.append(str(code))
    if codes:
        lines.append("拥堵集中在：" + "、".join(codes) + "（软件仿真热区，非现场遥测）。")
    return "\n".join(lines)


def _summary_jobasrp(result: dict[str, Any]) -> str:
    if not result.get("ok"):
        return (
            f"波次与储位联合优化未完成：{result.get('error') or '未知原因'}。"
            "本次不写入业务系统，也不返回伪优化结果。"
        )
    lines = [
        "波次与储位联合优化仿真已完成（启发式求解，非精确最优，不写入业务系统）。",
        (
            f"真实出库单 {result.get('order_count', 0)} 张，分成 {result.get('batch_count', 0)} 批；"
            f"联合成本 {_num(result.get('joint_cost'))} 格，"
            f"逐单独立拣选基线 {_num(result.get('baseline_cost_each_order_alone'))} 格，"
            f"节省 {_num(result.get('improvement_pct'), '%')}。"
        ),
    ]
    preview: list[str] = []
    for row in (result.get("plan") or [])[:3]:
        preview.append(
            f"其中一批 {row.get('order_count', 0)} 单、行走 {_num(row.get('batch_distance_grids'))} 格"
        )
    if preview:
        lines.append("；".join(preview) + "。")
    return "\n".join(lines)


def register_simulation_tools(registry: ToolRegistry, adapter: SqlAdapter) -> ToolRegistry:
    """注册三个只读仿真工具；重复注册会由 ToolRegistry 拒绝。"""

    def run_simulation_tool(
        warehouse_code: str = "",
        wave_strategy: str = "AUTO",
        routing_strategy: str = "NEAREST",
        order_multiplier: float = 1.0,
        breakdown_device: str = "",
        breakdown_at_minute: float = 0.0,
        breakdown_duration_minutes: float = 0.0,
        device_limit: int = 0,
        virtual_agv_count: int = 0,
        seed: int = 42,
        meters_per_grid: float = 0.0,
        walk_speed_m_per_min: float = 0.0,
        pick_minutes_per_stop: float = 0.0,
    ) -> dict[str, Any]:
        try:
            snap = _snapshot(adapter, warehouse_code)
            result = run_simulation(
                orders=snap["orders"],
                locations=snap["locations"],
                devices=snap["devices"],
                warehouse_code=(warehouse_code or "").strip(),
                wave_strategy=str(wave_strategy or "AUTO").upper(),
                routing_strategy=str(routing_strategy or "NEAREST").upper(),
                order_multiplier=float(order_multiplier or 1.0),
                breakdown_device=str(breakdown_device or ""),
                breakdown_at_minute=float(breakdown_at_minute or 0.0),
                breakdown_duration_minutes=float(breakdown_duration_minutes or 0.0),
                device_limit=int(device_limit or 0),
                seed=int(seed or 42),
                calibration={
                    "meters_per_grid": float(meters_per_grid or 0.0),
                    "walk_speed_m_per_min": float(walk_speed_m_per_min or 0.0),
                    "pick_minutes_per_stop": float(pick_minutes_per_stop or 0.0),
                },
                virtual_agv_count=int(virtual_agv_count or 0),
            )
            warnings = list(result.get("warnings") or [])
            effective_strategy = str(wave_strategy or "AUTO").upper()
            if effective_strategy == "SAVINGS":
                warnings.append(
                    "SAVINGS 已自动降级为「仅诊断策略」（实验/仅诊断，与 SEED 同等待遇，"
                    "不参与默认推荐）：合成大样本 150/300/500 单劣于 AUTO +18.1%/+14.4%/+6.0%，"
                    "仅优化物理距离；业务须签字确认是否仅适用于「节约步行优先、允许拆单/延迟」场景"
                )
            elif effective_strategy == "SEED":
                warnings.append(
                    "SEED 已废弃（实验/仅诊断，与 AUTO 排序键等价），不参与默认推荐；请改用 AUTO"
                )
            meta = algorithm_meta(
                data_source="simulation",
                note="软件仿真，不写入业务系统、不下发真实设备；合成数据只证明框架弹性，不是客户精度承诺",
                diagnostic_strategy_warning=(
                    warnings[-1] if effective_strategy in {"SAVINGS", "SEED"} else None
                ),
                final_answer=_summary_simulation(result),
            )
            return ToolResult(
                ok=True,
                tool="run_simulation",
                data={
                    "snapshot": result.get("input_summary") or {},
                    "metrics": result.get("metrics") or {},
                    "scenario": result.get("scenario") or {},
                    "warnings": warnings,
                },
                count=len(result.get("waves") or []),
                meta=meta,
            ).model_dump()
        except Exception as exc:  # noqa: BLE001
            return ToolResult(ok=False, tool="run_simulation", error=str(exc)).model_dump()

    def plan_mapf_tool(
        warehouse_code: str = "",
        agv_count: int = 3,
        algorithm: str = "prioritized",
        warehouse_type: str = "",
        allow_multilevel_projection: bool = False,
    ) -> dict[str, Any]:
        """第 58 轮 P0-I：allow_multilevel_projection 不暴露给 LLM 工具 schema，
        仅人工直调且同时配置 WMS_ALLOW_MULTILEVEL_PROJECTION=true 时才可开启；
        LLM 经 ToolRegistry.call 传入的该键会被过滤，恒 fail-closed。
        """
        try:
            import os

            snap = _snapshot(adapter, warehouse_code)
            # P1-3 / 第 57 轮 P1-I：仓库类型优先工具入参，其次环境变量，默认 flat；
            # 多层默认 fail-closed。allow_multilevel_projection=true 仅在人工审批并显式配置
            # WMS_ALLOW_MULTILEVEL_PROJECTION=true 后生效，禁止 LLM/工具自动传 true。
            resolved_type = str(warehouse_type or os.environ.get("WMS_WAREHOUSE_TYPE", "flat"))
            manual_approval = os.environ.get("WMS_ALLOW_MULTILEVEL_PROJECTION", "").strip().lower() == "true"
            effective_projection = bool(allow_multilevel_projection) and manual_approval
            result = plan_mapf(
                orders=snap["orders"],
                locations=snap["locations"],
                agv_count=int(agv_count or 3),
                algorithm=str(algorithm or "prioritized"),
                warehouse_type=resolved_type,
                allow_multilevel_projection=effective_projection,
            )
            if bool(allow_multilevel_projection) and not manual_approval:
                result = {
                    "ok": False,
                    "fail_closed": True,
                    "projection_accepted": False,
                    "manual_approval_required": True,
                    "error": (
                        "多层二维投影已 fail-closed：仅经人工审批并显式配置 "
                        "WMS_ALLOW_MULTILEVEL_PROJECTION=true 后方可开启，禁止 LLM/工具自动传 true"
                    ),
                    "data_source": "simulation",
                }
            meta = algorithm_meta(
                data_source="simulation",
                note="软件仿真，非真实 AGV 遥测，不下发真实设备",
                final_answer=_summary_mapf(result),
            )
            meta["projection_accepted"] = bool(result.get("projection_accepted"))
            meta["manual_approval_required"] = bool(result.get("manual_approval_required"))
            if result.get("projection_risk_warning"):
                meta["warnings"] = list(meta.get("warnings") or []) + [result["projection_risk_warning"]]
            return ToolResult(
                ok=bool(result.get("ok")),
                tool="plan_mapf",
                data=result if result.get("ok") else None,
                error=None if result.get("ok") else str(result.get("error") or "仿真未完成"),
                meta=meta,
            ).model_dump()
        except Exception as exc:  # noqa: BLE001
            return ToolResult(ok=False, tool="plan_mapf", error=str(exc)).model_dump()

    def solve_jobasrp_tool(
        warehouse_code: str = "",
        max_batch_size: int = 4,
        switch_cost: float = 2.0,
        improve_iterations: int = 40,
    ) -> dict[str, Any]:
        try:
            snap = _snapshot(adapter, warehouse_code)
            result = solve_jobasrp(
                orders=snap["orders"],
                locations=snap["locations"],
                max_batch_size=int(max_batch_size or 4),
                switch_cost=float(switch_cost if switch_cost is not None else 2.0),
                improve_iterations=int(improve_iterations or 0),
            )
            meta = algorithm_meta(
                data_source="simulation",
                note="启发式仿真，非精确最优，不写入业务系统",
                final_answer=_summary_jobasrp(result),
            )
            return ToolResult(
                ok=bool(result.get("ok")),
                tool="solve_jobasrp",
                data=result if result.get("ok") else None,
                error=None if result.get("ok") else str(result.get("error") or "仿真未完成"),
                meta=meta,
            ).model_dump()
        except Exception as exc:  # noqa: BLE001
            return ToolResult(ok=False, tool="solve_jobasrp", error=str(exc)).model_dump()

    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="run_simulation",
            description=(
                "用真实出库单、库位、设备快照做离散事件仿真，回答"
                "「按现在的订单和设备多久能做完」「换个波次或路径策略会不会更快」"
                "「某台设备停机有什么影响」。纯软件推演，不写入 WMS、不下发真实设备；"
                "未标定的格距/速度只给相对估算，假设会一并说明。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "warehouse_code": {"type": "string", "description": "真实仓库编码；未明确指定时不要填写，禁止编造"},
                    "wave_strategy": {"type": "string", "description": "波次策略：生产 AUTO/SKU/CATEGORY/PRIORITY（默认AUTO）；SAVINGS 已降级为仅诊断策略、SEED 已废弃，均不参与默认推荐且每次返回显式 warning"},
                    "routing_strategy": {"type": "string", "description": "路径策略：NEAREST/S_SHAPE/RETURN，默认NEAREST"},
                    "order_multiplier": {"type": "number", "description": "订单量注入倍率，1到10，默认1；大于1为假设场景"},
                    "breakdown_device": {"type": "string", "description": "停机设备编码；空表示不注入停机"},
                    "breakdown_at_minute": {"type": "number", "description": "停机注入时刻（分钟），默认0"},
                    "breakdown_duration_minutes": {"type": "number", "description": "停机持续分钟，0表示不停机"},
                    "device_limit": {"type": "integer", "description": "反事实：只启用N台堆垛机，0表示用真实全部"},
                    "virtual_agv_count": {"type": "integer", "description": "注入虚拟AGV台数，0到20，默认0"},
                    "seed": {"type": "integer", "description": "订单抽样随机种子，默认42"},
                    "meters_per_grid": {"type": "number", "description": "现场标定的每格米数；0表示沿用配置值"},
                    "walk_speed_m_per_min": {"type": "number", "description": "现场标定的行走速度米/分钟；0表示沿用配置值"},
                    "pick_minutes_per_stop": {"type": "number", "description": "现场标定的每点拣选分钟；0表示沿用配置值"},
                },
                "required": [],
            },
        ),
        run_simulation_tool,
    )
    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="plan_mapf",
            description=(
                "用真实库位建平面网格，对多台虚拟AGV做无冲突路径与时序拥堵仿真，"
                "回答「AGV太多会不会堵在哪里」「瓶颈库位是哪个」。"
                "软件仿真，非真实AGV遥测，不下发真实设备；依赖缺失或求解失败时明确说明，不返回伪指标。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "warehouse_code": {"type": "string", "description": "真实仓库编码；未明确指定时不要填写，禁止编造"},
                    "agv_count": {"type": "integer", "description": "注入虚拟AGV台数，1到30，默认3"},
                    "algorithm": {"type": "string", "description": "求解器：prioritized/wcbs/cbs/lacam/lns/pibt，默认prioritized"},
                    "warehouse_type": {"type": "string", "description": "仓库类型：flat(平面AGV)/multilevel(多层AS-RS)；默认读环境变量WMS_WAREHOUSE_TYPE，多层默认拒绝二维投影"},
                },
                "required": [],
            },
        ),
        plan_mapf_tool,
    )
    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="solve_jobasrp",
            description=(
                "对真实出库单做分批、排序与拣货路径的联合优化仿真，"
                "回答「这些订单怎么分批走的路最少」「联合优化比逐单拣选省多少」。"
                "启发式求解，不是精确最优，不写入业务系统；格距未标定时只给相对格数。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "warehouse_code": {"type": "string", "description": "真实仓库编码；未明确指定时不要填写，禁止编造"},
                    "max_batch_size": {"type": "integer", "description": "单批最多订单数，1到10，默认4"},
                    "switch_cost": {"type": "number", "description": "批次切换成本假设（格），默认2"},
                    "improve_iterations": {"type": "integer", "description": "局部交换改进轮数，0到200，默认40"},
                },
                "required": [],
            },
        ),
        solve_jobasrp_tool,
    )
    return registry
