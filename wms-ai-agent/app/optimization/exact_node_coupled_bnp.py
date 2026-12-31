"""节点耦合式 Branch-and-Price 可选主求解器模式（第99轮，L1 严格证明门控）。

回应「分支定价仍是分离式、节点级下界收紧未在主求解路径生效」的结构性上限。
设计纪律（不因追求最优性声明而放松证明）：

- **默认关闭**：`config/algorithm_solver_policy.yaml` 的
  `node_coupled_exact_bnp.enabled=false`，纯标准库分支定界与 CP-SAT 路径保持不变；
- **显式开启双闸门**：必须配置启用 + 白名单固定版本 SciPy（HiGHS）可用，
  否则直接降级调用 `wave_exact.solve_wave_assignment`；
- **真正节点耦合**：在分支树每个节点上求解受限主问题 LP 与精确冲突定价循环，
  得到该节点的有效下界；仅当节点 LP 解为整数覆盖时更新全局上界；
- **完备性状态机**：Ryan-Foster 同波/异波二分对任意订单对都是完备互斥划分，
  因此只有「栈中所有分支节点均被对偶可行下界剪枝或判不可行」才允许
  `proof_status=proven_optimal` 并抬升全局下界；任一节点定价不精确、LP 失败、
  预算/深度耗尽，一律 `proof_status=proof_incomplete_*`，**绝不抬升全局下界、
  绝不宣称最优、绝不覆盖主求解器结果**；
- **独立约束审计**：任何被采纳的波次覆盖必须通过 `_audit_constraints` 零违反；
- **硬隔离**：`decision_usable=false`、`release_allowed=false`、
  `upgrade_ready=false`、`evidence_chain_eligible=false`。
"""
from __future__ import annotations

import math
import time
from decimal import Decimal
from typing import Any, Mapping, Sequence

from . import wave_exact
from .branch_and_price import _pack_with_constraints, _ryan_foster_candidate_pool, derive_benders_cover_cuts
from .node_coupled_branch_and_price import (
    _exact_pricing_with_conflicts,
    _node_column_ok,
    _node_units,
    _node_weights,
)
from .lp_dual_pricing import (
    DUAL_TOL,
    _negative_rc_candidates,
    _restricted_lp,
)
from .solver_policy import probe_optional_dependency

DEFAULT_ENABLED = False
DEFAULT_MAX_NODES = 64
DEFAULT_MAX_PRICING_ROUNDS = 6
DEFAULT_MAX_PRICING_NODES = 4_000


def _load_policy(policy: Mapping[str, Any] | None) -> dict[str, Any]:
    if policy is not None:
        return dict(policy)
    try:
        from ...config.loader import load_config  # noqa: PLC0415

        cfg = load_config("algorithm_solver_policy.yaml")
        return dict(cfg) if isinstance(cfg, Mapping) else {}
    except Exception:  # noqa: BLE001 - 配置不可读时保守默认关闭
        return {}


def _integer_cover_from_support(
    support: Sequence[Sequence[int]],
    n_units: int,
) -> list[tuple[int, ...]] | None:
    """受限 LP 的支撑列两两不交且覆盖全部单元时，即为整数可行覆盖（充分条件）。"""
    if not support:
        return None
    seen: set[int] = set()
    for col in support:
        for idx in col:
            if idx in seen:
                return None
            seen.add(idx)
    if len(seen) != n_units:
        return None
    return [tuple(sorted(col)) for col in support]


