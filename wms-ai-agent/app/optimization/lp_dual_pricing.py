"""集合划分 LP 松弛对偶定价：仅在全局对偶可行时抬升波次下界（第96轮，L1 机制）。

数学纪律（不可放宽）：
- 波次组合等价于集合划分主问题 min Σ_c x_c s.t. Σ_{c∋i} x_c = 1, x_c ∈ {0,1}；
- 其 LP 对偶为 max Σ_i π_i s.t. Σ_{i∈c} π_i ≤ 1 ∀可行列 c；
- 任意**全局对偶可行** π 由弱对偶给出 Σ_i π_i ≤ z_LP ≤ z_IP，故
  ceil(Σ_i π_i - tol) 是合法整数下界；
- 受限列池 LP 的对偶解只保证池内列满足 Σ_{i∈c} π_i ≤ 1，**不是**全局对偶可行；
  只有在精确定价子问题求得 max_{c∈C_all} Σ_{i∈c} π_i ≤ 1 + tol 时，才可抬升下界；
  且此时严格可行对偶为 π / max(1, pricing_max_value)，合法整数下界必须按
  ceil(Σ_i π_i / max(1, pricing_max_value) - tol) 保守取整，禁止直接用未缩放
  Σ_i π_i 抬升（否则浮点容差会被 Σ_i π_i 放大，可能虚抬 1 波）；
- 定价子问题（多维 0/1 背包）为纯标准库有界精确分支定界，预算耗尽即
  pricing_exact=False，绝不抬升下界；
- 受限主问题 LP 仅使用白名单固定版本 SciPy linprog；缺失/版本不符显式降级，
  不静默换依赖、不虚报最优，输出 decision_usable=false、release_allowed=false。
"""
from __future__ import annotations

import math
import time
from decimal import Decimal
from typing import Any, Mapping, Sequence

from .solver_policy import probe_optional_dependency
from .wave_exact import _resource_ok

MAX_PRICING_ROUNDS = 32
MAX_PRICING_NODES = 20_000
# 第97轮加固：容差收紧至 1e-9，定价剪枝用更严格的 1e-12 防低估 max_value。
DUAL_TOL = 1e-9
LB_TOL = 1e-9
PRICING_PRUNE_TOL = 1e-12


def _weights(item: Mapping[str, Any], cap: Mapping[str, Decimal]) -> list[float]:
    return [
        1.0 / float(cap["orders"]),
        float(item["quantity"]) / float(cap["quantity"]),
        float(item["volume_cm3"]) / float(cap["volume_cm3"]),
        float(item["weight_kg"]) / float(cap["weight_kg"]),
    ]


def _exact_pricing(
    dual: Sequence[float],
    weights: Sequence[Sequence[float]],
    *,
    node_budget: int,
    deadline: float,
) -> dict[str, Any]:
    """精确求解 max_{可行列} Σ_{i∈列} π_i；有界预算耗尽即 pricing_exact=False。"""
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

    def _dfs(start: int, current: float, left: list[float]) -> None:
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
        if all(weights[i][r] <= left[r] + 1e-12 for r in range(dims)):
            chosen.append(i)
            _dfs(start + 1, current + dual[i], [left[r] - weights[i][r] for r in range(dims)])
            chosen.pop()
            if not exact:
                return
        _dfs(start + 1, current, left)

    _dfs(0, 0.0, [1.0] * dims)
    return {
        "max_value": best_value,
        "column": tuple(sorted(best_cols)),
        "nodes_explored": nodes,
        "pricing_exact": exact,
    }


def _negative_rc_candidates(
    dual: Sequence[float],
    items: Sequence[Mapping[str, Any]],
    cap: Mapping[str, Decimal],
    weights: Sequence[Sequence[float]],
    *,
    variants: int = 8,
) -> list[tuple[int, ...]]:
    """多起点确定性生成负 reduced-cost 可行列，加速列池收敛（不影响对偶可行性判定）。"""
    n = len(items)
    out: list[tuple[int, ...]] = []
    for v in range(variants):
        order = sorted(
            range(n),
            key=lambda i: (
                -dual[i] / max(weights[i][v % len(weights[0])], 1e-12),
                -dual[i],
                items[i]["order_no"],
            ),
        )
        col: list[int] = []
        for i in order:
            cand = col + [i]
            if len(cand) > int(cap["orders"]) or not _resource_ok(cand, items, cap):
                continue
            col = cand
        if len(col) > 1 and sum(dual[i] for i in col) > 1.0 + DUAL_TOL:
            out.append(tuple(sorted(col)))
    return out


