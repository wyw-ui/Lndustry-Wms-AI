"""有界精确波次组合求解（第93/94轮）：可行解 + 可证明下界 + 最优性 gap + 约束违反审计。

问题：把订单分配到若干波次，满足每波订单数/件数/体积/重量硬容量，
最小化波次数，其次最小化波内不相似度（SKU Jaccard 距离 + 可选坐标距离）。

口径纪律：
- 下界 LB = max(资源下界, 大件计数下界, 多序冲突图贪心团下界)，
  每一项都是任意可行解的有效下界，取 max 仍为有效下界；
- 上界 UB = 实际可行解的波次数；gap = (UB - LB) / LB；只有 gap == 0 且可行解
  通过独立约束审计才宣称 proven_optimal，否则一律 bounded_suboptimal / budget_exhausted；
- 外部求解器（CP-SAT / HiGHS MILP / CBC）只作为可选白名单固定版本后端，
  系数经 Decimal 精确整数缩放，目标严格字典序（波次数为主），
  结果一律经独立约束违反审计复核，不得绕过契约与回归锁；
- 任何依赖缺失或版本不符显式降级到纯标准库分支定界，decision_usable 恒 False。
"""
from __future__ import annotations

import math
import time
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from typing import Any, Mapping, Sequence

from .solver_policy import probe_solver_backend

_CAPACITY_KEYS = (
    ("max_orders", "orders"),
    ("max_quantity", "quantity"),
    ("max_volume_cm3", "volume_cm3"),
    ("max_weight_kg", "weight_kg"),
)


def _dec(value: Any) -> Decimal:
    try:
        return Decimal(str(value))
    except Exception:  # noqa: BLE001 - 非法输入 fail-closed
        return Decimal("-1")


def _cap_items(capacity: Mapping[str, Any] | None) -> dict[str, Decimal] | None:
    if not isinstance(capacity, Mapping):
        return None
    result: dict[str, Decimal] = {}
    for key, field in _CAPACITY_KEYS:
        value = _dec(capacity.get(key))
        if value <= 0:
            return None
        result[field] = value
    return result


