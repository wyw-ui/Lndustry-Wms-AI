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
    as_of: datetime | None = None,
) -> list[dict[str, Any]]:
    ""
    cfg = params or {}
    early_floor = _dec(cfg.get("early_floor", cfg.get("trend_smoothing", 1.0)))
    trend_min = _dec(cfg.get("trend_min", -0.9))
    trend_max = _dec(cfg.get("trend_max", 2.0))
    low_pct = _dec(cfg.get("confidence_low_pct", 0.8))
    high_pct = _dec(cfg.get("confidence_high_pct", 20.0))
    season_period = max(1, int(cfg.get("seasonal_period_days", 7) or 7))
    min_season_samples = max(2, int(cfg.get("min_seasonal_samples", 14) or 14))
    seasonal_blend = _dec(cfg.get("seasonal_blend", 0.4))
    seasonal_blend = max(Decimal("0"), min(seasonal_blend, Decimal("1")))
    horizon = max(1, min(int(days if days is not None else 7), 90))
    cutoff = as_of.date() if as_of else None
    grouped: dict[int, dict[Any, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    codes: dict[int, str] = {}
    for movement in movements:
        if not _is_outbound(movement) or not movement.occurred_at:
            continue
        day = _date(movement.occurred_at)
        if cutoff is not None and day is not None and day > cutoff:
            continue
        if sku_code and sku_code not in f"{movement.sku_code or ''} {movement.sku_name or ''}":
            continue
        code = movement.sku_code or movement.sku_name or str(movement.sku_id)
        # 同一物料编码/名称变化时只保留一条序列，不能被拆成两个预测结果。
        codes.setdefault(movement.sku_id, code)
        grouped[movement.sku_id][day] += abs(movement.quantity)

    results: list[dict[str, Any]] = []
    for sku_id, daily in grouped.items():
        code = codes[sku_id]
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
            if early <= early_floor:
                method_core += f"；历史基线过低，趋势已钳制到 {trend_max}，可能低估新品爆发"

        blended = average * (Decimal("1") + trend)
        forecast = blended * Decimal(horizon)

        active_days = [day for day in dates if daily[day] > 0]
        # 有记录日期（含显式零出库）才作为季节样本；补零但无记录的日期视为「无记录」。
        recorded_days = set(dates)
        season_sample_days = [day for day in full_dates if day in recorded_days]
        seasonal_missing_slots: list[int] = []
        if len(season_sample_days) >= min_season_samples and season_period > 1:
            season_total = sum((filled[day] for day in season_sample_days), Decimal("0"))
            season_avg = season_total / Decimal(len(season_sample_days))
            season_by_slot: dict[int, list[Decimal]] = defaultdict(list)
            for day in season_sample_days:
                # 以窗口首日为相位基准，支持 7 天以外的季节周期。
                season_by_slot[(day - first_day).days % season_period].append(filled[day])
            if season_avg > 0:
                factors: dict[int, Decimal] = {}
                for slot in range(season_period):
                    bucket = season_by_slot.get(slot, [])
                    if bucket:
                        bucket_avg = sum(bucket, Decimal("0")) / Decimal(len(bucket))
                        factor = bucket_avg / season_avg
                        # 有记录且明确为零的槽位必须保留 0，不能按中性 1.0 高估。
                        factors[slot] = (
                            Decimal("0") if factor == 0
                            else max(Decimal("0.2"), min(factor, Decimal("3.0")))
                        )
                    else:
                        factors[slot] = Decimal("1")
                        seasonal_missing_slots.append(slot)
                seasonal_total = Decimal("0")
                future_day = last_day + timedelta(days=1)
                for _ in range(horizon):
                    seasonal_total += blended * factors[(future_day - first_day).days % season_period]
                    future_day += timedelta(days=1)
                forecast = forecast * (Decimal("1") - seasonal_blend) + seasonal_total * seasonal_blend
                method_core += (
                    f" + {season_period}日季节基线（{len(season_sample_days)}个有记录样本日，"
                    f"其中{len(active_days)}个有出库，混合权重 {seasonal_blend}"
                )
                if seasonal_missing_slots:
                    method_core += f"，{len(seasonal_missing_slots)}个无记录槽按中性系数1.0处理"
                method_core += "）"

        low = forecast * low_pct
        high = forecast * high_pct
        method_core += (
            "；区间为经验包络（下界保守、上界仅作极端波动参考），不是预测精度或置信区间"
        )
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
                "method_display": (
                    "依据历史出库量、近期趋势和周季节波动估算；区间为经验包络，"
                    "下界是保守参考、上界仅作极端波动提示，不是预测精度；仅供人工复核。"
                ),
            }
        )
    results.sort(key=lambda item: Decimal(item["forecast_qty"]), reverse=True)
    return results


