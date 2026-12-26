"""需求预测 ML 模型（可解释、无重依赖、可与基线对照）。

模型设计：
- 特征：趋势项、周内哑变量、近 7 日均值、外部因子（促销/节假日/天气/停工）；
- 训练：numpy 岭回归（L2，截距不惩罚），零出库日按 0 零填充进日历序列；
- 验证：时间序列留出回测（不能用随机切分，避免未来信息泄漏）；留出窗口内的
  滞后特征只用 cutoff 及之前的历史，避免把留出期真实值泄漏进特征；
- 升级：若配置 model=lightgbm（或环境变量 FORECAST_MODEL）且安装 lightgbm，
  则改用 LGBMRegressor，未安装时回退 ridge 并在 method 里标注实际模型，绝不谎报；
  回测指标始终由最终选用的模型计算。
- 边界：只预测「日均需求 × 天数」，不承诺 SKU 级统计置信区间；区间用留出残差分位数。

本模块不直接读业务库；由工具层注入 movements 与 factors，保持纯函数可测试。
"""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from typing import Any, Mapping

from ..algorithms.intelligence import _is_outbound
from ..domain.models import StockMovement
from .external_factors import FactorConfig, factor_vector, load_factors


def _daily(movements: list[StockMovement], sku_id: int, as_of: date) -> dict[date, float]:
    out: dict[date, float] = {}
    for movement in movements:
        if movement.sku_id != sku_id or not _is_outbound(movement) or not movement.occurred_at:
            continue
        day = movement.occurred_at.date()
        if day > as_of:
            continue
        out[day] = out.get(day, 0.0) + abs(float(movement.quantity))
    return out


def _features(day: date, history: dict[date, float], factors: dict[date, dict[str, float]]) -> list[float]:
    recent = [history.get(day - timedelta(days=offset), 0.0) for offset in range(1, 8)]
    avg7 = sum(recent) / 7.0
    weekday = [0.0] * 7
    weekday[day.weekday()] = 1.0
    vector, _source = factor_vector(day, factors)
    # 趋势：历史最近14天与之前14天的日均比（ capped ）
    last14 = [history.get(day - timedelta(days=offset), 0.0) for offset in range(1, 15)]
    prev14 = [history.get(day - timedelta(days=offset), 0.0) for offset in range(15, 29)]
    a = sum(last14) / 14.0
    b = sum(prev14) / 14.0
    trend = min(max(a / b if b > 0 else 1.0, 0.2), 5.0)
    return [1.0, avg7, trend, *weekday, *vector]


def _ridge_fit(X: list[list[float]], y: list[float], alpha: float = 1.0) -> list[float]:
    import numpy as np
    matrix = np.asarray(X, dtype=float)
    target = np.asarray(y, dtype=float)
    penalty = alpha * np.eye(matrix.shape[1])
    penalty[0, 0] = 0.0  # 截距是第 0 列，不做 L2 收缩，避免把整体需求水平压向 0
    gram = matrix.T @ matrix + penalty
    try:
        return list(np.linalg.solve(gram, matrix.T @ target))
    except np.linalg.LinAlgError:
        return list(np.linalg.lstsq(matrix, target, rcond=None)[0])


def _ridge_predict(coef: list[float], x: list[float]) -> float:
    return max(0.0, float(sum(c * v for c, v in zip(coef, x))))


def _lgbm_predict(
    X_train: list[list[float]],
    y_train: list[float],
    X_test: list[list[float]],
    X_future: list[list[float]],
) -> tuple[list[float], list[float]] | None:
    """可选 LightGBM 升级路径；未安装时返回 None（由调用方回退 ridge）。"""
    try:
        from lightgbm import LGBMRegressor  # type: ignore
    except ImportError:
        return None
    import numpy as np
    model = LGBMRegressor(n_estimators=120, learning_rate=0.05, max_depth=4, verbose=-1)
    model.fit(np.asarray(X_train, dtype=float), np.asarray(y_train, dtype=float))
    test_pred = [max(0.0, float(value)) for value in model.predict(np.asarray(X_test, dtype=float))]
    future_pred = [max(0.0, float(value)) for value in model.predict(np.asarray(X_future, dtype=float))]
    return test_pred, future_pred


def _int_cfg(cfg: Mapping[str, Any], key: str, default: int, minimum: int) -> int:
    raw = cfg.get(key, default)
    try:
        value = int(default if raw is None else raw)
    except (TypeError, ValueError):
        value = default
    return max(minimum, value)


