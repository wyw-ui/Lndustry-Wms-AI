"""CQR + ACI 可选区间后端（第99轮，默认关闭，统计功效与稀疏尺度双门禁）。

回应「CQR+ACI 仍是离线回放原型，未接入 forecast_demand」的结构性上限：
- 提供 forecast_demand 可消费的**可选**区间后端数据通路，默认关闭，
  不改变现有 split conformal 契约与任何预测值；
- 统计功效门禁：仅接受 `dataset_origin=real_execution` 且 ≥56 天（≥8 周）
  真实日观察序列；显式拒绝 synthetic / simulated / rehearsal / offline_sample；
- 稀疏尺度爆炸防护：对零值占比与峰值/中位非零比设置守卫，防止 CQR/ACI
  直接应用于稀疏序列时产生尺度爆炸区间；
- 即使回放指标达标，`interval_usable` 仍恒为 False：条件覆盖需 ≥8 周真实
  出库序列校准、高风险 SKU/高峰期分层评审与 G-4 现场签字。
"""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

from .cqr_aci_replay import cqr_aci_offline_replay

MIN_REAL_DAYS = 56
MAX_ZERO_FRACTION = 0.90
MAX_PEAK_TO_MEDIAN = 50.0
ALLOWED_ORIGINS = frozenset({"real_execution"})


def _sparsity_diagnostics(values: Sequence[float]) -> dict[str, Any]:
    n = len(values)
    zeros = sum(1 for v in values if v <= 1e-9)
    positives = sorted(v for v in values if v > 1e-9)
    median = positives[len(positives) // 2] if positives else 0.0
    peak = positives[-1] if positives else 0.0
    ratio = peak / median if median > 1e-9 else math.inf
    zero_fraction = zeros / n if n else 1.0
    return {
        "observations": n,
        "zero_fraction": round(zero_fraction, 6),
        "peak_to_positive_median": round(ratio, 6) if math.isfinite(ratio) else None,
        "zero_fraction_exceeds_guard": zero_fraction > MAX_ZERO_FRACTION,
        "scale_explosion_risk": (
            (not math.isfinite(ratio)) or ratio > MAX_PEAK_TO_MEDIAN or zero_fraction > MAX_ZERO_FRACTION
        ),
    }


def cqr_aci_interval_backend(
    series: Sequence[float],
    *,
    enabled: bool = False,
    dataset_origin: str = "unknown",
    policy: Mapping[str, Any] | None = None,
    alpha: float = 0.2,
    gamma: float = 0.01,
) -> dict[str, Any]:
    """forecast_demand 可选 CQR+ACI 区间后端；默认关闭且永不点亮 interval_usable。"""
    out: dict[str, Any] = {
        "method": "cqr_plus_aci_optional_interval_backend",
        "evidence_layer": "L1",
        "enabled": bool(enabled),
        "backend_status": "disabled_by_default",
        "dataset_origin": dataset_origin,
        "min_real_days": MIN_REAL_DAYS,
        "conditional_coverage_guaranteed": False,
        "interval_usable": False,
        "decision_usable": False,
        "release_allowed": False,
        "upgrade_ready": False,
        "evidence_chain_eligible": False,
        "requires_confirmation": True,
        "site_unlock_prerequisites": [
            "≥8 周客户真实出库序列（real_execution，不得为合成/演练/离线样例）",
            "高风险 SKU 与需求高峰期的条件覆盖分层校准",
            "G-4 现场真实数据签字与业务专家评审分位数特征、ACI 步长 gamma",
        ],
    }
    if not enabled:
        return out
    clean = [float(v) for v in series if v is not None and math.isfinite(float(v)) and float(v) >= 0]
    sparsity = _sparsity_diagnostics(clean)
    out["sparsity_diagnostics"] = sparsity
    if dataset_origin not in ALLOWED_ORIGINS:
        return {**out, "backend_status": "blocked_by_statistical_power_gate",
                "reason": "NON_REAL_DATASET_ORIGIN_REJECTED"}
    if len(clean) < MIN_REAL_DAYS:
        return {**out, "backend_status": "blocked_by_statistical_power_gate",
                "reason": "INSUFFICIENT_REAL_DAYS_LT_8_WEEKS"}
    if sparsity["scale_explosion_risk"]:
        return {**out, "backend_status": "blocked_by_sparsity_guard",
                "reason": "SPARSE_OR_HEAVY_TAILED_SERIES_SCALE_EXPLOSION_RISK"}
    replay = cqr_aci_offline_replay(clean, alpha=alpha, gamma=gamma, policy=policy)
    out.update({
        "backend_status": "replayed_l1_only",
        "replay_status": replay.get("replay_status"),
        "replay_reason": replay.get("reason"),
        "empirical_coverage": replay.get("empirical_coverage"),
        "pinball_ratio_to_fixed_cqr": replay.get("pinball_ratio_to_fixed_cqr"),
        "alpha_final": replay.get("alpha_final"),
        "quantile_regressor_dependency": replay.get("quantile_regressor_dependency"),
        "reason": "L1_OPTIONAL_BACKEND_ONLY_SITE_CALIBRATION_AND_G4_SIGNATURE_REQUIRED",
    })
    return out