def _solve_node(
    items: Sequence[Mapping[str, Any]],
    cap: Mapping[str, Decimal],
    affinity: Sequence[Sequence[float]],
    same_pairs: Sequence[tuple[int, int]],
    diff_pairs: Sequence[tuple[int, int]],
    cuts: Sequence[dict[str, Any]],
    linprog: Any,
    *,
    max_pricing_rounds: int,
    deadline: float,
) -> dict[str, Any]:
    """在单个分支节点上运行受限 LP + 精确冲突定价循环，返回有效节点下界或降级原因。"""
    out: dict[str, Any] = {
        "status": "pricing_rounds_exhausted",
        "node_lb": None,
        "integer_waves": None,
        "pricing_rounds": 0,
        "column_pool_size": 0,
        "dual_feasible_proven": False,
    }
    units = _node_units(items, same_pairs)
    unit_weights = [_node_weights(unit, cap) for unit in units]
    unit_of = {idx: u for u, unit in enumerate(units) for idx in unit["members"]}
    conflicts: dict[int, set[int]] = {u: set() for u in range(len(units))}
    for ia, ib in diff_pairs:
        ua, ub_ = unit_of[ia], unit_of[ib]
        if ua != ub_:
            conflicts[ua].add(ub_)
            conflicts[ub_].add(ua)
    cover_sets = [set(c["orders"]) for c in cuts if c["type"] == "knapsack_cover"]

    node_cover = _pack_with_constraints(
        items, cap, affinity, same_pairs=same_pairs, diff_pairs=diff_pairs, cuts=cuts
    )
    if node_cover is None:
        return {**out, "status": "infeasible_under_branch_and_cuts"}
    columns: set[tuple[int, ...]] = {tuple([u]) for u in range(len(units))}
    for wave in node_cover:
        col = tuple(sorted(unit_of[idx] for idx in wave))
        if _node_column_ok(col, units, cap, diff_pairs, cover_sets):
            columns.add(col)

    for rnd in range(max(1, min(max_pricing_rounds, 8))):
        if time.monotonic() >= deadline:
            return {**out, "status": "deadline_exhausted", "pricing_rounds": rnd}
        sorted_cols = sorted(columns, key=lambda c: (-len(c), c))
        lp = _restricted_lp(sorted_cols, len(units), linprog)
        if lp["status"] != "ok":
            return {**out, "status": f"lp_{lp['status']}", "pricing_rounds": rnd}
        out["pricing_rounds"] = rnd + 1
        pricing = _exact_pricing_with_conflicts(
            lp["dual"], unit_weights, conflicts,
            node_budget=DEFAULT_MAX_PRICING_NODES, deadline=deadline,
        )
        if not pricing["pricing_exact"]:
            return {**out, "status": "pricing_exact_unavailable", "pricing_rounds": rnd + 1}
        if pricing["max_value"] <= 1.0 + DUAL_TOL:
            scale = max(1.0, pricing["max_value"])
            node_lb = max(0, math.ceil(lp["primal_value"] / scale - DUAL_TOL))
            integer_cols = _integer_cover_from_support(lp.get("primal_support") or [], len(units))
            integer_waves: list[list[int]] | None = None
            if integer_cols is not None:
                integer_waves = [
                    sorted(idx for u in col for idx in units[u]["members"]) for col in integer_cols
                ]
                violations = wave_exact._audit_constraints(integer_waves, list(items), cap)
                if violations:
                    integer_waves = None
            return {
                **out,
                "status": "dual_feasible",
                "node_lb": node_lb,
                "integer_waves": integer_waves,
                "dual_feasible_proven": True,
                "column_pool_size": len(columns),
                "pricing_max_value": round(pricing["max_value"], 9),
            }
        added = 0
        priced_col = tuple(sorted(pricing["column"]))
        if _node_column_ok(priced_col, units, cap, diff_pairs, cover_sets) and priced_col not in columns:
            columns.add(priced_col)
            added += 1
        candidates = _negative_rc_candidates(lp["dual"], units, cap, unit_weights, variants=4)
        for col in candidates:
            if len(columns) >= 400:
                break
            if _node_column_ok(col, units, cap, diff_pairs, cover_sets) and col not in columns:
                columns.add(col)
                added += 1
        if added == 0:
            return {**out, "status": "pricing_column_blocked", "pricing_rounds": rnd + 1}
    return {**out, "column_pool_size": len(columns)}


def _pick_branch_pair(
    items: Sequence[Mapping[str, Any]],
    cap: Mapping[str, Decimal],
    affinity: Sequence[Sequence[float]],
    same_pairs: Sequence[tuple[int, int]],
    diff_pairs: Sequence[tuple[int, int]],
    cuts: Sequence[dict[str, Any]],
) -> tuple[int, int] | None:
    """Ryan-Foster 分支对：任意未固定订单对均构成完备互斥二分，优先高亲和跨波对。"""
    fixed = {tuple(sorted(p)) for p in same_pairs} | {tuple(sorted(p)) for p in diff_pairs}
    cover = _pack_with_constraints(items, cap, affinity, same_pairs=same_pairs, diff_pairs=diff_pairs, cuts=cuts)
    if cover is not None:
        for pair in _ryan_foster_candidate_pool(cover, affinity):
            key = tuple(sorted(pair))
            if key not in fixed and key[0] != key[1]:
                return key
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if (i, j) not in fixed:
                return (i, j)
    return None