def backtest_and_forecast(
    movements: list[StockMovement],
    sku_id: int,
    as_of: datetime,
    horizon_days: int = 14,
    factor_cfg: Mapping[str, Any] | None = None,
    model_cfg: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """时间序列留出回测 + 未来预测。返回结构与 forecast_demand 兼容的 avg_daily_demand 等字段。"""
    model_cfg = model_cfg or {}
    cfg = factor_cfg or {}
    if not bool(model_cfg.get("enabled", True)):
        return {"status": "disabled"}
    holdout = _int_cfg(model_cfg, "holdout_days", 14, 7)
    min_train = _int_cfg(model_cfg, "min_train_days", 45, 28)
    raw_alpha = model_cfg.get("ridge_alpha", 1.0)
    try:
        alpha = max(0.0, float(1.0 if raw_alpha is None else raw_alpha))
    except (TypeError, ValueError):
        alpha = 1.0
    try:
        horizon = max(1, int(horizon_days if horizon_days is not None else 14))
    except (TypeError, ValueError):
        horizon = 14
    day = as_of.date()
    factor_config = FactorConfig.from_yaml(cfg)
    factors = load_factors(factor_config, day) if cfg and factor_config.enabled else {}
    history = _daily(movements, sku_id, day)
    if not history:
        return {
            "status": "insufficient",
            "reason": "历史窗口内无出库记录，ML 模型不启用",
        }
    dates = sorted(day_ for day_ in history if day_ <= day)
    first_day = dates[0]
    # 训练/留出看的是「日历跨度」而不是「有出库的天数」：零出库日同样构成历史样本。
    span_days = (day - first_day).days + 1
    if span_days < min_train + holdout:
        return {
            "status": "insufficient",
            "reason": f"历史日历跨度 {span_days} 天 < 训练+留出 {min_train + holdout}，ML 模型不启用",
        }

    cutoff = day - timedelta(days=holdout)
    calendar = [first_day + timedelta(days=offset) for offset in range(span_days)]
    train_dates = [d for d in calendar if d <= cutoff]
    test_dates = [cutoff + timedelta(days=offset) for offset in range(1, holdout + 1)]
    X_train = [_features(d, history, factors) for d in train_dates]
    y_train = [history.get(d, 0.0) for d in train_dates]
    # 防泄漏：留出期的特征只允许看到 cutoff 及之前的真实历史。
    holdout_history = {d: v for d, v in history.items() if d <= cutoff}
    X_test = [_features(d, holdout_history, factors) for d in test_dates]
    y_test = [history.get(d, 0.0) for d in test_dates]
    if sum(y_test) <= 0:
        return {"status": "insufficient", "reason": "留出窗口无真实出库标签"}

    coef = _ridge_fit(X_train, y_train, alpha)
    predicted_test = [_ridge_predict(coef, x) for x in X_test]

    future_dates = [day + timedelta(days=offset) for offset in range(1, horizon + 1)]
    X_future = [_features(d, history, factors) for d in future_dates]
    future_pred = [_ridge_predict(coef, x) for x in X_future]
    model_name = "ridge"
    requested = str(
        model_cfg.get("model") or os.environ.get("FORECAST_MODEL", "ridge") or "ridge"
    ).strip().lower()
    model_note = ""
    if requested == "lightgbm":
        lgbm_pred = _lgbm_predict(X_train, y_train, X_test, X_future)
        if lgbm_pred is None:
            model_note = "；已配置 lightgbm 但当前环境未安装，实际回退 ridge"
        else:
            model_name = "lightgbm"
            predicted_test, future_pred = lgbm_pred

    errors = [abs(actual - pred) for actual, pred in zip(y_test, predicted_test)]
    positive_actuals = [a for a in y_test if a > 0]
    mape = (
        sum(abs(a - p) / a for a, p in zip(y_test, predicted_test) if a > 0)
        / max(1, len(positive_actuals)) * 100
    )
    wmape = sum(errors) / sum(y_test) * 100

    sorted_errors = sorted(errors)
    p80 = sorted_errors[min(len(sorted_errors) - 1, int(len(sorted_errors) * 0.8))]
    avg_daily = sum(future_pred) / len(future_pred)
    return {
        "status": "ok",
        "model": model_name,
        "model_requested": requested,
        "avg_daily_demand": round(avg_daily, 4),
        "forecast_qty": round(sum(future_pred), 2),
        "confidence_low": round(max(0.0, avg_daily * 0.6 * horizon), 2),
        "confidence_high": round((avg_daily + p80) * 1.2 * horizon, 2),
        "mape": round(mape, 1),
        "wmape": round(wmape, 1),
        "holdout_days": holdout,
        "train_days": len(train_dates),
        "history_span_days": span_days,
        "factor_source": "external" if factors else "fallback",
        "method": (
            f"{model_name} 岭回归/GBM：趋势+周内哑变量+近7日均值+外部因子；"
            f"时间序列留出 {holdout} 天回测（零出库日零填充，留出特征只用 cutoff 前历史）；"
            f"区间用留出残差 P80，不是统计置信区间{model_note}"
        ),
        "used_external_factors": bool(factors),
    }
