"""保形分位数区间校准与多模型留出回测选择（第93轮，纯标准库）。

口径纪律：
- 保形分位数用时间外滚动留出残差，有限样本校正 q=ceil((n+1)*(1-α/2))/(n+1)，
  不以样本内分位数冒充统计区间；
- 校准窗与评估窗按时间严格分离，评估相对 pinball loss 与零宽点预测参照对比，
  只有 pinball_ratio < 1 且覆盖率达标才认为区间「有信息量」；
- 样本不足（<30）时 interval_usable=false，绝不把经验包络写成置信区间；
- 所有输出 decision_usable=false、release_allowed=false，需现场 ≥8 周真实数据与签字解锁。
"""
from __future__ import annotations

import math
from typing import Any, Callable, Mapping, Sequence

from ..analytics.significance import paired_ab_test

DEFAULT_ALPHA = 0.1  # 名义 90% 区间（τ=0.05 / 0.95）
MIN_CONFORMAL_SAMPLES = 30
MIN_EVAL_SAMPLES = 10
MAX_HIGH_MULTIPLIER = 5.0
MIN_LOW_MULTIPLIER = 0.5


def _quantile(values: Sequence[float], q: float) -> float:
    if not values:
        raise ValueError("空样本无法计算分位数")
    ordered = sorted(values)
    pos = min(len(ordered) - 1, max(0, math.ceil((len(ordered) + 1) * q) - 1))
    return ordered[pos]


def _rolling_mean_predict(history: Sequence[float]) -> float:
    if not history:
        return 0.0
    return sum(history[-14:]) / len(history[-14:])


def _pinball(actual: float, low: float, high: float, tau_low: float, tau_high: float) -> tuple[float, float]:
    denom = abs(actual) if abs(actual) > 1e-9 else 1.0
    l = max(tau_low * (actual - low), -(1.0 - tau_low) * (actual - low)) / denom
    h = max(tau_high * (actual - high), -(1.0 - tau_high) * (actual - high)) / denom
    return l, h


def calibrate_conformal_interval(
    series: Sequence[float],
    *,
    horizon: int = 1,
    alpha: float = DEFAULT_ALPHA,
    min_conformal_samples: int = MIN_CONFORMAL_SAMPLES,
    min_eval_samples: int = MIN_EVAL_SAMPLES,
    min_low_multiplier: float = MIN_LOW_MULTIPLIER,
    max_high_multiplier: float = MAX_HIGH_MULTIPLIER,
    point_predictor: Callable[[Sequence[float]], float] | None = None,
    eval_fraction: float = 0.25,
) -> dict[str, Any]:
    """滚动留出保形区间校准；校准窗与评估窗按时间分离。"""
    values = [float(v) for v in series if v is not None and math.isfinite(float(v))]
    n = len(values)
    predict = point_predictor or _rolling_mean_predict
    result: dict[str, Any] = {
        "method": "split_conformal_multiplicative_residual_quantile",
        "alpha": alpha,
        "tau_low": alpha / 2.0,
        "tau_high": 1.0 - alpha / 2.0,
        "nominal_coverage": 1.0 - alpha,
        "sample_size": n,
        "min_conformal_samples": min_conformal_samples,
        "interval_usable": False,
        "decision_usable": False,
        "release_allowed": False,
        "requires_confirmation": True,
    }
    if n < min_conformal_samples + min_eval_samples + horizon + 1:
        return {**result, "reason": "INSUFFICIENT_ROLLING_ORIGIN_SAMPLES"}
    split = max(min_conformal_samples, int(n * (1.0 - eval_fraction)))
    if n - split - horizon < min_eval_samples:
        return {**result, "reason": "INSUFFICIENT_HELD_OUT_EVAL_SAMPLES"}

    ratios: list[float] = []
    for idx in range(14, split - horizon + 1):
        pred = predict(values[:idx])
        if pred <= 1e-9:
            continue
        actual = values[idx + horizon - 1]
        if actual <= 0:
            continue
        ratios.append(actual / pred)
    if len(ratios) < min_conformal_samples:
        return {**result, "conformal_samples": len(ratios), "reason": "INSUFFICIENT_VALID_CONFORMAL_RESIDUALS"}

    q_low = math.ceil((len(ratios) + 1) * (alpha / 2.0)) / (len(ratios) + 1)
    q_high = math.ceil((len(ratios) + 1) * (1.0 - alpha / 2.0)) / (len(ratios) + 1)
    low_pct = round(max(min_low_multiplier, _quantile(ratios, q_low)), 6)
    high_pct = round(min(max_high_multiplier, _quantile(ratios, q_high)), 6)
    if high_pct < low_pct:
        return {**result, "conformal_samples": len(ratios), "reason": "DEGENERATE_QUANTILE_ORDER"}

    eval_cover = 0
    eval_total = 0
    pin_low: list[float] = []
    pin_high: list[float] = []
    pin_point_low: list[float] = []
    pin_point_high: list[float] = []
    for idx in range(split, n - horizon + 1):
        pred = predict(values[:idx])
        if pred <= 1e-9:
            continue
        actual = values[idx + horizon - 1]
        if actual <= 0:
            continue
        lo, hi = pred * low_pct, pred * high_pct
        eval_total += 1
        if lo <= actual <= hi:
            eval_cover += 1
        pl, ph = _pinball(actual, lo, hi, alpha / 2.0, 1.0 - alpha / 2.0)
        ppl, pph = _pinball(actual, pred, pred, alpha / 2.0, 1.0 - alpha / 2.0)
        pin_low.append(pl)
        pin_high.append(ph)
        pin_point_low.append(ppl)
        pin_point_high.append(pph)
    if eval_total < min_eval_samples:
        return {**result, "conformal_samples": len(ratios), "eval_samples": eval_total, "reason": "INSUFFICIENT_VALID_EVAL_SAMPLES"}

    coverage = eval_cover / eval_total
    min_coverage = max(0.0, (1.0 - alpha) - 0.05)
    pinball_mean = (sum(pin_low) + sum(pin_high)) / (2 * eval_total)
    pinball_point_mean = (sum(pin_point_low) + sum(pin_point_high)) / (2 * eval_total)
    pinball_ratio = (pinball_mean / pinball_point_mean) if pinball_point_mean > 1e-12 else None
    clipped = low_pct <= min_low_multiplier or high_pct >= max_high_multiplier
    usable = bool(
        pinball_ratio is not None
        and pinball_ratio < 1.0
        and coverage >= min_coverage
        and not clipped
    )
    return {
        **result,
        "conformal_samples": len(ratios),
        "eval_samples": eval_total,
        "q_low_correction": round(q_low, 6),
        "q_high_correction": round(q_high, 6),
        "low_pct": low_pct,
        "high_pct": high_pct,
        "multiplier_clipped": clipped,
        "empirical_coverage": round(coverage, 6),
        "min_coverage": round(min_coverage, 6),
        "pinball_mean": round(pinball_mean, 6),
        "pinball_point_mean": round(pinball_point_mean, 6),
        "pinball_ratio_to_point": round(pinball_ratio, 6) if pinball_ratio is not None else None,
        "interval_usable": usable,
        "reason": "INFORMATIVE_CONFORMAL_INTERVAL" if usable else "PINBALL_NOT_BETTER_THAN_POINT_OR_CLIPPED",
    }