def solve_waves_with_optional_bnp_coupling(
    items: Sequence[Mapping[str, Any]],
    cap: Mapping[str, Decimal],
    affinity: Sequence[Sequence[float]],
    *,
    lb: int,
    ub: int,
    policy: Mapping[str, Any] | None = None,
    deadline: float | None = None,
) -> dict[str, Any]:
    """可选节点耦合主求解器；默认关闭，纯标准库降级路径保持原样。

    返回结构与 `wave_exact.solve_wave_assignment` 的关键字段同口径，并附
    `bnp_coupling` 证明审计；仅在 `proof_status=proven_optimal` 且零违反时
    允许 `optimality_claim=True` 与 `global_lower_bound_after=best_ub`。
    """
    cfg = _load_policy(policy)
    bnp_cfg = cfg.get("node_coupled_exact_bnp") or {}
    started = time.monotonic()
    stop_at = deadline if deadline is not None else started + 2.0
    enabled = bool(bnp_cfg.get("enabled", DEFAULT_ENABLED))
    out: dict[str, Any] = {
        "method": "optional_node_coupled_branch_and_price",
        "evidence_layer": "L1",
        "coupling_mode": "disabled" if not enabled else "optional_enabled",
        "proof_status": "disabled_by_policy",
        "global_lower_bound_before": lb,
        "global_lower_bound_after": lb,
        "global_lower_bound_untouched": True,
        "optimality_claim": False,
        "ub_adopted_by_solver": False,
        "nodes_explored": 0,
        "pruned_by_bound": 0,
        "pruned_infeasible": 0,
        "open_nodes_at_exit": 0,
        "strict_improvement": False,
        "decision_usable": False,
        "release_allowed": False,
        "upgrade_ready": False,
        "evidence_chain_eligible": False,
        "requires_confirmation": True,
        "site_unlock_prerequisites": [
            "白名单固定版本 scipy==1.15.2 / ortools==9.12.4544 离线 wheel 现场核验",
            "隔离环境完整分支树证明验证与数百单规模收敛评估",
            "≥8 周客户真实出库序列与 G-4 现场真实数据签字",
        ],
    }
    if not enabled:
        return out
    spec = ((cfg.get("optional_dependencies") or {}).get("scipy") or {})
    pin = str(spec.get("pinned_version") or "1.15.2")
    probe = probe_optional_dependency("scipy", pin, str(spec.get("import_module") or "scipy.optimize"))
    out["solver_dependency"] = probe
    if probe["status"] != "available_pinned":
        return {**out, "proof_status": "unavailable_missing_dependency"}
    from scipy.optimize import linprog  # noqa: PLC0415 - 白名单固定版本已探测

    max_nodes = max(1, int(bnp_cfg.get("max_nodes", DEFAULT_MAX_NODES)))
    max_pricing_rounds = max(1, int(bnp_cfg.get("max_pricing_rounds", DEFAULT_MAX_PRICING_ROUNDS)))
    max_depth = max(1, min(2 * len(items), 64))
    cuts = derive_benders_cover_cuts(items, cap)
    best_ub = ub
    best_waves: list[list[int]] | None = None
    stack: list[tuple[Sequence[tuple[int, int]], Sequence[tuple[int, int]], int]] = [((), (), 0)]
    out["benders_cover_cuts"] = len(cuts)
    out["node_budget"] = max_nodes
    out["max_branch_depth"] = max_depth

    while stack:
        same_pairs, diff_pairs, depth = stack.pop()
        if out["nodes_explored"] >= max_nodes or time.monotonic() >= stop_at:
            out["open_nodes_at_exit"] = len(stack) + 1
            return {**out, "proof_status": "proof_incomplete_budget_exhausted"}
        out["nodes_explored"] += 1
        node = _solve_node(
            items, cap, affinity, same_pairs, diff_pairs, cuts, linprog,
            max_pricing_rounds=max_pricing_rounds, deadline=stop_at,
        )
        if node["status"] == "infeasible_under_branch_and_cuts":
            out["pruned_infeasible"] += 1
            continue
        if node["status"] != "dual_feasible" or not node["dual_feasible_proven"]:
            out["open_nodes_at_exit"] = len(stack) + 1
            return {**out, "proof_status": f"proof_incomplete_{node['status']}"}
        node_lb = int(node["node_lb"])
        integer_waves = node.get("integer_waves")
        if integer_waves is not None and len(integer_waves) < best_ub:
            violations = wave_exact._audit_constraints(integer_waves, list(items), cap)
            if not violations:
                best_ub = len(integer_waves)
                best_waves = integer_waves
                out["strict_improvement"] = True
        if node_lb >= best_ub:
            out["pruned_by_bound"] += 1
            continue
        if depth >= max_depth:
            out["open_nodes_at_exit"] = len(stack) + 1
            return {**out, "proof_status": "proof_incomplete_depth_exhausted"}
        pair = _pick_branch_pair(items, cap, affinity, same_pairs, diff_pairs, cuts)
        if pair is None:
            out["open_nodes_at_exit"] = len(stack) + 1
            return {**out, "proof_status": "proof_incomplete_no_branch_pair"}
        i, j = pair
        # 同波 / 异波互斥完备划分：栈顺序不影响证明结论。
        stack.append((same_pairs, tuple(diff_pairs) + ((i, j),), depth + 1))
        stack.append((tuple(same_pairs) + ((i, j),), diff_pairs, depth + 1))

    out.update({
        "proof_status": "proven_optimal",
        "global_lower_bound_after": best_ub,
        "global_lower_bound_untouched": False,
        "optimality_claim": True,
        "ub_adopted_by_solver": bool(best_waves and not wave_exact._audit_constraints(best_waves, list(items), cap)),
        "proof_scope": "integer_lp_witness" if best_waves else "external_feasible_ub_matched_by_branch_bounds",
        "best_waves": best_waves,
        "constraint_violations": 0 if best_waves else None,
    })
    return out
