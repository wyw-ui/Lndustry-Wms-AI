"""CQR + ACI 组合离线回放只读框架（第97轮，L1 机制预备）。

- CQR 部分：白名单 SciPy linprog 精确最小化 pinball 损失拟合上下条件分位数回归器，
  校准窗滚动留出计算非一致性分数 s_i = max(q_lo - y_i, y_i - q_hi)；
- ACI 部分：评估窗按标准更新 α_t ← α_t + γ(α - err_t) 在线自适应目标未覆盖率，
  在当前 α_t 下取 CQR 非一致性分数分位数作为校正量并同步重拟合分位数水平；
- 校准窗与评估窗严格时间分离，不使用未来数据；
- 仅离线回放机制验证：条件覆盖仅近似、在线渐近保证≠有限样本精确覆盖、
  不接入 split conformal 或生产预测工具、不点亮 interval_usable/decision_usable/
  release_allowed/upgrade_ready/evidence_chain_eligible；
- 现场解锁前提：≥8 周客户真实出库序列 + G-4 签字 + 业务专家评审分位数特征与 γ。
"""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

from ..optimization.solver_policy import probe_optional_dependency
from .conformal_quantile_regression import (
    MIN_CALIBRATION_SAMPLES,
    WARMUP,
    _features,
    _fit_quantile_regressor,
    _predict,
)
from .interval_calibration import _pinball, _quantile, DEFAULT_ALPHA, MIN_EVAL_SAMPLES
from .sequential_conformal import MAX_ALPHA, MIN_ALPHA, DEFAULT_GAMMA

MIN_ALPHA = MIN_ALPHA
MAX_ALPHA = MAX_ALPHA
DEFAULT_FIT_STRIDE = 7