def _in_transit_summary(
    receipts: list[InboundReceipt] | None,
    params: dict[str, Any] | None,
    as_of: datetime | None = None,
) -> dict[int, dict[str, Any]]:
    """汇总在途入库，返回 {sku_id: {qty, arrival_days, buckets, docs, estimated_count}}。

    显式契约：`arrival_days` 恒为非 None 整数天数；`buckets` 按到货日分组，
    每项含 qty / arrival_days / estimated_count / docs。当单据无预约到货日
    （expect_time is None）时回填 `default_arrival_days`（默认 3，最小 0），
    并置 `estimated_count += 1`，doc 中标注「按默认到货天数估算」。
    `arrival_days` 仅为最早到货日展示字段，下游必须用 `_counted_transit_in_window`
    按 buckets 分桶扣减，不能把整批在途都当成最早到货日可用。
    若未来允许「不估算」路径（如 default=0 表示未知），必须同步改下游保守分支。
    """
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
        estimated = receipt.expect_time is None
        arrival_days = (
            max(0, (receipt.expect_time.date() - today).days)
            if receipt.expect_time
            else default_days
        )
        row = result.setdefault(
            receipt.sku_id,
            {
                "qty": Decimal("0"),
                "arrival_days": arrival_days,
                "buckets": {},
                "docs": [],
                "estimated_count": 0,
            },
        )
        bucket = row["buckets"].setdefault(
            arrival_days,
            {"qty": Decimal("0"), "estimated_count": 0, "docs": []},
        )
        row["qty"] += qty
        # 兼容字段：保留最早到货日供展示，但下游必须按 buckets 分桶扣减。
        row["arrival_days"] = min(row["arrival_days"], arrival_days)
        bucket["qty"] += qty
        if estimated:
            row["estimated_count"] += 1
            bucket["estimated_count"] += 1
        doc = (
            f"{receipt.order_no}：{qty.quantize(Decimal('0.01'))}件/{arrival_days}天"
            + ("（按默认到货天数估算）" if estimated else "")
        )
        row["docs"].append(doc)
        bucket["docs"].append(doc)
    for row in result.values():
        row["buckets"] = [
            {
                "qty": bucket["qty"],
                "arrival_days": days,
                "estimated_count": bucket["estimated_count"],
                "docs": bucket["docs"],
            }
            for days, bucket in sorted(row["buckets"].items())
        ]
    return result


def _counted_transit_in_window(
    info: dict[str, Any] | None,
    cutoff_days: Decimal,
) -> tuple[Decimal, list[dict[str, Any]]]:
    """按到货日分桶扣减在途；只计入 cutoff_days 内到货的数量。"""
    if not info:
        return Decimal("0"), []
    counted = Decimal("0")
    applied: list[dict[str, Any]] = []
    for bucket in info.get("buckets") or []:
        days = int(bucket["arrival_days"])
        if days <= cutoff_days:
            counted += bucket["qty"]
            applied.append(bucket)
    return counted, applied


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


