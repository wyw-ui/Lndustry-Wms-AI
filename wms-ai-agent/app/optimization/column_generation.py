"""有界列生成可行列池增强（第95轮，纯标准库，仅改进上界 UB）。

定位与纪律：
- 对应集合划分（Set Partitioning）主问题 + 定价子问题的 L1 机制原型，
  为数百单规模的波次组合提供比 BFD/局部搜索更好的可行上界；
- 定价用确定性对偶价格扰动生成高价值可行列，主问题用有界精确覆盖搜索
  （Algorithm X 风格）在列池内求最少列覆盖；
- **绝不抬升下界、绝不宣称最优**：下界仍由 wave_exact._lower_bounds 独立给出，
  是否 proven_optimal 只由外层 gap=0 与独立约束审计决定；
- 迭代轮数、列池规模、节点预算与 deadline 四重有界，超时或无改进即原样返回；
- 纯标准库、确定性、可复算，输出 decision_usable=false、release_allowed=false。
"""
from __future__ import annotations

import time
from decimal import Decimal
from typing import Any, Mapping, Sequence

from .wave_exact import _resource_ok

MAX_POOL_SIZE = 1200
MAX_PRICING_ROUNDS = 6
MAX_NODES = 6_000


def _resource_share(item: Mapping[str, Any], cap: Mapping[str, Decimal]) -> float:
    return max(
        float(item[field]) / float(cap[field])
        for field in ("quantity", "volume_cm3", "weight_kg")
        if cap[field] > 0
    )


def _pricing_column(
    items: list[dict[str, Any]],
    cap: Mapping[str, Decimal],
    dual: list[float],
) -> tuple[int, ...]:
    """确定性定价：在给定对偶价格下构造高 reduced-value 的可行波次列。"""
    order = sorted(
        range(len(items)),
        key=lambda i: (-dual[i], -_resource_share(items[i], cap), items[i]["order_no"]),
    )
    chosen: list[int] = []
    for i in order:
        candidate = chosen + [i]
        if len(candidate) > int(cap["orders"]):
            continue
        if _resource_ok(candidate, items, cap):
            chosen.append(i)
    return tuple(sorted(chosen))


def _restricted_master(
    columns: list[tuple[int, ...]],
    n: int,
    *,
    target: int,
    node_budget: int,
    deadline: float,
) -> tuple[list[tuple[int, ...]] | None, int]:
    """列池内精确覆盖最少列搜索；只找 <= target 列的覆盖，节点/时间双有界。"""
    by_item: list[list[int]] = [[] for _ in range(n)]
    for col_idx, col in enumerate(columns):
        for item_idx in col:
            by_item[item_idx].append(col_idx)

    order_masks = [0] * len(columns)
    for col_idx, col in enumerate(columns):
        mask = 0
        for item_idx in col:
            mask |= 1 << item_idx
        order_masks[col_idx] = mask
    full_mask = (1 << n) - 1
    nodes = 0

    def _dfs(covered: int, chosen: list[tuple[int, ...]]) -> bool:
        nonlocal nodes
        nodes += 1
        if nodes > node_budget or time.monotonic() > deadline:
            return False
        if covered == full_mask:
            return True
        if len(chosen) >= target:
            return False
        # 选取未覆盖订单中候选列最少者分支（确定性 tie-break），降低无效搜索。
        uncovered = [i for i in range(n) if not (covered >> i) & 1]
        pivot = min(uncovered, key=lambda i: (len(by_item[i]), i))
        candidates = sorted(
            by_item[pivot],
            key=lambda c: (-order_masks[c].bit_count(), c),
        )
        for col_idx in candidates:
            col = columns[col_idx]
            if order_masks[col_idx] & covered:
                continue
            chosen.append(col)
            if _dfs(covered | order_masks[col_idx], chosen):
                return True
            chosen.pop()
            if nodes > node_budget or time.monotonic() > deadline:
                return False
        return False

    chosen: list[tuple[int, ...]] = []
    found = _dfs(0, chosen)
    return (chosen if found else None), nodes


