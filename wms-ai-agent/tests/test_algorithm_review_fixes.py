""
from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.render import has_hallucinated_number
from app.algorithms.intelligence import (
    detect_anomalies,
    forecast_demand,
    forecast_labor,
    predict_fulfillment_risk,
    predict_maintenance,
    predict_stockout,
    suggest_pick_path,
    suggest_replenishment,
    suggest_transfer,
)
from app.algorithms.params import (
    _DEFAULT_PARAMS,
    algorithm_meta,
    page_meta,
    reason_code,
    section as algorithm_section,
)
from app.algorithms.reslot import suggest_reslot
from app.algorithms.slotting import suggest_locations
from app.algorithms.wave import _order_anchor_distance, suggest_waves
from app.domain.models import (
    CheckResult,
    Device,
    FulfillmentOrder,
    InboundReceipt,
    InventoryItem,
    Location,
    MaintenanceRecord,
    LocationOccupancy,
    OutboundOrder,
    OutboundOrderLine,
    Sku,
    StockMovement,
    StockWarning,
    TaskRecord,
)

PASS = 0
FAIL = 0
FAILURES: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"[PASS] {name}")
    else:
        FAIL += 1
        FAILURES.append(f"{name}: {detail}")
        print(f"[FAIL] {name}: {detail}")


def order(no: str, qty: int, vol: int, wt: int, warehouse: str = "WH1", sku: int = 1) -> OutboundOrder:
    return OutboundOrder(
        id=int(no.split("-")[-1]),
        order_no=no,
        warehouse_code=warehouse,
        priority=2,
        plan_time=datetime.now(),
        lines=[
            OutboundOrderLine(
                sku_id=sku, quantity=Decimal(qty),
                volume_cm3=Decimal(vol), weight_kg=Decimal(wt),
                location_code=f"A-{sku:02d}",
            )
        ],
    )



orders = [
    order("O-1", qty=30, vol=1000000, wt=100),
    order("O-2", qty=30, vol=1000000, wt=100),
    order("O-3", qty=5, vol=1000, wt=5),
]
skipped: list[dict] = []
waves = suggest_waves(
    orders, max_orders_per_wave=5, strategy="AUTO",
    capacity={"max_quantity": 50, "max_volume_cm3": 2000000, "max_weight_kg": 500},
    skipped_out=skipped,
)
all_wave_orders = [no for w in waves for no in w.order_numbers]
check("1a 容量硬约束：O-1+O-3 后 O-2 因件数超限被拆到后续波次",
      len(waves) >= 2 and all_wave_orders.count("O-1") == 1 and all_wave_orders.count("O-2") == 1,
      f"waves={[w.order_numbers for w in waves]}, skipped={skipped}")
check("1b 容量硬约束：每波件数不超上限",
      all(w.total_quantity <= 50 for w in waves),
      f"quantities={[str(w.total_quantity) for w in waves]}")
check("1c 容量硬约束：capacity_status=available（有体积重量数据）",
      all(w.capacity_status == "available" for w in waves))
waves_savings = suggest_waves(orders, strategy="SAVINGS", capacity={"max_quantity": 50})
check("1d SAVINGS 策略可用且订单不丢", len(waves_savings) >= 1,
      f"waves={[w.order_numbers for w in waves_savings]}")
waves_seed = suggest_waves(orders, strategy="SEED", local_search_iterations=5,
                           capacity={"max_quantity": 50})
check("1e SEED+SHIFT 策略可用", len(waves_seed) >= 1)


sku = Sku(id=1, code="SKU-1", name="测试", weight=Decimal("100"),
          length=Decimal("100"), width=Decimal("100"), height=Decimal("100"))
locations = [
    Location(id=1, code="L-NEAR", warehouse_id=1, row_no=0, col_no=0,
             max_weight=Decimal("10"), max_volume=Decimal("1000000"), status="AVAILABLE"),
    Location(id=2, code="L-OK", warehouse_id=1, row_no=5, col_no=5,
             max_weight=Decimal("500"), max_volume=Decimal("5000000"), status="AVAILABLE"),
    Location(id=3, code="L-DISABLED", warehouse_id=1, row_no=1, col_no=1,
             max_weight=Decimal("500"), max_volume=Decimal("5000000"), status="DISABLED"),
]
rejected: list[dict] = []
slots = suggest_locations(sku, locations, [], quantity=1, params={"hard_reject_overload": True},
                          rejected_out=rejected)
codes = [s.location_code for s in slots]
check("2a 一票否决：超重库位 L-NEAR 不出现在建议", "L-NEAR" not in codes, f"codes={codes}")
check("2b 一票否决：状态不可用 L-DISABLED 不出现", "L-DISABLED" not in codes)
check("2c 一票否决：只有 L-OK 可用", codes == ["L-OK"], f"codes={codes}")
check("2d 被否决原因可追溯", len(rejected) >= 2, f"rejected={rejected}")


now = datetime.now()
movements = []
for day in range(8):
    qty = 1 if day < 4 else 5  
    for _ in range(qty):
        movements.append(StockMovement(
            id=len(movements) + 1, sku_id=1, sku_code="SKU-1",
            movement_type="SALES_OUT", direction=2, quantity=Decimal("1"),
            occurred_at=now - timedelta(days=7 - day),
        ))
forecasts = forecast_demand(movements, days=7,
                            params={"trend_smoothing": 1.0, "trend_min": -0.9, "trend_max": 2.0})
trend_pct = float(forecasts[0]["trend_pct"])
check("3a 趋势平滑：小样本趋势不再放大到 400%", trend_pct < 400,
      f"trend_pct={trend_pct}%")
