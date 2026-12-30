"""需求预测质量在线评估与降级开关。

背景：项目回测报告显示本地样例 MAPE 21.5%、WMAPE 18.7%（3 SKU/11 标签，统计功效不足，
全局 decision_usable=false；历史旧精度值已撤回，见《算法回测报告.md》第 2 节审计记录），此时不应把预测值及区间作为
补货/调拨决策依据。本模块用同一预测函数的滚动留出回测在线计算精度指标，
超阈值时返回 degraded=true，并把预测结果降级为「历史日均 + 波动提示」。

设计原则：
1. 只用真实历史标签，无标签时返回 status=insufficient，不伪造准确率。
2. 降级不改变原始算法输出，只在 meta/结果里叠加降级标记与替代口径。
3. 阈值来自 config/algorithm_params.yaml forecast.quality，现场可调。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Callable

from ..domain.models import StockMovement
from .intelligence import _is_outbound, forecast_demand


def _daily_totals(
    movements: list[StockMovement], as_of: datetime, sku_id: int
) -> dict[date, Decimal]:
    out: dict[date, Decimal] = {}
    for movement in movements:
        if movement.sku_id != sku_id or not _is_outbound(movement) or not movement.occurred_at:
            continue
        day = movement.occurred_at.date()
        if day > as_of.date():
            continue
        out[day] = out.get(day, Decimal("0")) + abs(movement.quantity)
    return out


def evaluate_forecast_quality(
    movements: list[StockMovement],
    as_of: datetime,
    params: dict[str, Any] | None = None,
    forecast_fn: Callable[..., list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """滚动留出回测：用前 N 天预测后 H 天，计算 MAPE/WMAPE。"""
    cfg = (params or {}).get("quality") or {}
    if not bool(cfg.get("enabled", True)):
        return {"status": "disabled", "mape": None, "wmape": None, "degraded": False}
    holdout_days = max(1, int(cfg.get("holdout_days", 14) or 14))
    train_days = max(holdout_days + 1, int(cfg.get("train_days", 45) or 45))
    max_skus = max(1, int(cfg.get("max_skus", 10) or 10))
    mape_threshold = float(cfg.get("mape_degrade_threshold", 50.0) or 50.0)
    wmape_threshold = float(cfg.get("wmape_degrade_threshold", 50.0) or 50.0)
    fn = forecast_fn or forecast_demand

    sku_ids: dict[int, str] = {}
    for movement in movements:
        if not _is_outbound(movement) or not movement.occurred_at:
            continue
        if movement.occurred_at.date() <= as_of.date():
            sku_ids.setdefault(movement.sku_id, movement.sku_code or movement.sku_name or str(movement.sku_id))
    if not sku_ids:
        return {"status": "insufficient", "reason": "无可用于回测的历史出库标签", "degraded": False}

    cutoff = as_of.date() - timedelta(days=holdout_days)
    train_start = cutoff - timedelta(days=train_days)
    # 回测必须与生产预测使用同一套参数口径（只剔除 quality 自身配置），
    # 否则现场改过趋势/季节参数后，质量评估与真实预测脱节。
    eval_params = {key: value for key, value in (params or {}).items() if key != "quality"}
    eval_params.setdefault("early_floor", 1.0)
    eval_params.setdefault("trend_min", -0.9)
    eval_params.setdefault("trend_max", 2.0)
    eval_params.setdefault("seasonal_blend", 0.4)
    apes: list[float] = []
    abs_errors = 0.0
    actual_total = 0.0
    pred_total = 0.0
    evaluated = 0
    by_sku: list[dict[str, Any]] = []
    unpredicted_skus: list[dict[str, Any]] = []
    min_train_days = max(7, holdout_days // 2)
    for sku_id, code in list(sku_ids.items())[:max_skus]:
        daily = _daily_totals(movements, as_of, sku_id)
        train = [value for day, value in sorted(daily.items()) if train_start <= day <= cutoff]
        actual = sum((value for day, value in daily.items() if cutoff < day <= as_of.date()), Decimal("0"))
        if actual <= 0:
            continue
        if len(train) < min_train_days:
            unpredicted_skus.append({
                "sku_id": sku_id,
                "sku_code": code,
                "actual_holdout_qty": round(float(actual), 2),
                "horizon_days": holdout_days,
                "reason": f"训练期有效天数 {len(train)} < {min_train_days}，未生成预测行",
            })
            continue
        train_movements = [
            movement for movement in movements
            if movement.sku_id == sku_id
            and movement.occurred_at
            and train_start <= movement.occurred_at.date() <= cutoff
        ]
        try:
            rows = fn(
                train_movements, None, days=holdout_days,
                params=eval_params,
                as_of=datetime.combine(cutoff, datetime.min.time()),
            )
        except Exception as exc:  # noqa: BLE001 - 预测失败必须显式登记为 unpredicted，不静默丢行
            unpredicted_skus.append({
                "sku_id": sku_id,
                "sku_code": code,
                "actual_holdout_qty": round(float(actual), 2),
                "horizon_days": holdout_days,
                "reason": f"预测调用异常：{exc}",
            })
            continue
        if not rows or rows[0].get("forecast_qty") is None:
            unpredicted_skus.append({
                "sku_id": sku_id,
                "sku_code": code,
                "actual_holdout_qty": round(float(actual), 2),
                "horizon_days": holdout_days,
                "reason": "预测器返回空行或 forecast_qty=null（如匹配歧义）",
            })
            continue
        predicted = Decimal(str(rows[0].get("forecast_qty") or 0))
        if predicted < 0:
            unpredicted_skus.append({
                "sku_id": sku_id,
                "sku_code": code,
                "actual_holdout_qty": round(float(actual), 2),
                "horizon_days": holdout_days,
                "reason": "预测器返回负数量，已拒绝",
            })
            continue
        float_actual = float(actual)
        float_pred = float(predicted)
        apes.append(abs(float_actual - float_pred) / float_actual)
        abs_errors += abs(float_actual - float_pred)
        actual_total += float_actual
        pred_total += float_pred
        sku_wmape = abs(float_actual - float_pred) / float_actual * 100
        sku_bias = (float_pred - float_actual) / float_actual * 100
        low_confidence = sku_wmape > wmape_threshold or sku_bias < -50.0
        by_sku.append({
            "sku_id": sku_id,
            "sku_code": code,
            "actual": round(float_actual, 2),
            "predicted": round(float_pred, 2),
            "wmape_pct": round(sku_wmape, 1),
            "bias_pct": round(sku_bias, 1),
            "confidence": "low" if low_confidence else "ok",
            "decision_usable": not low_confidence,
            "review_note": "该 SKU 历史预测偏差大，建议人工复核" if sku_wmape > wmape_threshold else None,
        })
        evaluated += 1

    if evaluated == 0:
        return {"status": "insufficient", "reason": "留出窗口无可比对的真实标签", "degraded": False}
    mape = sum(apes) / len(apes) * 100
    wmape = (abs_errors / actual_total * 100) if actual_total else None
    bias_pct = ((pred_total - actual_total) / actual_total * 100) if actual_total else None
    degraded = mape > mape_threshold or (wmape is not None and wmape > wmape_threshold)
    return {
        "status": "ok",
        "evaluated_skus": evaluated,
        "holdout_days": holdout_days,
        "train_days": train_days,
        "mape": round(mape, 1),
        "wmape": round(wmape, 1) if wmape is not None else None,
        "bias_pct": round(bias_pct, 1) if bias_pct is not None else None,
        "by_sku": by_sku,
        # 留出期有真实出库但训练期无足够信号/预测失败：不得静默丢，工具层显式输出 unpredicted 行
        "unpredicted_skus": unpredicted_skus,
        "unpredicted_count": len(unpredicted_skus),
        "unpredicted_actual_qty": round(sum(row["actual_holdout_qty"] for row in unpredicted_skus), 2),
        "mape_threshold": mape_threshold,
        "wmape_threshold": wmape_threshold,
        "degraded": degraded,
        "degrade_reason": (
            f"滚动留出回测 MAPE={mape:.1f}% / WMAPE={wmape:.1f}% 超过阈值，"
            "预测值不作为决策依据，已降级为历史日均 + 波动提示"
            if degraded else "精度达到可用阈值"
        ),
    }


def apply_degradation(
    results: list[dict[str, Any]],
    quality: dict[str, Any],
    movements: list[StockMovement],
    as_of: datetime,
) -> list[dict[str, Any]]:
    """在超阈值时把预测口径降级为历史日均 + 波动提示，保留原始值供审计对照。

    P1-9：即使整体未超阈值，逐 SKU WMAPE 超阈值的 SKU 也降级 confidence=low 并提示人工复核。
    第 49 轮：无论是否降级，逐行定稿结构化 decision_usable / confidence 契约字段，
    使「禁止把点预测当补货依据」成为机器可消费的契约，而不只是文档/文案约束。
    """
    low_sku = {
        str(row.get("sku_code") or ""): row
        for row in (quality.get("by_sku") or [])
        if row.get("confidence") == "low"
    }
    degraded = bool(quality.get("degraded"))
    quality_status = quality.get("status")
    # 无真实标签（insufficient/disabled）时不得声称可用，保守标 unknown + false
    no_label = quality_status in {"insufficient", "disabled"}
    if not degraded and not low_sku and not no_label:
        return [
            {**row, "confidence": "ok", "decision_usable": True}
            for row in results
            if not row.get("unpredicted")
        ]
    if not degraded and not no_label:
        return [
            {
                **row,
                "confidence": "low",
                "decision_usable": False,
                "review_note": "该 SKU 历史预测偏差大，建议人工复核",
            }
            if str(row.get("sku_code") or "") in low_sku
            else {**row, "confidence": "ok", "decision_usable": True}
            for row in results
            if not row.get("unpredicted")
        ]
    # 第 36 轮：主评估按 sku_id 聚合，降级分支原按 sku_code 字符串聚合会在
    # 同码多 SKU 或空码兜底时混算；现优先按 sku_id，仅对无 sku_id 的旧结果行退回 code。
    daily_by_sku: dict[int, list[Decimal]] = {}
    daily_by_code: dict[str, list[Decimal]] = {}
    for movement in movements:
        if not _is_outbound(movement) or not movement.occurred_at or movement.occurred_at.date() > as_of.date():
            continue
        sid = movement.sku_id
        if sid not in daily_by_sku:
            window = [movement.occurred_at.date() - timedelta(days=offset) for offset in range(28)]
            daily_by_sku[sid] = [
                sum((abs(item.quantity) for item in movements
                     if item.sku_id == sid
                     and item.occurred_at and item.occurred_at.date() == day and _is_outbound(item)),
                    Decimal("0"))
                for day in window
            ]
        code = movement.sku_code or movement.sku_name or str(sid)
        if code not in daily_by_code:
            window = [movement.occurred_at.date() - timedelta(days=offset) for offset in range(28)]
            daily_by_code[code] = [
                sum((abs(item.quantity) for item in movements
                     if (item.sku_code or item.sku_name or str(item.sku_id)) == code
                     and item.occurred_at and item.occurred_at.date() == day and _is_outbound(item)),
                    Decimal("0"))
                for day in window
            ]
    if no_label and not degraded:
        return [
            {
                **row,
                "confidence": "unknown",
                "decision_usable": False,
                "decision_usable_reason": "无真实历史标签完成留出回测，无法证明预测可用于决策",
            }
            for row in results
            if not row.get("unpredicted")
        ]
    degraded_rows: list[dict[str, Any]] = []
    for row in results:
        if row.get("degraded") or row.get("forecast_qty") is None:
            degraded_rows.append({**row, "confidence": "low", "decision_usable": False})
            continue
        sid = row.get("sku_id")
        try:
            sid_int = int(sid) if sid is not None else None
        except (TypeError, ValueError):
            sid_int = None
        values = daily_by_sku.get(sid_int) if sid_int is not None else None
        if values is None:
            values = daily_by_code.get(str(row.get("sku_code") or "")) or []
        avg = sum(values, Decimal("0")) / Decimal(len(values)) if values else Decimal("0")
        max_value = max(values) if values else Decimal("0")
        # forecast_qty 是 horizon_days 天总量：降级后必须按天数放大，与原始口径同单位。
        try:
            horizon_days = max(1, int(row.get("horizon_days") or 1))
        except (TypeError, ValueError):
            horizon_days = 1
        horizon = Decimal(horizon_days)
        degraded_qty = avg * horizon
        degraded_rows.append({
            **row,
            "model_forecast_qty": row.get("forecast_qty"),
            "avg_daily_demand": str(avg.quantize(Decimal("0.01"))),
            "forecast_qty": str(degraded_qty.quantize(Decimal("0.01"))),
            "confidence_low": str((degraded_qty * Decimal("0.5")).quantize(Decimal("0.01"))),
            "confidence_high": str((max_value * horizon * Decimal("1.2")).quantize(Decimal("0.01"))),
            "degraded": True,
            "confidence": "low",
            "decision_usable": False,
            "decision_usable_reason": "预测精度未达可用阈值，已降级为历史日均 + 波动提示，禁止作为补货/调拨依据",
            "degrade_reason": quality.get("degrade_reason"),
            "method_display": (
                f"预测精度未达可用阈值，已降级为近28天历史日均×预测天数({horizon_days}天) + 波动上限提示；"
                "上限为近28天单日峰值×预测天数×1.2 的极端上界，不是统计置信上界；"
                "仅供人工复核，不作为补货/调拨决策依据。"
            ),
        })
    return degraded_rows
