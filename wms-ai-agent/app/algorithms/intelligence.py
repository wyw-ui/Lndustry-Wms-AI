""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from math import hypot
from typing import Any

from ..domain.models import (
    CheckResult,
    Device,
    FulfillmentOrder,
    InboundReceipt,
    InventoryItem,
    Location,
    MaintenanceRecord,
    StockMovement,
    StockWarning,
    TaskRecord,
)


def _dec(value: Any) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value))


def _dict_key(value: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    """Stable identity for a finding, independent of dict insertion order."""
    return tuple(sorted((str(key), str(item)) for key, item in value.items()))


def _is_outbound(movement: StockMovement) -> bool:
    return movement.movement_type == "SALES_OUT" or (
        movement.direction in {2, -1} and abs(movement.quantity) > 0
    )


def _date(value: datetime | None) -> Any:
    return value.date() if value else None


def forecast_demand(
    movements: list[StockMovement],
    sku_code: str | None = None,
    days: int = 7,
    params: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    ""
    cfg = params or {}
    early_floor = _dec(cfg.get("early_floor", cfg.get("trend_smoothing", 1.0)))
    trend_min = _dec(cfg.get("trend_min", -0.9))
    trend_max = _dec(cfg.get("trend_max", 2.0))
    low_pct = _dec(cfg.get("confidence_low_pct", 0.8))
    high_pct = _dec(cfg.get("confidence_high_pct", 1.2))
    season_period = max(1, int(cfg.get("seasonal_period_days", 7) or 7))
    min_season_samples = max(2, int(cfg.get("min_seasonal_samples", 14) or 14))
    seasonal_blend = _dec(cfg.get("seasonal_blend", 0.4))
    seasonal_blend = max(Decimal("0"), min(seasonal_blend, Decimal("1")))
    horizon = max(1, min(int(days or 7), 90))
    grouped: dict[tuple[int, str], dict[Any, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for movement in movements:
        if not _is_outbound(movement) or not movement.occurred_at:
            continue
        if sku_code and sku_code not in f"{movement.sku_code or ''} {movement.sku_name or ''}":
            continue
        key = (movement.sku_id, movement.sku_code or movement.sku_name or str(movement.sku_id))
        grouped[key][_date(movement.occurred_at)] += abs(movement.quantity)

    results: list[dict[str, Any]] = []
    for (sku_id, code), daily in grouped.items():
        dates = sorted(day for day in daily if day is not None)
        if not dates:
            continue
        first_day = dates[0]
        last_day = dates[-1]
        span_days = (last_day - first_day).days + 1
        filled: dict[Any, Decimal] = {}
        for offset in range(span_days):
            day = first_day + timedelta(days=offset)
            filled[day] = daily.get(day, Decimal("0"))
        full_dates = sorted(filled)
        values = [filled[day] for day in full_dates]
        historical = sum(values, Decimal("0"))
        average = historical / Decimal(len(values))
        trend = Decimal("0")
        method_core = "样本不足，按最近日均静态外推"

        if len(values) >= 2:
            split = max(1, min(len(values) // 2, len(values) - 1))
            early = sum(values[:split], Decimal("0")) / Decimal(split)
            recent = sum(values[split:], Decimal("0")) / Decimal(len(values) - split)
            denominator = max(early, early_floor)
            trend = (recent - early) / denominator if denominator > 0 else Decimal("0")
            trend = max(trend_min, min(trend, trend_max))
            method_core = (
                "按完整日期窗口补零 + 前后半段移动平均 + 平滑趋势"
                f"（分母 max(early, early_floor={early_floor})，钳制 [{trend_min},{trend_max}]，区间 [{low_pct},{high_pct}]）"
            )

        blended = average * (Decimal("1") + trend)
        forecast = blended * Decimal(horizon)

        active_days = [day for day in dates if daily[day] > 0]
        seasonal_missing_slots: list[int] = []
        if len(active_days) >= min_season_samples and season_period > 1:
            active_total = sum((daily[day] for day in active_days), Decimal("0"))
            active_avg = active_total / Decimal(len(active_days))
            active_by_slot: dict[int, list[Decimal]] = defaultdict(list)
            for day in active_days:
                active_by_slot[day.weekday() % season_period].append(daily[day])
            if active_avg > 0:
                factors: dict[int, Decimal] = {}
                for slot in range(season_period):
                    bucket = active_by_slot.get(slot, [])
                    if bucket:
                        bucket_avg = sum(bucket, Decimal("0")) / Decimal(len(bucket))
                        factor = bucket_avg / active_avg
                        factors[slot] = max(Decimal("0.2"), min(factor, Decimal("3.0")))
                    else:
                        factors[slot] = Decimal("1")
                        seasonal_missing_slots.append(slot)
                seasonal_total = Decimal("0")
                future_day = last_day + timedelta(days=1)
                for _ in range(horizon):
                    seasonal_total += blended * factors[future_day.weekday() % season_period]
                    future_day += timedelta(days=1)
                forecast = forecast * (Decimal("1") - seasonal_blend) + seasonal_total * seasonal_blend
                method_core += (
                    f" + {season_period}日季节基线（{len(active_days)}个有效出库日，"
                    f"混合权重 {seasonal_blend}"
                )
                if seasonal_missing_slots:
                    method_core += f"，{len(seasonal_missing_slots)}个无样本日按中性系数1.0处理"
                method_core += "）"

        low = forecast * low_pct
        high = forecast * high_pct
        results.append(
            {
                "sku_id": sku_id,
                "sku_code": code,
                "sample_days": span_days,
                "active_sample_days": len(active_days),
                "seasonal_missing_slots": seasonal_missing_slots,
                "historical_out_qty": str(historical),
                "avg_daily_demand": str(average.quantize(Decimal("0.01"))),
                "trend_pct": str((trend * 100).quantize(Decimal("0.1"))),
                "horizon_days": horizon,
                "forecast_qty": str(forecast.quantize(Decimal("0.01"))),
                "confidence_low": str(low.quantize(Decimal("0.01"))),
                "confidence_high": str(high.quantize(Decimal("0.01"))),
                "method": method_core,
                "method_display": "依据历史出库量、近期趋势和周季节波动估算，并给出可能范围；仅供备货参考。",
            }
        )
    results.sort(key=lambda item: Decimal(item["forecast_qty"]), reverse=True)
    return results


def _in_transit_summary(
    receipts: list[InboundReceipt] | None,
    params: dict[str, Any] | None,
    as_of: datetime | None = None,
) -> dict[int, dict[str, Any]]:
    cfg = params or {}
    raw_statuses = cfg.get("in_transit_statuses", [1, 2])
    transit_statuses = {int(value) for value in raw_statuses if str(value).strip() != ""}
    default_days = max(0, int(cfg.get("default_arrival_days", 3) or 3))
    today = (as_of or datetime.now()).date()
    result: dict[int, dict[str, Any]] = {}
    for receipt in receipts or []:
        if receipt.order_status is None or receipt.order_status not in transit_statuses:
            continue
        qty = max(Decimal("0"), receipt.expect_qty - receipt.recv_qty)
        if qty <= 0:
            continue
        arrival_days = (
            max(0, (receipt.expect_time.date() - today).days)
            if receipt.expect_time
            else default_days
        )
        row = result.setdefault(
            receipt.sku_id,
            {"qty": Decimal("0"), "arrival_days": arrival_days, "docs": []},
        )
        row["qty"] += qty
        row["arrival_days"] = min(row["arrival_days"], arrival_days)
        row["docs"].append(f"{receipt.order_no}：{qty.quantize(Decimal('0.01'))}件/{arrival_days}天")
    return result


def _in_transit_by_warehouse(
    receipts: list[InboundReceipt] | None,
    params: dict[str, Any] | None,
    as_of: datetime | None = None,
) -> dict[tuple[int, str], dict[str, Any]]:
    cfg = params or {}
    raw_statuses = cfg.get("in_transit_statuses", [1, 2])
    transit_statuses = {int(value) for value in raw_statuses if str(value).strip() != ""}
    default_days = max(0, int(cfg.get("default_arrival_days", 3) or 3))
    today = (as_of or datetime.now()).date()
    result: dict[tuple[int, str], dict[str, Any]] = {}
    for receipt in receipts or []:
        if receipt.order_status is None or receipt.order_status not in transit_statuses:
            continue
        qty = max(Decimal("0"), receipt.expect_qty - receipt.recv_qty)
        if qty <= 0:
            continue
        arrival_days = (
            max(0, (receipt.expect_time.date() - today).days)
            if receipt.expect_time
            else default_days
        )
        key = (receipt.sku_id, receipt.warehouse_code or "UNKNOWN")
        row = result.setdefault(
            key,
            {"qty": Decimal("0"), "arrival_days": arrival_days, "docs": []},
        )
        row["qty"] += qty
        row["arrival_days"] = min(row["arrival_days"], arrival_days)
        row["docs"].append(f"{receipt.order_no}：{qty.quantize(Decimal('0.01'))}件/{arrival_days}天")
    return result


def predict_stockout(
    forecasts: list[dict[str, Any]],
    inventory: list[InventoryItem],
    warnings: list[StockWarning],
    horizon_days: int = 14,
    receipts: list[InboundReceipt] | None = None,
    params: dict[str, Any] | None = None,
    as_of: datetime | None = None,
) -> list[dict[str, Any]]:
    ""
    warning_by_sku: dict[int, list[StockWarning]] = defaultdict(list)
    for warning in warnings:
        warning_by_sku[warning.sku_id].append(warning)
    stock_by_sku: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))
    for item in inventory:
        stock_by_sku[item.sku_id] += item.available_qty
    transit = _in_transit_summary(receipts, params, as_of=as_of)
    results: list[dict[str, Any]] = []
    for forecast in forecasts:
        sku_id = int(forecast["sku_id"])
        daily = _dec(forecast["avg_daily_demand"])
        available = stock_by_sku.get(sku_id, Decimal("0"))
        on_hand_days = available / daily if daily > 0 else Decimal(horizon_days * 2)
        info = transit.get(sku_id)
        in_transit_qty = info["qty"] if info else Decimal("0")
        arrival_days = info["arrival_days"] if info else None
        if daily > 0 and info and Decimal(arrival_days or 0) <= on_hand_days:
            days_left = (available + in_transit_qty) / daily
            effective_available = available + in_transit_qty
            transit_note = (
                f"已计入在途 {in_transit_qty.quantize(Decimal('0.01'))} 件，"
                f"预计 {arrival_days} 天到货，到货前库存可支撑"
            )
        else:
            days_left = on_hand_days
            effective_available = available
            if info:
                transit_note = (
                    f"在途 {in_transit_qty.quantize(Decimal('0.01'))} 件预计 {arrival_days} 天到货，"
                    f"晚于当前可售天数，短期风险未解除"
                )
            else:
                transit_note = "无在途入库单据"

        threshold = warning_by_sku.get(sku_id) or []
        min_stock = min((row.min_stock for row in threshold), default=Decimal("0"))
        risk = (
            "高" if days_left < 7 or effective_available < min_stock
            else ("中" if days_left < 14 else "低")
        )
        results.append(
            {
                "sku_code": forecast["sku_code"],
                "available_qty": str(available.quantize(Decimal("0.01"))),
                "in_transit_qty": str(in_transit_qty.quantize(Decimal("0.01"))),
                "effective_available_qty": str(effective_available.quantize(Decimal("0.01"))),
                "in_transit_arrival_days": arrival_days,
                "avg_daily_demand": str(daily),
                "days_to_stockout": str(days_left.quantize(Decimal("0.1"))),
                "horizon_days": horizon_days,
                "risk_level": risk,
                "threshold_min_stock": str(min_stock),
                "in_transit_note": transit_note,
                "reason": (
                    f"现货可支撑 {on_hand_days.quantize(Decimal('0.1'))} 天；"
                    f"{transit_note}；综合可支撑 {days_left.quantize(Decimal('0.1'))} 天；预警阈值 {min_stock}"
                ),
            }
        )
    results.sort(key=lambda item: Decimal(item["days_to_stockout"]))
    return results


def suggest_replenishment(
    forecasts: list[dict[str, Any]],
    inventory: list[InventoryItem],
    warnings: list[StockWarning],
    lead_time_days: int = 3,
    horizon_days: int = 14,
    receipts: list[InboundReceipt] | None = None,
    params: dict[str, Any] | None = None,
    as_of: datetime | None = None,
) -> list[dict[str, Any]]:
    ""
    stock_by_sku: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))
    for item in inventory:
        stock_by_sku[item.sku_id] += item.available_qty
    warning_by_sku: dict[int, StockWarning] = {}
    for warning in warnings:
        warning_by_sku.setdefault(warning.sku_id, warning)
    transit = _in_transit_summary(receipts, params, as_of=as_of)
    cover_days = Decimal(horizon_days + max(0, lead_time_days))
    results: list[dict[str, Any]] = []
    for forecast in forecasts:
        sku_id = int(forecast["sku_id"])
        daily = _dec(forecast["avg_daily_demand"])
        available = stock_by_sku.get(sku_id, Decimal("0"))
        info = transit.get(sku_id)
        in_transit_qty = info["qty"] if info else Decimal("0")
        arrival_days = info["arrival_days"] if info else None
        counted_transit = (
            in_transit_qty
            if info and Decimal(arrival_days if arrival_days is not None else cover_days) <= cover_days
            else Decimal("0")
        )
        effective_available = available + counted_transit
        target = daily * cover_days
        suggested = max(Decimal("0"), target - effective_available)
        warning = warning_by_sku.get(sku_id)
        min_stock = warning.min_stock if warning else Decimal("0")
        if min_stock > 0 and effective_available <= min_stock:
            trigger = "低于安全库存但无预测消耗" if suggested <= 0 else "预测缺口 + 低于预警阈值"
        elif suggested > 0:
            trigger = "预测缺口"
        else:
            trigger = "库存充足"
        if counted_transit > 0:
            transit_note = f"已扣减在途 {counted_transit.quantize(Decimal('0.01'))}，预计到货 {arrival_days} 天"
        elif in_transit_qty > 0:
            transit_note = f"在途 {in_transit_qty.quantize(Decimal('0.01'))} 到货晚于补货窗口，未扣减"
        else:
            transit_note = "无在途入库单据"
        results.append(
            {
                "sku_code": forecast["sku_code"],
                "suggested_qty": str(suggested.quantize(Decimal("0.01"))),
                "available_qty": str(available.quantize(Decimal("0.01"))),
                "effective_available_qty": str(effective_available.quantize(Decimal("0.01"))),
                "in_transit_qty": str(in_transit_qty.quantize(Decimal("0.01"))),
                "in_transit_arrival_days": arrival_days,
                "in_transit_note": transit_note,
                "forecast_window_qty": str(target.quantize(Decimal("0.01"))),
                "lead_time_days": lead_time_days,
                "trigger": trigger,
                "threshold_min_stock": str(min_stock),
                "warehouse_code": warning.warehouse_code if warning else "全部仓",
            }
        )
    results.sort(key=lambda item: Decimal(item["suggested_qty"]), reverse=True)
    return results


def suggest_transfer(
    inventory: list[InventoryItem],
    tasks: list[TaskRecord],
    warnings: list[StockWarning],
    sku_code: str | None = None,
    forecasts: list[dict[str, Any]] | None = None,
    params: dict[str, Any] | None = None,
    receipts: list[InboundReceipt] | None = None,
    as_of: datetime | None = None,
) -> list[dict[str, Any]]:
    ""
    cfg = params or {}
    inbound_cfg = cfg.get("inbound") if isinstance(cfg.get("inbound"), dict) else cfg
    transit = _in_transit_by_warehouse(receipts, inbound_cfg, as_of=as_of)
    max_out_ratio = _dec(cfg.get("max_out_ratio", 0.3))
    raw_lead_time = cfg.get("lead_time_days", 3)
    try:
        lead_time_days = max(1, int(raw_lead_time))
    except (TypeError, ValueError):
        lead_time_days = 3
    stock: dict[tuple[int, str], Decimal] = defaultdict(lambda: Decimal("0"))
    names: dict[int, str] = {}
    for item in inventory:
        if sku_code and sku_code not in f"{item.sku_code or ''} {item.sku_name or ''}":
            continue
        stock[(item.sku_id, item.warehouse_code or "UNKNOWN")] += item.available_qty
        names[item.sku_id] = item.sku_code or item.sku_name or str(item.sku_id)
    warning_by_sku = {warning.sku_id: warning for warning in warnings}
    warning_by_sku_warehouse = {
        (warning.sku_id, warning.warehouse_code): warning
        for warning in warnings
        if warning.warehouse_code
    }
    forecast_by_sku: dict[int, Decimal] = {}
    forecast_by_sku_warehouse: dict[tuple[int, str], Decimal] = {}
    for forecast_row in forecasts or []:
        if forecast_row.get("sku_id") is None:
            continue
        sku = int(forecast_row["sku_id"])
        daily = _dec(forecast_row.get("avg_daily_demand"))
        warehouse = forecast_row.get("warehouse_code")
        if warehouse:
            forecast_by_sku_warehouse[(sku, str(warehouse))] = daily
        else:
            forecast_by_sku.setdefault(sku, daily)
    raw_task_statuses = cfg.get("in_transit_task_statuses", [1, 2, 3])
    in_transit_task_statuses = {
        int(value) for value in raw_task_statuses if str(value).strip() != ""
    }
    in_transit = [
        task
        for task in tasks
        if task.status in in_transit_task_statuses and task.target_warehouse_id
    ]
    results: list[dict[str, Any]] = []
    sku_ids = sorted({sku_id for sku_id, _warehouse in stock})
    for sku_id in sku_ids:
        by_warehouse = [
            (warehouse, value)
            for (sku, warehouse), value in stock.items()
            if sku == sku_id
        ]
        if len(by_warehouse) < 2:
            continue
        threshold = warning_by_sku.get(sku_id)
        fallback_min_stock = threshold.min_stock if threshold else Decimal("0")

        def build_row(warehouse: str, value: Decimal) -> tuple[Any, ...]:
            warehouse_warning = warning_by_sku_warehouse.get(
                (sku_id, warehouse), threshold
            )
            min_stock = warehouse_warning.min_stock if warehouse_warning else fallback_min_stock
            daily = forecast_by_sku_warehouse.get(
                (sku_id, warehouse),
                forecast_by_sku.get(sku_id, Decimal("0")),
            )
            required = max(min_stock, daily * Decimal(lead_time_days))
            return warehouse, value, value - required, min_stock, daily, required

        surplus_rows = [build_row(warehouse, value) for warehouse, value in by_warehouse]
        surplus_rows.sort(key=lambda row: row[2], reverse=True)
        source_row = surplus_rows[0]
        target_row = surplus_rows[-1]
        source_warehouse, source_qty, source_surplus, source_min_stock, _source_daily, _source_required = source_row
        target_warehouse, target_qty, target_surplus, min_stock, daily, required = target_row
        if source_warehouse == target_warehouse or source_surplus <= 0 or target_surplus >= 0:
            continue

        transit_info = transit.get((sku_id, target_warehouse))
        target_in_transit = transit_info["qty"] if transit_info else Decimal("0")
        transit_arrival = transit_info["arrival_days"] if transit_info else None
        counted_target_transit = (
            target_in_transit
            if transit_info and int(transit_arrival if transit_arrival is not None else lead_time_days) <= lead_time_days
            else Decimal("0")
        )
        target_gap = max(Decimal("0"), -target_surplus - counted_target_transit)
        if target_gap <= 0:
            continue
        source_cap = min(
            max(Decimal("0"), source_surplus),
            max(Decimal("0"), source_qty - source_min_stock),
            max(Decimal("0"), source_qty * max_out_ratio),
        )
        qty = min(source_cap, target_gap)
        if qty <= 0:
            continue
        related_tasks = [
            task.task_no for task in in_transit if task.target_warehouse_id is not None
        ][:3]
        results.append(
            {
                "sku_code": names.get(sku_id, str(sku_id)),
                "source_warehouse": source_warehouse,
                "target_warehouse": target_warehouse,
                "source_available": str(source_qty.quantize(Decimal("0.01"))),
                "target_available": str(target_qty.quantize(Decimal("0.01"))),
                "source_surplus": str(source_surplus.quantize(Decimal("0.01"))),
                "target_gap": str(target_gap.quantize(Decimal("0.01"))),
                "target_in_transit_qty": str(target_in_transit.quantize(Decimal("0.01"))),
                "target_in_transit_arrival_days": transit_arrival,
                "required_qty": str(required.quantize(Decimal("0.01"))),
                "suggested_qty": str(qty.quantize(Decimal("0.01"))),
                "threshold_min_stock": str(min_stock),
                "lead_time_days": lead_time_days,
                "reason": f"{source_warehouse} 可用 {source_qty.quantize(Decimal('0.01'))}，富余 {source_surplus.quantize(Decimal('0.01'))}；"
                f"{target_warehouse} 可用 {target_qty.quantize(Decimal('0.01'))}，原始缺口 {(-target_surplus).quantize(Decimal('0.01'))}，"
                f"同物料在途入库 {counted_target_transit.quantize(Decimal('0.01'))}，实际缺口 {target_gap.quantize(Decimal('0.01'))}；"
                f"需求口径 max(日均{daily}×提前期{lead_time_days}天, 安全库存{min_stock})={required.quantize(Decimal('0.01'))}，"
                f"建议调拨 {qty.quantize(Decimal('0.01'))}",
                "in_transit_basis": (
                    f"同物料在途入库已扣减 {counted_target_transit.quantize(Decimal('0.01'))}，"
                    f"预计到货 {transit_arrival} 天；未带物料信息的未完成任务仅提示：{', '.join(related_tasks) or '无'}"
                ),
            }
        )
    results.sort(key=lambda item: Decimal(item["suggested_qty"]), reverse=True)
    return results


def forecast_labor(
    orders: list[FulfillmentOrder],
    tasks: list[TaskRecord],
    warehouse_code: str | None = None,
    days: int = 7,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ""
    cfg = params or {}
    w_order = float(cfg.get("weight_per_order", 0.35))
    w_task = float(cfg.get("weight_per_task", 0.5))
    w_line = float(cfg.get("weight_per_pick_line", 0))
    shift_hours = float(cfg.get("shift_hours", 8))
    horizon = max(1, min(int(days or 7), 90))
    filtered_orders = [
        order for order in orders if not warehouse_code or order.warehouse_code == warehouse_code
    ]
    filtered_tasks = [
        task for task in tasks if not warehouse_code or task.warehouse_code == warehouse_code
    ]
    dates = [order.created_at.date() for order in filtered_orders if order.created_at]
    dates.extend(task.created_at.date() for task in filtered_tasks if task.created_at)
    span = max(1, (max(dates) - min(dates)).days + 1) if dates else 1
    daily_orders = len(filtered_orders) / span
    daily_tasks = len(filtered_tasks) / span
    daily_lines = (
        sum(abs(getattr(task, "pick_line_count", 0) or 0) for task in filtered_tasks) / span
        if w_line > 0
        else 0.0
    )
    labor_hours = daily_orders * w_order + daily_tasks * w_task + daily_lines * w_line
    return {
        "warehouse_code": warehouse_code or "全部仓",
        "history_days": span,
        "avg_orders_per_day": round(daily_orders, 2),
        "avg_tasks_per_day": round(daily_tasks, 2),
        "avg_pick_lines_per_day": round(daily_lines, 2),
        "forecast_orders": round(daily_orders * horizon, 2),
        "forecast_tasks": round(daily_tasks * horizon, 2),
        "forecast_labor_hours": round(labor_hours * horizon, 2),
        "suggested_headcount": max(1, round(labor_hours / shift_hours, 1)),
        "horizon_days": horizon,
        "weight_source": "config/algorithm_params.yaml（业务经验值，后续可 OLS 校准）",
        "pick_line_source": (
            "已接入真实拣选行字段" if w_line > 0 else "未接真实拣选行字段，本版不计入"
        ),
        "method": (
            f"历史日均订单×{w_order} + 任务×{w_task} + 拣选行×{w_line}（人时），"
            f"按班次 {shift_hours:g} 小时折算；"
            f"{'拣选行按真实字段统计' if w_line > 0 else '拣选行未接真实字段，本版不计入'}"
        ),
    }


def detect_anomalies(
    receipts: list[InboundReceipt],
    checks: list[CheckResult],
    tasks: list[TaskRecord],
    params: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    ""
    cfg = params or {}
    abnormal_statuses = {
        int(value)
        for value in cfg.get("task_abnormal_statuses", [5, 6, 7, 8, 9])
        if str(value).strip() != ""
    }
    inbound_cfg = cfg.get("inbound") if isinstance(cfg.get("inbound"), dict) else cfg
    transit_statuses = {
        int(value)
        for value in inbound_cfg.get("in_transit_statuses", [1, 2])
        if str(value).strip() != ""
    }
    high_severity_statuses = {
        int(value)
        for value in cfg.get("high_severity_statuses", [6, 7, 8, 9])
        if str(value).strip() != ""
    }
    severity_abs = _dec(cfg.get("severity_abs_threshold", 10))
    severity_ratio = _dec(cfg.get("severity_ratio_threshold", Decimal("0.05")))

    def severity_of(delta: Decimal, baseline: Decimal | None) -> str:
        difference = abs(delta)
        if baseline and baseline > 0 and difference / abs(baseline) >= severity_ratio:
            return "高"
        return "高" if difference > severity_abs else "中"

    findings: list[dict[str, Any]] = []
    for receipt in receipts:
        if receipt.order_status is not None and receipt.order_status in transit_statuses:
            continue
        delta = receipt.expect_qty - receipt.recv_qty
        if delta > 0:
            findings.append(
                {
                    "type": "入库短收",
                    "doc_no": receipt.order_no,
                    "sku_code": receipt.sku_code,
                    "delta_qty": str(delta),
                    "severity": severity_of(delta, receipt.expect_qty),
                    "clue": f"应收 {receipt.expect_qty}，实收 {receipt.recv_qty}，核对供应商送货单",
                }
            )
        elif delta < 0:
            over = -delta
            findings.append(
                {
                    "type": "入库超收",
                    "doc_no": receipt.order_no,
                    "sku_code": receipt.sku_code,
                    "delta_qty": str(over),
                    "severity": severity_of(over, receipt.expect_qty),
                    "clue": f"应收 {receipt.expect_qty}，实收 {receipt.recv_qty}，多收 {over}",
                }
            )
    for check in checks:
        if check.real_qty is not None:
            delta = check.book_qty - check.real_qty
            if delta != 0:
                direction = "盘亏" if delta > 0 else "盘盈"
                findings.append(
                    {
                        "type": f"盘点差异（{direction}）",
                        "direction": direction,
                        "doc_no": check.order_no,
                        "sku_code": check.sku_code,
                        "delta_qty": str(delta),
                        "severity": severity_of(delta, check.book_qty),
                        "clue": f"{direction}；账面 {check.book_qty}，实盘 {check.real_qty}，库位 {check.location_code}",
                    }
                )
        if check.item_count != check.input_count:
            findings.append(
                {
                    "type": "盘点录入缺失",
                    "doc_no": check.order_no,
                    "sku_code": check.sku_code,
                    "delta_qty": str(check.item_count - check.input_count),
                    "severity": "高",
                    "clue": f"应盘 {check.item_count} 项，已录 {check.input_count} 项",
                }
            )
    for task in tasks:
        if task.status in abnormal_statuses or task.abnormal_reason:
            findings.append(
                {
                    "type": "任务异常",
                    "doc_no": task.task_no,
                    "sku_code": task.abnormal_reason or "未注明",
                    "delta_qty": "0",
                    "severity": "高" if task.status in high_severity_statuses else "中",
                    "clue": f"任务状态 {task.status}，执行人 {task.executor_name or '未分配'}",
                }
            )
    # 同一盘点单/任务在多张明细行上重复出现时，业务上只需要一条异常记录。
    # 这里按稳定业务字段去重，避免详情里出现几十条“看起来一样”的数据。
    unique_findings: list[dict[str, Any]] = []
    seen_findings: set[tuple[tuple[str, str], ...]] = set()
    for finding in findings:
        key = _dict_key(finding)
        if key in seen_findings:
            continue
        seen_findings.add(key)
        unique_findings.append(finding)
    return unique_findings[:50]


def predict_fulfillment_risk(
    orders: list[FulfillmentOrder], params: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    ""
    cfg = params or {}
    cancel_statuses = {
        int(value)
        for value in cfg.get("cancel_statuses", [7, 8])
        if str(value).strip() != ""
    }
    abnormal_statuses = {
        int(value)
        for value in cfg.get("abnormal_statuses", [5, 6])
        if str(value).strip() != ""
    }
    active_orders = [
        order for order in orders if order.status not in cancel_statuses
    ]
    valid = [order for order in active_orders if order.plan_time]
    on_time = sum(
        1
        for order in valid
        if (order.ship_time or order.task_finish_time)
        and (order.ship_time or order.task_finish_time) <= order.plan_time
    )
    on_time_rate = on_time / len(valid) if valid else 1.0
    results: list[dict[str, Any]] = []
    for order in active_orders:
        if not order.plan_time:
            continue
        actual = order.ship_time or order.task_finish_time
        delay_hours = (
            (actual - order.plan_time).total_seconds() / 3600 if actual else 0.0
        )
        if (
            order.status in abnormal_statuses
            or order.task_status in abnormal_statuses
            or order.abnormal_reason
        ):
            risk = "高"
            escalation = "立即通知主管，核查任务异常并改派"
        elif delay_hours > 0:
            risk = "高" if delay_hours > 24 else "中"
            escalation = "重新承诺交期并优先安排复核发货"
        elif actual is None:
            risk = "中"
            escalation = "未发货且无完成时间，检查任务排队"
        else:
            risk = "低"
            escalation = "按计划履约，无需升级"
        results.append(
            {
                "order_no": order.order_no,
                "warehouse_code": order.warehouse_code,
                "plan_time": order.plan_time.isoformat(),
                "actual_time": actual.isoformat() if actual else None,
                "delay_hours": round(delay_hours, 1),
                "risk_level": risk,
                "historical_on_time_rate": round(on_time_rate, 3),
                "escalation": escalation,
            }
        )
    risk_order = {"高": 0, "中": 1, "低": 2}
    results.sort(
        key=lambda item: (
            -item["delay_hours"],
            risk_order.get(item["risk_level"], 3),
            str(item["order_no"]),
        )
    )
    return results


def predict_maintenance(
    devices: list[Device],
    records: list[MaintenanceRecord],
    as_of: datetime | None = None,
) -> list[dict[str, Any]]:
    ""
    by_device: dict[int, list[MaintenanceRecord]] = defaultdict(list)
    for record in records:
        by_device[record.device_id].append(record)
    results: list[dict[str, Any]] = []
    for device in devices:
        items = sorted(
            by_device.get(device.id, []),
            key=lambda record: record.report_time or datetime.min,
        )
        if not items:
            continue
        intervals = [
            (items[index].report_time - items[index - 1].report_time).days
            for index in range(1, len(items))
            if items[index].report_time and items[index - 1].report_time
        ]
        interval = sum(intervals) / len(intervals) if intervals else float(device.maintain_cycle or 30)
        last = items[-1].report_time
        next_window = last + timedelta(days=max(1, int(interval))) if last else None
        elapsed = ((as_of or datetime.now()) - last).days if last else 0
        cycle = device.maintain_cycle or 30
        risk = "高" if elapsed > interval * 1.2 else ("中" if elapsed > cycle * 0.8 else "低")
        avg_labor = sum(record.labor_minutes for record in items) / len(items) / 60
        avg_cost = sum((record.total_cost for record in items), Decimal("0")) / len(items)
        results.append(
            {
                "device_code": device.code,
                "device_name": device.name,
                "maintenance_type": items[-1].maintenance_type,
                "sample_records": len(items),
                "avg_interval_days": round(interval, 1),
                "last_report_time": last.isoformat() if last else None,
                "next_maintenance_window": next_window.isoformat() if next_window else None,
                "elapsed_days": elapsed,
                "risk_level": risk,
                "avg_labor_hours": round(avg_labor, 2),
                "avg_cost": str(avg_cost.quantize(Decimal("0.01"))),
                "reason": f"近{len(items)}次维护平均间隔 {interval:.1f} 天，已过 {elapsed} 天，规则周期 {cycle} 天",
            }
        )
    risk_order = {"高": 0, "中": 1, "低": 2}
    results.sort(
        key=lambda item: (
            risk_order.get(item["risk_level"], 3),
            str(item["device_code"]),
        )
    )
    return results


def suggest_pick_path(
    wave_no: str | None,
    locations: list[Location],
    pick_codes: list[str],
    tasks: list[TaskRecord],
    devices: list[Device] | None = None,
    routing_strategy: str = "NEAREST",
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ""
    cfg = params or {}
    raw_active = cfg.get("active_task_statuses")
    if raw_active is not None:
        active_statuses: set[int] = set()
        for value in raw_active or []:
            try:
                active_statuses.add(int(value))
            except (TypeError, ValueError):
                continue
        tasks = [task for task in tasks if task.status in active_statuses]
    coords = {
        location.code: (float(location.row_no), float(location.col_no))
        for location in locations
        if location.row_no is not None and location.col_no is not None
    }
    if not coords:
        return {
            "wave_no": wave_no or "全部待拣任务",
            "routing_strategy": str(routing_strategy or "NEAREST").upper(),
            "ordered_locations": [],
            "stop_count": 0,
            "estimated_distance": {"value": 0.0, "unit": "坐标格", "note": "无可用库位坐标"},
            "estimated_minutes": {"value": 0.0, "unit": "分钟"},
            "congestion_factor": "无库位坐标，未估算",
            "device_availability": "无库位坐标，未估算",
            "method": "无可用库位坐标，未生成路径",
        }

    points = [code for code in dict.fromkeys(pick_codes) if code in coords]
    if not points:
        points = sorted(coords)[:5]
    anchor = (
        min(coords[code][0] for code in points),
        min(coords[code][1] for code in points),
    )
    strategy = str(routing_strategy or "NEAREST").upper()
    if strategy not in {"NEAREST", "S_SHAPE", "RETURN"}:
        strategy = "NEAREST"

    if strategy == "NEAREST":
        ordered, total_distance = _nearest_route(points, coords, anchor)
        method_note = (
            "启发式就近取货，未强制巷道单向遍历，可能存在局部回头路，"
            "建议结合前置区复核；拥堵和设备状态按配置权重处理"
        )
    else:
        ordered, total_distance = _aisle_route(points, coords, strategy)
        method_note = (
            "布局感知巷道遍历（按列分组巷道，组内按行顺序或蛇形前进），"
            "减少跨巷道回头；拥堵和设备状态按配置权重处理"
        )

    meters_per_grid = max(0.0, float(_dec(cfg.get("meters_per_grid", 0))))
    walk_speed = float(_dec(cfg.get("walk_speed_m_per_min", 60)))
    if walk_speed <= 0:
        walk_speed = 60.0
    pick_minutes_per_stop = max(0.0, float(_dec(cfg.get("pick_minutes_per_stop", 2))))
    congestion_weight = max(0.0, float(_dec(cfg.get("congestion_weight_per_task", 0))))
    congestion_max_extra = max(0.0, float(_dec(cfg.get("congestion_max_extra", 0.5))))
    idle_device_delay = max(0.0, float(_dec(cfg.get("idle_device_delay_minutes", 0))))

    density = defaultdict(int)
    for task in tasks:
        if task.target_location_id:
            density[task.target_location_id] += 1
    busy = sum(density.values())
    idle_devices = [device for device in (devices or []) if device.status != 1]

    congestion_multiplier = 1.0 + min(congestion_max_extra, busy * congestion_weight)
    device_delay_minutes = len(idle_devices) * idle_device_delay

    distance_info: dict[str, Any] = {
        "value": round(total_distance, 2),
        "unit": "坐标格",
        "note": "按库位行列格数计算的相对距离；未配置现场格距时为相对值，不是物理米数",
    }
    if meters_per_grid > 0:
        distance_m = total_distance * meters_per_grid
        distance_info["meters"] = {"value": round(distance_m, 2), "unit": "米"}
        distance_info["note"] = "按算法参数配置的实际格距换算，需现场标定"
        base_minutes = distance_m / walk_speed + len(ordered) * pick_minutes_per_stop
        time_basis = (
            f"距离(米)/步行速度{walk_speed:g} + 停留点数×{pick_minutes_per_stop:g}分钟"
        )
    else:
        base_minutes = total_distance * 1.5 + len(ordered) * 2
        time_basis = "距离(坐标格)×1.5 + 停留点数×2分钟；未标定格距，仅供相对比较"

    estimated_minutes = base_minutes * congestion_multiplier + device_delay_minutes
    method_note += (
        f"；耗时公式：({time_basis})×拥堵系数{congestion_multiplier:.2f}"
        f"+非运行设备预占缓冲{device_delay_minutes:.1f}分钟"
    )

    congestion_text = (
        f"当前任务快照 {busy} 条/当前快照；已按每任务 {congestion_weight:g} 计入耗时，"
        f"当前拥堵系数 {congestion_multiplier:.2f}"
        if congestion_weight > 0
        else f"当前任务快照 {busy} 条/当前快照；未配置时间权重，仅作风险提示，未计入耗时"
    )
    device_text = (
        f"非运行设备 {len(idle_devices)} 台；已按每台 {idle_device_delay:g} 分钟计入预占/绕行缓冲"
        "（保守假设：不代表等待所有设备恢复）"
        if idle_device_delay > 0
        else f"非运行设备 {len(idle_devices)} 台；未配置缓冲权重，仅作风险提示，未计入耗时"
    )

    return {
        "wave_no": wave_no or "全部待拣任务",
        "routing_strategy": strategy,
        "ordered_locations": ordered,
        "stop_count": len(ordered),
        "estimated_distance": distance_info,
        "estimated_minutes": {"value": round(estimated_minutes, 1), "unit": "分钟"},
        "congestion_factor": congestion_text,
        "device_availability": device_text,
        "method": method_note,
    }


def _nearest_route(
    points: list[str],
    coords: dict[str, tuple[float, float]],
    anchor: tuple[float, float],
) -> tuple[list[str], float]:
    ""
    remaining = list(points)
    ordered: list[str] = []
    current = anchor
    total = 0.0
    while remaining:
        next_code = min(
            remaining,
            key=lambda code: hypot(coords[code][0] - current[0], coords[code][1] - current[1]),
        )
        step = hypot(coords[next_code][0] - current[0], coords[next_code][1] - current[1])
        total += step
        ordered.append(next_code)
        current = coords[next_code]
        remaining.remove(next_code)
    return ordered, total


def _aisle_route(
    points: list[str],
    coords: dict[str, tuple[float, float]],
    strategy: str,
) -> tuple[list[str], float]:
    ""
    aisles: dict[float, list[tuple[float, str]]] = defaultdict(list)
    for code in points:
        row, col = coords[code]
        aisles[col].append((row, code))
    ordered: list[str] = []
    total = 0.0
    current: tuple[float, float] | None = None
    for index, col in enumerate(sorted(aisles)):
        members = sorted(aisles[col], key=lambda item: item[0])
        if strategy == "S_SHAPE" and index % 2 == 1:
            members.reverse()

        first_row, first_code = members[0]
        if current is not None:
            total += hypot(first_row - current[0], col - current[1])
        ordered.append(first_code)

        for position in range(1, len(members)):
            prev_row, _ = members[position - 1]
            row, code = members[position]
            total += abs(row - prev_row)
            ordered.append(code)

        if strategy == "RETURN":
            total += abs(members[0][0] - members[-1][0])
        current = (members[-1][0], col) if strategy == "S_SHAPE" else (members[0][0], col)
    return ordered, total