check("3b 趋势平滑：趋势被钳制在 [min,max]", -90 <= trend_pct <= 200,
      f"trend_pct={trend_pct}%")


reslot_movements = [
    StockMovement(id=i + 1, sku_id=1, sku_code="SKU-1", movement_type="SALES_OUT",
                  direction=2, quantity=Decimal("10"), biz_no=f"B-{i}",
                  location_code="A-02",  
                  occurred_at=now - timedelta(days=40 - i * 3))
    for i in range(30)
]
reslot_skus = [Sku(id=1, code="SKU-1", name="测试", weight=Decimal("5"))]
reslot_locations = [
    Location(id=1, code="A-01", warehouse_id=1, row_no=1, col_no=1, max_weight=Decimal("100"), status="AVAILABLE"),
    Location(id=2, code="A-02", warehouse_id=1, row_no=2, col_no=1, max_weight=Decimal("100"), status="AVAILABLE"),
]
result = suggest_reslot(reslot_movements, reslot_skus, reslot_locations, top_n=1)
if result.suggestions:
    gain = result.suggestions[0].expected_gain
    check("4a 收益拆分：同时输出物理距离与综合得分", "物理距离缩短" in gain and "综合得分提升" in gain,
          f"gain={gain}")
else:
    check("4a 收益拆分：有建议生成", False, "无建议")


same_loc = suggest_reslot(
    [StockMovement(id=1, sku_id=1, sku_code="SKU-1", movement_type="SALES_OUT",
                   direction=2, quantity=Decimal("10"), location_code="A-01",
                   occurred_at=now - timedelta(days=1)) for _ in range(21)],
    reslot_skus, reslot_locations, top_n=1,
)
check("4c 已在最优库位时不生成无效搬移建议",
      not same_loc.suggestions, f"suggestions={same_loc.suggestions}")
check("4d 无效搬移被计入普通提示而非告警",
      any("未生成无效搬移建议" in w for w in same_loc.data_quality.notes),
      f"notes={same_loc.data_quality.notes}")
result_no_current = suggest_reslot(
    [], reslot_skus, reslot_locations, top_n=1)
check("4b 无流水时不硬编 50.0 收益",
      "无可用流水样本" in "".join(result_no_current.data_quality.warnings))


inventory = [
    InventoryItem(sku_id=1, sku_code="SKU-1", warehouse_id=1, warehouse_code="WH1", available_qty=Decimal("100")),
    InventoryItem(sku_id=1, sku_code="SKU-1", warehouse_id=2, warehouse_code="WH2", available_qty=Decimal("0")),
]
warnings = [StockWarning(id=1, sku_id=1, min_stock=Decimal("10"))]
forecasts_t = [{"sku_id": 1, "sku_code": "SKU-1", "avg_daily_demand": "10.00"}]
transfers = suggest_transfer(inventory, [], warnings, forecasts=forecasts_t,
                             params={"max_out_ratio": 0.3, "lead_time_days": 3})
qty = Decimal(transfers[0]["suggested_qty"]) if transfers else Decimal("0")
check("5a 预测缺口：调拨量=min(源可调出30, 预测缺口30)=30，不是15",
      qty == Decimal("30.00"), f"qty={qty}, transfers={transfers}")
check("5b 预测缺口：reason 明确写需求口径与缺口",
      bool(transfers) and "缺口" in transfers[0]["reason"] and "需求口径" in transfers[0]["reason"],
      f"reason={transfers[0]['reason'] if transfers else 'N/A'}")