def _normalize_items(items: Sequence[Mapping[str, Any]], cap: Mapping[str, Decimal]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """过滤自身超容量订单并做严格数值校验；非法数值 fail-closed。"""
    clean: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for row in items:
        order_no = str(row.get("order_no") or "").strip()
        if not order_no:
            skipped.append({"order_no": "", "reason": "EMPTY_ORDER_NO"})
            continue
        entry: dict[str, Any] = {"order_no": order_no}
        # 订单数由分组长度派生，不是单条订单字段；只校验三条资源字段。
        for field in ("quantity", "volume_cm3", "weight_kg"):
            value = _dec(row.get(field))
            if value < 0 or not value.is_finite():
                skipped.append({"order_no": order_no, "reason": f"INVALID_{field.upper()}"})
                break
            entry[field] = value
        else:
            skus = row.get("skus") or ()
            entry["skus"] = frozenset(str(s) for s in skus if str(s))
            entry["coords"] = row.get("coords")
            over = [
                field for field in ("quantity", "volume_cm3", "weight_kg")
                if entry[field] > cap[field]
            ]
            if over:
                skipped.append({"order_no": order_no, "reason": "SELF_OVER_CAPACITY:" + ",".join(over)})
            else:
                clean.append(entry)
    return clean, skipped


def _affinity_matrix(items: list[dict[str, Any]]) -> list[list[float]]:
    n = len(items)
    matrix = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            a, b = items[i]["skus"], items[j]["skus"]
            union = a | b
            jaccard = (len(a & b) / len(union)) if union else 1.0
            coord_cost = 0.0
            ca, cb = items[i]["coords"], items[j]["coords"]
            if isinstance(ca, (tuple, list)) and isinstance(cb, (tuple, list)) and len(ca) >= 2 and len(cb) >= 2:
                try:
                    coord_cost = math.hypot(float(ca[0]) - float(cb[0]), float(ca[1]) - float(cb[1]))
                except (TypeError, ValueError):
                    coord_cost = 0.0
            cost = round((1.0 - jaccard) + coord_cost, 6)
            matrix[i][j] = matrix[j][i] = cost
    return matrix


def _group_cost(groups: Sequence[Sequence[int]], affinity: list[list[float]]) -> float:
    return round(
        sum(affinity[i][j] for group in groups
            for idx, i in enumerate(group) for j in group[idx + 1:]),
        6,
    )


def _resource_ok(ids: Sequence[int], items: list[dict[str, Any]], cap: Mapping[str, Decimal]) -> bool:
    totals = {field: Decimal("0") for field in ("quantity", "volume_cm3", "weight_kg")}
    for i in ids:
        for field in totals:
            totals[field] += items[i][field]
    return Decimal(len(ids)) <= cap["orders"] and all(
        totals[field] <= cap[field] for field in totals
    )


_RESOURCE_FIELDS = ("orders", "quantity", "volume_cm3", "weight_kg")


def _large_item_count_lb(
    items: list[dict[str, Any]], cap: Mapping[str, Decimal]
) -> dict[str, Any]:
    """大件计数下界：对资源 r 与 k>=2，单件 a_ir > C_r/k 的订单每波最多 k-1 件。

    若 k 件均超过 C_r/k，则其和必大于 C_r，故不可能同波；
    因此波次数 >= ceil(count/(k-1))。该界对多资源逐项取最大，恒为有效下界。
    注：加权资源比值的凸组合上界不超过单资源最大比值，故不采用冗余的加权资源下界。
    """
    best = 0
    witness: dict[str, Any] = {}
    for field in ("quantity", "volume_cm3", "weight_kg"):
        limit = cap[field]
        for k in (2, 3, 4, 5):
            threshold = limit / Decimal(k)
            count = sum(1 for item in items if item[field] > threshold)
            val = math.ceil(count / (k - 1))
            if val > best:
                best, witness = int(val), {"field": field, "k": k, "count": count}
    return {"lb_large_item": best, "large_item_witness": witness}


def _greedy_clique(conflict: list[list[bool]], order: Sequence[int]) -> int:
    best = 1
    for start in order:
        clique = [start]
        for candidate in order:
            if candidate == start:
                continue
            if all(conflict[candidate][member] for member in clique):
                clique.append(candidate)
        best = max(best, len(clique))
    return best


def _lower_bounds(items: list[dict[str, Any]], cap: Mapping[str, Decimal]) -> dict[str, Any]:
    """资源下界 + 大件计数下界 + 多序冲突图贪心团下界，均为有效下界。"""
    n = len(items)
    if n == 0:
        return {"lb_resource": 0, "lb_large_item": 0, "lb_clique": 0, "lower_bound": 0, "method": "empty"}
    resource_lb = max(
        math.ceil(sum((items[i][field] for i in range(n)), Decimal("0")) / cap[field])
        for field in ("quantity", "volume_cm3", "weight_kg")
    )
    resource_lb = max(resource_lb, math.ceil(n / float(cap["orders"])))
    large_item = _large_item_count_lb(items, cap)
    conflict = [[False] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            bad = any(items[i][field] + items[j][field] > cap[field]
                      for field in ("quantity", "volume_cm3", "weight_kg"))
            if bad:
                conflict[i][j] = conflict[j][i] = True
    degree = [sum(1 for j in range(n) if conflict[i][j]) for i in range(n)]
    orderings = (
        range(n),
        sorted(range(n), key=lambda i: (-degree[i], i)),
        sorted(range(n), key=lambda i: (
            -max(float(items[i][field]) / float(cap[field]) for field in ("quantity", "volume_cm3", "weight_kg")),
            i,
        )),
    )
    best_clique = max(_greedy_clique(conflict, order) for order in orderings)
    return {
        "lb_resource": int(resource_lb),
        "lb_large_item": int(large_item["lb_large_item"]),
        "large_item_witness": large_item["large_item_witness"],
        "lb_clique": int(best_clique),
        "lower_bound": int(max(resource_lb, large_item["lb_large_item"], best_clique)),
        "method": "max(ceil(sum_resource/cap_resource), ceil(large_item_count/(k-1)), multi_order_greedy_clique)",
    }


def _bfd(items: list[dict[str, Any]], cap: Mapping[str, Decimal], affinity: list[list[float]]) -> list[list[int]] | None:
    """Best-Fit Decreasing：按归一化资源降序，选可行且附加成本最小的已有波次。"""
    def _score(i: int) -> tuple[float, str]:
        return (
            -max(float(items[i][field]) / float(cap[field]) for field in ("quantity", "volume_cm3", "weight_kg")),
            items[i]["order_no"],
        )

    order = sorted(range(len(items)), key=_score)
    groups: list[list[int]] = []
    for i in order:
        best_idx: int | None = None
        best_key: tuple[float, int] | None = None
        for idx, group in enumerate(groups):
            if not _resource_ok([*group, i], items, cap):
                continue
            added = sum(affinity[i][j] for j in group)
            key = (added, len(group))
            if best_key is None or key < best_key:
                best_key, best_idx = key, idx
        if best_idx is None:
            groups.append([i])
        else:
            groups[best_idx].append(i)
    return groups


def _local_search(groups: list[list[int]], items: list[dict[str, Any]], cap: Mapping[str, Decimal], affinity: list[list[float]]) -> list[list[int]]:
    """在波次数不变前提下做 relocate/swap 降本，确定性顺序、有界轮数。"""
    current = [list(g) for g in groups]
    best_cost = _group_cost(current, affinity)
    for _ in range(30):
        improved = False
        for src in range(len(current)):
            for pos, item_i in enumerate(list(current[src])):
                if len(current[src]) <= 1:
                    continue
                trial = [list(g) for g in current]
                trial[src].pop(pos)
                for dst in range(len(trial)):
                    if dst == src or not _resource_ok([*trial[dst], item_i], items, cap):
                        continue
                    trial[dst].append(item_i)
                    cost = _group_cost(trial, affinity)
                    if cost < best_cost - 1e-9:
                        current, best_cost, improved = trial, cost, True
                        break
                if improved:
                    break
            if improved:
                break
        if not improved:
            break
    return current


def _branch_and_bound(
    items: list[dict[str, Any]],
    cap: Mapping[str, Decimal],
    affinity: list[list[float]],
    lb: int,
    ub: int,
    *,
    deadline: float,
    node_budget: int,
) -> tuple[list[list[int]], str, int]:
    """纯标准库有界分支定界：按 K 从 LB 递增尝试可行性，首解即最优。"""
    def _score(i: int) -> tuple[float, str]:
        return (
            -max(float(items[i][field]) / float(cap[field]) for field in ("quantity", "volume_cm3", "weight_kg")),
            items[i]["order_no"],
        )

    order = sorted(range(len(items)), key=_score)
    n = len(order)
    best: list[list[int]] | None = None
    status = "proven_optimal"
    nodes = 0

    for target in range(max(1, lb), ub):
        group_items: list[list[int]] = []
        group_totals: list[dict[str, Decimal]] = []

        def _dfs(
            pos: int,
            used_bins: int,
            group_items: list[list[int]] = group_items,
            group_totals: list[dict[str, Decimal]] = group_totals,
            target: int = target,
        ) -> bool:
            nonlocal nodes, best
            nodes += 1
            if nodes > node_budget or time.monotonic() > deadline:
                return False
            if pos == n:
                best = [list(g) for g in group_items]
                return True
            item_i = order[pos]
            for bin_idx in range(used_bins):
                totals = group_totals[bin_idx]
                if any(
                    totals[field] + items[item_i][field] > cap[field]
                    for field in ("quantity", "volume_cm3", "weight_kg")
                ):
                    continue
                group_items[bin_idx].append(item_i)
                for field in ("quantity", "volume_cm3", "weight_kg"):
                    totals[field] += items[item_i][field]
                if _dfs(pos + 1, used_bins):
                    return True
                group_items[bin_idx].pop()
                for field in ("quantity", "volume_cm3", "weight_kg"):
                    totals[field] -= items[item_i][field]
            if used_bins < target:
                group_items.append([item_i])
                group_totals.append({
                    "quantity": items[item_i]["quantity"],
                    "volume_cm3": items[item_i]["volume_cm3"],
                    "weight_kg": items[item_i]["weight_kg"],
                })
                if _dfs(pos + 1, used_bins + 1):
                    return True
                group_items.pop()
                group_totals.pop()
            return False

        if _dfs(0, 0):
            return best or [], "proven_optimal", nodes
        if nodes > node_budget or time.monotonic() > deadline:
            status = "budget_exhausted"
            break
    return best or [], status, nodes


def _audit_constraints(
    groups: Sequence[Sequence[int]], items: list[dict[str, Any]], cap: Mapping[str, Decimal]
) -> list[dict[str, Any]]:
    """独立约束审计：绝不信任外部求解器自报可行性。"""
    violations: list[dict[str, Any]] = []
    placed: set[int] = set()
    for wave_idx, group in enumerate(groups, start=1):
        for i in group:
            if i in placed:
                violations.append({"wave": wave_idx, "order_no": items[i]["order_no"], "type": "DUPLICATE_ASSIGNMENT"})
            placed.add(i)
        totals = {field: sum((items[i][field] for i in group), Decimal("0")) for field in ("quantity", "volume_cm3", "weight_kg")}
        totals["orders"] = Decimal(len(group))
        for field, total in totals.items():
            if total > cap[field]:
                violations.append({
                    "wave": wave_idx,
                    "type": "CAPACITY_EXCEEDED",
                    "field": field,
                    "actual": str(total),
                    "limit": str(cap[field]),
                })
    for i in range(len(items)):
        if i not in placed:
            violations.append({"order_no": items[i]["order_no"], "type": "UNASSIGNED_ORDER"})
    return violations


def _integer_coefficients(
    items: list[dict[str, Any]], cap: Mapping[str, Decimal]
) -> dict[str, Any] | None:
    """Decimal 资源精确整数化；超过 6 位小数时保守取整（容量向下、订单向上）。

    第97轮修正：orders 是订单计数而非缩放物理量，CP-SAT 约束 sum(x[i][k]) <= caps['orders'] * y[k]
    必须与 sum(x) 同量纲，故取 floor(cap['orders']) 且不乘 scale。
    对所有约束统一执行保守不变量校验：缩放容量 <= 真实容量 * scale，
    缩放条目 >= 真实条目 * scale；任一违背即整批拒绝，杜绝乐观舍入。
    """
    scaled_fields = ("quantity", "volume_cm3", "weight_kg")
    values = [cap[field] for field in _RESOURCE_FIELDS]
    values += [items[i][field] for i in range(len(items)) for field in scaled_fields]
    max_dp = max((0, *(-v.as_tuple().exponent for v in values if v.is_finite())))
    lossless = max_dp <= 6
    scale = 10 ** min(max_dp, 6)
    cap_round = ROUND_CEILING if lossless else ROUND_FLOOR
    item_round = ROUND_CEILING
    caps_int: dict[str, int] = {
        "orders": int(cap["orders"].to_integral_value(rounding=ROUND_FLOOR)),
        **{
            field: int((cap[field] * scale).to_integral_value(rounding=cap_round))
            for field in scaled_fields
        },
    }
    if any(v <= 0 for v in caps_int.values()):
        return None
    sizes = {
        i: {
            field: int((items[i][field] * scale).to_integral_value(rounding=item_round))
            for field in scaled_fields
        }
        for i in range(len(items))
    }
    if any(v < 0 for row in sizes.values() for v in row.values()):
        return None
    # 统一保守不变量：容量不放大、条目不缩小、订单计数不放大。
    if Decimal(caps_int["orders"]) > cap["orders"]:
        return None
    for field in scaled_fields:
        if Decimal(caps_int[field]) > cap[field] * scale:
            return None
    for i in range(len(items)):
        for field in scaled_fields:
            if Decimal(sizes[i][field]) < items[i][field] * scale:
                return None
    return {
        "scale": scale,
        "lossless": lossless,
        "caps": caps_int,
        "sizes": sizes,
        "rounding_policy": {
            "scaled_resource_fields": list(scaled_fields),
            "capacity_rounding": "ROUND_CEILING(lossless) / ROUND_FLOOR(conservative)",
            "item_rounding": "ROUND_CEILING(always)",
            "orders_constraint": "unscaled_floor(capacity_orders)",
            "conservative_invariant_checked": True,
        },
    }


def _solve_ortools_cp_sat_core(
    items: list[dict[str, Any]],
    cap: Mapping[str, Decimal],
    affinity: list[list[float]],
    *,
    K: int,
    seed: int,
    time_limit: float,
) -> dict[str, Any]:
    """白名单 CP-SAT 后端：精确整数系数 + 严格字典序目标（波次数绝对优先）。

    小规模使用精确二次波内不相似度；大规模退化为线性决胜项，
    并由外层确定性局部搜索在不增加波次数前提下优化亲和度。
    """
    from ortools.sat.python import cp_model

    coeffs = _integer_coefficients(items, cap)
    if coeffs is None:
        return {"waves": None, "status": "integer_scale_failed", "lossless": False,
                "objective_bound": None, "wave_lb_from_bound": None, "affinity_model": "none"}
    n = len(items)
    use_pairwise = n <= 40 and K <= 20
    model = cp_model.CpModel()
    x = [[model.NewBoolVar(f"x_{i}_{k}") for k in range(K)] for i in range(n)]
    y = [model.NewBoolVar(f"y_{k}") for k in range(K)]
    for i in range(n):
        model.AddExactlyOne(x[i])
    for k in range(K):
        for field in ("quantity", "volume_cm3", "weight_kg"):
            model.Add(sum(coeffs["sizes"][i][field] * x[i][k] for i in range(n)) <= coeffs["caps"][field])
        model.Add(sum(x[i][k] for i in range(n)) <= coeffs["caps"]["orders"] * y[k])
        for i in range(n):
            model.Add(x[i][k] <= y[k])
    secondary_terms: list[Any] = []
    if use_pairwise:
        pair_w = {(i, j): int(round(affinity[i][j] * 100)) for i in range(n) for j in range(i + 1, n)}
        max_secondary = sum(pair_w.values())
        for k in range(K):
            for (i, j), w in pair_w.items():
                if w <= 0:
                    continue
                both = model.NewBoolVar(f"both_{i}_{j}_{k}")
                model.Add(both >= x[i][k] + x[j][k] - 1)
                secondary_terms.append(w * both)
        affinity_model = "pairwise_exact_jaccard_and_coords"
    else:
        for i in range(n):
            c = ((i * 37) % 97) + 1
            for k in range(K):
                secondary_terms.append(c * x[i][k])
        affinity_model = "linear_deterministic_tiebreak_then_local_search"
    # M 严格大于任何可行解的次级目标上界，保证波次数绝对优先，杜绝以更多波次换取亲和度。
    M = max_secondary + 1
    model.Minimize(M * sum(y) + sum(secondary_terms))
    solver = cp_model.CpSolver()
    solver.parameters.random_seed = seed
    solver.parameters.num_search_workers = 1
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.log_search_progress = False
    status_code = solver.Solve(model)
    status = {
        cp_model.OPTIMAL: "proven_optimal",
        cp_model.FEASIBLE: "feasible_upper_bound",
        cp_model.INFEASIBLE: "infeasible",
        cp_model.UNKNOWN: "unknown",
    }.get(status_code, "unknown")
    objective_bound = solver.BestObjectiveBound()
    wave_lb = (int(math.floor(objective_bound / M)) if coeffs["lossless"] and objective_bound >= 0 else None)
    if status_code not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {"waves": None, "status": status, "lossless": coeffs["lossless"],
                "scale": coeffs["scale"], "objective_bound": objective_bound,
                "wave_lb_from_bound": wave_lb, "affinity_model": affinity_model}
    groups = [[i for i in range(n) if solver.Value(x[i][k])] for k in range(K)]
    groups = [g for g in groups if g]
    if sum(len(g) for g in groups) != n:
        return {"waves": None, "status": "incomplete_assignment", "lossless": coeffs["lossless"],
                "scale": coeffs["scale"], "objective_bound": objective_bound,
                "wave_lb_from_bound": wave_lb, "affinity_model": affinity_model}
    return {"waves": groups, "status": status, "lossless": coeffs["lossless"],
            "scale": coeffs["scale"], "objective_bound": objective_bound,
            "wave_lb_from_bound": wave_lb, "affinity_model": affinity_model}


def _solve_ortools_cp_sat(
    items: list[dict[str, Any]],
    cap: Mapping[str, Decimal],
    affinity: list[list[float]],
    *,
    K: int,
    seed: int,
    time_limit: float,
) -> list[list[int]] | None:
    """兼容包装：仅返回波次分组；证明信息由 _solve_ortools_cp_sat_core 提供。"""
    return _solve_ortools_cp_sat_core(items, cap, affinity, K=K, seed=seed, time_limit=time_limit)["waves"]


def solve_wave_assignment(
    items: Sequence[Mapping[str, Any]],
    capacity: Mapping[str, Any] | None,
    *,
    time_limit_seconds: float | None = None,
    seed: int | None = None,
    backend: str | None = None,
    evidence_layer: str = "L1",
    policy: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """返回可行波次分配、下界、最优性 gap、约束违反审计与求解器归因。"""
    started = time.monotonic()
    probe = probe_solver_backend(policy=policy, preferred=backend)
    chosen = probe["backend"]
    limit = probe["default_time_limit_seconds"] if time_limit_seconds is None else float(time_limit_seconds)
    limit = max(0.05, min(limit, probe["max_time_limit_seconds"]))
    use_seed = probe["seed"] if seed is None else int(seed)
    base = {
        "objective": "minimize_wave_count_then_affinity",
        "solver_backend": chosen,
        "solver_status": "not_attempted",
        "seed": use_seed,
        "time_limit_seconds": limit,
        "evidence_layer": evidence_layer,
        "replay_attribution": probe["replay_attribution"],
        "decision_usable": False,
        "requires_confirmation": True,
        "release_allowed": False,
        "optimality_claim": False,
        "constraint_violations": [],
    }
    cap = _cap_items(capacity)
    if cap is None:
        return {**base, "feasible": False, "status": "infeasible_input", "reason": "CAPACITY_UNCALIBRATED_OR_MISSING"}
    clean, skipped = _normalize_items(items, cap)
    if skipped:
        return {**base, "feasible": False, "status": "infeasible_input", "reason": "INVALID_OR_SELF_OVER_CAPACITY_ORDER", "skipped_orders": skipped}
    if not clean:
        return {**base, "feasible": True, "status": "proven_optimal", "wave_count": 0, "waves": [],
                "lower_bound": 0, "upper_bound": 0, "optimality_gap": 0.0, "optimality_claim": True,
                "skipped_orders": []}

    affinity = _affinity_matrix(clean)
    bounds = _lower_bounds(clean, cap)
    lb = int(bounds["lower_bound"])
    deadline = started + limit
    policy_cfg = (policy or {}).get("policy") or {}
    max_provable = max(1, int(policy_cfg.get("max_provable_orders", 400)))
    max_bnb = max(1, int(policy_cfg.get("stdlib_bnb_max_orders", 40)))

    bfd = _bfd(clean, cap, affinity)
    if bfd is None:
        return {**base, "feasible": False, "status": "infeasible_input", "reason": "NO_FEASIBLE_PACKING", "skipped_orders": skipped}
    best = _local_search(bfd, clean, cap, affinity)
    ub = len(best)
    lp_dual_report: dict[str, Any] | None = None
    lb_refined_by_lp_dual = False
    cg_report: dict[str, Any] | None = None
    solver_status = "lower_bound_matches_upper_bound" if lb == ub else "heuristic_upper_bound"
    if ub > lb:
        from .lp_dual_pricing import enhance_lower_bound_by_lp_dual_pricing

        # 第96轮：受限 LP + 精确 reduced-cost 定价；仅全局对偶可行时抬升下界。
        lp_dual_report = enhance_lower_bound_by_lp_dual_pricing(
            clean, cap, lb=lb, ub=ub,
            deadline=min(deadline, started + limit * 0.30),
            policy=policy,
        )
        if lp_dual_report["dual_feasible_proven"] and lp_dual_report["lower_bound_after"] > lb:
            lb = int(lp_dual_report["lower_bound_after"])
            lb_refined_by_lp_dual = True
            solver_status = "lp_dual_feasible_lower_bound_refined"
    if ub > lb:
        from .column_generation import enhance_upper_bound_by_column_generation

        cg_report = enhance_upper_bound_by_column_generation(
            clean, cap, affinity, lb=lb, ub=ub, seed=use_seed,
            deadline=min(deadline, started + limit * 0.45),
            initial_columns=(lp_dual_report or {}).get("generated_columns"),
        )
        cg_cover = cg_report.get("coverage")
        if cg_cover and len(cg_cover) < ub:
            best = cg_cover
            ub = len(best)
            solver_status = "column_generation_upper_bound_improved"
    bp_report: dict[str, Any] | None = None
    if ub > lb:
        from .branch_and_price import branch_and_price_upper_bound_probe

        # L1 基准必须确定性：仅用节点预算，不依赖墙钟负载；其余执行仍受时间上限约束。
        bp_report = branch_and_price_upper_bound_probe(
            clean, cap, affinity, lb=lb, ub=ub, seed=use_seed,
            deadline=None if evidence_layer == "L1" else min(deadline, started + limit * 0.55),
        )
        bp_cover = bp_report.get("coverage")
        if bp_cover and len(bp_cover) < ub:
            best = bp_cover
            ub = len(best)
            solver_status = "branch_and_price_upper_bound_improved"
    nodes = 0
    affinity_model = "stdlib_bfd_local_search"
    cp_sat_proof: dict[str, Any] | None = None

    if chosen == "ortools_cp_sat" and len(clean) <= max_provable:
        try:
            cp_sat_proof = _solve_ortools_cp_sat_core(
                clean, cap, affinity, K=ub, seed=use_seed,
                time_limit=min(limit, max(0.05, deadline - time.monotonic())),
            )
            waves_cp = cp_sat_proof.get("waves")
            if waves_cp and len(waves_cp) <= ub:
                best = waves_cp
                ub = len(best)
                solver_status = "cp_sat_" + str(cp_sat_proof.get("status"))
                affinity_model = str(cp_sat_proof.get("affinity_model"))
                if affinity_model != "pairwise_exact_jaccard_and_coords":
                    best = _local_search(best, clean, cap, affinity)
                    ub = len(best)
            else:
                solver_status = "cp_sat_degraded_to_stdlib"
                cp_sat_proof = None
                chosen = "stdlib_branch_and_bound"
        except Exception as exc:  # noqa: BLE001 - 外部求解器异常显式降级
            solver_status = f"cp_sat_error_degraded:{type(exc).__name__}"
            cp_sat_proof = None
            chosen = "stdlib_branch_and_bound"

    lb_refined_by_exhaustive_infeasibility = False
    if chosen == "stdlib_branch_and_bound" and len(clean) <= max_bnb and ub > lb:
        best_bb, bb_status, nodes = _branch_and_bound(
            clean, cap, affinity, lb, ub, deadline=deadline, node_budget=20_000
        )
        if best_bb and len(best_bb) <= ub:
            best = best_bb
            ub = len(best)
        solver_status = bb_status
        # 分支定界穷尽证明 [lb, ub-1] 全部不可行 ⇒ 有效下界提升至 ub，gap=0 可宣称最优。
        if bb_status == "proven_optimal":
            lb = ub
            lb_refined_by_exhaustive_infeasibility = True

    violations = _audit_constraints(best, clean, cap)
    cp_sat_proven_optimal = False
    if not violations and cp_sat_proof and cp_sat_proof.get("lossless"):
        bound_lb = cp_sat_proof.get("wave_lb_from_bound")
        if isinstance(bound_lb, int) and bound_lb > lb:
            lb = min(bound_lb, ub)
        if cp_sat_proof.get("status") == "proven_optimal":
            lb = ub
            cp_sat_proven_optimal = True
    gap = round((ub - lb) / lb, 6) if lb > 0 and ub >= lb else None
    optimal = bool(not violations and lb > 0 and ub == lb)
    status = "proven_optimal" if optimal else ("bounded_suboptimal" if not violations and gap is not None else "audit_failed")
    within_provable_tier = (
        (chosen == "ortools_cp_sat" and len(clean) <= max_provable)
        or (chosen == "stdlib_branch_and_bound" and len(clean) <= max_bnb)
    )
    # 只有实际产出最优性证明时才标 exact_provable：后端超时返回可行上界不得虚报可证明层级。
    scale_tier = (
        "exact_provable" if within_provable_tier and optimal
        else "bounded_suboptimal_within_provable_tier" if within_provable_tier
        else "bounded_large_scale_heuristic"
    )
    return {
        **base,
        "feasible": not violations,
        "status": status,
        "solver_backend": chosen,
        "solver_status": solver_status,
        "affinity_model": affinity_model,
        "scale_tier": scale_tier,
        "provable_order_limit": max_provable if chosen == "ortools_cp_sat" else max_bnb,
        "waves": [[clean[i]["order_no"] for i in group] for group in best],
        "wave_count": ub,
        "lower_bound": lb,
        "upper_bound": ub,
        "lower_bound_detail": {
            **bounds,
            "lb_refined_by_lp_dual": lb_refined_by_lp_dual,
            "lb_refined_by_exhaustive_infeasibility": lb_refined_by_exhaustive_infeasibility,
            "lb_refined_by_cp_sat_proof": cp_sat_proven_optimal,
            "final_lower_bound": lb,
        },
        "lp_dual_pricing": lp_dual_report,
        "optimality_gap": gap,
        "optimality_claim": optimal,
        "affinity_cost": _group_cost(best, affinity),
        "nodes_explored": nodes,
        "elapsed_seconds": round(max(0.0, time.monotonic() - started), 4),
        "constraint_violations": violations,
        "skipped_orders": skipped,
        "column_generation": (
            {k: v for k, v in cg_report.items() if k != "coverage"}
            if cg_report is not None else None
        ),
        "branch_and_price": (
            {k: v for k, v in bp_report.items() if k != "coverage"}
            if bp_report is not None else None
        ),
        "disclosure": (
            "L1 公开/合成基准口径：仅证明机制、约束满足与最优性 gap；"
            "有界解不等于现场最优，超过可证明规模时诚实报 bounded_suboptimal；"
            "依赖版本/参数已写入 replay_attribution，不改变 decision_usable=false、"
            "人工审批恒需确认与 G-1~G-5 现场签字门禁。"
        ),
    }
