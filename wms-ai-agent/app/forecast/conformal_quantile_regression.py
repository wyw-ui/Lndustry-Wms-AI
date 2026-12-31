"""CQR（Conformalized Quantile Regression）只读研究原型（第96轮，L1 机制）。

- 分位数回归器用白名单固定版本 SciPy linprog 精确最小化 pinball 损失
  （线性化 LP，无额外依赖），预测上下条件分位数；
- 非一致性分数 s_i = max(q_lo(x_i) - y_i, y_i - q_hi(x_i)) 在校准窗滚动留出计算，
  评估窗时间分离，按有限样本保形校正 q_{1-α}(s) 构造区间；
- 与 split conformal / ACI 完全解耦，不接入生产工具与任何决策/发布/证据门禁；
- 条件覆盖仅为分位数回归器给出的**近似**，不作有限样本条件覆盖保证；
- 现场解锁前提：≥8 周客户真实出库序列 + G-4 签字 + 分位数回归特征评审。
"""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

from ..optimization.solver_policy import probe_optional_dependency
from .interval_calibration import _pinball, _quantile, DEFAULT_ALPHA, MIN_EVAL_SAMPLES

MIN_CALIBRATION_SAMPLES = 28
WARMUP = 14


def _features(history: Sequence[float]) -> list[float]:
    """纯确定性线性基：截距、最近 7 日均值、最近 28 日均值、滞后 1 日。"""
    n = len(history)
    last = history[-1] if n else 0.0
    w7 = sum(history[-7:]) / min(7, n) if n else 0.0
    w28 = sum(history[-28:]) / min(28, n) if n else 0.0
    return [1.0, w7, w28, last]


def _fit_quantile_regressor(
    rows: Sequence[Sequence[float]],
    actuals: Sequence[float],
    tau: float,
    linprog: Any,
) -> list[float] | None:
    """pinball 损失线性化 LP：min Σ(τ u_i + (1-τ) v_i)，y - Xβ ≤ u，Xβ - y ≤ v。"""
    m = len(actuals)
    p = len(rows[0]) if rows else 0
    if m < p + 4 or not (0.0 < tau < 1.0):
        return None
    c = [0.0] * p + [tau] * m + [1.0 - tau] * m
    a_ub: list[list[float]] = []
    b_ub: list[float] = []
    for i, (x, y) in enumerate(zip(rows, actuals, strict=True)):
        # y - Xβ - u_i ≤ 0
        a_ub.append([-v for v in x] + [-1.0 if j == i else 0.0 for j in range(m)] + [0.0] * m)
        b_ub.append(-y)
        # Xβ - y - v_i ≤ 0
        a_ub.append(list(x) + [0.0] * m + [-1.0 if j == i else 0.0 for j in range(m)])
        b_ub.append(y)
    bounds = [(None, None)] * p + [(0.0, None)] * (2 * m)
    try:
        res = linprog(c, A_ub=a_ub, b_ub=b_ub, bounds=bounds, method="highs")
    except Exception:  # noqa: BLE001 - 数值异常显式降级
        return None
    if not getattr(res, "success", False):
        return None
    beta = [float(v) for v in res.x[:p]]
    return beta if all(math.isfinite(v) for v in beta) else None


def _predict(beta: Sequence[float], x: Sequence[float]) -> float:
    return sum(b * v for b, v in zip(beta, x, strict=True))