# ---------- 6. pick_path S_SHAPE/RETURN ----------
pick_locations = [
    Location(id=i, code=f"A-{i:02d}", warehouse_id=1, row_no=i % 4, col_no=i // 4)
    for i in range(8)
]
pick_codes = [f"A-{i:02d}" for i in range(8)]
p_nearest = suggest_pick_path("W-1", pick_locations, pick_codes, [], routing_strategy="NEAREST")
p_s = suggest_pick_path("W-1", pick_locations, pick_codes, [], routing_strategy="S_SHAPE")
p_return = suggest_pick_path("W-1", pick_locations, pick_codes, [], routing_strategy="RETURN")
check("6a NEAREST 免责声明", "启发式" in p_nearest["method"] and "回头路" in p_nearest["method"],
      f"method={p_nearest['method']}")
check("6b S_SHAPE 策略生效", p_s["routing_strategy"] == "S_SHAPE" and "蛇形" in p_s["method"])
check("6c RETURN 策略生效", p_return["routing_strategy"] == "RETURN")
check("6d 距离单位仍为坐标格", p_nearest["estimated_distance"]["unit"] == "坐标格")


labor_orders = [FulfillmentOrder(id=i, order_no=f"O-{i}", warehouse_code="WH1",
                                created_at=now - timedelta(days=10 - i)) for i in range(10)]
labor_result = forecast_labor(labor_orders, [], days=7,
                              params={"weight_per_order": 0.5, "weight_per_task": 0.4,
                                      "weight_per_pick_line": 0.1, "shift_hours": 8})
check("7a labor 权重从配置注入", "0.5" in labor_result["method"] and "0.4" in labor_result["method"],
      f"method={labor_result['method']}")
check("7b labor 标注权重来源", "algorithm_params.yaml" in labor_result.get("weight_source", ""))


executed = [{"name": "query_inventory", "result": {"ok": True, "data": [
    {"sku_code": "SKU-01", "on_hand_qty": "400.0000", "available_qty": "383.0000"}
]}}]
check("8a 400 vs 400.0000 数值等价不误杀",
      not has_hallucinated_number("库存 400 件", executed))
check("8b 真幻觉数字仍被拦截",
      has_hallucinated_number("库存 393 件", executed))
check("8c SKU-01 中的 01 不被当独立数字误判",
      not has_hallucinated_number("SKU-01 库存 400 件", executed))
check("8d 无数字回答不触发幻觉",
      not has_hallucinated_number("库存查询完成", executed))

# ---------- 9. 2026-12-11 算法硬伤修复 ----------
single_day = forecast_demand(
    [StockMovement(
        id=9001, sku_id=9, sku_code="ONE-DAY",
        movement_type="SALES_OUT", direction=2, quantity=Decimal("3"),
        occurred_at=now,
    )],
    days=3,
)
check("9a 单日样本不再除零，按日均静态外推",
      len(single_day) == 1 and Decimal(single_day[0]["forecast_qty"]) == Decimal("9.00")
      and "样本不足" in single_day[0]["method"],
      f"single_day={single_day}")

season_movements = []
for day_index in range(21):
    sample_day = now - timedelta(days=20 - day_index)
    season_qty = Decimal("4") if sample_day.weekday() >= 5 else Decimal("1")
    season_movements.append(StockMovement(
        id=9100 + day_index, sku_id=10, sku_code="SEASON",
        movement_type="SALES_OUT", direction=2, quantity=season_qty,
        occurred_at=sample_day,
    ))
seasonal = forecast_demand(season_movements, days=7)
check("9b 样本充足时启用轻量周季节基线",
      bool(seasonal) and "季节基线" in seasonal[0]["method"],
      f"method={seasonal[0]['method'] if seasonal else 'N/A'}")

heavy_sku = [Sku(id=2, code="HEAVY", name="重品", weight=Decimal("30"))]
heavy_locations = [
    Location(id=11, code="H-01", warehouse_id=1, row_no=1, col_no=1, layer_no=5,
             max_weight=Decimal("100"), status="AVAILABLE"),
    Location(id=12, code="H-02", warehouse_id=1, row_no=2, col_no=1, layer_no=0,
             max_weight=Decimal("100"), status="AVAILABLE"),
]
heavy_movements = [
    StockMovement(
        id=9200 + i, sku_id=2, sku_code="HEAVY",
        movement_type="SALES_OUT", direction=2, quantity=Decimal("10"),
        location_code="H-01", occurred_at=now - timedelta(days=30 - i),
    )
    for i in range(25)
]
heavy_result = suggest_reslot(
    heavy_movements, heavy_sku, heavy_locations, top_n=1,
    params={"heavy_weight_kg": 20, "layer_penalty": 2.0, "affinity_bonus": 3.0,
            "asrs_uncalibrated_policy": "warn"},
)
heavy_gain = heavy_result.suggestions[0].expected_gain if heavy_result.suggestions else ""
check("9c 重品收益计算含当前库位层惩罚",
      bool(heavy_result.suggestions)
      and heavy_result.suggestions[0].suggested_location == "H-02"
      and float(heavy_gain.split("综合得分提升约 ")[1].split("%")[0]) > 50,
      f"gain={heavy_gain}")

calibration_tasks = [
    TaskRecord(id=9300 + i, task_no=f"CT-{i}", target_location_id=i)
    for i in range(5)
]
calibration_devices = [Device(id=99, code="D-CAL", name="调试设备", status=0)]
calibrated_pick = suggest_pick_path(
    "W-CAL", pick_locations, pick_codes, calibration_tasks, calibration_devices,
    routing_strategy="NEAREST",
    params={
        "meters_per_grid": 2,
        "walk_speed_m_per_min": 60,
        "pick_minutes_per_stop": 1,
        "congestion_weight_per_task": 0.01,
        "idle_device_delay_minutes": 3,
    },
)
check("9d 物理米标定生效",
      calibrated_pick["estimated_distance"].get("meters", {}).get("unit") == "米",
      f"distance={calibrated_pick['estimated_distance']}")
check("9e 拥堵和设备权重真正进入耗时公式",
      "已按每任务" in calibrated_pick["congestion_factor"]
      and "已按每台" in calibrated_pick["device_availability"]
      and calibrated_pick["estimated_minutes"]["value"] > 0,
      f"minutes={calibrated_pick['estimated_minutes']}")

# ---------- 10. 用户评审 18 条对应修复 ----------
savings_coords = {
    "ANCHOR": (0.0, 0.0),
    "NEAR-A": (1000.0, 0.0),
    "NEAR-B": (1001.0, 0.0),
    "FAR-Y": (1.0, 10000.0),
    "SMALL": (1.0, 0.0),
}
savings_orders = [
    order("SV-1", 1, 1, 1),
    order("SV-2", 1, 1, 1),
    order("SV-3", 1, 1, 1),
    order("SV-4", 1, 1, 1),
]
for savings_order, savings_code in zip(
    savings_orders, ["NEAR-A", "NEAR-B", "FAR-Y", "SMALL"]
):
    savings_order.lines[0].location_code = savings_code
savings_waves = suggest_waves(
    savings_orders, location_coords=savings_coords, strategy="SAVINGS",
    max_orders_per_wave=2,
)
first_wave = set(savings_waves[0].order_numbers) if savings_waves else set()
check("10a SAVINGS 使用订单间距离而非 union 退化公式",
      first_wave == {"SV-1", "SV-2"},
      f"waves={[w.order_numbers for w in savings_waves]}")

oversized_skipped: list[dict] = []
oversized_waves = suggest_waves(
    [order("BIG-1", 100, 1, 1)],
    capacity={"max_quantity": 50, "max_volume_cm3": 2000000, "max_weight_kg": 500},
    skipped_out=oversized_skipped,
)
check("10b 单订单超容量被排除并提示人工拆单",
      not oversized_waves and any("人工拆单" in str(r.get("reason", "")) for r in oversized_skipped),
      f"skipped={oversized_skipped}")

transfer_inventory = [
    InventoryItem(sku_id=30, sku_code="X", warehouse_id=1, warehouse_code="A", available_qty=Decimal("1000")),
    InventoryItem(sku_id=30, sku_code="X", warehouse_id=2, warehouse_code="B", available_qty=Decimal("500")),
]
transfer_forecasts = [
    {"sku_id": 30, "sku_code": "X", "warehouse_code": "A", "avg_daily_demand": "1666.67"},
    {"sku_id": 30, "sku_code": "X", "warehouse_code": "B", "avg_daily_demand": "0"},
]
surplus_transfer = suggest_transfer(
    transfer_inventory, [], [], forecasts=transfer_forecasts,
    params={"max_out_ratio": 0.3, "lead_time_days": 3},
)
check("10c 调拨按仓需求盈余选源/目标，不再按绝对库存",
      bool(surplus_transfer)
      and surplus_transfer[0]["source_warehouse"] == "B"
      and surplus_transfer[0]["target_warehouse"] == "A",
      f"transfer={surplus_transfer}")

lead_zero_inventory = [
    InventoryItem(sku_id=31, sku_code="LZ", warehouse_id=1, warehouse_code="A", available_qty=Decimal("100")),
    InventoryItem(sku_id=31, sku_code="LZ", warehouse_id=2, warehouse_code="B", available_qty=Decimal("0")),
]
lead_zero = suggest_transfer(
    lead_zero_inventory, [],
    [StockWarning(id=3, sku_id=31, min_stock=Decimal("10"))],
    forecasts=[{"sku_id": 31, "sku_code": "LZ", "avg_daily_demand": "10"}],
    params={"max_out_ratio": 0.3, "lead_time_days": 0},
)
check("10d lead_time_days=0 兜底为 1，调拨不再恒为 0",
      bool(lead_zero) and int(lead_zero[0]["lead_time_days"]) == 1
      and Decimal(lead_zero[0]["suggested_qty"]) > 0,
      f"lead_zero={lead_zero}")

one_record_device = Device(id=88, code="D-ONE", name="单条设备", maintain_cycle=30)
one_record = [MaintenanceRecord(
    id=1, record_no="M-ONE", device_id=88,
    report_time=now - timedelta(days=40), labor_minutes=60,
    total_cost=Decimal("100"),
)]
one_maintenance = predict_maintenance([one_record_device], one_record)
check("10e 单条维护记录用 maintain_cycle 兜底，不再除零",
      bool(one_maintenance) and one_maintenance[0]["avg_interval_days"] == 30,
      f"maintenance={one_maintenance}")

cancelled = predict_fulfillment_risk(
    [FulfillmentOrder(id=89, order_no="CNL-1", status=7, plan_time=now)],
    params={"cancel_statuses": [7, 8]},
)
check("10f 已取消/已作废订单不进入履约风险",
      cancelled == [], f"cancelled={cancelled}")

anomaly_receipts = [
    InboundReceipt(id=1, order_no="OVER-1", sku_id=1, expect_qty=Decimal("10"), recv_qty=Decimal("12"), order_status=9),
    InboundReceipt(id=2, order_no="TRANSIT-1", sku_id=1, expect_qty=Decimal("100"), recv_qty=Decimal("0"), order_status=1),
]
anomaly_checks = [CheckResult(
    id=1, order_no="CHK-1", sku_id=1, book_qty=Decimal("10"), real_qty=Decimal("12"),
    item_count=1, input_count=1,
)]
anomaly_tasks = [TaskRecord(id=1, task_no="T-7", status=7)]
anomalies = detect_anomalies(
    anomaly_receipts, anomaly_checks, anomaly_tasks,
    params={"task_abnormal_statuses": [5, 6, 7, 8, 9], "in_transit_statuses": [1, 2]},
)
anomaly_types = [item["type"] for item in anomalies]
check("10g 超收/盘盈/新异常态覆盖，且在途订单不计短收",
      "入库超收" in anomaly_types
      and "盘点差异（盘盈）" in anomaly_types
      and any(item["type"] == "任务异常" and item["severity"] == "高" for item in anomalies)
      and not any(item["doc_no"] == "TRANSIT-1" for item in anomalies),
      f"types={anomaly_types}")

transit_stockout = predict_stockout(
    [{"sku_id": 40, "sku_code": "Z", "avg_daily_demand": "20"}],
    [InventoryItem(sku_id=40, sku_code="Z", warehouse_id=1, warehouse_code="A", available_qty=Decimal("100"))],
    [],
    horizon_days=14,
    receipts=[InboundReceipt(
        id=3, order_no="IN-1", sku_id=40, expect_qty=Decimal("500"), recv_qty=Decimal("0"),
        order_status=1, expect_time=now + timedelta(days=3),
    )],
    params={"in_transit_statuses": [1, 2], "default_arrival_days": 3},
)
check("10h 在途入库真正计入缺货判断",
      bool(transit_stockout)
      and Decimal(transit_stockout[0]["in_transit_qty"]) == Decimal("500.00")
      and Decimal(transit_stockout[0]["days_to_stockout"]) == Decimal("30.0")
      and "已计入可用库存" in transit_stockout[0]["in_transit_note"],
      f"stockout={transit_stockout}")

below_min_replenishment = suggest_replenishment(
    [{"sku_id": 50, "sku_code": "SAFE", "avg_daily_demand": "0"}],
    [InventoryItem(sku_id=50, sku_code="SAFE", warehouse_id=1, warehouse_code="A", available_qty=Decimal("5"))],
    [StockWarning(id=4, sku_id=50, min_stock=Decimal("10"))],
)
check("10i 低于安全库存但无预测消耗时单独标识并补足至预警阈值",
      bool(below_min_replenishment)
      and Decimal(below_min_replenishment[0]["suggested_qty"]) == 5
      and "低于安全库存" in below_min_replenishment[0]["trigger"],
      f"replenishment={below_min_replenishment}")

sparse_movements = [
    StockMovement(
        id=9400 + index, sku_id=60, sku_code="SPARSE",
        movement_type="SALES_OUT", direction=2, quantity=Decimal("5"),
        occurred_at=now - timedelta(days=20 - index * 10),
    )
    for index in range(3)
]
sparse_forecast = forecast_demand(
    sparse_movements, days=7,
    params={"min_seasonal_samples": 14, "seasonal_period_days": 7},
)
check("10j 非零出库日不足时不启用季节基线",
      bool(sparse_forecast)
      and sparse_forecast[0]["active_sample_days"] == 3
      and "季节基线" not in sparse_forecast[0]["method"],
      f"method={sparse_forecast[0]['method'] if sparse_forecast else 'N/A'}")

# ---------- 11. 验收前 6 个细节补丁 ----------
centroid_order = order("SV-100", 1, 1, 1)
centroid_order.lines[0].location_code = "NEAR-A"
centroid_order.lines.append(OutboundOrderLine(
    sku_id=1, quantity=Decimal(1), volume_cm3=Decimal(1), weight_kg=Decimal(1),
    location_code="ANCHOR",
))
centroid_distance = _order_anchor_distance(centroid_order, savings_coords)
check("11a SAVINGS 的 d(i) 统一为质心到锚点距离",
      abs(centroid_distance - 500.0) < 1e-6,
      f"d(i)={centroid_distance}, expected=500.0")

missing_slot_days = []
# 季节相位以窗口首日为基准，固定从周一（2026-01-05）起构造 21 个工作日，
# 避免测试随运行当天星期几漂移（周二起算会让缺失槽从 {5,6} 变成 {4,5}）。
cursor = date(2026, 1, 5)
while len(missing_slot_days) < 21:
    if cursor.weekday() < 5:
        missing_slot_days.append(cursor)
    cursor += timedelta(days=1)
missing_slot_movements = [
    StockMovement(
        id=9500 + index, sku_id=70, sku_code="WEEKDAY",
        movement_type="SALES_OUT", direction=2, quantity=Decimal("2"),
        occurred_at=datetime(day.year, day.month, day.day),
    )
    for index, day in enumerate(missing_slot_days)
]
missing_slot_forecast = forecast_demand(
    missing_slot_movements, days=7,
    params={"min_seasonal_samples": 14, "seasonal_period_days": 7},
)
missing_slots = set(missing_slot_forecast[0]["seasonal_missing_slots"]) if missing_slot_forecast else set()
check("11b 季节基线无样本 weekday 用中性系数并输出缺失槽",
      bool(missing_slot_forecast)
      and "季节基线" in missing_slot_forecast[0]["method"]
      and {5, 6}.issubset(missing_slots),
      f"missing_slots={sorted(missing_slots)}, method={missing_slot_forecast[0]['method'] if missing_slot_forecast else 'N/A'}")

over_receipt_receipts = [
    InboundReceipt(
        id=5, order_no="TRANSIT-OVER", sku_id=80,
        expect_qty=Decimal("10"), recv_qty=Decimal("20"), order_status=2,
    ),
    InboundReceipt(
        id=6, order_no="DONE-OVER", sku_id=80,
        expect_qty=Decimal("10"), recv_qty=Decimal("20"), order_status=9,
    ),
]
over_receipt_anomalies = detect_anomalies(
    over_receipt_receipts, [], [],
    params={"task_abnormal_statuses": [5, 6, 7, 8, 9], "in_transit_statuses": [1, 2]},
)
check("11c 在途入库单同时跳过短收和超收",
      any(item["type"] == "入库超收" and item["doc_no"] == "DONE-OVER" for item in over_receipt_anomalies)
      and not any(item["doc_no"] == "TRANSIT-OVER" for item in over_receipt_anomalies),
      f"anomalies={over_receipt_anomalies}")

# ---------- 12. 可信度工程补丁 ----------
fixed_asof = datetime(2026, 12, 11, 12, 0)
asof_receipt = InboundReceipt(
    id=90, order_no="ASOF-1", sku_id=90, expect_qty=Decimal("100"),
    recv_qty=Decimal("0"), order_status=1,
    expect_time=fixed_asof + timedelta(days=2),
)
asof_stockout = predict_stockout(
    [{"sku_id": 90, "sku_code": "ASOF", "avg_daily_demand": "10"}],
    [], [],
    receipts=[asof_receipt],
    params={"in_transit_statuses": [1], "default_arrival_days": 3},
    as_of=fixed_asof,
)
check("12a as_of 固定后缺货预测可复现",
      bool(asof_stockout)
      and asof_stockout[0]["in_transit_arrival_days"] == 2
      and Decimal(asof_stockout[0]["in_transit_qty"]) == Decimal("100.00"),
      f"stockout={asof_stockout}")

asof_device = Device(id=91, code="ASOF-D", name="基准设备", maintain_cycle=30)
asof_record = MaintenanceRecord(
    id=91, record_no="M-ASOF", device_id=91,
    report_time=fixed_asof - timedelta(days=10),
    labor_minutes=60, total_cost=Decimal("100"),
)
asof_maintenance = predict_maintenance(
    [asof_device], [asof_record], as_of=fixed_asof
)
check("12b as_of 固定后设备维护可复现",
      bool(asof_maintenance) and asof_maintenance[0]["elapsed_days"] == 10,
      f"maintenance={asof_maintenance}")

meta_sample = algorithm_meta(trace="ok")
page_sample = page_meta(12, 10, trace="ok")
reason_samples = [
    reason_code(0, no_data=True),
    reason_code(0),
    reason_code(5, all_zero=True),
    reason_code(5),
]
check("12c 版本指纹与截断/原因码辅助函数可用",
      bool(meta_sample.get("algorithm_version"))
      and len(str(meta_sample.get("params_hash"))) == 16
      and page_sample["total_count"] == 12
      and page_sample["returned_count"] == 10
      and page_sample["truncated"] is True
      and reason_samples == ["no_data", "filtered", "all_zero", None],
      f"meta={meta_sample}, page={page_sample}, reasons={reason_samples}")

replenishment_cfg = algorithm_section("replenishment")
check("12d 补货提前期来自算法参数配置",
      int(replenishment_cfg.get("lead_time_days", 0)) == 3,
      f"replenishment={replenishment_cfg}")

severity_task = TaskRecord(id=96, task_no="SEV-9", status=9)
sev_default = detect_anomalies(
    [], [], [severity_task],
    params={"task_abnormal_statuses": [9], "high_severity_statuses": [6, 7, 8, 9]},
)
sev_custom = detect_anomalies(
    [], [], [severity_task],
    params={"task_abnormal_statuses": [9], "high_severity_statuses": []},
)
abnormal_order = FulfillmentOrder(
    id=97, order_no="ABN-1", status=5,
    plan_time=fixed_asof, ship_time=fixed_asof,
)
risk_default = predict_fulfillment_risk(
    [abnormal_order], params={"cancel_statuses": [7, 8], "abnormal_statuses": [5, 6]}
)
risk_custom = predict_fulfillment_risk(
    [abnormal_order], params={"cancel_statuses": [7, 8], "abnormal_statuses": [9]}
)
check("12e 任务异常与履约异常状态可配置",
      bool(sev_default) and sev_default[0]["severity"] == "高"
      and bool(sev_custom) and sev_custom[0]["severity"] == "中"
      and bool(risk_default) and risk_default[0]["risk_level"] == "高"
      and bool(risk_custom) and risk_custom[0]["risk_level"] == "低",
      f"sev={sev_default}/{sev_custom}, risk={risk_default}/{risk_custom}")

status_sku = Sku(id=95, code="STS", name="状态测试")
status_location = Location(
    id=95, code="STS-01", warehouse_id=1, row_no=1, col_no=1,
    max_weight=Decimal("100"), status="CUSTOM_OK",
)
custom_status_slots = suggest_locations(
    status_sku, [status_location], [], quantity=1,
    params={
        "hard_reject_overload": True,
        "available_location_statuses": ["CUSTOM_OK"],
        "affinity_bonus": 8.0,
    },
)
default_status_slots = suggest_locations(
    status_sku, [status_location], [], quantity=1,
    params={"hard_reject_overload": True, "affinity_bonus": 8.0},
)
check("12f 库位可用状态可配置",
      bool(custom_status_slots) and not default_status_slots,
      f"custom={custom_status_slots}, default={default_status_slots}")

# ---------- 13. 只读算法审计修复 ----------
zero_fill_movements = [
    StockMovement(
        id=9600 + index, sku_id=71, sku_code="ZERO-FILL",
        movement_type="SALES_OUT", direction=2, quantity=Decimal("5"),
        occurred_at=now - timedelta(days=offset),
    )
    for index, offset in enumerate((20, 10, 0))
]
zero_fill_forecast = forecast_demand(zero_fill_movements, days=7)
check("13a 需求预测按完整日期窗口补零，间歇物料不再高估日均",
      bool(zero_fill_forecast)
      and zero_fill_forecast[0]["sample_days"] == 21
      and Decimal(zero_fill_forecast[0]["avg_daily_demand"]) == Decimal("0.71")
      and Decimal(zero_fill_forecast[0]["forecast_qty"]) < Decimal("8"),
      f"forecast={zero_fill_forecast}")

replenish_transit = suggest_replenishment(
    [{"sku_id": 72, "sku_code": "REP-TRANSIT", "avg_daily_demand": "10"}],
    [InventoryItem(sku_id=72, sku_code="REP-TRANSIT", warehouse_id=1,
                   warehouse_code="A", available_qty=Decimal("100"))],
    [],
    lead_time_days=3,
    horizon_days=14,
    receipts=[InboundReceipt(
        id=72, order_no="IN-72", sku_id=72, expect_qty=Decimal("40"),
        recv_qty=Decimal("0"), order_status=1, expect_time=now + timedelta(days=2),
    )],
    params={"in_transit_statuses": [1, 2], "default_arrival_days": 3},
    as_of=now,
)
check("13b 补货建议扣减窗口内同SKU在途入库",
      bool(replenish_transit)
      and Decimal(replenish_transit[0]["in_transit_qty"]) == Decimal("40.00")
      and Decimal(replenish_transit[0]["suggested_qty"]) == Decimal("30.00"),
      f"replenishment={replenish_transit}")

transfer_transit = suggest_transfer(
    [
        InventoryItem(sku_id=73, sku_code="TR-TRANSIT", warehouse_id=1,
                      warehouse_code="A", available_qty=Decimal("100")),
        InventoryItem(sku_id=73, sku_code="TR-TRANSIT", warehouse_id=2,
                      warehouse_code="B", available_qty=Decimal("0")),
    ],
    [],
    [StockWarning(id=73, sku_id=73, min_stock=Decimal("10"))],
    forecasts=[{"sku_id": 73, "sku_code": "TR-TRANSIT", "avg_daily_demand": "10"}],
    params={
        "max_out_ratio": 0.3,
        "lead_time_days": 3,
        "inbound": {"in_transit_statuses": [1, 2], "default_arrival_days": 3},
    },
    receipts=[InboundReceipt(
        id=73, order_no="IN-73", sku_id=73, warehouse_code="B",
        expect_qty=Decimal("20"), recv_qty=Decimal("0"),
        order_status=1, expect_time=now + timedelta(days=2),
    )],
    as_of=now,
)
check("13c 调拨建议扣减目标仓同SKU在途入库",
      bool(transfer_transit)
      and Decimal(transfer_transit[0]["target_in_transit_qty"]) == Decimal("20.00")
      and Decimal(transfer_transit[0]["suggested_qty"]) == Decimal("10.00"),
      f"transfer={transfer_transit}")

severity_receipts = [
    InboundReceipt(id=80, order_no="RATIO-HIGH", sku_id=1,
                   expect_qty=Decimal("10"), recv_qty=Decimal("8"), order_status=9),
    InboundReceipt(id=81, order_no="RATIO-LOW", sku_id=1,
                   expect_qty=Decimal("1000"), recv_qty=Decimal("990"), order_status=9),
]
severity_rows = detect_anomalies(
    severity_receipts, [], [],
    params={
        "task_abnormal_statuses": [], "in_transit_statuses": [1, 2],
        "severity_abs_threshold": 10, "severity_ratio_threshold": 0.05,
    },
)
severity_map = {row["doc_no"]: row["severity"] for row in severity_rows}
check("13d 异常严重度同时看比例与绝对量",
      severity_map.get("RATIO-HIGH") == "高" and severity_map.get("RATIO-LOW") == "中",
      f"severity={severity_map}")

labor_no_lines = forecast_labor(
    [FulfillmentOrder(id=82, order_no="L-82", created_at=now)],
    [TaskRecord(id=82, task_no="T-82", sort_order=999)],
    params={"weight_per_pick_line": 0},
)
check("13e 人力预测不再把 sort_order 当拣选行",
      float(labor_no_lines["avg_pick_lines_per_day"]) == 0.0
      and "未接真实字段" in labor_no_lines["method"],
      f"labor={labor_no_lines}")

snapshot_pick = suggest_pick_path(
    "W-SNAPSHOT", pick_locations, pick_codes, calibration_tasks,
    routing_strategy="NEAREST",
)
check("13f 拣货路径文案改为当前任务快照",
      "当前任务快照" in snapshot_pick["congestion_factor"],
      f"congestion={snapshot_pick['congestion_factor']}")

risk_tie_orders = [
    FulfillmentOrder(
        id=93, order_no="RISK-M", status=1,
        plan_time=now - timedelta(hours=2), ship_time=now,
    ),
    FulfillmentOrder(
        id=94, order_no="RISK-H", status=1,
        plan_time=now - timedelta(hours=2), ship_time=now,
        abnormal_reason="复核异常",
    ),
]
risk_tie_rows = predict_fulfillment_risk(
    risk_tie_orders,
    params={"cancel_statuses": [7, 8], "abnormal_statuses": [5, 6]},
)
check("13g 履约风险同延迟按高→中→低排序",
      [row["order_no"] for row in risk_tie_rows[:2]] == ["RISK-H", "RISK-M"],
      f"risk_rows={risk_tie_rows[:2]}")

maintenance_devices = [
    Device(id=94, code="D-MED", name="中风险设备", maintain_cycle=30),
    Device(id=95, code="D-HIGH", name="高风险设备", maintain_cycle=30),
]
maintenance_records = [
    MaintenanceRecord(
        id=4, record_no="M-MED", device_id=94,
        report_time=now - timedelta(days=28), labor_minutes=30,
        total_cost=Decimal("50"),
    ),
    MaintenanceRecord(
        id=5, record_no="M-HIGH", device_id=95,
        report_time=now - timedelta(days=40), labor_minutes=30,
        total_cost=Decimal("50"),
    ),
]
maintenance_rows = predict_maintenance(maintenance_devices, maintenance_records, as_of=now)
check("13h 设备维护风险按高→中→低排序",
      [row["device_code"] for row in maintenance_rows[:2]] == ["D-HIGH", "D-MED"],
      f"maintenance_rows={maintenance_rows[:2]}")

default_pick_line_weight = _DEFAULT_PARAMS.get("labor", {}).get("weight_per_pick_line")
configured_pick_line_weight = algorithm_section("labor").get("weight_per_pick_line")
check("13i 人力预测兜底权重与配置真源一致",
      float(default_pick_line_weight) == 0 and float(configured_pick_line_weight) == 0,
      f"default={default_pick_line_weight}, configured={configured_pick_line_weight}")

coi_soft_locations = [
    Location(id=9401, code="COI-NEAR", warehouse_id=1, row_no=0, col_no=0,
             max_weight=Decimal("10"), max_volume=Decimal("5000000"), status="AVAILABLE"),
    Location(id=9402, code="COI-OK", warehouse_id=1, row_no=3, col_no=3,
             max_weight=Decimal("500"), max_volume=Decimal("5000000"), status="AVAILABLE"),
]
coi_soft = suggest_locations(
    sku, coi_soft_locations, [], quantity=1, strategy="COI",
    params={"hard_reject_overload": False, "coi_weight": 0, "affinity_bonus": 0},
)
coi_soft_codes = [row.location_code for row in coi_soft]
check("13j COI 策略未硬否决时风险同样扣分",
      bool(coi_soft_codes) and coi_soft_codes[0] == "COI-OK",
      f"coi_soft={[(row.location_code, row.score, row.risks) for row in coi_soft]}")

snapshot_tasks = [
    TaskRecord(id=9501, task_no="SNAP-ACTIVE", target_location_id=1, status=2),
    TaskRecord(id=9502, task_no="SNAP-DONE", target_location_id=2, status=4),
]
snapshot_filtered = suggest_pick_path(
    "W-SNAPSHOT-STATUS", pick_locations, pick_codes, snapshot_tasks,
    routing_strategy="NEAREST",
    params={"congestion_weight_per_task": 0.1, "active_task_statuses": [1, 2, 3, 7]},
)
check("13k 拣货拥堵只统计当前任务状态",
      "当前任务快照 1 条" in snapshot_filtered["congestion_factor"],
      f"congestion={snapshot_filtered['congestion_factor']}")

task_finish_order = FulfillmentOrder(
    id=9601, order_no="TF-OK", plan_time=now,
    task_finish_time=now - timedelta(hours=1),
)
task_finish_rate = predict_fulfillment_risk(
    [task_finish_order], params={"cancel_statuses": [7, 8], "abnormal_statuses": [5, 6]}
)[0]["historical_on_time_rate"]
check("13l 履约准时率与风险使用同一 actual 口径",
      float(task_finish_rate) == 1.0, f"on_time_rate={task_finish_rate}")

span_tasks = [
    TaskRecord(id=9602, task_no="SPAN-OLD", warehouse_code="WH1",
               created_at=now - timedelta(days=20))
]
span_result = forecast_labor(
    labor_orders, span_tasks, days=7,
    params={"weight_per_order": 0.5, "weight_per_task": 0.4,
            "weight_per_pick_line": 0, "shift_hours": 8},
)
check("13m 人力预测历史跨度覆盖订单与任务日期",
      int(span_result["history_days"]) == 20,
      f"history_days={span_result['history_days']}")

dup_orders = [
    order("D-1", qty=30, vol=1000, wt=5),
    order("D-2", qty=30, vol=1000, wt=5),
    order("D-3", qty=30, vol=1000, wt=5),
    order("D-4", qty=5, vol=1000, wt=5),
]
skipped_dup: list[dict] = []
suggest_waves(
    dup_orders, strategy="AUTO",
    capacity={"max_quantity": 50, "max_volume_cm3": 2000000, "max_weight_kg": 500},
    skipped_out=skipped_dup,
)
dup_keys = [(row.get("order_no"), row.get("reason")) for row in skipped_dup]
# P0-2 语义修正：skipped_out 只保留"最终未进入任何波次"的订单。
# 本场景 4 单全部被分波（D-1+D-4 / D-2 / D-3），中间因当前簇容量记的 skip 已在收尾剔除。
check("13n 波次跳过清单按订单与原因去重，且不含已入波订单",
      len(dup_keys) == len(set(dup_keys)) and len(dup_keys) == 0,
      f"skipped={skipped_dup}")

dup_checks = [
    CheckResult(
        id=9701 + i, order_no="CHK-DUP-1", sku_id=97, sku_code="DUP-SKU",
        location_code="1-1-1-1", book_qty=Decimal("0"), real_qty=None,
        item_count=6, input_count=0,
    )
    for i in range(5)
]
dup_anomalies = detect_anomalies([], dup_checks, [])
missing_rows = [row for row in dup_anomalies if row["type"] == "盘点录入缺失"]
check("13o 异常检测按业务字段去重，避免详情重复数据",
      len(missing_rows) == 1 and missing_rows[0]["doc_no"] == "CHK-DUP-1",
      f"missing_rows={missing_rows}")

def test_algorithm_review_fixes() -> None:
    """让完整 pytest 也执行本脚本的 65 项断言，避免算法回归只在独立脚本里跑。"""
    assert FAIL == 0, (
        f"算法专项 {FAIL} 项失败：\n" + "\n".join(FAILURES)
    )


def test_seasonal_missing_slots_timezone_independent(monkeypatch) -> None:
    """季节相位以窗口首日（naive date）为基准；固定周一起构造时缺失槽不随 CI 时区漂移。"""
    slot_days: list[date] = []
    cursor = date(2026, 1, 5)  # 周一
    while len(slot_days) < 21:
        if cursor.weekday() < 5:
            slot_days.append(cursor)
        cursor += timedelta(days=1)
    movements = [
        StockMovement(
            id=9600 + index, sku_id=71, sku_code="TZ-PHASE",
            movement_type="SALES_OUT", direction=2, quantity=Decimal("2"),
            occurred_at=datetime(day.year, day.month, day.day),  # naive datetime，不依赖本地时区
        )
        for index, day in enumerate(slot_days)
    ]
    for tz in ("", "UTC", "Asia/Shanghai", "America/Los_Angeles"):
        monkeypatch.setenv("WMS_DECISION_TIMEZONE", tz)
        rows = forecast_demand(
            movements, days=7,
            params={"min_seasonal_samples": 14, "seasonal_period_days": 7},
        )
        assert rows and rows[0]["seasonal_missing_slots"] == [5, 6], (
            f"WMS_DECISION_TIMEZONE={tz!r} 时季节缺失槽漂移"
        )


if __name__ == "__main__":
    print(f"\n===== RESULT: {PASS} PASS / {FAIL} FAIL =====")
    sys.exit(1 if FAIL else 0)