def compare_forecast_models(
    actual: Sequence[float],
    candidates: Mapping[str, Sequence[float]],
    *,
    min_paired_samples: int = 30,
    alpha: float = 0.05,
    seed: int = 42,
) -> dict[str, Any]:
    """按真实留出成对样本做多模型对比；统计功效不足时拒绝选优。"""
    models = {
        name: [float(v) for v in preds]
        for name, preds in candidates.items()
        if len(preds) == len(actual)
    }
    if not models or not actual:
        return {"selected_model": None, "decision_usable": False, "reason": "NO_PAIRED_CANDIDATES"}
    n = len(actual)
    errors = {
        name: [abs(a - p) for a, p in zip(actual, preds)]
        for name, preds in models.items()
    }
    wmape = {
        name: round(sum(e) / sum(abs(a) for a in actual), 6) if sum(abs(a) for a in actual) > 0 else None
        for name, e in errors.items()
    }
    best = min(wmape, key=lambda name: wmape[name] if wmape[name] is not None else float("inf"))
    if n < min_paired_samples:
        return {
            "selected_model": None,
            "best_descriptive_model": best,
            "paired_sample_size": n,
            "min_paired_samples": min_paired_samples,
            "wmape": wmape,
            "statistical_gate_passed": False,
            "decision_usable": False,
            "release_allowed": False,
            "reason": "INSUFFICIENT_PAIRED_SAMPLES",
        }
    runner_up = min(
        (name for name in wmape if name != best),
        key=lambda name: wmape[name] if wmape[name] is not None else float("inf"),
        default=None,
    )
    comparison = None
    if runner_up:
        comparison = paired_ab_test(
            errors[runner_up], errors[best],
            alpha=alpha, min_samples=min_paired_samples, seed=seed,
            higher_is_better=False,
        )
    gate_passed = bool(comparison and comparison["statistical_conclusion_allowed"] and comparison["significant"])
    return {
        "selected_model": best if gate_passed else None,
        "best_descriptive_model": best,
        "paired_sample_size": n,
        "min_paired_samples": min_paired_samples,
        "wmape": wmape,
        "significance_vs_runner_up": comparison,
        "statistical_gate_passed": gate_passed,
        "decision_usable": False,
        "release_allowed": False,
        "requires_confirmation": True,
        "reason": "SIGNIFICANT_PAIRED_ADVANTAGE" if gate_passed else "NO_SIGNIFICANT_ADVANTAGE",
    }
