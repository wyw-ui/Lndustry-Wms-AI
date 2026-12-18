"""JOBASRP 联合建模（分批 + 分配 + 排序 + 路径）软件仿真模型。

来源：学界 JOBASRP 无带许可证的完整开源实现；按调研结论借鉴
- Zalando batching-benchmarks(MIT) 的 DGA 距离贪心
- kit-dsm/ware_ops_algos(BSD-3) 的 batching+routing 联合目标
- 本仓库已有 suggest_waves 分批、suggest_pick_path 路径
自写联合目标 + 局部交换改进。不是精确求解，是启发式仿真模型。

边界：
1. 输入订单/库位来自真实快照；内部只做组合优化，不造业务数据。
2. 联合成本 = 分批内拣货路径距离 + 批次间排序切换成本；局部交换改进。
3. 全程标注 data_source=simulation，不冒充真实作业方案。
"""
from __future__ import annotations

from typing import Any

from ..domain.models import Location, OutboundOrder


def _coords(locations: list[Location]) -> dict[str, tuple[float, float]]:
    result: dict[str, tuple[float, float]] = {}
    for loc in locations:
        if loc.row_no is not None and loc.col_no is not None:
            result[loc.code] = (float(loc.row_no), float(loc.col_no))
    return result


def _order_codes(order: OutboundOrder, coords: dict[str, tuple[float, float]]) -> list[str]:
    codes: list[str] = []
    for line in order.lines:
        code = (line.location_code or "").strip()
        if code in coords:
            codes.append(code)
    return codes


def _code_to_idx(codes_map: dict[str, int], code: str) -> int:
    return codes_map.get(code, -1)


def _route_distance(seq: list[str], coord_list: list[tuple[float, float]], codes_map: dict[str, int]) -> float:
    """曼哈顿路径长度（仓库巷道式行走口径）；入库口为索引 0。"""
    if not seq:
        return 0.0
    idxs = [_code_to_idx(codes_map, code) for code in seq]
    idxs = [i for i in idxs if i >= 0]
    if not idxs:
        return 0.0
    points = [(0.0, 0.0)] + [coord_list[i] for i in idxs]
    total = 0.0
    for a, b in zip(points, points[1:]):
        total += abs(a[0] - b[0]) + abs(a[1] - b[1])
    return total


def _batch_distance(batch: list[list[str]], coord_list: list[tuple[float, float]], codes_map: dict[str, int]) -> float:
    """一个批次内把所有订单的拣货点串起来的距离（DGA 贪心：最近邻串联）。"""
    all_codes: list[str] = [code for order in batch for code in order]
    if not all_codes:
        return 0.0
    remaining = list(all_codes)
    route: list[str] = []
    cur = (0.0, 0.0)
    while remaining:
        nearest = min(
            remaining,
            key=lambda code: (
                abs(coord_list[codes_map[code]][0] - cur[0])
                + abs(coord_list[codes_map[code]][1] - cur[1])
            ),
        )
        route.append(nearest)
        cur = coord_list[codes_map[nearest]]
        remaining.remove(nearest)
    return _route_distance(route, coord_list, codes_map)


def _joint_cost(
    batches: list[list[list[str]]],
    coord_list: list[tuple[float, float]],
    codes_map: dict[str, int],
    switch_cost: float,
) -> float:
    """联合成本 = 各批拣货距离之和 + 批次切换成本*(批次数-1)。"""
    distance = sum(_batch_distance(batch, coord_list, codes_map) for batch in batches)
    return distance + switch_cost * max(0, len(batches) - 1)