def cqr_aci_offline_replay(
    series: Sequence[float],
    *,
    alpha: float = DEFAULT_ALPHA,
    gamma: float = DEFAULT_GAMMA,
    eval_fraction: float = 0.25,
    fit_stride: int = DEFAULT_FIT_STRIDE,
    policy: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """CQR + ACI 组合离线回放；仅 L1 机制，不授予现场决策权。"""
    values = [float(v) for v in series if v is not None and math.isfinite(float(v))]
    n = len(values)
    result: dict[str, Any] = {
        "method": "cqr_plus_aci_offline_replay_probe",
        "evidence_layer": "L1",
        "alpha": alpha,
        "gamma": gamma,
        "fit_stride": fit_stride,
        "aci_update_rule": "alpha_t <- clamp(alpha_t + gamma * (alpha - err_t), MIN_ALPHA, MAX_ALPHA)",
        "exchangeability_required": False,
        "conditional_coverage_guaranteed": False,
        "finite_sample_conditional_coverage": False,
        "online_asymptotic_only": True,
        "split_conformal_module_unchanged": True,
        "interval_usable": False,
        "decision_usable": False,
        "release_allowed": False,
        "upgrade_ready": False,
        "evidence_chain_eligible": False,
        "requires_confirmation": True,
        "site_unlock_prerequisites": [
            "≥8 周客户真实出库序列",
            "G-4 现场真实数据签字",
            "业务专家评审分位数回归特征与 ACI 步长 gamma",
        ],
    }
    if not (0.0 < alpha < 0.5) or not (0.0 < gamma <= 0.2) or fit_stride < 1:
        return {**result, "reason": "INVALID_REPLAY_PARAMETERS"}
    if n < MIN_CALIBRATION_SAMPLES + MIN_EVAL_SAMPLES + WARMUP + 2:
        return {**result, "reason": "INSUFFICIENT_ROLLING_ORIGIN_SAMPLES"}

    spec = ((policy or {}).get("optional_dependencies") or {}).get("scipy") or {}
    pin = str(spec.get("pinned_version") or "1.15.2")
    probe = probe_optional_dependency("scipy", pin, str(spec.get("import_module") or "scipy.optimize"))
    result["quantile_regressor_dependency"] = probe
    if probe["status"] != "available_pinned":
        return {**result, "replay_status": "unavailable_missing_dependency",
                "reason": "WHITELISTED_SCIPY_UNAVAILABLE"}
    from scipy.optimize import linprog  # noqa: PLC0415 - 白名单固定版本已探测

    split = max(MIN_CALIBRATION_SAMPLES + WARMUP, int(n * (1.0 - eval_fraction)))
    if n - split < MIN_EVAL_SAMPLES:
        return {**result, "reason": "INSUFFICIENT_HELD_OUT_EVAL_SAMPLES"}

    def _fit_pair(t: int, tau_lo: float, tau_hi: float) -> tuple[list[float], list[float]] | None:
        rows = [_features(values[:i]) for i in range(WARMUP, t)]
        actuals = values[WARMUP:t]
        lo = _fit_quantile_regressor(rows, actuals, tau_lo, linprog)
        hi = _fit_quantile_regressor(rows, actuals, tau_hi, linprog)
        return (lo, hi) if lo is not None and hi is not None else None

    scores: list[float] = []
    cached_pair: tuple[int, tuple[list[float], list[float]] | None] | None = None

    def _pair_at(t: int, tau_lo: float, tau_hi: float) -> tuple[list[float], list[float]] | None:
        nonlocal cached_pair
        # 刻度对齐：同一分位水平下每 fit_stride 步重拟合一次，减少离线回放开销。
        key = t // fit_stride
        if cached_pair is not None and cached_pair[0] == key and abs(tau_lo - alpha / 2.0) < 1e-12:
            return cached_pair[1]
        pair = _fit_pair(t, tau_lo, tau_hi)
        cached_pair = (key, pair)
        return pair

    # 校准窗逐时刻累计非一致性分数，分位数回归器每 fit_stride 步重拟合一次。
    for t in range(WARMUP + 6, split):
        pair = _pair_at(t, alpha / 2.0, 1.0 - alpha / 2.0)
        if pair is None:
            continue
        x = _features(values[:t])
        q_lo, q_hi = _predict(pair[0], x), _predict(pair[1], x)
        if q_lo > q_hi + 1e-9:
            continue
        scores.append(max(q_lo - values[t], values[t] - q_hi))
    if len(scores) < MIN_CALIBRATION_SAMPLES:
        return {**result, "calibration_samples": len(scores), "reason": "INSUFFICIENT_VALID_CQR_SCORES"}

    alpha_t = float(alpha)
    covered = 0
    total = 0
    pin_aci: list[float] = []
    pin_cqr_fixed: list[float] = []
    alpha_trace: list[float] = []
    q_base = _quantile(scores, min(0.999, 1.0 - alpha))
    for t in range(split, n):
        tau_lo, tau_hi = alpha_t / 2.0, 1.0 - alpha_t / 2.0
        pair = _fit_pair(t, tau_lo, tau_hi)
        if pair is None:
            continue
        x = _features(values[:t])
        q_corr = _quantile(scores, min(0.999, 1.0 - alpha_t))
        lo, hi = _predict(pair[0], x) - q_corr, _predict(pair[1], x) + q_corr
        if lo > hi + 1e-9:
            continue
        actual = values[t]
        miss = 0.0 if lo <= actual <= hi else 1.0
        covered += int(miss == 0.0)
        total += 1
        alpha_trace.append(round(alpha_t, 6))
        pl, ph = _pinball(actual, lo, hi, tau_lo, tau_hi)
        pin_aci.append(pl + ph)
        # 固定 α 的纯 CQR 参照：同一拟合分位数 + 基准 CQR 校正量。
        fl, fh = _predict(pair[0], x) - q_base, _predict(pair[1], x) + q_base
        fpl, fph = _pinball(actual, fl, fh, tau_lo, tau_hi)
        pin_cqr_fixed.append(fpl + fph)
        candidate = alpha_t + gamma * (alpha - miss)
        if not math.isfinite(candidate):
            return {**result, "eval_samples": total, "reason": "ACI_ALPHA_NONFINITE"}
        alpha_t = min(MAX_ALPHA, max(MIN_ALPHA, candidate))
        if not (MIN_ALPHA <= alpha_t <= MAX_ALPHA):
            return {**result, "eval_samples": total, "reason": "ACI_ALPHA_BOUND_GUARD_VIOLATION"}
    if total < MIN_EVAL_SAMPLES:
        return {**result, "eval_samples": total, "reason": "INSUFFICIENT_VALID_CQR_ACI_EVAL"}

    aci_mean = sum(pin_aci) / total
    fixed_mean = sum(pin_cqr_fixed) / total
    return {
        **result,
        "replay_status": "cqr_plus_aci_offline_replayed",
        "calibration_samples": len(scores),
        "eval_samples": total,
        "empirical_coverage": round(covered / total, 6),
        "alpha_initial": alpha,
        "alpha_final": alpha_trace[-1],
        "alpha_min": round(min(alpha_trace), 6),
        "alpha_max": round(max(alpha_trace), 6),
        "alpha_bound_guard": {
            "alpha_min": MIN_ALPHA,
            "alpha_max": MAX_ALPHA,
            "clamped_within_bounds": bool(all(MIN_ALPHA <= a <= MAX_ALPHA for a in alpha_trace)),
        },
        "pinball_mean_cqr_aci": round(aci_mean, 6),
        "pinball_mean_fixed_cqr": round(fixed_mean, 6),
        "pinball_ratio_to_fixed_cqr": round(aci_mean / fixed_mean, 6) if fixed_mean > 1e-12 else None,
        "reason": "L1_CQR_PLUS_ACI_REPLAY_ONLY_SITE_UNLOCK_REQUIRED",
    }