def _warehouse_shortage_details(
    sku_id: int,
    inventory: list[InventoryItem],
    warnings: list[StockWarning],
) -> list[tuple[str, Decimal]]:
    """跨仓单仓缺口：返回 [(描述, 缺口量)]，只统计有该仓预警阈值的仓。

    全局按 SKU 聚合会掩盖「总量够、但某仓低于安全库存」的情况（客户验收会质疑）。
    """
    stock_by_wh: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    warehouses: set[str] = set()
    for item in inventory:
        if item.sku_id != sku_id:
            continue
        wh = item.warehouse_code or "UNKNOWN"
        warehouses.add(wh)
        stock_by_wh[wh] += item.available_qty
    if len(warehouses) < 2:
        return []
    min_by_wh: dict[str, Decimal] = {}
    for warning in warnings:
        if warning.sku_id == sku_id and warning.warehouse_code:
            current = min_by_wh.get(warning.warehouse_code)
            if current is None or warning.min_stock > current:
                min_by_wh[warning.warehouse_code] = warning.min_stock
    details: list[tuple[str, Decimal]] = []
    for wh in sorted(warehouses):
        threshold = min_by_wh.get(wh)
        if threshold is not None and threshold > 0 and stock_by_wh[wh] < threshold:
            gap = threshold - stock_by_wh[wh]
            details.append((
                f"{wh} 仓可用 {stock_by_wh[wh].quantize(Decimal('0.01'))}"
                f" 低于该仓安全库存 {threshold.quantize(Decimal('0.01'))}，缺口 {gap.quantize(Decimal('0.01'))}",
                gap,
            ))
    return details