def _restricted_lp(
    columns: list[tuple[int, ...]],
    n: int,
    linprog: Any,
) -> dict[str, Any]:
    """求受限主问题 LP 原解与对偶 π；显式校验对偶符号与池内可行性。"""
    try:
        rows = [[0.0] * len(columns) for _ in range(n)]
        for c_idx, col in enumerate(columns):
            for i in col:
                rows[i][c_idx] = 1.0
        res = linprog(
            [1.0] * len(columns),
            A_eq=rows,
            b_eq=[1.0] * n,
            bounds=(0.0, None),
            method="highs",
        )
    except Exception as exc:  # noqa: BLE001 - 数值异常显式降级
        return {"status": "linprog_error", "error": f"{type(exc).__name__}: {exc}"}
    if not getattr(res, "success", False):
        return {"status": "linprog_infeasible"}

    marginals = getattr(getattr(res, "eqlin", None), "marginals", None)
    if marginals is None or len(marginals) != n:
        return {"status": "dual_unavailable"}
    dual = [float(x) for x in marginals]
    if not all(math.isfinite(x) for x in dual):
        return {"status": "dual_nonfinite"}

    def _pool_violation(vec: Sequence[float]) -> float:
        return max((sum(vec[i] for i in col) - 1.0 for col in columns), default=0.0)

    if _pool_violation(dual) > DUAL_TOL:
        # 若符号相反但取负后池内可行，则使用取负后的向量并继续严格定价验证。
        neg = [-x for x in dual]
        if _pool_violation(neg) <= DUAL_TOL:
            dual = neg
        else:
            return {"status": "dual_sign_invalid"}

    support = [
        list(columns[c_idx])
        for c_idx, x in enumerate(res.x)
        if float(x) > 1e-6
    ]
    return {"status": "ok", "dual": dual, "primal_support": support, "primal_value": float(res.fun)}


