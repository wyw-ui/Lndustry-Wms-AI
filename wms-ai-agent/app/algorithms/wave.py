"""波次组合建议（纯函数）。

策略菜单：
- AUTO / SKU / CATEGORY / PRIORITY：软打分贪心（原有）
- SAVINGS：Clarke-Wright 合并节省距离，按 savings 降序合批
- SEED：选库位数最多的种子，围绕种子相似度成批 + SHIFT 局部搜索

硬约束（第一级评审修复）：
- 同仓强约束
- 单波件数 / 体积 / 重量上限：候选超限直接跳过，不进入软打分
- 数据缺失时只做能做的校验，并标注 capacity_status=partial_data / no_data
- 单订单自身超限则保留该单并给 warning（不丢单），由人工拆分
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from itertools import combinations
from typing import Any

from ..domain.models import OutboundOrder, WaveSuggestion

LocationCoords = dict[str, tuple[float, float]]
# qty, volume_cm3, weight_kg, has_volume_data, has_weight_data
Metrics = tuple[Decimal, Decimal, Decimal, bool, bool]

DEFAULT_CAPACITY: dict[str, Any] = {
    "max_orders": 5,
    "max_quantity": Decimal("50"),
    "max_volume_cm3": Decimal("2000000"),
    "max_weight_kg": Decimal("500"),
}


def _dec(value: Any) -> Decimal:
    return Decimal(str(value)) if value is not None else Decimal("0")


def _normalize_capacity(capacity: dict[str, Any] | None) -> dict[str, Any]:
    merged = dict(DEFAULT_CAPACITY)
    for key, value in (capacity or {}).items():
        if key in merged:
            merged[key] = _dec(value) if key != "max_orders" else max(1, min(int(value), 50))
    return merged


def _skus(order: OutboundOrder) -> set[int]:
    return {line.sku_id for line in order.lines if line.sku_id}


def _categories(order: OutboundOrder) -> set[int]:
    return {
        line.category_id
        for line in order.lines
        if line.category_id is not None
    }


def _jaccard(left: set[int], right: set[int]) -> float:
    if not left and not right:
        return 0.0
    return len(left & right) / len(left | right)


def _priority_key(order: OutboundOrder) -> tuple[int, datetime]:
    return (
        order.priority if order.priority is not None else 99,
        order.plan_time or datetime.max,
    )


def _priority_label(priority: int | None) -> str:
    return {1: "高", 2: "中", 3: "低"}.get(priority or 0, f"P{priority}")


def _valid_location_codes(order: OutboundOrder) -> list[str]:
    return [
        line.location_code
        for line in order.lines
        if line.location_code and line.location_code not in {"0", ""}
    ]


def _distance(code: str, coords: LocationCoords, anchor: tuple[float, float]) -> float | None:
    point = coords.get(code)
    if point is None:
        return None
    return ((point[0] - anchor[0]) ** 2 + (point[1] - anchor[1]) ** 2) ** 0.5


def _metrics(order: OutboundOrder) -> Metrics:
    """聚合订单件数/体积/重量，并标记数据是否可用。"""
    qty = sum((line.quantity for line in order.lines), Decimal("0"))
    volume = sum((line.volume_cm3 for line in order.lines), Decimal("0"))
    weight = sum((line.weight_kg for line in order.lines), Decimal("0"))
    has_volume = any(line.volume_cm3 > 0 for line in order.lines)
    has_weight = any(line.weight_kg > 0 for line in order.lines)
    return qty, volume, weight, has_volume, has_weight


def _capacity_ok(
    cluster_metrics: list[Metrics],
    candidate: Metrics,
    cap: dict[str, Any],
    check_volume: bool,
    check_weight: bool,
) -> tuple[bool, str | None]:
    """硬约束检查：任一上限超限直接拒绝，不参与软打分。"""
    cur_qty = sum((m[0] for m in cluster_metrics), Decimal("0"))
    cur_vol = sum((m[1] for m in cluster_metrics), Decimal("0"))
    cur_wt = sum((m[2] for m in cluster_metrics), Decimal("0"))
    if cur_qty + candidate[0] > cap["max_quantity"]:
        return False, "超单波件数上限"
    if check_volume and cur_vol + candidate[1] > cap["max_volume_cm3"]:
        return False, "超单波体积上限"
    if check_weight and cur_wt + candidate[2] > cap["max_weight_kg"]:
        return False, "超单波重量上限"
    return True, None


def _hard_metrics(orders: list[OutboundOrder]) -> tuple[bool, bool, list[str]]:
    """判断本批订单是否有体积/重量数据，并生成数据质量 warning。"""
    has_volume = any(_metrics(o)[3] for o in orders)
    has_weight = any(_metrics(o)[4] for o in orders)
    warnings: list[str] = []
    if not has_volume:
        warnings.append("容量数据缺失：SKU 长宽高未维护，未做体积硬校验")
    if not has_weight:
        warnings.append("容量数据缺失：SKU 重量未维护，未做重量硬校验")
    return has_volume, has_weight, warnings


def _similarity(seed: OutboundOrder, candidate: OutboundOrder, strategy: str) -> float:
    overlap = _jaccard(_skus(seed), _skus(candidate))
    categories = _jaccard(_categories(seed), _categories(candidate))
    priority_bonus = 0.2 if seed.priority == candidate.priority else 0.0
    if strategy == "SKU":
        return overlap
    if strategy == "CATEGORY":
        return categories
    if strategy == "PRIORITY":
        return priority_bonus
    return 0.5 * overlap + 0.3 * categories + priority_bonus


def _greedy_batches(
    orders: list[OutboundOrder],
    cap: dict[str, Any],
    strategy: str,
    check_volume: bool,
    check_weight: bool,
    skipped_out: list[dict[str, Any]] | None,
) -> list[list[OutboundOrder]]:
    """软打分贪心 + 容量硬约束。"""
    remaining = sorted(orders, key=_priority_key)
    batches: list[list[OutboundOrder]] = []
    while remaining:
        seed = remaining.pop(0)
        cluster = [seed]
        cluster_metrics = [_metrics(seed)]
        # 单订单自身超限不丢单，记录 warning 由人工拆分
        seed_metrics = cluster_metrics[0]
        if seed_metrics[0] > cap["max_quantity"] or (
            check_volume and seed_metrics[1] > cap["max_volume_cm3"]
        ) or (check_weight and seed_metrics[2] > cap["max_weight_kg"]):
            if skipped_out is not None:
                skipped_out.append({"order_no": seed.order_no, "reason": "单订单自身超容量上限"})
        while len(cluster) < cap["max_orders"] and remaining:
            scored: list[tuple[float, int, OutboundOrder]] = []
            for index, candidate in enumerate(remaining):
                ok, reason = _capacity_ok(
                    cluster_metrics, _metrics(candidate), cap, check_volume, check_weight
                )
                if not ok:
                    if skipped_out is not None:
                        skipped_out.append(
                            {"order_no": candidate.order_no, "reason": reason or "超容量上限"}
                        )
                    continue
                scored.append((_similarity(seed, candidate, strategy), index, candidate))
            if not scored:
                break
            scored.sort(key=lambda item: (-item[0], _priority_key(item[2]), item[1]))
            _, chosen_index, chosen = scored[0]
            cluster.append(chosen)
            cluster_metrics.append(_metrics(chosen))
            remaining.pop(chosen_index)
        batches.append(cluster)
    return batches


def _global_anchor(coords: LocationCoords) -> tuple[float, float]:
    if not coords:
        return (0.0, 0.0)
    return (
        min(p[0] for p in coords.values()),
        min(p[1] for p in coords.values()),
    )


def _order_anchor_distance(order: OutboundOrder, coords: LocationCoords) -> float:
    """订单库位到全局锚点的最小距离，Savings 的距离口径。"""
    if not coords:
        return 0.0
    anchor = _global_anchor(coords)
    distances = [
        d
        for code in _valid_location_codes(order)
        if (d := _distance(code, coords, anchor)) is not None
    ]
    return min(distances, default=1e9)


def _savings_batches(
    orders: list[OutboundOrder],
    coords: LocationCoords,
    cap: dict[str, Any],
    check_volume: bool,
    check_weight: bool,
    skipped_out: list[dict[str, Any]] | None,
) -> list[list[OutboundOrder]]:
    """Clarke-Wright Savings：s(q,r) = d(q) + d(r) - d(q∪r)，按节省降序合并。"""
    remaining = sorted(orders, key=_priority_key)
    d = {o.order_no: _order_anchor_distance(o, coords) for o in remaining}
    anchor = _global_anchor(coords)
    pairs: list[tuple[float, int, int]] = []
    for i, j in combinations(range(len(remaining)), 2):
        left, right = remaining[i], remaining[j]
        merged_codes = _valid_location_codes(left) + _valid_location_codes(right)
        union = min(
            (
                dd
                for code in merged_codes
                if (dd := _distance(code, coords, anchor)) is not None
            ),
            default=d[left.order_no] + d[right.order_no] if not coords else 1e9,
        )
        saving = d[left.order_no] + d[right.order_no] - union
        pairs.append((saving, i, j))
    pairs.sort(key=lambda item: (-item[0], item[1], item[2]))

    parent = list(range(len(remaining)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def group_metrics(root: int) -> list[Metrics]:
        return [_metrics(remaining[k]) for k in range(len(remaining)) if find(k) == root]

    for _saving, i, j in pairs:
        ri, rj = find(i), find(j)
        if ri == rj:
            continue
        left_members = [k for k in range(len(remaining)) if find(k) == ri]
        right_members = [k for k in range(len(remaining)) if find(k) == rj]
        if len(left_members) + len(right_members) > cap["max_orders"]:
            continue
        left_metrics = [_metrics(remaining[k]) for k in left_members]
        right_metrics = [_metrics(remaining[k]) for k in right_members]
        ok, reason = True, None
        for m in right_metrics:
            ok, reason = _capacity_ok(left_metrics, m, cap, check_volume, check_weight)
            if not ok:
                break
            left_metrics.append(m)
        if not ok:
            if skipped_out is not None:
                skipped_out.append(
                    {"order_no": remaining[j].order_no, "reason": reason or "超容量上限"}
                )
            continue
        parent[rj] = ri

    groups: dict[int, list[int]] = defaultdict(list)
    for index in range(len(remaining)):
        groups[find(index)].append(index)
    return [[remaining[i] for i in sorted(indices)] for indices in groups.values()]


def _seed_batches(
    orders: list[OutboundOrder],
    cap: dict[str, Any],
    check_volume: bool,
    check_weight: bool,
    local_search_iterations: int,
    skipped_out: list[dict[str, Any]] | None,
) -> list[list[OutboundOrder]]:
    """种子 + SHIFT 局部搜索：先按库位数选种子，再相似度成批，最后尝试交换改进。"""
    remaining = sorted(
        orders,
        key=lambda o: (-len(_valid_location_codes(o)), -_metrics(o)[0], _priority_key(o)),
    )
    batches: list[list[OutboundOrder]] = []
    while remaining:
        seed = remaining.pop(0)
        cluster = [seed]
        metrics = [_metrics(seed)]
        while len(cluster) < cap["max_orders"] and remaining:
            scored = [
                (_similarity(seed, candidate, "AUTO"), index, candidate)
                for index, candidate in enumerate(remaining)
                if _capacity_ok(metrics, _metrics(candidate), cap, check_volume, check_weight)[0]
            ]
            if not scored:
                break
            scored.sort(key=lambda item: (-item[0], _priority_key(item[2]), item[1]))
            chosen = scored[0][2]
            cluster.append(chosen)
            metrics.append(_metrics(chosen))
            remaining.remove(chosen)

        # SHIFT 局部搜索：用 remaining 中兼容订单替换 cluster 中贡献最低者
        for _ in range(max(0, min(local_search_iterations, 100))):
            if not remaining:
                break
            improved = False
            for out_idx in range(1, len(cluster)):
                outgoing = cluster[out_idx]
                trial_metrics = metrics[:out_idx] + metrics[out_idx + 1 :]
                best_gain = 0.0
                best_idx = -1
                for in_idx, incoming in enumerate(remaining):
                    ok, _ = _capacity_ok(
                        trial_metrics, _metrics(incoming), cap, check_volume, check_weight
                    )
                    if not ok:
                        continue
                    gain = _similarity(seed, incoming, "AUTO") - _similarity(
                        seed, outgoing, "AUTO"
                    )
                    if gain > best_gain:
                        best_gain, best_idx = gain, in_idx
                if best_idx >= 0:
                    metrics = trial_metrics + [_metrics(remaining[best_idx])]
                    cluster[out_idx] = remaining.pop(best_idx)
                    improved = True
                    break
            if not improved:
                break
        batches.append(cluster)
    return batches


def _finalize_wave(
    cluster: list[OutboundOrder],
    wave_index: int,
    warehouse_code: str,
    coords: LocationCoords,
    basis: list[str],
    warnings: list[str],
    capacity_status: str,
) -> WaveSuggestion:
    """把一批订单统一封装为 WaveSuggestion（所有策略共用）。"""
    all_codes = [code for order in cluster for code in _valid_location_codes(order)]
    known = [code for code in all_codes if code in coords]
    location_status = "location_unavailable"
    ordered = sorted(cluster, key=_priority_key)
    if len(known) >= 2:
        anchor = (
            min(coords[code][0] for code in known),
            min(coords[code][1] for code in known),
        )
        ordered.sort(
            key=lambda order: min(
                (
                    distance
                    for code in _valid_location_codes(order)
                    if (distance := _distance(code, coords, anchor)) is not None
                ),
                default=1e9,
            )
        )
        basis.append("LOCATION_NEAREST")
        location_status = "available"
    else:
        warnings.append(
            "location_unavailable: 拣货库位缺失或坐标不可用，已按优先级/计划时间降级排序"
        )

    pair_scores = [
        _jaccard(_skus(left), _skus(right))
        for index, left in enumerate(cluster)
        for right in cluster[index + 1 :]
    ]
    if any(score > 0 for score in pair_scores):
        basis.insert(0, "SKU_JACCARD")
    category_scores = [
        _jaccard(_categories(left), _categories(right))
        for index, left in enumerate(cluster)
        for right in cluster[index + 1 :]
    ]
    if any(score > 0 for score in category_scores):
        basis.insert(0, "CATEGORY_MERGE")

    priority_distribution: dict[str, int] = {}
    for order in cluster:
        label = _priority_label(order.priority)
        priority_distribution[label] = priority_distribution.get(label, 0) + 1

    metrics = [_metrics(order) for order in cluster]
    return WaveSuggestion(
        wave_index=wave_index,
        warehouse_code=warehouse_code,
        order_numbers=[order.order_no for order in ordered],
        sku_count=len(_skus_from(cluster)),
        total_quantity=sum((m[0] for m in metrics), Decimal("0")),
        total_volume_cm3=sum((m[1] for m in metrics), Decimal("0")),
        total_weight_kg=sum((m[2] for m in metrics), Decimal("0")),
        clustering_basis=basis,
        priority_distribution=priority_distribution,
        location_status=location_status,
        capacity_status=capacity_status,
        warnings=warnings,
        requires_confirmation=True,
    )


def suggest_waves(
    orders: list[OutboundOrder],
    location_coords: LocationCoords | None = None,
    max_orders_per_wave: int = 5,
    strategy: str = "AUTO",
    capacity: dict[str, Any] | None = None,
    local_search_iterations: int = 0,
    skipped_out: list[dict[str, Any]] | None = None,
) -> list[WaveSuggestion]:
    """把待成波订单分成建议波次；纯计算，不修改输入。

    Args:
        strategy: AUTO/SKU/CATEGORY/PRIORITY/SAVINGS/SEED
        capacity: 容量硬约束，键同 config/algorithm_params.yaml 的 wave 段
        skipped_out: 可选输出参数，收集因容量被跳过的订单及原因
    """
    coords = location_coords or {}
    cap = _normalize_capacity(capacity)
    if max_orders_per_wave:
        cap["max_orders"] = max(1, min(int(max_orders_per_wave), 50))
    grouped: dict[str, list[OutboundOrder]] = {}
    for order in orders:
        grouped.setdefault(order.warehouse_code or "UNKNOWN", []).append(order)

    suggestions: list[WaveSuggestion] = []
    valid_strategies = {"AUTO", "SKU", "CATEGORY", "PRIORITY", "SAVINGS", "SEED"}
    raw_strategy = str(strategy or "AUTO").upper()
    normalized_strategy = raw_strategy if raw_strategy in valid_strategies else "AUTO"

    for warehouse_code in sorted(grouped):
        warehouse_orders = grouped[warehouse_code]
        has_volume, has_weight, data_warnings = _hard_metrics(warehouse_orders)
        capacity_status = (
            "available" if has_volume and has_weight
            else ("partial_data" if has_volume or has_weight else "no_data")
        )

        if normalized_strategy == "SAVINGS":
            batches = _savings_batches(
                warehouse_orders, coords, cap, has_volume, has_weight, skipped_out
            )
        elif normalized_strategy == "SEED":
            batches = _seed_batches(
                warehouse_orders,
                cap,
                has_volume,
                has_weight,
                local_search_iterations,
                skipped_out,
            )
        else:
            batches = _greedy_batches(
                warehouse_orders, cap, normalized_strategy, has_volume, has_weight, skipped_out
            )

        for wave_index, cluster in enumerate(batches, start=1):
            basis = ["PRIORITY_AND_PLAN_TIME"]
            if normalized_strategy == "SAVINGS":
                basis.insert(0, "CLARKE_WRIGHT_SAVINGS")
            elif normalized_strategy == "SEED":
                basis.insert(0, "SEED_AND_SHIFT_LOCAL_SEARCH")
            elif normalized_strategy != "AUTO":
                basis.insert(0, normalized_strategy)
            warnings = list(data_warnings)
            suggestions.append(
                _finalize_wave(
                    cluster, wave_index, warehouse_code, coords, basis, warnings, capacity_status
                )
            )

    if raw_strategy not in valid_strategies:
        for suggestion in suggestions:
            suggestion.warnings.append(f"未知策略 {strategy}，已按 AUTO 处理")
    return suggestions


def _skus_from(orders: list[OutboundOrder]) -> set[int]:
    result: set[int] = set()
    for order in orders:
        result.update(_skus(order))
    return result
