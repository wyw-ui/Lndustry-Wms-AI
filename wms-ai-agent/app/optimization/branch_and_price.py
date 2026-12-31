"""Ryan-Foster 分支 + 逻辑 Benders 覆盖割的有界上界增强只读原型（第97轮，L1 机制）。

回应「分支定价 + 逻辑 Benders 分解」的范式目标，严格限定边界：
- 纯标准库、确定性、有节点/时间预算；
- 逻辑 Benders 可行性割以「列可行性过滤」形式生效：pair cover 与 knapsack cover
  均源自单波容量约束，任何被割拒绝的列必然违反真实容量；
- Ryan-Foster 分支对 (i, j) 分为同波支（合并为原子打包单元）与异波支（加入
  diff_pairs 约束），不破坏列池结构、不引入浮点惩罚；
- 仅当分支节点产出**独立约束审计零违反**且严格改进当前 UB 的覆盖解时才采纳；
- 绝不抬升下界、绝不宣称最优、不点亮 decision_usable / release_allowed /
  upgrade_ready / evidence_chain_eligible；不替代现场真实数据与 G-4 签字。
"""
from __future__ import annotations

import time
from typing import Any, Mapping, Sequence

from .wave_exact import _audit_constraints, _resource_ok

_RESOURCE_FIELDS = ("quantity", "volume_cm3", "weight_kg")
MAX_BRANCH_PAIRS = 12
MAX_NODES = 64


