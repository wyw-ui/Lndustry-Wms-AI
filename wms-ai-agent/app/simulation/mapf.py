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


def _build_grid(locations: list[Location]) -> tuple[list[list[int]], dict[tuple[int, int], list[str]], dict[str, tuple[int, int]], int, int]:
    """按 (row_no,col_no) 建平面网格；1=障碍, 0=可通行。

    返回 (grid, cell_to_codes, code_to_cell, rows, cols)。
    cell_to_codes 保留该平面格上的所有真实库位编码（多层/双深位）；
    code_to_cell 让每个真实库位编码都能映射到平面格，避免有损覆盖。
    """
    pairs = [
        (int(loc.row_no), int(loc.col_no))
        for loc in locations
        if loc.row_no is not None and loc.col_no is not None
    ]
    if not pairs:
        return [], {}, {}, 0, 0
    min_r, min_c = min(r for r, _ in pairs), min(c for _, c in pairs)
    max_r, max_c = max(r for r, _ in pairs), max(c for _, c in pairs)
    rows, cols = max_r - min_r + 1, max_c - min_c + 1
    scale = max(1, (max(rows, cols) + _MAX_GRID - 1) // _MAX_GRID)
    grid = [[1] * ((cols + scale - 1) // scale) for _ in range((rows + scale - 1) // scale)]
    cell_to_codes: dict[tuple[int, int], list[str]] = {}
    code_to_cell: dict[str, tuple[int, int]] = {}
    for loc in locations:
        if loc.row_no is None or loc.col_no is None:
            continue
        cell = ((int(loc.row_no) - min_r) // scale, (int(loc.col_no) - min_c) // scale)
        if 0 <= cell[0] < len(grid) and 0 <= cell[1] < len(grid[0]):
            grid[cell[0]][cell[1]] = 0
            cell_to_codes.setdefault(cell, []).append(loc.code)
            code_to_cell[loc.code] = cell
    return grid, cell_to_codes, code_to_cell, len(grid), len(grid[0])


def plan_mapf(
    *,
    orders: list[OutboundOrder],
    locations: list[Location],
    agv_count: int = 3,
    algorithm: str = "prioritized",
    max_agents: int = _MAX_AGENTS,
) -> dict[str, Any]:
    """对真实出库单做 MAPF 时序拥堵仿真。

    agv_count: 注入的虚拟 AGV 台数（软件假设）。每台 AGV 认领一张单的首个拣货库位平面格。
    """
    agv_count = max(1, min(int(agv_count if agv_count is not None else 3), max(1, int(max_agents))))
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

    # 起点取前 N 个不同的可通行格；MAPF 不允许多个 agent 共享起点。
    starts = passable[: len(goals)]
    agents = [
        pymapf.Agent(f"AGV-{i + 1}", starts[i], cell)
        for i, (cell, _) in enumerate(goals)
    ]
    try:
        problem = pymapf.MAPFProblem(pymapf.GridMap(grid), agents)
        solver = algorithm if algorithm in pymapf.available_solvers() else "prioritized"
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
            "起点取真实库位平面格中前 N 个不同格作为 AGV 待命位，非真实 AGV 停车位",
            "prioritized 求无冲突路径；拥堵热区=多 AGV 经过同一平面格的次数",
            "等待步数为路径中原地停留次数，仅软件仿真，不是真实 AGV 遥测",
            "拥堵热区最多展示前10个，其余数量见 hotspots_truncated",
        ],
        "solver": solver,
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
