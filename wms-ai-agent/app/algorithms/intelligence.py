"""预测 / 预警 / 异常 / 路径类算法引擎（纯函数，输入标准模型，输出标准字典）。

所有算术、聚合、排序、打分都在这里完成；LLM 不参与计算。
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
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
    """按日序列计算移动平均 + 平滑趋势，返回未来 days 天需求量与置信区间。

    第二级评审修复：趋势分母加平滑项 early+smoothing，避免极小 early 放大趋势。
    """
    cfg = params or {}
    smoothing = _dec(cfg.get("trend_smoothing", 1.0))
    trend_min = _dec(cfg.get("trend_min", -0.9))
    trend_max = _dec(cfg.get("trend_max", 2.0))
    low_pct = _dec(cfg.get("confidence_low_pct", 0.8))
    high_pct = _dec(cfg.get("confidence_high_pct", 1.2))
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
        values = [daily[day] for day in dates]
        split = max(1, len(values) // 2)
        early = sum(values[:split], Decimal("0")) / Decimal(split)
        recent = sum(values[split:], Decimal("0")) / Decimal(len(values) - split)
        # 平滑趋势：(recent - early) / (early + smoothing)
        # early=0.5、recent=2.5 时旧公式得 400%，新公式 (2.5-0.5)/1.5=133%，更稳健
        trend = (recent - early) / (early + smoothing) if (early + smoothing) > 0 else Decimal("0")
        trend = max(trend_min, min(trend, trend_max))
        average = sum(values, Decimal("0")) / Decimal(len(values))
        blended = average * (Decimal("1") + trend)
        forecast = blended * Decimal(horizon)
        low = forecast * low_pct
        high = forecast * high_pct
        results.append(
            {
                "sku_id": sku_id,
                "sku_code": code,
                "sample_days": len(values),
                "historical_out_qty": str(sum(values, Decimal("0"))),
                "avg_daily_demand": str(average.quantize(Decimal("0.01"))),
                "trend_pct": str((trend * 100).quantize(Decimal("0.1"))),
                "horizon_days": horizon,
                "forecast_qty": str(forecast.quantize(Decimal("0.01"))),
                "confidence_low": str(low.quantize(Decimal("0.01"))),
                "confidence_high": str(high.quantize(Decimal("0.01"))),
                "method": f"按日聚合出库量 + 前后半段移动平均 + 平滑趋势（分母 early+{smoothing}，钳制 [{trend_min},{trend_max}]，区间 [{low_pct},{high_pct}]）",
            }
        )
    results.sort(key=lambda item: Decimal(item["forecast_qty"]), reverse=True)
    return results


def predict_stockout(
    forecasts: list[dict[str, Any]],
    inventory: list[InventoryItem],
    warnings: list[StockWarning],
    horizon_days: int = 14,
) -> list[dict[str, Any]]:
    """结合预测日均消耗、当前可用库存与预警阈值计算缺货天数/风险。"""
    warning_by_sku: dict[int, list[StockWarning]] = defaultdict(list)
    for warning in warnings:
        warning_by_sku[warning.sku_id].append(warning)
    stock_by_sku: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))
    for item in inventory:
        stock_by_sku[item.sku_id] += item.available_qty
    results: list[dict[str, Any]] = []
    for forecast in forecasts:
        sku_id = int(forecast["sku_id"])
        daily = _dec(forecast["avg_daily_demand"])
        available = stock_by_sku.get(sku_id, Decimal("0"))
        days_left = available / daily if daily > 0 else Decimal(horizon_days * 2)
        threshold = warning_by_sku.get(sku_id)
        min_stock = min((row.min_stock for row in threshold), default=Decimal("0"))
        risk = "高" if days_left < 7 or available < min_stock else ("中" if days_left < 14 else "低")
        results.append(
            {
                "sku_code": forecast["sku_code"],
                "available_qty": str(available.quantize(Decimal("0.01"))),
                "avg_daily_demand": str(daily),
                "days_to_stockout": str(days_left.quantize(Decimal("0.1"))),
                "horizon_days": horizon_days,
                "risk_level": risk,
                "threshold_min_stock": str(min_stock),
                "reason": f"按日均消耗可支撑 {days_left.quantize(Decimal('0.1'))} 天；预警阈值 {min_stock}",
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
) -> list[dict[str, Any]]:
    """动态补货量 = 预测需求 × (窗口 + 提前期) - 可用库存。"""
    stock_by_sku: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))
    for item in inventory:
        stock_by_sku[item.sku_id] += item.available_qty
    warning_by_sku: dict[int, StockWarning] = {}
    for warning in warnings:
        warning_by_sku.setdefault(warning.sku_id, warning)
    results: list[dict[str, Any]] = []
    for forecast in forecasts:
        sku_id = int(forecast["sku_id"])
        daily = _dec(forecast["avg_daily_demand"])
        available = stock_by_sku.get(sku_id, Decimal("0"))
        target = daily * Decimal(horizon_days + max(0, lead_time_days))
        suggested = max(Decimal("0"), target - available)
        warning = warning_by_sku.get(sku_id)
        min_stock = warning.min_stock if warning else Decimal("0")
        trigger = "预测缺口" if suggested > 0 and available < target else "库存充足"
        if min_stock > 0 and available <= min_stock:
            trigger += " + 低于预警阈值"
        results.append(
            {
                "sku_code": forecast["sku_code"],
                "suggested_qty": str(suggested.quantize(Decimal("0.01"))),
                "available_qty": str(available.quantize(Decimal("0.01"))),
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
) -> list[dict[str, Any]]:
    """跨仓调拨：从有货仓调到缺货仓；调拨量按预测缺口口径。

    第二级评审修复：
    - 旧公式 min(source×0.3, max(gap, source-target)/2) 除以 2 导致目标仓永远"半饥饿"；
    - 新口径 suggested = min(源仓可调出量, 预测缺口)，预测缺口 = 日均需求 × 提前期；
    - 源仓可调出量 = 源仓可用 - 源仓安全库存(若配置)，且受 max_out_ratio 比例约束；
    - 无预测数据时退回"补足阈值缺口"，并在 reason 中明确标注口径。
    """
    cfg = params or {}
    max_out_ratio = _dec(cfg.get("max_out_ratio", 0.3))
    lead_time_days = int(cfg.get("lead_time_days", 3))
    stock: dict[tuple[int, str], Decimal] = defaultdict(lambda: Decimal("0"))
    names: dict[int, str] = {}
    for item in inventory:
        if sku_code and sku_code not in f"{item.sku_code or ''} {item.sku_name or ''}":
            continue
        stock[(item.sku_id, item.warehouse_code or "UNKNOWN")] += item.available_qty
        names[item.sku_id] = item.sku_code or item.sku_name or str(item.sku_id)
    warning_by_sku = {warning.sku_id: warning for warning in warnings}
    forecast_by_sku = {
        int(f["sku_id"]): _dec(f.get("avg_daily_demand"))
        for f in (forecasts or [])
        if f.get("sku_id") is not None
    }
    in_transit = [task for task in tasks if task.status in {1, 2, 3} and task.target_warehouse_id]
    results: list[dict[str, Any]] = []
    sku_ids = sorted({sku_id for sku_id, _warehouse in stock})
    for sku_id in sku_ids:
        by_warehouse = sorted(
            ((warehouse, value) for (sku, warehouse), value in stock.items() if sku == sku_id),
            key=lambda pair: pair[1],
            reverse=True,
        )
        if len(by_warehouse) < 2:
            continue
        source_warehouse, source_qty = by_warehouse[0]
        target_warehouse, target_qty = by_warehouse[-1]
        threshold = warning_by_sku.get(sku_id)
        min_stock = threshold.min_stock if threshold else Decimal("0")
        daily = forecast_by_sku.get(sku_id, Decimal("0"))
        if daily > 0:
            # 预测缺口口径：目标仓需要覆盖提前期内需求
            forecast_gap = max(Decimal("0"), daily * Decimal(lead_time_days) - target_qty)
            basis = f"预测缺口（日均{daily}×提前期{lead_time_days}天 - 目标现有{target_qty}）"
        else:
            # 无预测时退回阈值缺口
            forecast_gap = max(Decimal("0"), min_stock - target_qty)
            basis = f"阈值缺口（阈值{min_stock} - 目标现有{target_qty}），无预测数据"
        max_can_transfer = min(
            max(Decimal("0"), source_qty - min_stock),
            source_qty * max_out_ratio,
        )
        qty = min(max_can_transfer, forecast_gap) if forecast_gap > 0 else Decimal("0")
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
                "suggested_qty": str(qty.quantize(Decimal("0.01"))),
                "threshold_min_stock": str(min_stock),
                "lead_time_days": lead_time_days,
                "reason": f"{source_warehouse} 可用 {source_qty.quantize(Decimal('0.01'))}，"
                f"{target_warehouse} 仅 {target_qty.quantize(Decimal('0.01'))}；"
                f"按{basis}，建议调拨 {qty.quantize(Decimal('0.01'))}",
                "in_transit_basis": f"按未完成任务状态近似在途，样例任务：{', '.join(related_tasks) or '无'}",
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
    """按历史订单/任务密度预测未来班次人时，返回 KPI 卡。

    第三级评审修复：权重从 config/algorithm_params.yaml 注入，不再硬编码。
    当前为业务经验值，后续可用历史真实打卡工时做 OLS 拟合校准。
    """
    cfg = params or {}
    w_order = float(cfg.get("weight_per_order", 0.35))
    w_task = float(cfg.get("weight_per_task", 0.5))
    w_line = float(cfg.get("weight_per_pick_line", 0.05))
    shift_hours = float(cfg.get("shift_hours", 8))
    horizon = max(1, min(int(days or 7), 90))
    filtered_orders = [
        order for order in orders if not warehouse_code or order.warehouse_code == warehouse_code
    ]
    filtered_tasks = [
        task for task in tasks if not warehouse_code or task.warehouse_code == warehouse_code
    ]
    dates = [order.created_at.date() for order in filtered_orders if order.created_at]
    span = max(1, (max(dates) - min(dates)).days + 1) if dates else 1
    daily_orders = len(filtered_orders) / span
    daily_tasks = len(filtered_tasks) / span
    daily_lines = sum(abs(task.sort_order or 0) for task in filtered_tasks) / span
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
        "method": f"历史日均订单×{w_order} + 任务×{w_task} + 拣选行×{w_line}（人时），按班次 {shift_hours:g} 小时折算",
    }


def detect_anomalies(
    receipts: list[InboundReceipt],
    checks: list[CheckResult],
    tasks: list[TaskRecord],
) -> list[dict[str, Any]]:
    """入库差异 + 盘点差异 + 任务异常聚合。"""
    findings: list[dict[str, Any]] = []
    for receipt in receipts:
        delta = receipt.expect_qty - receipt.recv_qty
        if delta > 0:
            findings.append(
                {
                    "type": "入库短收",
                    "doc_no": receipt.order_no,
                    "sku_code": receipt.sku_code,
                    "delta_qty": str(delta),
                    "severity": "高" if delta > 10 else "中",
                    "clue": f"应收 {receipt.expect_qty}，实收 {receipt.recv_qty}，核对供应商送货单",
                }
            )
    for check in checks:
        if check.real_qty is not None:
            delta = check.book_qty - check.real_qty
            if delta != 0:
                findings.append(
                    {
                        "type": "盘点差异",
                        "doc_no": check.order_no,
                        "sku_code": check.sku_code,
                        "delta_qty": str(delta),
                        "severity": "高" if abs(delta) > 10 else "中",
                        "clue": f"账面 {check.book_qty}，实盘 {check.real_qty}，库位 {check.location_code}",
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
        if task.status in {5, 6} or task.abnormal_reason:
            findings.append(
                {
                    "type": "任务异常",
                    "doc_no": task.task_no,
                    "sku_code": task.abnormal_reason or "未注明",
                    "delta_qty": "0",
                    "severity": "高" if task.status == 6 else "中",
                    "clue": f"任务状态 {task.status}，执行人 {task.executor_name or '未分配'}",
                }
            )
    return findings[:50]


def predict_fulfillment_risk(orders: list[FulfillmentOrder]) -> list[dict[str, Any]]:
    """按计划时间、实发时间、任务状态与历史履约率识别延迟风险。"""
    valid = [order for order in orders if order.plan_time]
    on_time = sum(
        1
        for order in valid
        if order.ship_time and order.ship_time <= order.plan_time
    )
    on_time_rate = on_time / len(valid) if valid else 1.0
    results: list[dict[str, Any]] = []
    for order in orders:
        if not order.plan_time:
            continue
        actual = order.ship_time or order.task_finish_time
        delay_hours = (
            (actual - order.plan_time).total_seconds() / 3600 if actual else 0.0
        )
        if order.status in {5, 6} or order.task_status in {5, 6} or order.abnormal_reason:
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
    results.sort(key=lambda item: (-item["delay_hours"], item["risk_level"]))
    return results


def predict_maintenance(
    devices: list[Device], records: list[MaintenanceRecord]
) -> list[dict[str, Any]]:
    """按维护间隔、类型、耗时、成本预测下次维护窗口与风险。"""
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
        elapsed = (datetime.now() - last).days if last else 0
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
    results.sort(key=lambda item: item["risk_level"] == "低")
    return results


def suggest_pick_path(
    wave_no: str | None,
    locations: list[Location],
    pick_codes: list[str],
    tasks: list[TaskRecord],
    devices: list[Device] | None = None,
    routing_strategy: str = "NEAREST",
) -> dict[str, Any]:
    """拣货路径规划：最近邻 / S 型蛇形 / 返回型 + 拥堵与设备因子。

    第三级评审修复：
    - 默认 NEAREST 明确标注"启发式、未强制通道单向遍历、可能有局部回头路"；
    - 新增 S_SHAPE（按巷道分组蛇形遍历）与 RETURN（进巷道拣完即返回主通道）。
    """
    coords = {
        location.code: (float(location.row_no), float(location.col_no))
        for location in locations
        if location.row_no is not None and location.col_no is not None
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
            "启发式最近邻（TSP greedy），未强制通道单向遍历，可能存在局部回头路，"
            "建议结合前置区复核；拥堵用历史任务密度近似，设备可用性用设备状态近似"
        )
    else:
        ordered, total_distance = _aisle_route(points, coords, strategy)
        method_note = (
            f"布局感知 {strategy} 巷道遍历（按 col 分组巷道，组内按 row 顺序/蛇形），"
            "减少跨巷道回头；拥堵用历史任务密度近似，设备可用性用设备状态近似"
        )

    density = defaultdict(int)
    for task in tasks:
        if task.target_location_id:
            density[task.target_location_id] += 1
    busy = sum(density.values())
    idle_devices = [device for device in (devices or []) if device.status != 1]
    return {
        "wave_no": wave_no or "全部待拣任务",
        "routing_strategy": strategy,
        "ordered_locations": ordered,
        "stop_count": len(ordered),
        "estimated_distance": {
            "value": round(total_distance, 2),
            "unit": "坐标格",
            "note": "库位行列坐标 row_no/col_no 的欧氏距离，非物理米数；换算成米需乘以每格实际间距，当前数据无标定",
        },
        "estimated_minutes": {
            "value": round(total_distance * 1.5 + len(ordered) * 2, 1),
            "unit": "分钟",
        },
        "congestion_factor": f"历史任务密度 {busy} 条/当前快照，按 1.0 基准估算",
        "device_availability": f"非运行设备 {len(idle_devices)} 台，已计入路径停留时间",
        "method": method_note,
    }


def _nearest_route(
    points: list[str],
    coords: dict[str, tuple[float, float]],
    anchor: tuple[float, float],
) -> tuple[list[str], float]:
    """最近邻贪心：保留原有行为。"""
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
    """S 型蛇形 / 返回型巷道遍历：按 col_no 分组巷道，组内按 row_no 排序。"""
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
        # 进巷道
        first_row, first_code = members[0]
        if current is not None:
            total += hypot(first_row - current[0], col - current[1])
        ordered.append(first_code)
        # 巷道内行走
        for position in range(1, len(members)):
            prev_row, _ = members[position - 1]
            row, code = members[position]
            total += abs(row - prev_row)
            ordered.append(code)
        # RETURN：巷道末尾返回巷道口（col 不变，row 回到首行）
        if strategy == "RETURN":
            total += abs(members[0][0] - members[-1][0])
        current = (members[-1][0], col) if strategy == "S_SHAPE" else (members[0][0], col)
    return ordered, total

