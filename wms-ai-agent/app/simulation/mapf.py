"""MAPF 多智能体时序拥堵仿真（软件模型，基于成熟库 pymapf，MIT）。

边界（不可越界）：
1. 用真实库位的(row_no,col_no)建平面网格图；AGV 在巷道平面行走，层/深位不影响平面路径。
2. 每个虚拟 AGV = 一个 agent，从入库口到真实拣货库位的(row,col)；pymapf 求无冲突路径。
3. 拥堵指标来自 pymapf 的 congestion()（格子被多 agent 经过次数）与路径等待步数，
   是软件仿真假设，不是真实 AGV 遥测，data_source 明确标注 simulation。
4. 真实硬件到位时只换输入映射，不改本模块算法；本模块不接任何硬件。

关于真实数据结构：Admin.NET 的库位 (row_no,col_no) 是"排-列"，同一 (row,col)
可有多层/双深位库位（真实库 128 库位仅 14 个唯一 (row,col)）。因此网格节点用
(row,col) 平面坐标，订单目标取其库位的 (row,col)，原始编码仅作展示，不参与建图。
"""
from __future__ import annotations

from typing import Any

from ..domain.models import Location, OutboundOrder

_MAX_AGENTS = 30  # prioritized 保守上限
_MAX_GRID = 60  # 网格边长上限


