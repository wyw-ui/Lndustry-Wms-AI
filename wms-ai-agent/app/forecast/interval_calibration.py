"""保形分位数区间校准与多模型留出回测选择（第93/94轮，纯标准库）。

口径纪律：
- 保形分位数用时间外滚动留出残差，有限样本校正 q=ceil((n+1)*(1-α/2))/(n+1)，
  不以样本内分位数冒充统计区间；
- 点预测器在滚动均值与周季节+阻尼趋势之间按校准窗内滚动留出成对误差选优，
  绝不使用评估窗信息；
- 校准窗与评估窗按时间严格分离，评估相对 pinball loss 与零宽点预测参照对比，
  只有 pinball_ratio < 1、覆盖率达标且校准→评估无实质分布漂移才认为区间「有信息量」；
- 显式披露 split conformal 的交换性假设：漂移序列下仅提供边际覆盖，
  不保证条件覆盖，序列共形尚未实现；
- 分布漂移诊断同时检验残差比率均值与原始目标水平比，避免自适应滚动预测器
  吸收阶跃后掩盖校准窗→评估窗的非平稳性；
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


def _seasonal_trend_predict(history: Sequence[float], horizon: int = 1) -> float:
    """纯标准库周季节 + 阻尼趋势点预测；不足 4 周历史时退回滚动均值。"""
    if len(history) < 28:
        return _rolling_mean_predict(history)
    window = history[-56:]
    length = len(window)
    n_weeks = length // 7
    week_means = [
        sum(window[i * 7:(i + 1) * 7]) / 7.0
        for i in range(n_weeks)
    ]
    # 季节因子：按相位对周均值归一化，并钳制避免小样本极端放大。
    season_factors = [1.0] * 7
    for phase in range(7):
        samples = [
            window[week * 7 + phase] / week_means[week]
            for week in range(n_weeks)
            if week_means[week] > 1e-9
        ]
        if samples:
            season_factors[phase] = min(1.6, max(0.6, sum(samples) / len(samples)))
    level_samples = [
        window[idx] / season_factors[idx % 7]
        for idx in range(length - 28, length)
        if season_factors[idx % 7] > 1e-9
    ]
    level = sum(level_samples) / len(level_samples) if level_samples else _rolling_mean_predict(history)
    slope = 0.0
    if len(week_means) >= 3 and week_means[0] > 1e-9:
        raw_slope = (week_means[-1] - week_means[0]) / (len(week_means) - 1)
        slope = min(0.15 * level, max(-0.15 * level, raw_slope))
    target_pos = len(history) + max(1, int(horizon)) - 1
    days_from_window_end = target_pos - (length - 1)
    weeks_ahead = max(0.0, days_from_window_end / 7.0)
    damping = 0.8
    trend_component = slope * (1.0 - damping ** weeks_ahead) / (1.0 - damping) if slope else 0.0
    return max(0.0, (level + trend_component) * season_factors[target_pos % 7])


def _choose_point_predictor(
    values: Sequence[float], split: int, horizon: int, min_origin_samples: int = 20
) -> tuple[Callable[[Sequence[float]], float], dict[str, Any]]:
    """仅在校准窗内按滚动留出成对误差选点预测器；不访问评估窗。"""
    errors_rolling: list[float] = []
    errors_seasonal: list[float] = []
    for idx in range(28, split - horizon + 1):
        pred_r = _rolling_mean_predict(values[:idx])
        pred_s = _seasonal_trend_predict(values[:idx], horizon=horizon)
        actual = values[idx + horizon - 1]
        if pred_r <= 1e-9 or pred_s <= 1e-9 or actual <= 0:
            continue
        errors_rolling.append(abs(actual - pred_r) / actual)
        errors_seasonal.append(abs(actual - pred_s) / actual)
    if len(errors_rolling) < min_origin_samples:
        return _rolling_mean_predict, {
            "selected": "rolling_mean_14d",
            "reason": "INSUFFICIENT_PAIRED_ORIGIN_SAMPLES",
            "paired_origins": len(errors_rolling),
        }
    wmape_r = sum(errors_rolling) / len(errors_rolling)
    wmape_s = sum(errors_seasonal) / len(errors_seasonal)
    use_seasonal = wmape_s < wmape_r * 0.98
    return (_seasonal_trend_predict if use_seasonal else _rolling_mean_predict), {
        "selected": "seasonal_trend_damped" if use_seasonal else "rolling_mean_14d",
        "reason": "CALIBRATION_WINDOW_PAIRED_WMAPE" if use_seasonal else "NO_MATERIAL_GAIN_OVER_ROLLING_MEAN",
        "paired_origins": len(errors_rolling),
        "wmape_rolling_mean": round(wmape_r, 6),
        "wmape_seasonal_trend": round(wmape_s, 6),
    }


def _pinball(actual: float, low: float, high: float, tau_low: float, tau_high: float) -> tuple[float, float]:
    denom = abs(actual) if abs(actual) > 1e-9 else 1.0
    loss_low = max(tau_low * (actual - low), -(1.0 - tau_low) * (actual - low)) / denom
    loss_high = max(tau_high * (actual - high), -(1.0 - tau_high) * (actual - high)) / denom
    return loss_low, loss_high


def calibrate_conformal_interval(
    series: Sequence[float],
    *,
    horizon: int = 1,
    alpha: float = DEFAULT_ALPHA,
    min_conformal_samples: int = MIN_CONFORMAL_SAMPLES,
    min_eval_samples: int = MIN_EVAL_SAMPLES,
    min_low_multiplier: float = MIN_LOW_MULTIPLIER,
    max_high_multiplier: float = MAX_HIGH_MULTIPLIER,
    point_predictor: Callable[[Sequence[float]], float] | str | None = None,
    eval_fraction: float = 0.25,
) -> dict[str, Any]:
    """滚动留出保形区间校准；校准窗与评估窗按时间分离，显式披露交换性假设边界。"""
    values = [float(v) for v in series if v is not None and math.isfinite(float(v))]
    n = len(values)
    result: dict[str, Any] = {
        "method": "split_conformal_multiplicative_residual_quantile",
        "alpha": alpha,
        "tau_low": alpha / 2.0,
        "tau_high": 1.0 - alpha / 2.0,
        "nominal_coverage": 1.0 - alpha,
        "sample_size": n,
        "min_conformal_samples": min_conformal_samples,
        "exchangeability_assumption": "finite_sample_exchangeability_of_residuals",
        "coverage_guarantee_scope": "marginal_only_under_distribution_shift",
        "conditional_coverage_guaranteed": False,
        "distribution_shift_robust": False,
        "sequential_conformal_applied": False,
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

    if callable(point_predictor):
        predictor, selection = point_predictor, {
            "selected": "caller_injected", "reason": "EXPLICIT_CALLABLE", "paired_origins": 0
        }
        predictor_name = "caller_injected"
    elif point_predictor in (None, "auto"):
        predictor, selection = _choose_point_predictor(values, split, horizon)
        predictor_name = selection["selected"]
    elif point_predictor == "rolling_mean":
        predictor, selection = _rolling_mean_predict, {"selected": "rolling_mean_14d", "reason": "EXPLICIT", "paired_origins": 0}
        predictor_name = "rolling_mean_14d"
    elif point_predictor == "seasonal_trend":
        predictor, selection = _seasonal_trend_predict, {"selected": "seasonal_trend_damped", "reason": "EXPLICIT", "paired_origins": 0}
        predictor_name = "seasonal_trend_damped"
    else:
        return {**result, "reason": "UNKNOWN_POINT_PREDICTOR"}

    def _predict(history: Sequence[float]) -> float:
        if predictor_name == "seasonal_trend_damped":
            return predictor(history, horizon)  # type: ignore[call-arg]
        return predictor(history)

    ratios: list[float] = []
    for idx in range(14, split - horizon + 1):
        pred = _predict(values[:idx])
        if pred <= 1e-9:
            continue
        actual = values[idx + horizon - 1]
        if actual <= 0:
            continue
        ratios.append(actual / pred)
    if len(ratios) < min_conformal_samples:
        return {**result, "point_predictor_name": predictor_name, "point_predictor_selection": selection,
                "conformal_samples": len(ratios), "reason": "INSUFFICIENT_VALID_CONFORMAL_RESIDUALS"}

    q_low = math.ceil((len(ratios) + 1) * (alpha / 2.0)) / (len(ratios) + 1)
    q_high = math.ceil((len(ratios) + 1) * (1.0 - alpha / 2.0)) / (len(ratios) + 1)
    low_pct = round(max(min_low_multiplier, _quantile(ratios, q_low)), 6)
    high_pct = round(min(max_high_multiplier, _quantile(ratios, q_high)), 6)
    if high_pct < low_pct:
        return {**result, "point_predictor_name": predictor_name, "point_predictor_selection": selection,
                "conformal_samples": len(ratios), "reason": "DEGENERATE_QUANTILE_ORDER"}

    eval_cover = 0
    eval_total = 0
    eval_ratios: list[float] = []
    pin_low: list[float] = []
    pin_high: list[float] = []
    pin_point_low: list[float] = []
    pin_point_high: list[float] = []
    for idx in range(split, n - horizon + 1):
        pred = _predict(values[:idx])
        if pred <= 1e-9:
            continue
        actual = values[idx + horizon - 1]
        if actual <= 0:
            continue
        lo, hi = pred * low_pct, pred * high_pct
        eval_total += 1
        eval_ratios.append(actual / pred)
        if lo <= actual <= hi:
            eval_cover += 1
        pl, ph = _pinball(actual, lo, hi, alpha / 2.0, 1.0 - alpha / 2.0)
        ppl, pph = _pinball(actual, pred, pred, alpha / 2.0, 1.0 - alpha / 2.0)
        pin_low.append(pl)
        pin_high.append(ph)
        pin_point_low.append(ppl)
        pin_point_high.append(pph)
    if eval_total < min_eval_samples:
        return {**result, "point_predictor_name": predictor_name, "point_predictor_selection": selection,
                "conformal_samples": len(ratios), "eval_samples": eval_total, "reason": "INSUFFICIENT_VALID_EVAL_SAMPLES"}

    coverage = eval_cover / eval_total
    min_coverage = max(0.0, (1.0 - alpha) - 0.05)
    pinball_mean = (sum(pin_low) + sum(pin_high)) / (2 * eval_total)
    pinball_point_mean = (sum(pin_point_low) + sum(pin_point_high)) / (2 * eval_total)
    pinball_ratio = (pinball_mean / pinball_point_mean) if pinball_point_mean > 1e-12 else None
    clipped = low_pct <= min_low_multiplier or high_pct >= max_high_multiplier
    cal_mean = sum(ratios) / len(ratios)
    eval_mean = sum(eval_ratios) / len(eval_ratios)
    shift_ratio = round(eval_mean / cal_mean, 6) if cal_mean > 1e-9 else None
    residual_shift_detected = shift_ratio is None or shift_ratio > 1.25 or shift_ratio < 0.8
    cal_level = sum(values[:split]) / split
    eval_window = values[split:]
    eval_level = sum(eval_window) / len(eval_window) if eval_window else 0.0
    level_shift_ratio = round(eval_level / cal_level, 6) if cal_level > 1e-9 else None
    level_shift_detected = level_shift_ratio is None or level_shift_ratio > 1.25 or level_shift_ratio < 0.8
    eval_shift_detected = residual_shift_detected or level_shift_detected
    half = max(1, len(ratios) // 2)
    early_mean = sum(ratios[:half]) / half
    late_mean = sum(ratios[half:]) / max(1, len(ratios) - half)
    cal_trend_ratio = round(late_mean / early_mean, 6) if early_mean > 1e-9 else None
    cal_nonstationary = cal_trend_ratio is None or cal_trend_ratio > 1.25 or cal_trend_ratio < 0.8
    exchangeability_violated = eval_shift_detected or cal_nonstationary
    usable = bool(
        pinball_ratio is not None
        and pinball_ratio < 1.0
        and coverage >= min_coverage
        and not clipped
        and not exchangeability_violated
    )
    reason = (
        "INFORMATIVE_CONFORMAL_INTERVAL_MARGINAL_ONLY" if usable
        else "EXCHANGEABILITY_VIOLATED_CALIBRATION_NONSTATIONARY" if cal_nonstationary
        else "EXCHANGEABILITY_VIOLATED_EVAL_SHIFT" if eval_shift_detected
        else "PINBALL_NOT_BETTER_THAN_POINT_OR_CLIPPED_OR_COVERAGE"
    )
    return {
        **result,
        "point_predictor_name": predictor_name,
        "point_predictor_selection": selection,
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
        "calibration_eval_ratio_shift": shift_ratio,
        "calibration_eval_level_ratio": level_shift_ratio,
        "eval_shift_detected": eval_shift_detected,
        "calibration_half_trend_ratio": cal_trend_ratio,
        "exchangeability_status": (
            "calibration_nonstationary" if cal_nonstationary
            else "eval_shift_detected" if eval_shift_detected
            else "no_material_shift_detected"
        ),
        "coverage_guarantee_downgraded": exchangeability_violated,
        "interval_usable": usable,
        "reason": reason,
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
        name: [abs(a - p) for a, p in zip(actual, preds, strict=False)]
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