def conformal_quantile_regression_probe(
    series: Sequence[float],
    *,
    alpha: float = DEFAULT_ALPHA,
    eval_fraction: float = 0.25,
    policy: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """滚动留出 CQR 机制验证；仅 L1，不点亮任何现场授权字段。"""
    values = [float(v) for v in series if v is not None and math.isfinite(float(v))]
    n = len(values)
    result: dict[str, Any] = {
        "method": "conformalized_quantile_regression_linear_pinball_lp_probe",
        "evidence_layer": "L1",
        "alpha": alpha,
        "cqr_applied": False,
        "quantile_regressor_applied": False,
        "conditional_coverage_guaranteed": False,
        "finite_sample_conditional_coverage": False,
        "split_conformal_module_unchanged": True,
        "aci_module_unchanged": True,
        "interval_usable": False,
        "decision_usable": False,
        "release_allowed": False,
        "upgrade_ready": False,
        "evidence_chain_eligible": False,
        "requires_confirmation": True,
        "site_unlock_prerequisites": [
            "≥8 周客户真实出库序列",
            "G-4 现场真实数据签字",
            "业务专家评审分位数回归特征与风险容忍度",
        ],
    }
    if not (0.0 < alpha < 0.5):
        return {**result, "reason": "INVALID_ALPHA"}
    if n < MIN_CALIBRATION_SAMPLES + MIN_EVAL_SAMPLES + WARMUP + 2:
        return {**result, "reason": "INSUFFICIENT_ROLLING_ORIGIN_SAMPLES"}

    spec = ((policy or {}).get("optional_dependencies") or {}).get("scipy") or {}
    pin = str(spec.get("pinned_version") or "1.15.2")
    import_name = str(spec.get("import_module") or "scipy.optimize")
    probe = probe_optional_dependency("scipy", pin, import_name)
    result["quantile_regressor_dependency"] = probe
    if probe["status"] != "available_pinned":
        return {**result, "quantile_regressor_status": "unavailable_missing_dependency",
                "reason": "WHITELISTED_SCIPY_UNAVAILABLE"}

    from scipy.optimize import linprog  # noqa: PLC0415 - 白名单固定版本已探测

    split = max(MIN_CALIBRATION_SAMPLES + WARMUP, int(n * (1.0 - eval_fraction)))
    if n - split < MIN_EVAL_SAMPLES:
        return {**result, "reason": "INSUFFICIENT_HELD_OUT_EVAL_SAMPLES"}

    def _fit_pair(end: int) -> tuple[list[float], list[float]] | None:
        rows: list[list[float]] = []
        actuals: list[float] = []
        for t in range(WARMUP, end):
            rows.append(_features(values[:t]))
            actuals.append(values[t])
        lo = _fit_quantile_regressor(rows, actuals, alpha / 2.0, linprog)
        hi = _fit_quantile_regressor(rows, actuals, 1.0 - alpha / 2.0, linprog)
        return (lo, hi) if lo is not None and hi is not None else None

    scores: list[float] = []
    calibration_fits = 0
    for t in range(WARMUP + 6, split):
        pair = _fit_pair(t)
        if pair is None:
            continue
        q_lo = _predict(pair[0], _features(values[:t]))
        q_hi = _predict(pair[1], _features(values[:t]))
        if q_lo > q_hi + 1e-9:
            continue
        scores.append(max(q_lo - values[t], values[t] - q_hi))
        calibration_fits += 1
    if len(scores) < MIN_CALIBRATION_SAMPLES:
        return {**result, "calibration_samples": len(scores), "reason": "INSUFFICIENT_VALID_CQR_SCORES"}

    level = min(0.999, max(0.0, (1.0 - alpha) * (1.0 + 1.0 / len(scores))))
    q_score = _quantile(scores, level)
    covered = 0
    total = 0
    pin_interval: list[float] = []
    pin_point: list[float] = []
    crossings = 0
    for t in range(split, n):
        pair = _fit_pair(t)
        if pair is None:
            continue
        x = _features(values[:t])
        q_lo = _predict(pair[0], x) - q_score
        q_hi = _predict(pair[1], x) + q_score
        if q_lo > q_hi + 1e-9:
            crossings += 1
            continue
        actual = values[t]
        covered += int(q_lo <= actual <= q_hi)
        total += 1
        pl, ph = _pinball(actual, q_lo, q_hi, alpha / 2.0, 1.0 - alpha / 2.0)
        ppl, pph = _pinball(actual, q_lo + q_score, q_hi - q_score, alpha / 2.0, 1.0 - alpha / 2.0)
        pin_interval.append(pl + ph)
        pin_point.append(ppl + pph)
    if total < MIN_EVAL_SAMPLES:
        return {**result, "eval_samples": total, "reason": "INSUFFICIENT_VALID_CQR_EVAL"}
    pin_mean = sum(pin_interval) / total
    pin_point_mean = sum(pin_point) / total
    return {
        **result,
        "quantile_regressor_status": "linear_pinball_lp_fitted",
        "cqr_applied": True,
        "quantile_regressor_applied": True,
        "calibration_samples": len(scores),
        "calibration_fits": calibration_fits,
        "eval_samples": total,
        "quantile_crossing_skipped": crossings,
        "nonconformity_quantile": round(q_score, 6),
        "empirical_coverage": round(covered / total, 6),
        "pinball_ratio_to_quantile_point": (
            round(pin_mean / pin_point_mean, 6) if pin_point_mean > 1e-12 else None
        ),
        "reason": "L1_CQR_MECHANISM_ONLY_SITE_UNLOCK_REQUIRED",
    }
