"""节点级 LP 对偶定价 + 列生成深度耦合只读诊断原型（第98轮，L1 机制）。

回应「把 lp_dual_pricing 的定价循环嵌入 branch_and_price 分支树，在节点层面同时收紧
LB 与 UB」的范式方向，严格限定边界：
- 每个 Ryan-Foster 分支节点上，用白名单 SciPy 求受限主问题对偶 π，并用纯标准库
  精确多维背包定价（same_pairs 合并为原子单元）诊断节点松弛下界；
- 同一节点用逻辑 Benders 覆盖割 + 分支约束生成可行覆盖，作为节点级上界诊断；
- 受限 LP 的对偶来自超集松弛（仅合并 same_pairs，不把 diff_pairs/覆盖割计入定价），
  因此对偶可行是保守充分条件，绝不因分支对启发式截断而抬升全局下界；
- 仅 L1 只读诊断：不采纳节点 UB 到主求解器、不抬升全局 LB、不宣称最优、
  不点亮 decision_usable / release_allowed / upgrade_ready / evidence_chain_eligible；
- 现场解锁需白名单固定版本 SciPy/OR-Tools + ≥8 周客户真实数据 + G-4 签字。
"""
from __future__ import annotations

import math
import time
from decimal import Decimal
from typing import Any, Mapping, Sequence

from .branch_and_price import (
    _pack_with_constraints,
    _ryan_foster_candidate_pool,
    derive_benders_cover_cuts,
)
from .lp_dual_pricing import (
    DUAL_TOL,
    PRICING_PRUNE_TOL,
    _negative_rc_candidates,
    _restricted_lp,
)
from .solver_policy import probe_optional_dependency
from .wave_exact import _audit_constraints, _resource_ok

MAX_NODES = 8
MAX_BRANCH_PAIRS = 3
MAX_PRICING_ROUNDS = 4
MAX_PRICING_NODES = 4_000


def _node_units(
    items: Sequence[Mapping[str, Any]],
    same_pairs: Sequence[tuple[int, int]],
) -> list[dict[str, Any]]:
    """并查集合并 same_pairs 为原子单元；聚合资源需求供节点级精确定价。"""
    n = len(items)
    parent = list(range(n))

    def _find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, j in same_pairs:
        ri, rj = _find(i), _find(j)
        if ri != rj:
            parent[ri] = rj
    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(_find(i), []).append(i)
    out: list[dict[str, Any]] = []
    for members in sorted(groups.values(), key=lambda g: sorted(g)):
        out.append({
            "members": members,
            "order_no": items[members[0]]["order_no"],
            "quantity": sum(int(items[i]["quantity"]) for i in members),
            "volume_cm3": sum(int(items[i]["volume_cm3"]) for i in members),
            "weight_kg": sum(int(items[i]["weight_kg"]) for i in members),
            "orders": len(members),
        })
    return out


def _node_weights(unit: Mapping[str, Any], cap: Mapping[str, Decimal]) -> list[float]:
    """单元级四维资源占比（含 orders 数量维），与 _exact_pricing 容量口径一致。"""
    return [
        float(unit["orders"]) / float(cap["orders"]),
        float(unit["quantity"]) / float(cap["quantity"]),
        float(unit["volume_cm3"]) / float(cap["volume_cm3"]),
        float(unit["weight_kg"]) / float(cap["weight_kg"]),
    ]


def _exact_pricing_with_conflicts(
    dual: Sequence[float],
    weights: Sequence[Sequence[float]],
    conflicts: Mapping[int, set[int]],
    *,
    node_budget: int,
    deadline: float,
) -> dict[str, Any]:
    """精确求解资源约束 + 异波冲突图下 max_{可行列} Σπ_i。

    分数松弛上界忽略冲突图只会放大 UB，因此剪枝保守合法；预算耗尽即 pricing_exact=False。
    """
    dims = len(weights[0]) if weights else 0
    pos = [i for i, v in enumerate(dual) if v > 1e-12]
    pos.sort(key=lambda i: (-dual[i] / max(weights[i]), -dual[i], i))
    pos_index = {idx: k for k, idx in enumerate(pos)}
    ratio_order = [
        sorted(pos, key=lambda i: -dual[i] / max(weights[i][r], 1e-12))
        for r in range(dims)
    ]
    best_value = 0.0
    best_cols: list[int] = []
    chosen: list[int] = []
    nodes = 0
    exact = True

    def _fractional_ub(start: int, left: Sequence[float]) -> float:
        bounds = []
        for r in range(dims):
            rem = left[r]
            if rem <= 1e-12:
                bounds.append(0.0)
                continue
            ub = 0.0
            for i in ratio_order[r]:
                if pos_index[i] < start:
                    continue
                w = weights[i][r]
                if w <= 1e-12:
                    ub += dual[i]
                    continue
                take = min(1.0, rem / w)
                ub += dual[i] * take
                rem -= take * w
                if rem <= 1e-12:
                    break
            bounds.append(ub)
        return min(bounds) if bounds else 0.0

    def _dfs(start: int, current: float, left: list[float], forbidden: set[int]) -> None:
        nonlocal best_value, best_cols, nodes, exact
        if not exact:
            return
        nodes += 1
        if nodes > node_budget or time.monotonic() > deadline:
            exact = False
            return
        if current + _fractional_ub(start, left) <= best_value + PRICING_PRUNE_TOL:
            return
        if start >= len(pos):
            if current > best_value:
                best_value = current
                best_cols = list(chosen)
            return
        i = pos[start]
        if i not in forbidden and all(weights[i][r] <= left[r] + 1e-12 for r in range(dims)):
            chosen.append(i)
            _dfs(
                start + 1, current + dual[i],
                [left[r] - weights[i][r] for r in range(dims)],
                forbidden | conflicts.get(i, set()),
            )
            chosen.pop()
            if not exact:
                return
        _dfs(start + 1, current, left, forbidden)

    _dfs(0, 0.0, [1.0] * dims, set())
    return {
        "max_value": best_value,
        "column": tuple(sorted(best_cols)),
        "nodes_explored": nodes,
        "pricing_exact": exact,
    }