def solve_jobasrp(
    *,
    orders: list[OutboundOrder],
    locations: list[Location],
    max_batch_size: int = 4,
    switch_cost: float = 2.0,
    improve_iterations: int = 40,
) -> dict[str, Any]:
    """JOBASRP 联合优化：分批 + 排序 + 路径，局部交换改进。"""
    coords = _coords(locations)
    # 建索引：0 号留作入库口，真实库位从 1 开始
    codes_map: dict[str, int] = {}
    coord_list: list[tuple[float, float]] = [(0.0, 0.0)]
    for code, point in coords.items():
        if code not in codes_map:
            codes_map[code] = len(coord_list)
            coord_list.append(point)

    valid_orders: list[tuple[str, list[str]]] = []
    for order in orders:
        codes = _order_codes(order, coords)
        if codes:
            valid_orders.append((order.order_no, codes))
    if not valid_orders:
        return {
            "ok": False,
            "error": "真实出库单无可映射库位坐标，JOBASRP 无输入；不返回伪优化结果",
            "data_source": "simulation",
        }

    # 初始分批：按 DGA 思路，拣货点相近的订单优先合批（最近邻聚类 + 容量约束）
    remaining = list(range(len(valid_orders)))
    batches: list[list[int]] = []
    while remaining:
        seed = remaining.pop(0)
        group = [seed]
        while len(group) < max_batch_size and remaining:
            # 找与当前批已有拣货点平均距离最近的订单
            def proximity(candidate: int) -> float:
                cand_codes = valid_orders[candidate][1]
                best = float("inf")
                for member in group:
                    for c1 in valid_orders[member][1]:
                        for c2 in cand_codes:
                            p1, p2 = coord_list[codes_map[c1]], coord_list[codes_map[c2]]
                            best = min(best, abs(p1[0] - p2[0]) + abs(p1[1] - p2[1]))
                return best

            nearest = min(remaining, key=proximity)
            group.append(nearest)
            remaining.remove(nearest)
        batches.append(group)

    def batches_to_payload(grouping: list[list[int]]) -> list[list[list[str]]]:
        return [[valid_orders[i][1] for i in group] for group in grouping]

    cost = _joint_cost(batches_to_payload(batches), coord_list, codes_map, switch_cost)

    # 局部交换改进：跨批交换订单，接受成本下降的邻居（迭代局部搜索简化版）
    accepted = 0
    for _ in range(improve_iterations):
        if len(batches) < 2:
            break
        # 确定性遍历所有批对（不引入随机源，结果可复现）
        idx_pairs = [(i, j) for i in range(len(batches)) for j in range(i + 1, len(batches))]
        if not idx_pairs:
            break
        improved = False
        for i, j in idx_pairs:
            for a in range(len(batches[i])):
                for b in range(len(batches[j])):
                    trial = [list(g) for g in batches]
                    trial[i][a], trial[j][b] = trial[j][b], trial[i][a]
                    trial_cost = _joint_cost(batches_to_payload(trial), coord_list, codes_map, switch_cost)
                    if trial_cost + 1e-9 < cost:
                        batches = trial
                        cost = trial_cost
                        accepted += 1
                        improved = True
                        break
                if improved:
                    break
            if improved:
                break
        if not improved:
            break

    # 输出方案
    plan: list[dict[str, Any]] = []
    for group in batches:
        orders_in_batch = [valid_orders[i][0] for i in group]
        codes_in_batch = [code for i in group for code in valid_orders[i][1]]
        distance = _batch_distance([valid_orders[i][1] for i in group], coord_list, codes_map)
        plan.append(
            {
                "order_numbers": orders_in_batch,
                "pick_codes": codes_in_batch,
                "batch_distance_grids": round(distance, 2),
                "order_count": len(orders_in_batch),
            }
        )

    baseline = _joint_cost(
        [[valid_orders[i][1]] for i in range(len(valid_orders))],
        coord_list,
        codes_map,
        switch_cost,
    )
    saving = (baseline - cost) / baseline * 100 if baseline > 0 else 0.0
    return {
        "ok": True,
        "data_source": "simulation",
        "assumptions": [
            "每件订单取其真实拣货库位坐标(row_no,col_no)，入库口为原点(0,0)",
            "距离用曼哈顿口径（巷道式行走），格距未标定时为相对格数",
            "批次切换成本为可调假设参数，不是真实换线耗时",
            "局部交换为迭代局部搜索简化版，非精确最优解",
        ],
        "model": "JOBASRP 启发式（DGA 贪心分批 + 跨批交换改进）",
        "order_count": len(valid_orders),
        "batch_count": len(batches),
        "max_batch_size": max_batch_size,
        "switch_cost": switch_cost,
        "joint_cost": round(cost, 2),
        "baseline_cost_each_order_alone": round(baseline, 2),
        "improvement_pct": round(saving, 2),
        "accepted_swaps": accepted,
        "plan": plan,
    }
