"""间歇需求预测：Croston / SBA / TSB 与需求分档路由（评审 P0-2）。

背景：forecast_demand 主框架是「季节分解 + 滑动平均 + 经验包络」，对长尾/间歇
需求（大量零出库日、低销量 SKU）天然失效。本模块补齐 WMS 补货领域标配的间歇
需求方法，并给出可离线复跑的「方法对比矩阵」，用数据决定哪类 SKU 用哪种方法，
避免一种方法打天下。

方法（均为纯函数，不读配置、不读库）：
- Croston(1972)：需求发生时分别指数平滑「需求量 z」与「需求间隔 p」，预测 = z/p。
- SBA(Syntetos-Boylan 2005)：对 Croston 的有偏估计做 (1 - α/2) 修正。
- TSB(Teunter-Syntetos-Babai 2011)：用不同平滑系数分别估计需求大小(α)与需求发生概率(β)，
  预测 = p × z；对间歇需求比 Croston 更稳健。
- 简单均值（baseline）：包含零出库日的全窗口日均，作为对照基线。

需求分档（Syntetos-Boylan 分类，按 CV² 与 ADI 两个维度）：
- smooth（平滑）：CV² < 0.49 且 ADI < 1.32 → 用简单均值/季节分解
- erratic（波动）：CV² ≥ 0.49 且 ADI < 1.32 → 用 TSB
- intermittent（间歇）：CV² < 0.49 且 ADI ≥ 1.32 → 用 Croston/SBA
- lumpy（块状）：CV² ≥ 0.49 且 ADI ≥ 1.32 → 用 TSB

边界与诚实披露：
- 方法对比矩阵用「滚动留出」计算 WMAPE，样本不足时返回 insufficient，不伪造精度。
- 路由是「算法选择」，不是精度承诺；现场须用 ≥8 周真实历史重跑对比矩阵后再定档位阈值。
- 本模块不替代 forecast_demand 的已验收基线，默认关闭，仅在显式开启时提供候选方法。
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _variance(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    mu = _mean(values)
    return sum((value - mu) ** 2 for value in values) / (len(values) - 1)


def classify_demand(series: list[float]) -> dict[str, Any]:
    """Syntetos-Boylan 需求分档。

    ADI = 总期数 / 非零需求期数（Syntetos-Boylan 定义，含首段空白与零期）；
    CV² = 非零需求量变异系数。阈值 1.32/0.49 是领域经验值，现场可配置覆盖。
    """
    clean = [max(0.0, float(value)) for value in series]
    nz = [value for value in clean if value > 0]
    if not nz:
        return {
            "classification": "no_demand",
            "adi": None,
            "cv_squared": None,
            "zero_day_ratio": 1.0,
            "sample_days": len(clean),
            "reason": "窗口内无出库，无法分档",
        }
    adi = len(clean) / len(nz)
    mu = _mean(nz)
    cv_squared = (_variance(nz) / (mu * mu)) if mu > 0 else 0.0
    adi_threshold = 1.32
    cv_threshold = 0.49
    if adi < adi_threshold and cv_squared < cv_threshold:
        classification = "smooth"
    elif adi < adi_threshold:
        classification = "erratic"
    elif cv_squared < cv_threshold:
        classification = "intermittent"
    else:
        classification = "lumpy"
    return {
        "classification": classification,
        "adi": round(adi, 4),
        "cv_squared": round(cv_squared, 4),
        "zero_day_ratio": round(1.0 - len(nz) / len(clean), 4) if clean else 1.0,
        "sample_days": len(clean),
        "adi_threshold": adi_threshold,
        "cv_threshold": cv_threshold,
    }


def croston(series: list[float], alpha: float = 0.2) -> float:
    """Croston：对非零需求量与需求间隔分别指数平滑，返回下一期需求率预测。"""
    clean = [max(0.0, float(value)) for value in series]
    alpha = min(max(float(alpha), 0.01), 1.0)
    z: float | None = None
    p: float | None = None
    last_demand_index = -1
    for index, value in enumerate(clean):
        if value <= 0:
            continue
        interval = index - last_demand_index
        last_demand_index = index
        z = value if z is None else alpha * value + (1 - alpha) * z
        p = float(interval) if p is None else alpha * interval + (1 - alpha) * p
    if z is None or p is None or p <= 0:
        return 0.0
    return max(0.0, z / p)


def sba(series: list[float], alpha: float = 0.2) -> float:
    """SBA：Croston 的 (1 - α/2) 偏差修正版。"""
    clean = [max(0.0, float(value)) for value in series]
    alpha = min(max(float(alpha), 0.01), 1.0)
    z: float | None = None
    p: float | None = None
    last_demand_index = -1
    for index, value in enumerate(clean):
        if value <= 0:
            continue
        interval = index - last_demand_index
        last_demand_index = index
        z = value if z is None else alpha * value + (1 - alpha) * z
        p = float(interval) if p is None else alpha * interval + (1 - alpha) * p
    if z is None or p is None or p <= 0:
        return 0.0
    return max(0.0, (1 - alpha / 2) * z / p)


def tsb(
    series: list[float],
    alpha: float = 0.2,
    beta: float = 0.05,
    init_p: float | None = None,
) -> float:
    """TSB(Teunter-Syntetos-Babai 2011)：
    每期更新需求发生概率 p = p + β(I_t - p)（无需求时 p=p(1-β)，有需求时 p=p+β(1-p)）；
    仅在需求发生时用 α 平滑需求量 z；预测 = p × z。

    第 36 轮修复：p 初值不可为 0。旧版 p=0 起步，在 β=0.05 时需约 60 期才能
    收敛到真实需求频率，导致 14-30 期常见窗口内对平滑/间歇需求系统性低估约 50%，
    并使滚动留出方法对比矩阵错误惩罚 TSB。现默认用训练期非零频率初始化
    p0 = clamp(nz/n, β, 1)，无未来泄漏；显式传 init_p 可覆盖。
    """
    clean = [max(0.0, float(value)) for value in series]
    alpha = min(max(float(alpha), 0.01), 1.0)
    beta = min(max(float(beta), 0.01), 1.0)
    if init_p is None:
        density = sum(1 for value in clean if value > 0) / len(clean) if clean else 0.0
        p = min(1.0, max(beta, density))
    else:
        p = min(1.0, max(beta, float(init_p)))
    z: float | None = None
    for value in clean:
        if value > 0:
            z = value if z is None else alpha * value + (1 - alpha) * z
            p = p + beta * (1.0 - p)
        else:
            p = p * (1.0 - beta)
    if z is None or p <= 0:
        return 0.0
    return max(0.0, p * z)


def mean_baseline(series: list[float]) -> float:
    """简单均值基线：含零出库日的全窗口日均。"""
    return max(0.0, _mean([max(0.0, float(value)) for value in series]))


_METHODS = {
    "croston": lambda s, cfg: croston(s, float(cfg.get("croston_alpha", 0.2))),
    "sba": lambda s, cfg: sba(s, float(cfg.get("sba_alpha", 0.2))),
    "tsb": lambda s, cfg: tsb(
        s,
        float(cfg.get("tsb_alpha", 0.2)),
        float(cfg.get("tsb_beta", 0.05)),
    ),
    "mean": lambda s, _cfg: mean_baseline(s),
}

# 分档 → 推荐方法（离线对比矩阵给出依据；阈值与方法可由 cfg 覆盖）
_DEFAULT_ROUTE = {
    "smooth": "mean",
    "erratic": "tsb",
    "intermittent": "sba",
    "lumpy": "tsb",
    "no_demand": "mean",
}


def route_method(
    series: list[float], cfg: dict[str, Any] | None = None
) -> tuple[str, dict[str, Any]]:
    """按需求分档返回推荐方法与分档诊断。"""
    cfg = cfg or {}
    info = classify_demand(series)
    route = dict(_DEFAULT_ROUTE)
    for key, value in (cfg.get("method_route") or {}).items():
        if value in _METHODS:
            route[str(key)] = str(value)
    method = route.get(info["classification"], "mean")
    return method, info


def method_comparison_matrix(
    sku_series: dict[str, list[float]],
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """在给定序列上做方法对比：按分档汇总各方法 WMAPE，并给出分档推荐。

    使用滚动单步留出：对每个 t（从 min_history 起），用 [0,t) 预测第 t 期真实值，
    在档位内聚合 |实际-预测| / 总实际。样本量不足的档位返回 insufficient，不伪造精度。

    sku_series: {sku_code: [每日出库量, ...]}（含零出库日）
    """
    cfg = cfg or {}
    min_history = max(3, int(cfg.get("min_history", 7) or 7))
    by_class: dict[str, dict[str, dict[str, float]]] = {}
    class_counts: dict[str, int] = {}
    for code, series in sku_series.items():
        clean = [max(0.0, float(value)) for value in series]
        if len(clean) < min_history + 1:
            continue
        info = classify_demand(clean)
        cls = info["classification"]
        if cls == "no_demand":
            continue
        class_counts[cls] = class_counts.get(cls, 0) + 1
        bucket = by_class.setdefault(
            cls,
            {
                name: {"abs_err": 0.0, "signed_err": 0.0, "actual": 0.0,
                       "naive_scale": 0.0, "scale_points": 0, "points": 0}
                for name in _METHODS
            },
        )
        for t in range(min_history, len(clean)):
            history = clean[:t]
            actual = clean[t]
            # MASE 尺度：训练期一期滞后朴素预测的平均绝对误差（Hyndman & Koehler 2006）。
            naive_abs_err = sum(
                abs(history[i] - history[i - 1]) for i in range(1, len(history))
            ) / max(1, len(history) - 1)
            # 零真实日同样计入分子与分母：剔除零日会系统性高估低预测方法的精度。
            for name, fn in _METHODS.items():
                pred = fn(history, cfg)
                bucket[name]["abs_err"] += abs(actual - pred)
                bucket[name]["signed_err"] += pred - actual
                bucket[name]["actual"] += actual
                bucket[name]["naive_scale"] += naive_abs_err
                bucket[name]["scale_points"] += 1
                bucket[name]["points"] += 1

    comparison: dict[str, Any] = {}
    for cls, methods in by_class.items():
        rows: dict[str, Any] = {}
        for name, acc in methods.items():
            naive_scale = (
                acc["naive_scale"] / acc["scale_points"] if acc["scale_points"] else 0.0
            )
            rows[name] = {
                "wmape_pct": round(acc["abs_err"] / acc["actual"] * 100, 2)
                if acc["actual"] > 0 else None,
                "bias_pct": round(acc["signed_err"] / acc["actual"] * 100, 2)
                if acc["actual"] > 0 else None,
                "mase": round(acc["abs_err"] / acc["points"] / naive_scale, 4)
                if naive_scale > 0 else None,
                "points": acc["points"],
            }
        ranked = sorted(
            (name for name, row in rows.items() if row["wmape_pct"] is not None),
            key=lambda name: rows[name]["wmape_pct"],
        )
        valid = ranked[0] if ranked else None
        mase_ranked = sorted(
            (name for name, row in rows.items() if row["mase"] is not None),
            key=lambda name: rows[name]["mase"],
        )
        best_mase = mase_ranked[0] if mase_ranked else None
        configured = (cfg.get("method_route") or {}).get(cls, _DEFAULT_ROUTE.get(cls, "mean"))
        configured_row = rows.get(configured) or {}
        comparison[cls] = {
            "sku_count": class_counts.get(cls, 0),
            "methods": rows,
            "best_by_wmape": valid,
            "best_by_mase": best_mase,
            "routed_method": configured,
            "routed_is_best": configured == valid,
            "routed_bias_pct": configured_row.get("bias_pct"),
        }
    return {
        "status": "ok" if comparison else "insufficient",
        "min_history": min_history,
        "by_classification": comparison,
        "note": (
            "WMAPE 为滚动单步留出结果（零真实日计入分子与分母）；间歇需求下 WMAPE 会结构性"
            "偏好系统性低预测的方法，必须同时看 bias_pct（预测-实际/实际，负值=低估）与"
            "MASE（相对一期滞后朴素预测，<1 才优于朴素）。方法路由是算法选择而非精度承诺，"
            "现场须用 ≥8 周真实历史重跑本矩阵并据结果调整 method_route 后再启用。"
        ),
    }


def recommended_daily_for_intermittent(
    series: list[float], cfg: dict[str, Any] | None = None
) -> dict[str, Any]:
    """给单 SKU 返回「按分档路由的日需求预测 + 诊断」，供 forecast_demand 可选叠加。

    返回 predicted_daily（下一期日需求率），不是区间预测；区间仍由主框架经验包络给出。
    """
    cfg = cfg or {}
    method, info = route_method(series, cfg)
    value = _METHODS[method](series, cfg)
    return {
        "predicted_daily": round(value, 4),
        "method": method,
        "demand_classification": info["classification"],
        "adi": info.get("adi"),
        "cv_squared": info.get("cv_squared"),
        "zero_day_ratio": info.get("zero_day_ratio"),
    }


def decimal_to_floats(filled: list[Decimal]) -> list[float]:
    """工具函数：把 forecast_demand 补齐的 Decimal 日序列转成 float。"""
    return [max(0.0, float(value)) for value in filled]