def _node_column_ok(
    column: Sequence[int],
    units: Sequence[Mapping[str, Any]],
    cap: Mapping[str, Decimal],
    diff_pairs: Sequence[tuple[int, int]],
    cover_sets: Sequence[set[int]],
) -> bool:
    """节点列必须同时满足容量、异波约束与逻辑 Benders 覆盖割。"""
    if not column or len(column) > int(cap["orders"]):
        return False
    if not _resource_ok(sorted(column), [dict(u) for u in units], cap):
        return False
    combined = {i for u in column for i in units[u]["members"]}
    if len(combined) > int(cap["orders"]):
        return False
    if any(i in combined and j in combined for i, j in diff_pairs):
        return False
    return not any(cover.issubset(combined) for cover in cover_sets)


def node_coupled_branch_and_price_probe(
    items: Sequence[Mapping[str, Any]],
    cap: Mapping[str, Decimal],
    affinity: Sequence[Sequence[float]],
    *,
    lb: int,
    ub: int,
    max_nodes: int = MAX_NODES,
    max_branch_pairs: int = MAX_BRANCH_PAIRS,
    max_pricing_rounds: int = MAX_PRICING_ROUNDS,
    policy: Mapping[str, Any] | None = None,
    deadline: float | None = None,
) -> dict[str, Any]:
    """节点级 LP 对偶 + 列生成耦合诊断；只读、绝不抬升全局下界。"""
    started = time.monotonic()
    stop_at = deadline if deadline is not None else started + 2.0
    out: dict[str, Any] = {
        "method": "node_coupled_lp_dual_and_column_generation_l1_diagnostic",
        "evidence_layer": "L1",
        "coupling_scope": "per_branch_node_lp_dual_pricing_and_feasible_column_cover",
        "global_lower_bound_before": lb,
        "global_lower_bound_after": lb,
        "global_lower_bound_untouched": True,
        "ub_adopted_by_solver": False,
        "optimality_claim": False,
        "node_reports": [],
        "nodes_explored": 0,
        "node_budget": max(1, max_nodes),
        "branch_pair_budget": max(1, max_branch_pairs),
        "dual_tolerance": DUAL_TOL,
        "replay_status": "not_attempted",
        "decision_usable": False,
        "release_allowed": False,
        "upgrade_ready": False,
        "evidence_chain_eligible": False,
        "requires_confirmation": True,
        "site_unlock_prerequisites": [
            "白名单固定版本 scipy==1.15.2 / ortools==9.12.4544 离线 wheel 现场核验",
            "≥8 周客户真实出库序列",
            "G-4 现场真实数据签字与完整分支定价证明口径业务评审",
        ],
        "disclosure": (
            "L1 节点级耦合只读诊断：在每个 Ryan-Foster 分支节点上同时运行受限 LP 对偶循环"
            "与节点精确定价（精确计入 same_pairs 合并和 diff_pairs 异波冲突；忽略逻辑覆盖割"
            "只会放大定价值，故对偶可行性判定保守），并生成分支约束下零违反的可行覆盖；"
            "分支对由启发式候选截断，无法覆盖全部分支，因此节点诊断值绝不用于抬升全局下界、"
            "绝不宣称最优，也不改变生产求解结果。"
        ),
    }
    if ub <= lb or len(items) <= 1:
        return {**out, "replay_status": "no_gap_to_close"}

    spec = ((policy or {}).get("optional_dependencies") or {}).get("scipy") or {}
    pin = str(spec.get("pinned_version") or "1.15.2")
    probe = probe_optional_dependency("scipy", pin, str(spec.get("import_module") or "scipy.optimize"))
    out["solver_dependency"] = probe
    if probe["status"] != "available_pinned":
        return {**out, "replay_status": "unavailable_missing_dependency"}
    from scipy.optimize import linprog  # noqa: PLC0415 - 白名单固定版本已探测

    cuts = derive_benders_cover_cuts(items, cap)
    cover_sets = [set(c["orders"]) for c in cuts if c["type"] == "knapsack_cover"]
    root_cover = _pack_with_constraints(items, cap, affinity, same_pairs=(), diff_pairs=(), cuts=cuts)
    if root_cover is None:
        return {**out, "replay_status": "root_infeasible_under_cover_cuts"}
    pool = _ryan_foster_candidate_pool(root_cover, affinity)
    branches = pool[:max_branch_pairs]
    out["ryan_foster_candidate_pair_pool"] = len(pool)
    out["branch_pair_budget_exhausted"] = len(pool) > max_branch_pairs
    out["selected_branch_pairs"] = [list(p) for p in branches]
    out["benders_cover_cuts"] = len(cuts)

    for i, j in branches:
        for mode in ("same_wave", "different_wave"):
            if out["nodes_explored"] >= out["node_budget"] or time.monotonic() >= stop_at:
                out["replay_status"] = "budget_exhausted"
                return out
            out["nodes_explored"] += 1
            same_pairs = [(i, j)] if mode == "same_wave" else ()
            diff_pairs = () if mode == "same_wave" else ((i, j),)
            units = _node_units(items, same_pairs)
            unit_weights = [_node_weights(unit, cap) for unit in units]
            unit_of = {idx: u for u, unit in enumerate(units) for idx in unit["members"]}
            conflicts: dict[int, set[int]] = {u: set() for u in range(len(units))}
            for ia, ib in diff_pairs:
                ua, ub_ = unit_of[ia], unit_of[ib]
                if ua != ub_:
                    conflicts[ua].add(ub_)
                    conflicts[ub_].add(ua)
            columns: set[tuple[int, ...]] = {tuple([u]) for u in range(len(units))}

            # 节点级可行覆盖列（分支约束 + Benders 割），作为受限 LP 与定价的初始列池。
            node_cover = _pack_with_constraints(
                items, cap, affinity, same_pairs=same_pairs, diff_pairs=diff_pairs, cuts=cuts
            )
            if node_cover is None:
                out["node_reports"].append({
                    "branch_pair": [i, j], "mode": mode, "node_status": "infeasible_under_branch_and_cuts",
                    "dual_feasible_proven": False, "node_lb_diagnostic": None,
                    "node_ub_diagnostic": None, "constraint_violations": 0,
                    "global_lower_bound_untouched": True,
                })
                continue
            for wave in node_cover:
                col = tuple(sorted(
                    next(u for u, unit in enumerate(units) if idx in unit["members"])
                    for idx in wave
                ))
                if _node_column_ok(col, units, cap, diff_pairs, cover_sets):
                    columns.add(col)

            dual_feasible = False
            dual_lb: int | None = None
            pricing_rounds = 0
            pricing_max_value: float | None = None
            for rnd in range(max(1, min(max_pricing_rounds, 8))):
                if time.monotonic() >= stop_at:
                    break
                sorted_cols = sorted(columns, key=lambda c: (-len(c), c))
                lp = _restricted_lp(sorted_cols, len(units), linprog)
                if lp["status"] != "ok":
                    break
                pricing_rounds = rnd + 1
                # 节点精确定价：资源约束 + 异波冲突图精确求解；忽略逻辑覆盖割只会放大
                # max_value，故 max_value <= 1+tol 是节点对偶可行的保守充分条件。
                pricing = _exact_pricing_with_conflicts(
                    lp["dual"], unit_weights, conflicts,
                    node_budget=MAX_PRICING_NODES, deadline=stop_at,
                )
                pricing_max_value = round(pricing["max_value"], 9)
                if not pricing["pricing_exact"]:
                    break
                if pricing["max_value"] <= 1.0 + DUAL_TOL:
                    dual_feasible = True
                    scale = max(1.0, pricing["max_value"])
                    dual_lb = max(0, math.ceil(lp["primal_value"] / scale - DUAL_TOL))
                    break
                added = 0
                priced_col = tuple(sorted(pricing["column"]))
                if _node_column_ok(priced_col, units, cap, diff_pairs, cover_sets) and priced_col not in columns:
                    columns.add(priced_col)
                    added += 1
                candidates = _negative_rc_candidates(
                    lp["dual"], units, cap, unit_weights, variants=4
                )
                for col in candidates:
                    if len(columns) >= 400:
                        break
                    if _node_column_ok(col, units, cap, diff_pairs, cover_sets) and col not in columns:
                        columns.add(col)
                        added += 1
                if added == 0:
                    break

            violations = _audit_constraints(node_cover, list(items), cap)
            out["node_reports"].append({
                "branch_pair": [i, j],
                "mode": mode,
                "node_status": "dual_and_cover_evaluated",
                "node_column_pool_size": len(columns),
                "pricing_rounds": pricing_rounds,
                "pricing_max_value": pricing_max_value,
                "dual_feasible_proven": dual_feasible,
                "node_lb_diagnostic": dual_lb if dual_feasible else None,
                "node_ub_diagnostic": len(node_cover) if not violations else None,
                "constraint_violations": len(violations),
                "global_lower_bound_untouched": True,
            })
    out["replay_status"] = "node_coupled_l1_diagnostic_only"
    return out
