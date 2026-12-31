"""在线自适应保形区间只读原型（第95轮，纯标准库，L1 机制预备）。

回应复核意见「split conformal 仅边际覆盖、序列依赖下有限样本保证失效」：
- 实现 ACI（Adaptive Conformal Inference）风格的在线覆盖率自适应：
  逐时刻按上一时刻是否未覆盖调整名义 α_t，再用滚动残差比率分位数构造乘法区间；
- 不要求残差可交换性（exchangeability_required=false），但理论保证是
  **在线自适应/渐近口径**，不是有限样本精确覆盖，也不保证高风险样本的条件覆盖；
- CQR（Conformalized Quantile Regression）与分位数回归器未实现，显式披露；
- 独立只读原型，不接入 calibrate_conformal_interval、不改变现有 split conformal 契约，
  不点亮 interval_usable 之外的任何决策/发布/证据门禁；
- 现场解锁前提：≥8 周真实出库序列 + G-4 签字 + 业务专家确认在线自适应步长。
"""
from __future__ import annotations

import math
from typing import Any, Sequence

from .interval_calibration import (
    _pinball,
    _quantile,
    _rolling_mean_predict,
    _seasonal_trend_predict,
    DEFAULT_ALPHA,
    MIN_CONFORMAL_SAMPLES,
    MIN_EVAL_SAMPLES,
)

MIN_ALPHA = 0.02
MAX_ALPHA = 0.40
DEFAULT_GAMMA = 0.02
DEFAULT_RESIDUAL_WINDOW = 40