def _safe_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _build_grid(locations: list[Location]) -> tuple[list[list[int]], dict[tuple[int, int], list[str]], dict[str, tuple[int, int]], int, int]:
    """按 (row_no,col_no) 建平面网格；1=障碍, 0=可通行。

    库位坐标包围盒即拣货平面：巷道/通道与库位格都可通行（0），库位格用
    cell_to_codes / code_to_cell 标记为目标点。旧实现把非库位格全设为障碍，
    只剩孤立的库位格，任何不相邻的目标都无路可走，MAPF 网格是反的。

    返回 (grid, cell_to_codes, code_to_cell, rows, cols)。
    cell_to_codes 保留该平面格上的所有真实库位编码（多层/双深位）；
    code_to_cell 让每个真实库位编码都能映射到平面格，避免有损覆盖。
    """
    pairs = [
        (row, col)
        for loc in locations
        for row, col in [(_safe_int(loc.row_no), _safe_int(loc.col_no))]
        if row is not None and col is not None
    ]
    if not pairs:
        return [], {}, {}, 0, 0
    min_r, min_c = min(r for r, _ in pairs), min(c for _, c in pairs)
    max_r, max_c = max(r for r, _ in pairs), max(c for _, c in pairs)
    rows, cols = max_r - min_r + 1, max_c - min_c + 1
    scale = max(1, (max(rows, cols) + _MAX_GRID - 1) // _MAX_GRID)
    grid = [[0] * ((cols + scale - 1) // scale) for _ in range((rows + scale - 1) // scale)]
    cell_to_codes: dict[tuple[int, int], list[str]] = {}
    code_to_cell: dict[str, tuple[int, int]] = {}
    for loc in locations:
        row, col = _safe_int(loc.row_no), _safe_int(loc.col_no)
        if row is None or col is None:
            continue
        cell = ((row - min_r) // scale, (col - min_c) // scale)
        if 0 <= cell[0] < len(grid) and 0 <= cell[1] < len(grid[0]):
            cell_to_codes.setdefault(cell, []).append(loc.code)
            code_to_cell[loc.code] = cell
    return grid, cell_to_codes, code_to_cell, len(grid), len(grid[0])


# P2-2：求解器最优性保证与复杂度披露（复杂度为理论量级，实际受网格/智能体数影响）
MAPF_SOLVER_QUALITY: dict[str, dict[str, str]] = {
    "prioritized": {
        "solution_quality": "suboptimal",
        "optimality_note": "Prioritized Planning 按优先级逐台求解：完备性/解质量无保证，拥堵严重时可能死锁或给出较差解；"
                           "计算快（近似 O(k×A*)），拥堵严重时建议改用 CBS/ECBS。",
    },
    "cbs": {
        "solution_quality": "optimal",
        "optimality_note": "CBS（Conflict-Based Search）在高层的冲突约束树上搜索：完备且 sum-of-costs 最优，"
                           "最坏情况指数复杂度，大规模拥堵场景可能超时。",
    },
    "ecbs": {
        "solution_quality": "bounded_suboptimal",
        "optimality_note": "ECBS（Enhanced CBS）以有界次优换更快求解：sum-of-costs 不超过最优解 (1+ε) 倍，"
                           "适合拥堵场景的次优快速解。",
    },
}


def plan_mapf(
    *,
    orders: list[OutboundOrder],
    locations: list[Location],
    agv_count: int = 3,
    algorithm: str = "prioritized",
    max_agents: int = _MAX_AGENTS,
    warehouse_type: str = "flat",
    allow_multilevel_projection: bool = False,
) -> dict[str, Any]:
    """对真实出库单做 MAPF 时序拥堵仿真；所有返回分支统一携带投影审批字段。"""
    result = _plan_mapf_impl(
        orders=orders, locations=locations, agv_count=agv_count,
        algorithm=algorithm, max_agents=max_agents, warehouse_type=warehouse_type,
        allow_multilevel_projection=allow_multilevel_projection,
    )
    is_multilevel = (
        str(warehouse_type or "flat").strip().lower() in {"multilevel", "multi_level", "asrs_multilevel", "多层"}
        or len({
            layer for loc in locations
            for layer in [_safe_int(loc.layer_no)]
            if layer is not None and layer > 0
        }) > 1
    )
    accepted = bool(is_multilevel and allow_multilevel_projection)
    result["projection_accepted"] = accepted
    result.setdefault("manual_approval_required", accepted)
    if accepted and not result.get("projection_risk_warning"):
        result["projection_risk_warning"] = (
            "二维投影未计提升机换层时间，系统性低估行程，须人工审批/审计后方可解读，禁止自动采用"
        )
    return result


def _plan_mapf_impl(
    *,
    orders: list[OutboundOrder],
    locations: list[Location],
    agv_count: int = 3,
    algorithm: str = "prioritized",
    max_agents: int = _MAX_AGENTS,
    warehouse_type: str = "flat",
    allow_multilevel_projection: bool = False,
) -> dict[str, Any]:
    """对真实出库单做 MAPF 时序拥堵仿真。

    agv_count: 注入的虚拟 AGV 台数（软件假设）。每台 AGV 认领一张单的首个拣货库位平面格。
    warehouse_type: flat（平面 AGV）/ multilevel（多层 AS-RS）。
    allow_multilevel_projection: 多层场景是否允许二维投影；默认 False 时 fail-closed。
    """
    agv_count = max(1, min(int(agv_count if agv_count is not None else 3), max(1, int(max_agents))))

    # P1-3 多层立库检测：二维投影会系统性低估提升机换层时间。
    # 显式声明多层(warehouse_type=multilevel)或检测到多个 layer_no 时，默认 fail-closed。
    _declared_multilevel = str(warehouse_type or "flat").strip().lower() in {
        "multilevel", "multi_level", "asrs_multilevel", "多层"
    }
    _observed_layers = {
        layer for loc in locations
        for layer in [_safe_int(loc.layer_no)]
        if layer is not None and layer > 0
    }
    _is_multilevel = _declared_multilevel or len(_observed_layers) > 1
    if _is_multilevel and not allow_multilevel_projection:
        return {
            "ok": False,
            "error": (
                "检测到多层立库（warehouse_type 或 layer_no>1），当前 MAPF 为二维巷道投影，"
                "不含提升机换层时间，会系统性低估行程；已 fail-closed。"
                "请改用分层图模式；仅在人工审批并配置 WMS_ALLOW_MULTILEVEL_PROJECTION=true 后"
                "由人工显式开启二维投影（禁止 LLM/工具自动传 true）"
            ),
            "data_source": "simulation",
            "warehouse_type": warehouse_type,
            "observed_layers": sorted(_observed_layers),
            "fail_closed": True,
            "projection_accepted": False,
            "manual_approval_required": True,
            "assumptions": [
                "二维投影对多层 AS/RS 不成立：提升机换层时间是路径时间的显著部分",
                "本结果未做任何计算，不存在伪拥堵指标",
            ],
        }
    try:
        import pymapf  # type: ignore
    except ImportError:
        return {
            "ok": False,
            "error": "MAPF 依赖 pymapf 未安装（pip install pymapf），已跳过时序拥堵仿真",
            "data_source": "simulation",
        }

    grid, cell_to_codes, code_to_cell, rows, cols = _build_grid(locations)
    passable = [(r, c) for r in range(rows) for c in range(cols) if grid[r][c] == 0]
    if not passable:
        return {
            "ok": False,
            "error": "真实库位无(row_no,col_no)坐标，MAPF 无可用网格",
            "data_source": "simulation",
        }

    # 每张单取首个有平面坐标的拣货库位作为目标；目标平面格去重，避免两个 agent 同终点。
    goals: list[tuple[tuple[int, int], str]] = []
    seen_cells: set[tuple[int, int]] = set()
    for order in orders:
        for line in order.lines:
            code = (line.location_code or "").strip()
            cell = code_to_cell.get(code)
            if cell and cell not in seen_cells:
                seen_cells.add(cell)
                goals.append((cell, code))
                break
        if len(goals) >= min(agv_count, max_agents):
            break

    if not goals:
        return {
            "ok": False,
            "error": "真实出库单无可映射库位坐标，MAPF 无目标；距离为 0 不代表拥堵低",
            "data_source": "simulation",
            "grid_size": [rows, cols],
        }

    # 起点取与目标不重合的不同可通行格：既不能多 agent 共享起点，也不能起点=终点。
    goal_cells = {cell for cell, _ in goals}
    start_candidates = [cell for cell in passable if cell not in goal_cells]
    if len(start_candidates) < len(goals):
        return {
            "ok": False,
            "error": (
                f"平面网格仅 {rows}x{cols}，除去 {len(goal_cells)} 个目标格后可用起点不足 "
                f"{len(goals)} 个，无法构造无冲突多 AGV 起点；不返回伪拥堵指标"
            ),
            "data_source": "simulation",
            "grid_size": [rows, cols],
        }
    starts = start_candidates[: len(goals)]
    agents = [
        pymapf.Agent(f"AGV-{i + 1}", starts[i], cell)
        for i, (cell, _) in enumerate(goals)
    ]
    try:
        problem = pymapf.MAPFProblem(pymapf.GridMap(grid), agents)
        requested_solver = str(algorithm or "prioritized").strip().lower()
        available = set(pymapf.available_solvers())
        solver = requested_solver if requested_solver in available else "prioritized"
        solver_fallback = requested_solver != solver
        solution = pymapf.solve(problem, solver)
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "error": f"MAPF 求解失败: {exc}",
            "data_source": "simulation",
            "grid_size": [rows, cols],
            "agent_count": len(agents),
        }
    if solution is None or not solution.is_valid():
        return {
            "ok": False,
            "error": "MAPF 未在预算内求出无冲突路径，未返回伪拥堵指标",
            "data_source": "simulation",
            "solver": algorithm,
            "grid_size": [rows, cols],
            "agent_count": len(agents),
        }

    congestion = solution.congestion()
    all_hotspots = sorted(
        (
            {
                "grid": list(cell),
                "location_codes": cell_to_codes.get(cell, [])[:5],
                "pass_count": int(count),
            }
            for cell, count in congestion.items()
            if count > 1
        ),
        key=lambda item: item["pass_count"],
        reverse=True,
    )
    hotspots = all_hotspots[:10]
    hotspots_truncated = max(0, len(all_hotspots) - len(hotspots))

    wait_steps = 0
    per_agent_wait: dict[str, int] = {}
    for name, path in solution.paths.items():
        waits = sum(1 for i in range(1, len(path)) if path[i] == path[i - 1])
        per_agent_wait[str(name)] = waits
        wait_steps += waits

    return {
        "ok": True,
        "data_source": "simulation",
        "assumptions": [
            "AGV 在(row_no,col_no)巷道平面行走，多层/双深位库位映射到同一平面格",
            "库位坐标包围盒整面可通行，库位格作为目标点；未建模货架立柱等实体障碍",
            "起点取目标格以外的前 N 个不同可通行格作为 AGV 待命位（起点≠终点、互不重合），非真实 AGV 停车位",
            f"求解器={solver}（{MAPF_SOLVER_QUALITY.get(solver, MAPF_SOLVER_QUALITY['prioritized'])['solution_quality']}）；拥堵热区=多 AGV 经过同一平面格的次数",
            "等待步数为路径中原地停留次数，仅软件仿真，不是真实 AGV 遥测",
            "拥堵热区最多展示前10个，其余数量见 hotspots_truncated",
        ]
        + (
            ["[披露] 多层立库已显式允许二维投影：未计提升机换层时间，行程被系统性低估，不可用于多层实际排程"]
            if _is_multilevel else []
        ),
        "warehouse_type": warehouse_type,
        "multilevel_projection_allowed": bool(_is_multilevel),
        "projection_accepted": bool(_is_multilevel),
        "manual_approval_required": bool(_is_multilevel),
        "projection_risk_warning": (
            "二维投影未计提升机换层时间，系统性低估行程，须人工审批/审计后方可解读，禁止自动采用"
            if _is_multilevel else None
        ),
        "solver": solver,
        "solver_requested": requested_solver,
        "solver_fallback": solver_fallback,
        "solution_quality": MAPF_SOLVER_QUALITY.get(
            solver, MAPF_SOLVER_QUALITY["prioritized"]
        )["solution_quality"],
        "optimality_note": MAPF_SOLVER_QUALITY.get(
            solver, MAPF_SOLVER_QUALITY["prioritized"]
        )["optimality_note"],
        "grid_size": [rows, cols],
        "agent_count": len(agents),
        "makespan": int(solution.makespan),
        "sum_of_costs": int(solution.sum_of_costs),
        "runtime_seconds": round(float(solution.runtime), 4),
        "valid": bool(solution.is_valid()),
        "wait_steps_total": wait_steps,
        "wait_steps_per_agent": per_agent_wait,
        "congestion_hotspots": hotspots,
        "hotspots_truncated": hotspots_truncated,
        "congested_cells": len([v for v in congestion.values() if v > 1]),
        "paths": {str(name): [list(cell) for cell in path] for name, path in solution.paths.items()},
        "goals": [
            {"agv_id": f"AGV-{i + 1}", "location_code": code, "grid": list(cell)}
            for i, (cell, code) in enumerate(goals)
        ],
    }
