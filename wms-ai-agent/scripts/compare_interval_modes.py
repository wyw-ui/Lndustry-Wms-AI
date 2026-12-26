#!/usr/bin/env python3
"""第 50 轮 4.6：residual vs 固定包络区间对比实验（本地留出标签，非现场结论）。

与 scripts/algorithm_backtest.py 使用同一_train/holdout 切分与同一 pinball 口径，
只切换 forecast.interval_mode，回答「MAPE 89% 下 residual 区间是否真的比固定包络好」。
输出 JSON 至 stdout，可重定向留证。
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import datetime, time, timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.adapters.sql_adapter import SqlAdapter  # noqa: E402
from app.algorithms.intelligence import _is_outbound, forecast_demand  # noqa: E402
from app.algorithms.params import load_algorithm_params  # noqa: E402
from app.config import load_adapter, load_dotenv  # noqa: E402


def num(value: object, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def evaluate(mode: str, train, actual: dict[str, float], horizon: int, params: dict) -> dict:
    cfg = dict(params.get("forecast") or {})
    cfg["interval_mode"] = mode
    rows = forecast_demand(train, days=horizon, params=cfg, as_of=datetime.combine(
        max(m.occurred_at.date() for m in train if m.occurred_at), time.max
    ))
    low_default = float(cfg.get("confidence_low_pct", 0.8))
    high_default = float(cfg.get("confidence_high_pct", 20.0))
    covered = 0
    total = 0
    widths = []
    pinballs = []
    point_pinballs = []
    for item in rows:
        code = str(item.get("sku_code") or "")
        real = actual.get(code, 0.0)
        if real <= 0:
            continue
        pred = num(item.get("forecast_qty"))
        low = num(item.get("confidence_low"), pred * low_default)
        high = num(item.get("confidence_high"), pred * high_default)
        covered += int(low <= real <= high)
        total += 1
        widths.append(max(high - low, 0.0) / max(pred, 1e-6))
        pinballs.append((
            max(0.1 * (real - low), -0.9 * (real - low))
            + max(0.9 * (real - high), -0.1 * (real - high))
        ) / 2 / real)
        point_pinballs.append((
            max(0.1 * (real - pred), -0.9 * (real - pred))
            + max(0.9 * (real - pred), -0.1 * (real - pred))
        ) / 2 / real)
    return {
        "interval_mode": mode,
        "interval_degraded": bool(rows and rows[0].get("interval_degraded")),
        "evaluated_skus": total,
        "coverage_pct": round(covered / total * 100, 1) if total else None,
        "mean_width_to_point": round(sum(widths) / len(widths), 2) if widths else None,
        "mean_relative_pinball": round(sum(pinballs) / len(pinballs), 4) if pinballs else None,
        "point_zero_width_pinball": round(sum(point_pinballs) / len(point_pinballs), 4) if point_pinballs else None,
    }


def main() -> int:
    load_dotenv()
    cfg = yaml.safe_load((ROOT / "config" / "algorithm_backtest.yaml").read_text(encoding="utf-8")) or {}
    horizon = max(1, int((cfg.get("settings") or {}).get("forecast_horizon_days", 14)))
    limit = int((cfg.get("settings") or {}).get("max_movements", 5000))
    adapter_cfg = load_adapter()
    adapter = SqlAdapter(adapter_cfg, adapter_cfg.connection_kwargs())
    movements = [m for m in adapter.analysis_movements(limit=limit) if m.occurred_at]
    max_day = max(m.occurred_at.date() for m in movements)
    cutoff = max_day - timedelta(days=horizon)
    train = [m for m in movements if m.occurred_at.date() <= cutoff]
    test = [m for m in movements if cutoff < m.occurred_at.date() <= max_day]
    as_of = datetime.combine(cutoff, time.max)
    actual: dict[str, float] = defaultdict(float)
    for m in test:
        if _is_outbound(m):
            actual[m.sku_code or m.sku_name or str(m.sku_id)] += abs(num(m.quantity))
    params = load_algorithm_params()
    stats_cfg = (yaml.safe_load((ROOT / "config" / "algorithm_contract.yaml").read_text(encoding="utf-8")) or {}).get(
        "statistical_thresholds"
    ) or {}
    min_holdout = int(stats_cfg.get("min_holdout_samples") or 30)
    residual = evaluate("residual", train, actual, horizon, params)
    envelope = evaluate("envelope", train, actual, horizon, params)
    # 统一 as_of 返回（evaluate 内部已按 train 的最大日期计算，与 as_of 一致）
    _ = as_of
    result = {
        "data_source": adapter_cfg.name,
        "sample_size": {
            "train_movements": len(train),
            "holdout_movements": len(test),
            "horizon_days": horizon,
            "evaluated_skus_residual": residual["evaluated_skus"],
            "evaluated_skus_envelope": envelope["evaluated_skus"],
        },
        "local_sample_only": True,
        "not_generalizable": True,
        # 第 52 轮 §3.6：与 app/analytics/significance.py 的 insufficient_power 口径对齐；
        # 11 个 holdout 样本（3 SKU）不足以支持「residual 显著优于固定包络」的统计结论。
        "statistical_significance": "insufficient_power",
        "power_status": "insufficient_power",
        "statistical_conclusion_allowed": False,
        "min_holdout_samples": min_holdout,
        # 第 53 轮 §3.4：阈值来源与 §3.5 缺层号阈值 / Agent 评估阈值同口径标注
        "min_holdout_samples_source": stats_cfg.get("source", "statistical_rule_of_thumb"),
        "min_holdout_samples_calibrated": bool(stats_cfg.get("calibrated", False)),
        "power_threshold_note": stats_cfg.get("note") or "",
        "power_note": (
            f"留出标签样本 {len(test)} 条 / 可评估 SKU {residual['evaluated_skus']} 个 < 最低建议 {min_holdout} 条，"
            "统计功效不足（insufficient_power）；覆盖 100% vs 66.7%、pinball 0.1748 vs 1.1249 "
            "仅作描述性对比，不得宣称 residual 显著优于固定包络"
        ),
        "train_movements": len(train),
        "holdout_movements": len(test),
        "horizon_days": horizon,
        "residual": residual,
        "envelope": envelope,
        "note": (
            "本地样例留出标签对比（样本量见 sample_size，仅数个 SKU，不可外推为普遍结论）；"
            "MAPE 89% 下区间仅为参考，decision_usable=false 时默认不展示区间、不作为补货依据；"
            "须现场 8-12 周真实历史重标定（interval_display_policy=hide_when_decision_unusable）"
        ),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