def adaptive_conformal_probe(
    series: Sequence[float],
    *,
    horizon: int = 1,
    alpha: float = DEFAULT_ALPHA,
    gamma: float = DEFAULT_GAMMA,
    residual_window: int = DEFAULT_RESIDUAL_WINDOW,
    min_conformal_samples: int = MIN_CONFORMAL_SAMPLES,
    min_eval_samples: int = MIN_EVAL_SAMPLES,
    eval_fraction: float = 0.25,
    point_predictor: str = "auto",
) -> dict[str, Any]:
    """滚动留出在线自适应保形区间；仅 L1 机制验证，不授予现场决策权。"""
    values = [float(v) for v in series if v is not None and math.isfinite(float(v))]
    n = len(values)
    result: dict[str, Any] = {
        "method": "adaptive_conformal_inference_multiplicative_residual_probe",
        "evidence_layer": "L1",
        "alpha": alpha,
        "gamma": gamma,
        "residual_window": residual_window,
        "exchangeability_required": False,
        "theoretical_guarantee_scope": "online_adaptive_asymptotic_not_finite_sample_exact",
        "conditional_coverage_guaranteed": False,
        "cqr_applied": False,
        "quantile_regressor_applied": False,
        "split_conformal_module_unchanged": True,
        "aci_online_adaptation_applied": True,
        "interval_usable": False,
        "decision_usable": False,
        "release_allowed": False,
        "upgrade_ready": False,
        "evidence_chain_eligible": False,
        "requires_confirmation": True,
        "site_unlock_prerequisites": [
            "≥8 周客户真实出库序列",
            "G-4 现场真实数据签字",
            "业务专家确认在线自适应步长 gamma 与风险容忍度",
        ],
    }
    if n < min_conformal_samples + min_eval_samples + horizon + 1:
        return {**result, "reason": "INSUFFICIENT_ROLLING_ORIGIN_SAMPLES"}
    split = max(min_conformal_samples, int(n * (1.0 - eval_fraction)))
    if n - split - horizon < min_eval_samples:
        return {**result, "reason": "INSUFFICIENT_HELD_OUT_EVAL_SAMPLES"}
    if not (0.0 < alpha < 0.5) or not (0.0 < gamma <= 0.2) or residual_window < 5:
        return {**result, "reason": "INVALID_ADAPTIVE_PARAMETERS"}

    def _predict(history: Sequence[float]) -> float:
        if point_predictor == "seasonal_trend":
            return _seasonal_trend_predict(history, horizon)
        if point_predictor == "auto" and len(history) >= 28:
            # 校准窗内选优仅用于机制原型；不访问评估窗。
            return _seasonal_trend_predict(history, horizon)
        return _rolling_mean_predict(history)

    ratios: list[float] = []
    for idx in range(14, split - horizon + 1):
        pred = _predict(values[:idx])
        actual = values[idx + horizon - 1]
        if pred > 1e-9 and actual > 0:
            ratios.append(actual / pred)
    if len(ratios) < min_conformal_samples:
        return {**result, "conformal_samples": len(ratios), "reason": "INSUFFICIENT_VALID_CONFORMAL_RESIDUALS"}

    alpha_t = float(alpha)
    covered = 0
    total = 0
    miss_count = 0
    pin_interval: list[float] = []
    pin_point: list[float] = []
    alpha_trace: list[float] = []
    low_factors: list[float] = []
    high_factors: list[float] = []
    for idx in range(split, n - horizon + 1):
        pred = _predict(values[:idx])
        actual = values[idx + horizon - 1]
        if pred <= 1e-9 or actual <= 0:
            continue
        window = ratios[-residual_window:] if ratios else []
        lo_factor = max(0.5, _quantile(window, alpha_t / 2.0))
        hi_factor = min(5.0, _quantile(window, 1.0 - alpha_t / 2.0))
        lo, hi = pred * lo_factor, pred * hi_factor
        is_covered = lo <= actual <= hi
        miss = 0.0 if is_covered else 1.0
        covered += int(is_covered)
        total += 1
        miss_count += int(miss)
        alpha_trace.append(round(alpha_t, 6))
        low_factors.append(round(lo_factor, 6))
        high_factors.append(round(hi_factor, 6))
        pl, ph = _pinball(actual, lo, hi, alpha_t / 2.0, 1.0 - alpha_t / 2.0)
        ppl, pph = _pinball(actual, pred, pred, alpha_t / 2.0, 1.0 - alpha_t / 2.0)
        pin_interval.append(pl + ph)
        pin_point.append(ppl + pph)
        ratios.append(actual / pred)
        # 标准 ACI 更新（Gibbs & Candès）：α_t ← α_t + γ(α - err_t)。
        # 未覆盖 err=1 时 α_t 下降 ⇒ 目标覆盖率 1-α_t 上升 ⇒ 分位数更靠外 ⇒ 区间放宽；
        # 覆盖 err=0 时 α_t 回升 ⇒ 区间逐步收紧。原 γ(miss-α) 方向相反会加剧未覆盖。
        candidate_alpha = alpha_t + gamma * (alpha - miss)
        if not math.isfinite(candidate_alpha):
            return {**result, "eval_samples": total, "reason": "ALPHA_UPDATE_NONFINITE"}
        alpha_t = min(MAX_ALPHA, max(MIN_ALPHA, candidate_alpha))
        # 显式边界断言：任何越界即视为实现缺陷，fail-closed 拒绝输出。
        if not (MIN_ALPHA <= alpha_t <= MAX_ALPHA):
            return {**result, "eval_samples": total, "reason": "ALPHA_BOUND_GUARD_VIOLATION"}
    if total < min_eval_samples:
        return {**result, "conformal_samples": len(ratios), "eval_samples": total,
                "reason": "INSUFFICIENT_VALID_EVAL_SAMPLES"}

    empirical_coverage = covered / total
    pin_mean = sum(pin_interval) / total
    pin_point_mean = sum(pin_point) / total
    pinball_ratio = (pin_mean / pin_point_mean) if pin_point_mean > 1e-12 else None
    return {
        **result,
        "conformal_samples": len(ratios) - total,
        "eval_samples": total,
        "empirical_coverage": round(empirical_coverage, 6),
        "miss_count": miss_count,
        "pinball_ratio_to_point": round(pinball_ratio, 6) if pinball_ratio is not None else None,
        "alpha_initial": alpha,
        "alpha_final": alpha_trace[-1],
        "alpha_min": round(min(alpha_trace), 6),
        "alpha_max": round(max(alpha_trace), 6),
        "alpha_bound_guard": {
            "alpha_min": MIN_ALPHA,
            "alpha_max": MAX_ALPHA,
            "clamped_within_bounds": bool(all(MIN_ALPHA <= a <= MAX_ALPHA for a in alpha_trace)),
        },
        "low_pct_final": low_factors[-1],
        "high_pct_final": high_factors[-1],
        "reason": "L1_ADAPTIVE_MECHANISM_ONLY_SITE_UNLOCK_REQUIRED",
    }
