"""P3-15 收益函数 A/B 回测统计显著性（纯标准库实现，无 scipy 依赖）。

口径纪律：
- 只有成对样本（同一个业务对象执行前/后，或同一批订单 A/B 得分）才能做显著性检验；
- simulation 来源单独分组，不冒充真实执行收益；
- 样本量不足时明确 statistical_conclusion_allowed=false，不给"显著"结论；
- 输出均值差、95% 置信区间（bootstrap 百分位）、双侧 t 检验 p 值、Cohen's d 效应量。
"""
from __future__ import annotations

import math
import random
from typing import Any, Mapping, Sequence


def _betacf(a: float, b: float, x: float) -> float:
    """正则化不完全 beta 连分式（Numerical Recipes Lentz 法）。"""
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < 1e-30:
        d = 1e-30
    d = 1.0 / d
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-30:
            d = 1e-30
        c = 1.0 + aa / c
        if abs(c) < 1e-30:
            c = 1e-30
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-30:
            d = 1e-30
        c = 1.0 + aa / c
        if abs(c) < 1e-30:
            c = 1e-30
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3e-12:
            break
    return h


def _betai(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _t_two_sided_p(t_stat: float, df: float) -> float:
    """双侧 t 检验 p 值。"""
    if df <= 0:
        return 1.0
    x = df / (df + t_stat * t_stat)
    return min(1.0, max(0.0, _betai(df / 2.0, 0.5, x)))


def paired_ab_test(
    baseline: Sequence[float],
    candidate: Sequence[float],
    *,
    alpha: float = 0.05,
    min_samples: int = 10,
    recommended_samples: int = 30,
    higher_is_better: bool = False,
    bootstrap_iterations: int = 2000,
    seed: int = 42,
) -> dict[str, Any]:
    """配对样本显著性检验：candidate - baseline 的均值差与改进方向。"""
    if len(baseline) != len(candidate):
        raise ValueError("A/B 成对样本长度必须一致")
    pairs = [
        (float(a), float(b)) for a, b in zip(baseline, candidate)
        if a is not None and b is not None and math.isfinite(float(a)) and math.isfinite(float(b))
    ]
    n = len(pairs)
    if n < 2:
        return {
            "sample_size": n,
            "alpha": alpha,
            "min_samples": min_samples,
            "recommended_samples": recommended_samples,
            "significant": False,
            "statistical_conclusion_allowed": False,
            "power_status": "insufficient_power",
            "reason": "有效成对样本不足 2 条，无法计算方差与显著性",
            "higher_is_better": higher_is_better,
        }
    diffs = [b - a for a, b in pairs]
    mean_diff = sum(diffs) / n
    variance = sum((d - mean_diff) ** 2 for d in diffs) / (n - 1)
    sd_diff = math.sqrt(variance)
    t_stat = (mean_diff / (sd_diff / math.sqrt(n))) if sd_diff > 0 else (0.0 if mean_diff == 0 else math.copysign(float("inf"), mean_diff))
    p_value = 0.0 if math.isinf(t_stat) else _t_two_sided_p(t_stat, n - 1)
    cohen_d = (mean_diff / sd_diff) if sd_diff > 0 else 0.0

    rng = random.Random(seed)
    boot_means: list[float] = []
    boot_pct: list[float] = []
    for _ in range(max(100, int(bootstrap_iterations))):
        # 第 91 轮 D3：分子（成对差值均值）与分母（基线均值）必须来自同一次
        # bootstrap 重采样索引；旧实现各抽一次独立样本，导致改善率 CI 口径失真。
        indices = [rng.randrange(n) for _ in range(n)]
        m = sum(diffs[i] for i in indices) / n
        boot_means.append(m)
        boot_base_mean = sum(pairs[i][0] for i in indices) / n
        if boot_base_mean != 0:
            boot_pct.append(m / abs(boot_base_mean) * 100)
    boot_means.sort()
    boot_pct.sort()

    def percentile(values: list[float], q: float) -> float:
        if not values:
            return 0.0
        idx = min(len(values) - 1, max(0, int((len(values) - 1) * q)))
        return round(values[idx], 6)

    adequate = n >= min_samples
    significant = bool(adequate and p_value < alpha)
    improvement = mean_diff > 0 if higher_is_better else mean_diff < 0
    if not adequate:
        interpretation = f"样本量 {n} < 最低要求 {min_samples}，仅作描述性对比，不得宣称显著"
    elif significant:
        interpretation = "候选方案在给定显著性水平下显著优于基线" if improvement else "候选方案显著劣于基线"
    else:
        interpretation = "无统计显著差异，不得据此宣称收益提升"
    return {
        "sample_size": n,
        "alpha": alpha,
        "min_samples": min_samples,
        "recommended_samples": recommended_samples,
        "mean_diff": round(mean_diff, 6),
        "mean_diff_pct": round(
            mean_diff / (sum(a for a, _ in pairs) / n) * 100, 4
        ) if sum(a for a, _ in pairs) != 0 else None,
        "sd_diff": round(sd_diff, 6),
        "t_stat": round(t_stat, 6) if math.isfinite(t_stat) else None,
        "df": n - 1,
        "p_value": round(p_value, 6),
        "cohen_d": round(cohen_d, 6),
        "ci95_mean_diff": [percentile(boot_means, 0.025), percentile(boot_means, 0.975)],
        # 基线均值恒为 0 时改善率无定义，返回 None 而不是伪 0 区间。
        "ci95_improvement_pct": (
            [percentile(boot_pct, 0.025), percentile(boot_pct, 0.975)] if boot_pct else None
        ),
        "significant": significant,
        "statistical_conclusion_allowed": adequate,
        # P3-C：明确输出统计功效状态，避免真实执行小样本被误读为"A/B 已验证"。
        "power_status": "sufficient" if adequate else "insufficient_power",
        "power_note": (
            f"成对样本 {n} < 最低门槛 {min_samples}，统计功效不足（insufficient_power）；"
            f"仅作描述性展示，建议累计 ≥{recommended_samples} 对后再做结论"
            if not adequate else f"成对样本 {n} ≥ 最低门槛 {min_samples}，具备基础统计功效"
        ),
        "higher_is_better": higher_is_better,
        "interpretation": interpretation,
        "sample_size_note": (
            f"当前 {n} 对；建议累计 ≥{recommended_samples} 对再做正式结论（bootstrap={bootstrap_iterations}）"
        ),
    }


def analyze_baseline_significance(
    pairs: Sequence[Mapping[str, Any]],
    *,
    metric_map: Mapping[str, str] | None = None,
    higher_is_better: frozenset[str] = frozenset({"slotting_turnover"}),
    min_samples: int = 10,
) -> dict[str, Any]:
    """按 (metric, source) 分组做配对显著性；simulation 与 real_execution 永不混算。"""
    metric_map = metric_map or {
        "pick_path_distance": "pick_path_saving_pct",
        "pick_path_minutes": "pick_path_saving_pct",
        "wave_distance": "wave_distance_saving_pct",
        "wave_minutes": "wave_distance_saving_pct",
        "slotting_turnover": "slotting_gain",
    }
    grouped: dict[tuple[str, str], list[tuple[float, float]]] = {}
    for row in pairs:
        metric = str(row.get("metric") or "")
        source = str(row.get("source") or "manual")
        try:
            before = float(row["before_value"])
            after = float(row["after_value"])
        except (TypeError, ValueError, KeyError):
            continue
        if not (math.isfinite(before) and math.isfinite(after)) or before <= 0:
            continue
        key = (metric_map.get(metric, metric), source)
        grouped.setdefault(key, []).append((before, after))
    results: list[dict[str, Any]] = []
    for (metric, source), values in sorted(grouped.items()):
        baseline = [a for a, _ in values]
        candidate = [b for _, b in values]
        stat = paired_ab_test(
            baseline, candidate,
            min_samples=min_samples,
            higher_is_better=metric in higher_is_better,
        )
        results.append({
            "metric": metric,
            "source": source,
            "is_real_execution": source == "real_execution",
            **stat,
        })
    return {
        "method": "paired_t_test_two_sided + bootstrap_percentile_ci95",
        "data_source": "ROI 成对基线（按 metric + source 分组，仿真与真实执行不混算）",
        "group_count": len(results),
        "results": results,
        "notes": [
            "显著性结论要求成对样本 ≥min_samples；不足时仅描述性展示，不给统计结论。",
            "source=simulation 只代表仿真口径，不得冒充真实执行收益。",
        ],
    }