def enhance_upper_bound_by_column_generation(
    items: list[dict[str, Any]],
    cap: Mapping[str, Decimal],
    affinity: list[list[float]],
    *,
    lb: int,
    ub: int,
    seed: int = 42,
    deadline: float | None = None,
    max_pricing_rounds: int = MAX_PRICING_ROUNDS,
    max_pool_size: int = MAX_POOL_SIZE,
    node_budget: int = MAX_NODES,
    initial_columns: Sequence[Sequence[int]] | None = None,
) -> dict[str, Any]:
    """生成可行列并求解受限主问题；仅在覆盖数严格小于 ub 时返回改进解。"""
    started = time.monotonic()
    stop_at = deadline if deadline is not None else started + 2.0
    n = len(items)
    out: dict[str, Any] = {
        "status": "no_improvement",
        "coverage": None,
        "column_pool_size": 0,
        "pricing_rounds": 0,
        "nodes_explored": 0,
        "lower_bound_untouched": True,
        "optimality_claim": False,
        "decision_usable": False,
        "release_allowed": False,
    }
    if n == 0 or ub <= lb or time.monotonic() >= stop_at:
        return out

    pool: set[tuple[int, ...]] = {tuple([i]) for i in range(n)}
    # 第96轮：可选接入 LP 对偶定价生成的负 reduced-cost 列，仍做独立可行性校验。
    for raw in initial_columns or ():
        col = tuple(sorted(set(int(i) for i in raw)))
        if col and all(0 <= i < n for i in col) and _resource_ok(list(col), items, cap):
            pool.add(col)
    # 亲和度矩阵仅用于生成确定性对偶扰动，不参与可行性判定。
    neighbor_sum = [sum(affinity[i]) for i in range(n)]
    max_neighbor = max(neighbor_sum) if neighbor_sum else 1.0
    rounds = max(1, min(max_pricing_rounds, 6))
    for r in range(rounds):
        if time.monotonic() >= stop_at or len(pool) >= max_pool_size:
            break
        dual: list[float] = []
        for i in range(n):
            share = _resource_share(items[i], cap)
            aff = neighbor_sum[i] / max_neighbor if max_neighbor > 1e-9 else 0.0
            # 轮次间确定性切换权重，覆盖「重资源优先」「亲和优先」「混合」三类定价方向。
            if r == 0:
                weight = share
            elif r == 1:
                weight = (1.0 - aff) + 0.1 * share
            else:
                phase = (i * 37 + r * 17 + seed) % 11
                weight = share * (0.6 + 0.08 * phase) + (1.0 - aff) * (0.4 + 0.05 * ((phase + r) % 7))
            dual.append(max(1e-6, weight))
        col = _pricing_column(items, cap, dual)
        if len(col) > 1:
            pool.add(col)
        # 补充一条按 order_no 自然顺序的可行打包列，避免单一对偶方向陷入局部列池。
        if r == 0:
            natural = _pricing_column(items, cap, [1.0] * n)
            if len(natural) > 1:
                pool.add(natural)
        out["pricing_rounds"] = r + 1

    columns = sorted(pool, key=lambda c: (-len(c), c))
    columns = columns[:max_pool_size]
    # 逐目标波数从 lb 到 ub-1 搜索，首次找到即严格改进上界。
    nodes_total = 0
    target = max(1, lb)
    while target < ub and time.monotonic() < stop_at:
        coverage, nodes = _restricted_master(
            columns, n, target=target, node_budget=node_budget, deadline=stop_at
        )
        nodes_total += nodes
        if coverage is not None:
            out.update({
                "status": "improved_upper_bound",
                "coverage": [list(col) for col in coverage],
                "column_pool_size": len(columns),
                "nodes_explored": nodes_total,
            })
            return out
        if nodes > node_budget or time.monotonic() >= stop_at:
            out["status"] = "budget_exhausted"
            break
        target += 1
    out["column_pool_size"] = len(columns)
    out["nodes_explored"] = nodes_total
    return out