def _warehouse_shortages(
    sku_id: int,
    inventory: list[InventoryItem],
    warnings: list[StockWarning],
) -> list[str]:
    """跨仓单仓缺口描述列表（供披露与 warnings 用）。"""
    return [text for text, _gap in _warehouse_shortage_details(sku_id, inventory, warnings)]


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
    horizon_days = max(1, int(horizon_days if horizon_days is not None else 14))
    cfg = params or {}
    risk_high_days = Decimal(str(cfg.get("risk_high_days", 7)))
    risk_medium_days = Decimal(str(cfg.get("risk_medium_days", 14)))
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
        arrival_text = "未知" if arrival_days is None else str(arrival_days)
        estimated_count = int((info or {}).get("estimated_count") or 0)
        estimate_note = (
            f"（其中 {estimated_count} 单无预约到货日，按默认 {arrival_text} 天估算）"
            if estimated_count else ""
        )
        # 保守分支：arrival_days 为 None 表示到货时间未知，不计入可用库存。
        # 正常路径下 _in_transit_summary 契约保证非 None（estimated 时回填 default_days）。
        # 多笔在途按到货日分桶，只计入可售天数内到货的部分，不再用最早到货日代表整批。
        arrival_known = arrival_days is not None
        counted_transit, applied_buckets = _counted_transit_in_window(info, on_hand_days)
        if daily > 0 and info and arrival_known and counted_transit > 0:
            days_left = (available + counted_transit) / daily
            effective_available = available + counted_transit
            bucket_text = "、".join(
                f"{bucket['qty'].quantize(Decimal('0.01'))}件/{bucket['arrival_days']}天"
                for bucket in applied_buckets
            )
            transit_note = (
                f"在途 {in_transit_qty.quantize(Decimal('0.01'))} 件中，"
                f"仅 {counted_transit.quantize(Decimal('0.01'))} 件在可售期内到货（{bucket_text}），"
                f"已计入可用库存{estimate_note}"
            )
        else:
            days_left = on_hand_days
            effective_available = available
            if info:
                reason = (
                    "到货时间未知，保守不计入可用库存"
                    if not arrival_known
                    else f"可售期内无到货（最早 {arrival_text} 天），短期风险未解除"
                )
                transit_note = (
                    f"在途 {in_transit_qty.quantize(Decimal('0.01'))} 件预计最早 {arrival_text} 天到货，"
                    f"{reason}{estimate_note}"
                )
            else:
                transit_note = "无在途入库单据"

        threshold = warning_by_sku.get(sku_id) or []
        min_stock = min((row.min_stock for row in threshold), default=Decimal("0"))
        shortages = _warehouse_shortages(sku_id, inventory, warnings)
        if shortages:
            risk = "高"
        else:
            risk = (
                "高" if days_left < risk_high_days or effective_available < min_stock
                else ("中" if days_left < risk_medium_days else "低")
            )
        shortage_note = (
            "；单仓缺口：" + "；".join(shortages) + "（全局聚合可能掩盖单仓不足）"
            if shortages else ""
        )
        result_row = {
            "sku_code": forecast["sku_code"],
            "available_qty": str(available.quantize(Decimal("0.01"))),
            "in_transit_qty": str(in_transit_qty.quantize(Decimal("0.01"))),
            "effective_available_qty": str(effective_available.quantize(Decimal("0.01"))),
            "in_transit_arrival_days": arrival_days,
            "in_transit_buckets": [
                {
                    "arrival_days": bucket["arrival_days"],
                    "qty": str(bucket["qty"].quantize(Decimal("0.01"))),
                    "estimated_count": bucket["estimated_count"],
                }
                for bucket in ((info or {}).get("buckets") or [])
            ],
            "risk_thresholds_days": {
                "high": str(risk_high_days),
                "medium": str(risk_medium_days),
            },
            "avg_daily_demand": str(daily),
            "days_to_stockout": str(days_left.quantize(Decimal("0.1"))),
            "horizon_days": horizon_days,
            "risk_level": risk,
            "threshold_min_stock": str(min_stock),
            "in_transit_note": transit_note,
            "warehouse_shortages": shortages,
            "reason": (
                f"现货可支撑 {on_hand_days.quantize(Decimal('0.1'))} 天；"
                f"{transit_note}；综合可支撑 {days_left.quantize(Decimal('0.1'))} 天；预警阈值 {min_stock}"
                f"{shortage_note}"
            ),
        }
        if estimated_count > 0:
            result_row["warnings"] = [
                f"SKU {forecast['sku_code']} 有 {estimated_count} 单在途无预约到货日，"
                f"按默认 {arrival_text} 天估算，实际到货时间以采购确认为准"
            ]
        if shortages:
            result_row.setdefault("warnings", []).extend(
                f"SKU {forecast['sku_code']} {item}" for item in shortages
            )
        results.append(result_row)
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
    horizon_days = max(1, int(horizon_days if horizon_days is not None else 14))
    lead_time_days = max(0, int(lead_time_days if lead_time_days is not None else 0))
    stock_by_sku: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))
    for item in inventory:
        stock_by_sku[item.sku_id] += item.available_qty
    warning_by_sku: dict[int, StockWarning] = {}
    warning_by_sku_warehouse: dict[tuple[int, str], StockWarning] = {}
    for warning in warnings:
        warning_by_sku.setdefault(warning.sku_id, warning)
        if warning.warehouse_code:
            warning_by_sku_warehouse.setdefault(
                (warning.sku_id, warning.warehouse_code), warning
            )
    warehouses_by_sku: dict[int, set[str]] = defaultdict(set)
    for item in inventory:
        if item.warehouse_code:
            warehouses_by_sku[item.sku_id].add(item.warehouse_code)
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
        arrival_text = "未知" if arrival_days is None else str(arrival_days)
        # 与 predict_stockout 口径统一：arrival_days is None 表示到货时间未知，保守不计入在途。
        # 正常路径下 _in_transit_summary 契约保证非 None（estimated 时回填 default_days），
        # 此处防御上游「不估算」路径，避免 `None or cover_days` 把未知到货当成立即到货（宁少补货的反向风险）。
        arrival_known = arrival_days is not None
        counted_transit, applied_buckets = _counted_transit_in_window(info, cover_days)
        if not arrival_known:
            counted_transit = Decimal("0")
            applied_buckets = []
        effective_available = available + counted_transit
        target = daily * cover_days
        suggested = max(Decimal("0"), target - effective_available)
        mapped_warehouses = warehouses_by_sku.get(sku_id) or set()
        single_warehouse = next(iter(mapped_warehouses)) if len(mapped_warehouses) == 1 else None
        warning = (
            warning_by_sku_warehouse.get((sku_id, single_warehouse))
            if single_warehouse
            else None
        ) or warning_by_sku.get(sku_id)
        warning_scope = single_warehouse or (
            warning.warehouse_code if warning and warning.warehouse_code else "全部仓"
        )
        min_stock = warning.min_stock if warning else Decimal("0")
        if min_stock > 0 and effective_available <= min_stock:
            trigger = "低于安全库存但无预测消耗" if suggested <= 0 else "预测缺口 + 低于预警阈值"
        elif suggested > 0:
            trigger = "预测缺口"
        else:
            trigger = "库存充足"
        estimated_count = int((info or {}).get("estimated_count") or 0)
        estimate_note = (
            f"（其中 {estimated_count} 单无预约到货日，按默认 {arrival_text} 天估算）"
            if estimated_count else ""
        )
        if counted_transit > 0:
            bucket_text = "、".join(
                f"{bucket['qty'].quantize(Decimal('0.01'))}件/{bucket['arrival_days']}天"
                for bucket in applied_buckets
            )
            transit_note = (
                f"在途 {in_transit_qty.quantize(Decimal('0.01'))} 件中，"
                f"仅 {counted_transit.quantize(Decimal('0.01'))} 件在补货窗口内到货（{bucket_text}），"
                f"已扣减{estimate_note}"
            )
        elif in_transit_qty > 0:
            transit_note = (
                f"在途 {in_transit_qty.quantize(Decimal('0.01'))} 到货晚于补货窗口，未扣减{estimate_note}"
            )
        else:
            transit_note = "无在途入库单据"
        shortage_details = _warehouse_shortage_details(sku_id, inventory, warnings)
        shortages = [text for text, _gap in shortage_details]
        if shortages and single_warehouse is None:
            # 跨仓全局聚合掩盖单仓缺口：trigger 升级并把补货量抬到至少覆盖最大单仓缺口，
            # 避免「总量够 → 不补货 → 缺货仓继续缺」的错误结论。
            trigger = "单仓缺口（全局聚合掩盖）"
            max_gap = max((gap for _text, gap in shortage_details), default=Decimal("0"))
            suggested = max(suggested, max_gap)
        shortage_note = (
            "；单仓缺口：" + "；".join(shortages) if shortages else ""
        )
        result_row = {
            "sku_code": forecast["sku_code"],
            "suggested_qty": str(suggested.quantize(Decimal("0.01"))),
            "available_qty": str(available.quantize(Decimal("0.01"))),
            "effective_available_qty": str(effective_available.quantize(Decimal("0.01"))),
            "in_transit_qty": str(in_transit_qty.quantize(Decimal("0.01"))),
            "in_transit_arrival_days": arrival_days,
            "in_transit_buckets": [
                {
                    "arrival_days": bucket["arrival_days"],
                    "qty": str(bucket["qty"].quantize(Decimal("0.01"))),
                    "estimated_count": bucket["estimated_count"],
                }
                for bucket in ((info or {}).get("buckets") or [])
            ],
            "in_transit_note": transit_note + shortage_note,
            "forecast_window_qty": str(target.quantize(Decimal("0.01"))),
            "lead_time_days": lead_time_days,
            "trigger": trigger,
            "threshold_min_stock": str(min_stock),
            "warning_note": "" if warning else "无预警阈值记录，安全库存按0处理",
            "warehouse_code": warning_scope,
            "warehouse_shortages": shortages,
        }
        if shortages and single_warehouse is None:
            # 立库多仓正确策略是「先调拨，后补货」：直接抬全局补货量会加剧总库存过剩，
            # 且补来的货未必落到缺货仓。此处给出可调拨引导（不改补货量主口径，保守可回退）。
            result_row["transfer_hint"] = (
                "检测到跨仓失衡，建议先执行跨仓调拨（suggest_transfer）将富余仓库存调至缺口仓，"
                "再根据调拨后缺口决定补货量；当前补货量已按最大单仓缺口抬升，可能高于真实总需求"
            )
            result_row.setdefault("warnings", []).append(result_row["transfer_hint"])
        if estimated_count > 0:
            result_row["warnings"] = [
                f"SKU {forecast['sku_code']} 有 {estimated_count} 单在途无预约到货日，"
                f"按默认 {arrival_text} 天估算，实际到货时间以采购确认为准"
            ]
        if shortages:
            result_row.setdefault("warnings", []).extend(
                f"SKU {forecast['sku_code']} {item}" for item in shortages
            )
        results.append(result_row)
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
                    f"预计到货 {transit_arrival} 天；当前数据模型无任务物料字段，"
                    f"以下为全局在途任务前3条，与当前物料无关，仅供参考：{', '.join(related_tasks) or '无'}"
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
    as_of: datetime | None = None,
) -> dict[str, Any]:
    ""
    cfg = params or {}
    w_order = float(cfg.get("weight_per_order", 0.35))
    w_task = float(cfg.get("weight_per_task", 0.5))
    w_line = float(cfg.get("weight_per_pick_line", 0))
    shift_hours = float(cfg.get("shift_hours", 8))
    horizon = max(1, min(int(days if days is not None else 7), 90))
    cutoff = as_of.date() if as_of else None
    filtered_orders = [
        order for order in orders
        if (not warehouse_code or order.warehouse_code == warehouse_code)
        and (cutoff is None or not order.created_at or order.created_at.date() <= cutoff)
    ]
    filtered_tasks = [
        task for task in tasks
        if (not warehouse_code or task.warehouse_code == warehouse_code)
        and (cutoff is None or not task.created_at or task.created_at.date() <= cutoff)
    ]
    order_dates = [order.created_at.date() for order in filtered_orders if order.created_at]
    task_dates = [task.created_at.date() for task in filtered_tasks if task.created_at]
    all_dates = order_dates + task_dates
    span = max(1, (max(all_dates) - min(all_dates)).days + 1) if all_dates else 1
    order_span = max(1, (max(order_dates) - min(order_dates)).days + 1) if order_dates else 0
    task_span = max(1, (max(task_dates) - min(task_dates)).days + 1) if task_dates else 0
    # 订单与任务各自除以自己的历史跨度，避免日期范围差异大时日均值被并集稀释。
    daily_orders = len(filtered_orders) / order_span if order_span else 0.0
    daily_tasks = len(filtered_tasks) / task_span if task_span else 0.0
    daily_lines = (
        sum(abs(getattr(task, "pick_line_count", 0) or 0) for task in filtered_tasks) / task_span
        if w_line > 0 and task_span
        else 0.0
    )
    labor_hours = daily_orders * w_order + daily_tasks * w_task + daily_lines * w_line
    return {
        "warehouse_code": warehouse_code or "全部仓",
        "history_days": span,
        "order_history_days": order_span,
        "task_history_days": task_span,
        "avg_orders_per_day": round(daily_orders, 2),
        "avg_tasks_per_day": round(daily_tasks, 2),
        "avg_pick_lines_per_day": round(daily_lines, 2),
        "forecast_orders": round(daily_orders * horizon, 2),
        "forecast_tasks": round(daily_tasks * horizon, 2),
        "forecast_labor_hours": round(labor_hours * horizon, 2),
        "suggested_headcount": round(labor_hours / shift_hours, 1) if labor_hours > 0 else 0,
        "no_demand_note": "当前样本无历史工作量，不建议排班" if labor_hours <= 0 else "",
        "headcount_note": (
            "此处为日均人力当量（可小于1），不是排班人数；实际排班需按班次向上取整"
            if labor_hours > 0 else ""
        ),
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
    known_statuses = {
        int(value)
        for value in cfg.get("known_inbound_statuses", [0, 1, 2, 3, 4, 9])
        if str(value).strip() != ""
    }
    # 已取消入库单不再产生短收/超收告警：业务上已作废，不能按应收数量追责。
    cancelled_statuses = {
        int(value)
        for value in cfg.get("cancelled_inbound_statuses", [0])
        if str(value).strip() != ""
    }
    high_severity_statuses = {
        int(value)
        for value in cfg.get("high_severity_statuses", [6, 7, 8, 9])
        if str(value).strip() != ""
    }
    severity_abs = _dec(cfg.get("severity_abs_threshold", 10))
    severity_ratio = _dec(cfg.get("severity_ratio_threshold", Decimal("0.05")))
    severity_ratio_min_abs = _dec(cfg.get("severity_ratio_min_abs", 2))

    def severity_of(delta: Decimal, baseline: Decimal | None) -> str:
        difference = abs(delta)
        # 小基数 100% 差异不能仅凭比例判高，必须同时达到绝对量门槛。
        if (
            baseline
            and baseline > 0
            and difference >= severity_ratio_min_abs
            and difference / abs(baseline) >= severity_ratio
        ):
            return "高"
        return "高" if difference > severity_abs else "中"

    findings: list[dict[str, Any]] = []
    for receipt in receipts:
        # 状态未知、在途或已取消时不判短收/超收；与在途扣减口径保持一致。
        if (
            receipt.order_status is None
            or receipt.order_status in transit_statuses
            or receipt.order_status in cancelled_statuses
            or receipt.order_status not in known_statuses
        ):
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
    # 不在算法层静默截断：由工具层统一分页并输出 total_count / truncated。
    return unique_findings


def predict_fulfillment_risk(
    orders: list[FulfillmentOrder], params: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    ""
    cfg = params or {}
    high_delay_hours = float(cfg.get("high_delay_hours", 24))
    cancel_statuses = {
        int(value)
        for value in cfg.get("cancel_statuses", [0])
        if str(value).strip() != ""
    }
    abnormal_statuses = {
        int(value)
        for value in cfg.get("abnormal_statuses", [5, 6, 9])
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
    # 无历史时可算出货率时必须留空，不能冒充 100% 履约。
    on_time_rate = round(on_time / len(valid), 3) if valid else None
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
            risk = "高" if delay_hours > high_delay_hours else "中"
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
                "historical_on_time_rate": on_time_rate,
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
    params: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    ""
    cfg = params or {}
    high_ratio = float(cfg.get("high_risk_interval_ratio", 1.2))
    medium_ratio = float(cfg.get("medium_risk_cycle_ratio", 0.8))
    by_device: dict[int, list[MaintenanceRecord]] = defaultdict(list)
    for record in records:
        by_device[record.device_id].append(record)
    results: list[dict[str, Any]] = []
    for device in devices:
        items = by_device.get(device.id, [])
        if not items:
            continue
        # 无 report_time 的记录不参与排序、间隔、“近 N 次”文案和平均值，单独披露。
        dated_items = [record for record in items if record.report_time]
        timed_items = sorted(dated_items, key=lambda record: record.report_time)
        # 全部记录都没有时间时，平均值只能退化为对全部记录统计，并明确披露。
        base_items = timed_items or items
        intervals = [
            (timed_items[index].report_time - timed_items[index - 1].report_time).days
            for index in range(1, len(timed_items))
        ]
        interval = sum(intervals) / len(intervals) if intervals else float(device.maintain_cycle or 30)
        last = timed_items[-1].report_time if timed_items else None
        next_window = last + timedelta(days=max(1, int(interval))) if last else None
        elapsed = ((as_of or datetime.now()) - last).days if last else 0
        cycle = device.maintain_cycle or 30
        # 没有任何上报时间时无法判断风险，不能因为 elapsed=0 就报“低”。
        if not timed_items:
            risk = "未知"
        else:
            risk = "高" if elapsed > interval * high_ratio else ("中" if elapsed > cycle * medium_ratio else "低")
        # 适配器已把空值归一为 0；这里再兜底，保证纯函数被其他调用方传入 None 时不崩。
        # 平均值基数与 sample_records/reason 统一，避免间隔用有效记录、成本用全部记录。
        # 与 avg_cost 一样走 Decimal，避免脏数据里的 float/Decimal 分钟被 int() 截断。
        avg_labor = float(
            sum((_dec(record.labor_minutes or 0) for record in base_items), Decimal("0"))
            / len(base_items) / 60
        )
        avg_cost = sum((_dec(record.total_cost) for record in base_items), Decimal("0")) / len(base_items)
        warnings: list[str] = []
        if not device.maintain_cycle:
            warnings.append("设备未配置维护周期，按30天估算")
        missing_time = len(items) - len(dated_items)
        if missing_time:
            warnings.append(f"{missing_time} 条维护记录缺少上报时间，未计入间隔与趋势统计")
        if len(timed_items) < 2:
            warnings.append("有上报时间的维护记录不足2次，间隔按规则周期估算，不是真实平均间隔")
        latest_record = timed_items[-1] if timed_items else items[-1]
        if len(timed_items) >= 2:
            reason = (
                f"近{len(timed_items)}次有上报时间的维护记录平均间隔 "
                f"{interval:.1f} 天，已过 {elapsed} 天，规则周期 {cycle} 天"
            )
        elif timed_items:
            reason = (
                f"仅{len(timed_items)}次有上报时间的维护记录，间隔按规则周期 "
                f"{cycle} 天估算，已过 {elapsed} 天，不是真实平均间隔"
            )
        else:
            reason = f"共{len(items)}次维护记录均无上报时间，间隔按规则周期 {cycle} 天估算"
        results.append(
            {
                "device_code": device.code,
                "device_name": device.name,
                "maintenance_type": latest_record.maintenance_type,
                "sample_records": len(base_items),
                "total_records": len(items),
                "dated_records": len(dated_items),
                "avg_interval_days": round(interval, 1),
                "last_report_time": last.isoformat() if last else None,
                "next_maintenance_window": next_window.isoformat() if next_window else None,
                "elapsed_days": elapsed,
                "risk_level": risk,
                "avg_labor_hours": round(avg_labor, 2),
                "avg_cost": str(avg_cost.quantize(Decimal("0.01"))),
                "data_warning": "；".join(warnings),
                "reason": reason,
            }
        )
    risk_order = {"高": 0, "中": 1, "低": 2, "未知": 3}
    results.sort(
        key=lambda item: (
            risk_order.get(item["risk_level"], 4),
            str(item["device_code"]),
        )
    )
    return results


def _pick_zone_anchor(locations: list[Location]) -> tuple[tuple[float, float], str]:
    """Prefer the pick-zone centroid; never invent a dock coordinate."""
    picking = [
        location
        for location in locations
        if location.zone_type == 2
        and location.row_no is not None
        and location.col_no is not None
    ]
    if picking:
        return (
            (
                sum(float(location.row_no) for location in picking) / len(picking),
                sum(float(location.col_no) for location in picking) / len(picking),
            ),
            "拣货区库区中心作为拣货口近似锚点",
        )
    return (0.0, 0.0), "拣货口锚点缺失，取仓库坐标原点(0,0)近似"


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
    active_filter_note = ""
    raw_active = cfg.get("active_task_statuses")
    if raw_active is not None:
        active_statuses: set[int] = set()
        for value in raw_active or []:
            try:
                active_statuses.add(int(value))
            except (TypeError, ValueError):
                continue
        filtered = [task for task in tasks if task.status in active_statuses]
        if not filtered:
            active_filter_note = "当前快照无活跃任务，拥堵系数不作为耗时依据"
        tasks = filtered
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
            "estimated_distance": {"value": None, "unit": "坐标格", "note": "无可用库位坐标，距离不可用（不是0）"},
            "estimated_minutes": {"value": None, "unit": "分钟", "note": "无可用库位坐标，耗时不可用"},
            "congestion_factor": "无库位坐标，未估算",
            "device_availability": "无库位坐标，未估算",
            "method": "无可用库位坐标，未生成路径",
        }

    points = [code for code in dict.fromkeys(pick_codes) if code in coords]
    if pick_codes and not points:
        return {
            "ok": False,
            "error": f"指定的 {len(pick_codes)} 个拣货库位均无可用坐标，未生成路径；请核对库位编码或坐标维护",
            "wave_no": wave_no or "全部待拣任务",
            "routing_strategy": str(routing_strategy or "NEAREST").upper(),
            "ordered_locations": [],
            "stop_count": 0,
        }
    if not points:
        points = sorted(coords)[:5]
    anchor, anchor_note = _pick_zone_anchor(locations)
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
        f"；{anchor_note}"
    )
    if active_filter_note:
        method_note += f"；{active_filter_note}"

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