def derive_benders_cover_cuts(
    items: Sequence[Mapping[str, Any]], cap: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """派生逻辑 Benders 可行性覆盖割（确定性、无浮点近似容量放宽）。"""
    n = len(items)
    cuts: list[dict[str, Any]] = []
    for i in range(n):
        for j in range(i + 1, n):
            if any(items[i][f] + items[j][f] > cap[f] for f in _RESOURCE_FIELDS):
                cuts.append({
                    "type": "pair_cover",
                    "orders": [i, j],
                    "max_per_wave": 1,
                    "reason": "pair_exceeds_single_wave_capacity",
                })
    for field in _RESOURCE_FIELDS:
        order = sorted(range(n), key=lambda i: (-items[i][field], i))
        # 按降序求最小前缀 k 使总资源 > 容量；这 k 件中任意 k 件总和均 > 容量。
        prefix = items[0][field] * 0 if n else 0
        for k, idx in enumerate(order, 1):
            prefix += items[idx][field]
            if prefix > cap[field] and k >= 2:
                cuts.append({
                    "type": "knapsack_cover",
                    "resource": field,
                    "orders": list(order[:k]),
                    "max_per_wave": k - 1,
                    "reason": "top_k_items_exceed_single_wave_capacity",
                })
                break
    return cuts


def _unit_ok(
    unit: Sequence[int],
    items: Sequence[Mapping[str, Any]],
    cap: Mapping[str, Any],
    same_pairs: Sequence[tuple[int, int]],
) -> bool:
    """原子打包单元必须自身满足容量约束，且不得违反同波约束。"""
    if not _resource_ok(list(unit), items, cap):
        return False
    member = set(unit)
    return all((i in member) == (j in member) for i, j in same_pairs)


def _pack_with_constraints(
    items: Sequence[Mapping[str, Any]],
    cap: Mapping[str, Any],
    affinity: Sequence[Sequence[float]],
    *,
    same_pairs: Sequence[tuple[int, int]],
    diff_pairs: Sequence[tuple[int, int]],
    cuts: Sequence[dict[str, Any]],
) -> list[list[int]] | None:
    """单元级 Best-Fit Decreasing + 波合并，严格遵守 Ryan-Foster 分支与 Benders 割。"""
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
    units = sorted(groups.values(), key=lambda u: (-max(float(items[i][f]) / float(cap[f]) for i in u for f in _RESOURCE_FIELDS), sorted(u)))
    for unit in units:
        if not _unit_ok(unit, items, cap, same_pairs):
            return None
    # 逻辑 Benders 割：pair_cover 禁止同波；knapsack_cover 禁止单波包含全部 k 件。
    forbidden_pairs = [tuple(c["orders"]) for c in cuts if c["type"] == "pair_cover"]
    cover_sets = [set(c["orders"]) for c in cuts if c["type"] == "knapsack_cover"]
    diff_set = set(diff_pairs) | set(forbidden_pairs)

    def _wave_compatible(wave: list[int], unit: list[int]) -> bool:
        combined = set(wave) | set(unit)
        if len(combined) > int(cap["orders"]):
            return False
        if not _resource_ok(sorted(combined), items, cap):
            return False
        for i, j in diff_set:
            if i in combined and j in combined:
                return False
        for cover in cover_sets:
            if cover.issubset(combined):
                return False
        return True

    waves: list[list[int]] = []
    for unit in units:
        placed = False
        best_idx, best_cost = None, float("inf")
        for idx, wave in enumerate(waves):
            if _wave_compatible(wave, unit):
                cost = sum(affinity[i][j] for i in wave for j in unit)
                if cost < best_cost:
                    best_idx, best_cost = idx, cost
        if best_idx is not None:
            waves[best_idx].extend(unit)
            placed = True
        if not placed:
            waves.append(list(unit))
    # 波合并局部改进：将整波并入另一波，进一步压低 UB。
    changed = True
    while changed:
        changed = False
        for a in range(len(waves)):
            for b in range(len(waves)):
                if a == b:
                    continue
                if _wave_compatible(waves[b], waves[a]):
                    waves[b].extend(waves[a])
                    waves.pop(a)
                    changed = True
                    break
            if changed:
                break
    return [sorted(w) for w in waves]


def _ryan_foster_candidate_pool(
    waves: Sequence[Sequence[int]],
    affinity: Sequence[Sequence[float]],
) -> list[tuple[int, int]]:
    """全量 Ryan-Foster 候选对（按亲和度降序），用于披露分支对预算截断。"""
    wave_of = {i: k for k, group in enumerate(waves) for i in group}
    candidates: list[tuple[float, int, int]] = []
    for i in sorted(wave_of):
        for j in sorted(wave_of):
            if j <= i or wave_of[i] == wave_of[j]:
                continue
            if affinity[i][j] > 0:
                candidates.append((-affinity[i][j], i, j))
    candidates.sort()
    return [(i, j) for _, i, j in candidates]


def _ryan_foster_pairs(
    waves: Sequence[Sequence[int]],
    affinity: Sequence[Sequence[float]],
    *,
    max_pairs: int,
) -> list[tuple[int, int]]:
    """选择高亲和度但位于不同波的订单对作为 Ryan-Foster 分支候选。"""
    return _ryan_foster_candidate_pool(waves, affinity)[:max_pairs]


def branch_and_price_upper_bound_probe(
    items: Sequence[Mapping[str, Any]],
    cap: Mapping[str, Any],
    affinity: Sequence[Sequence[float]],
    *,
    lb: int,
    ub: int,
    seed: int = 42,
    max_nodes: int = MAX_NODES,
    deadline: float | None = None,
) -> dict[str, Any]:
    """有界 Ryan-Foster 分支 + 逻辑 Benders 覆盖割；仅严格改进 UB 且零违反才采纳。"""
    started = time.monotonic()
    stop_at = deadline if deadline is not None else started + 1.0
    out: dict[str, Any] = {
        "method": "bounded_ryan_foster_branch_and_price_benders_cover_probe",
        "evidence_layer": "L1",
        "branch_rule": "ryan_foster_same_wave_vs_different_wave",
        "benders_cut_form": "logical_feasibility_cover_as_column_filter",
        "seed": seed,
        "nodes_explored": 0,
        "node_budget": max(1, max_nodes),
        "branch_pair_budget": MAX_BRANCH_PAIRS,
        "max_nodes_default": MAX_NODES,
        "ryan_foster_candidate_pair_pool": 0,
        "branch_pair_budget_exhausted": False,
        "ub_quality_degraded_on_budget_exhaustion": False,
        "attains_global_lower_bound": False,
        "ub_before": ub,
        "ub_after": ub,
        "improved": False,
        "lower_bound_untouched": True,
        "optimality_claim": False,
        "coverage": None,
        "reason": "no_gap_to_close",
        "decision_usable": False,
        "release_allowed": False,
        "upgrade_ready": False,
        "evidence_chain_eligible": False,
        "requires_confirmation": True,
        "disclosure": (
            "有界 L1 上界增强子模块：MAX_BRANCH_PAIRS=12 与 MAX_NODES=64 是分支对/节点搜索预算，"
            "与可证明规模上限 max_provable_orders（CP-SAT 后端上限）不是同一口径；"
            "分支对预算耗尽或节点预算耗尽时可能错过更优可行上界，须显式标注质量降级；"
            "本模块绝不抬升下界、绝不宣称最优，不点亮 decision_usable/release_allowed。"
        ),
    }
    if ub <= lb or len(items) <= 1:
        return out
    cuts = derive_benders_cover_cuts(items, cap)
    out["benders_cover_cuts"] = {
        "total": len(cuts),
        "pair_cover_count": sum(1 for c in cuts if c["type"] == "pair_cover"),
        "knapsack_cover_count": sum(1 for c in cuts if c["type"] == "knapsack_cover"),
    }
    best = [[i] for i in range(len(items))]
    waves = _pack_with_constraints(items, cap, affinity, same_pairs=(), diff_pairs=(), cuts=cuts)
    if waves is None:
        return {**out, "reason": "root_node_infeasible_under_cover_cuts"}
    best = waves
    # coverage 与 ub_after/improved 必须在每次更新时同步，避免任何提前返回丢失已采纳的可行解。
    out["coverage"] = best
    pool = _ryan_foster_candidate_pool(best, affinity)
    branches = pool[:MAX_BRANCH_PAIRS]
    out["ryan_foster_candidate_pair_pool"] = len(pool)
    out["branch_pair_budget_exhausted"] = len(pool) > MAX_BRANCH_PAIRS
    out["ryan_foster_candidate_pairs"] = [list(p) for p in branches]
    for i, j in branches:
        for mode in ("same_wave", "different_wave"):
            if out["nodes_explored"] >= out["node_budget"] or time.monotonic() >= stop_at:
                out["reason"] = "budget_exhausted"
                out["ub_quality_degraded_on_budget_exhaustion"] = len(best) > lb
                return out
            out["nodes_explored"] += 1
            same_pairs = [(i, j)] if mode == "same_wave" else ()
            diff_pairs = () if mode == "same_wave" else ((i, j),)
            candidate = _pack_with_constraints(
                items, cap, affinity, same_pairs=same_pairs, diff_pairs=diff_pairs, cuts=cuts
            )
            if candidate is None or len(candidate) >= len(best):
                continue
            violations = _audit_constraints(candidate, list(items), cap)
            if violations:
                continue
            best = candidate
            out["coverage"] = best
            out["ub_after"] = len(best)
            out["improved"] = True
            out["reason"] = "upper_bound_improved_zero_violations"
            if len(best) == lb:
                out["attains_global_lower_bound"] = True
                return out
    if out["branch_pair_budget_exhausted"] and out["ub_after"] > lb:
        out["ub_quality_degraded_on_budget_exhaustion"] = True
    if not out["improved"]:
        out["reason"] = "no_strict_improvement_within_budget"
    return out