def enhance_lower_bound_by_lp_dual_pricing(
    items: list[dict[str, Any]],
    cap: Mapping[str, Decimal],
    *,
    lb: int,
    ub: int,
    deadline: float | None = None,
    max_rounds: int = MAX_PRICING_ROUNDS,
    node_budget: int = MAX_PRICING_NODES,
    policy: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """受限 LP + 精确 reduced-cost 定价；仅全局对偶可行时返回抬升后的下界。"""
    started = time.monotonic()
    stop_at = deadline if deadline is not None else started + 2.0
    n = len(items)
    out: dict[str, Any] = {
        "lp_relaxation_status": "not_attempted",
        "dual_feasible_proven": False,
        "lower_bound_before": lb,
        "lower_bound_after": lb,
        "lp_dual_value": None,
        "lp_dual_lower_bound": None,
        "pricing_exact": False,
        "pricing_rounds": 0,
        "pricing_max_value": None,
        "reduced_cost_min": None,
        "generated_columns": [],
        "primal_support_columns": [],
        "lower_bound_untouched_until_dual_feasible": True,
        "dual_tolerance": DUAL_TOL,
        "lb_tolerance": LB_TOL,
        "dual_feasibility_assertion": None,
        "optimality_claim": False,
        "decision_usable": False,
        "release_allowed": False,
    }
    if n == 0 or ub <= lb:
        return {**out, "lp_relaxation_status": "no_gap_to_close"}

    spec = ((policy or {}).get("optional_dependencies") or {}).get("scipy") or {}
    pin = str(spec.get("pinned_version") or "1.15.2")
    import_name = str(spec.get("import_module") or "scipy.optimize")
    probe = probe_optional_dependency("scipy", pin, import_name)
    out["solver_dependency"] = probe
    if probe["status"] != "available_pinned":
        return {**out, "lp_relaxation_status": "unavailable_missing_dependency"}

    from scipy.optimize import linprog  # noqa: PLC0415 - 白名单固定版本已探测

    weights = [_weights(item, cap) for item in items]
    pool: set[tuple[int, ...]] = {tuple([i]) for i in range(n)}
    # 初始可行多订单列来自 BFD 风格的贪心打包，保证 LP 有非平凡列池。
    for phase in range(3):
        col: list[int] = []
        order = sorted(
            range(n),
            key=lambda i: (
                -max(weights[i]) if phase == 0 else
                (weights[i][2] if phase == 1 else weights[i][3]),
                items[i]["order_no"],
            ),
        )
        for i in order:
            cand = col + [i]
            if len(cand) > int(cap["orders"]) or not _resource_ok(cand, items, cap):
                continue
            col.append(i)
        if len(col) > 1:
            pool.add(tuple(sorted(col)))

    rounds = 0
    for _ in range(max(1, min(max_rounds, 60))):
        if time.monotonic() >= stop_at:
            out["lp_relaxation_status"] = "budget_exhausted"
            break
        columns = sorted(pool, key=lambda c: (-len(c), c))
        lp = _restricted_lp(columns, n, linprog)
        rounds += 1
        if lp["status"] != "ok":
            out["lp_relaxation_status"] = lp["status"]
            break
        dual = lp["dual"]
        out["primal_support_columns"] = lp["primal_support"]
        pricing = _exact_pricing(dual, weights, node_budget=node_budget, deadline=stop_at)
        out["pricing_rounds"] = rounds
        out["pricing_exact"] = pricing["pricing_exact"]
        out["pricing_max_value"] = round(pricing["max_value"], 9)
        out["reduced_cost_min"] = round(1.0 - pricing["max_value"], 9)
        if not pricing["pricing_exact"]:
            out["lp_relaxation_status"] = "pricing_budget_exhausted_no_lb_lift"
            break
        if pricing["max_value"] <= 1.0 + DUAL_TOL:
            dual_value = sum(dual)
            # 严格数学保守化：已知 Σ_{i∈c} π_i ≤ pricing_max_value = 1+ε，
            # 则 π/(1+ε) 是严格可行对偶，只能以缩放后的值抬升整数下界。
            scale_factor = max(1.0, float(pricing["max_value"]))
            scaled_dual_value = dual_value / scale_factor
            candidate_lb = int(math.ceil(scaled_dual_value - LB_TOL))
            assertion = {
                "pricing_exact": bool(pricing["pricing_exact"]),
                "pricing_max_value": round(float(pricing["max_value"]), 12),
                "dual_tolerance": DUAL_TOL,
                "dual_feasible_within_tol": bool(pricing["max_value"] <= 1.0 + DUAL_TOL),
                "scale_factor": round(scale_factor, 12),
                "dual_value_raw": round(dual_value, 12),
                "dual_value_scaled": round(scaled_dual_value, 12),
                "lb_formula": "ceil(sum(pi) / max(1, pricing_max_value) - LB_TOL)",
                "candidate_lb": candidate_lb,
            }
            out["dual_feasibility_assertion"] = assertion
            if not (
                assertion["pricing_exact"]
                and assertion["dual_feasible_within_tol"]
                and math.isfinite(scaled_dual_value)
                and candidate_lb <= ub
            ):
                out["lp_relaxation_status"] = "inconsistent_bound_rejected"
                break
            out["lp_dual_value"] = round(scaled_dual_value, 9)
            out["lp_dual_lower_bound"] = max(lb, candidate_lb)
            out["lower_bound_after"] = max(lb, candidate_lb)
            out["dual_feasible_proven"] = True
            out["lp_relaxation_status"] = "dual_feasible_proven"
            break
        new_cols = [pricing["column"]] + _negative_rc_candidates(dual, items, cap, weights)
        added = False
        for new_col in new_cols:
            if not new_col or new_col in pool or not _resource_ok(list(new_col), items, cap):
                continue
            pool.add(new_col)
            out["generated_columns"].append(list(new_col))
            added = True
        if not added:
            out["lp_relaxation_status"] = "pricing_no_new_column_no_lb_lift"
            break
    if out["lp_relaxation_status"] == "not_attempted":
        out["lp_relaxation_status"] = "max_rounds_reached_no_lb_lift"
    return out
