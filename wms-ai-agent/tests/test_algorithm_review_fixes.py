"""评审意见 8 项修复的回归测试（纯函数，不依赖数据库/LLM）。

覆盖：
1. wave 容量硬约束（件数/体积/重量超限直接跳过）
2. slotting 一票否决（超重/超容积/不可用直接 continue）
3. forecast_demand 趋势平滑（小样本不再放大 400%）
4. reslot 收益拆分（物理/综合分分离，无当前库位不硬编 50.0）
5. transfer 预测缺口（不再除 2）
6. pick_path S_SHAPE/RETURN + NEAREST 免责声明
7. labor 权重配置化
8. render 双层数字比对（400 vs 400.0000 不误杀，SKU-01 不误判）
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.render import has_hallucinated_number
from app.algorithms.intelligence import (
    forecast_demand,
    forecast_labor,
    suggest_pick_path,
    suggest_transfer,
)
from app.algorithms.reslot import suggest_reslot
from app.algorithms.slotting import suggest_locations
from app.algorithms.wave import suggest_waves
from app.domain.models import (
    FulfillmentOrder,
    InventoryItem,
    Location,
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


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"[PASS] {name}")
    else:
        FAIL += 1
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


# ---------- 1. wave 容量硬约束 ----------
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

# ---------- 2. slotting 一票否决 ----------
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

# ---------- 3. forecast_demand 趋势平滑 ----------
now = datetime.now()
movements = []
for day in range(8):
    qty = 1 if day < 4 else 5  # 前4天共4件，后4天共20件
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

# ---------- 4. reslot 收益拆分 ----------
reslot_movements = [
    StockMovement(id=i + 1, sku_id=1, sku_code="SKU-1", movement_type="SALES_OUT",
                  direction=2, quantity=Decimal("10"), biz_no=f"B-{i}",
                  location_code="A-02",  # 当前在较远库位，最优应为更近的 A-01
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

# 4c 已在最优库位时不得生成"从A搬到A"的无效建议
same_loc = suggest_reslot(
    [StockMovement(id=1, sku_id=1, sku_code="SKU-1", movement_type="SALES_OUT",
                   direction=2, quantity=Decimal("10"), location_code="A-01",
                   occurred_at=now - timedelta(days=1)) for _ in range(21)],
    reslot_skus, reslot_locations, top_n=1,
)
check("4c 已在最优库位时不生成无效搬移建议",
      not same_loc.suggestions, f"suggestions={same_loc.suggestions}")
check("4d 无效搬移被计入 warning",
      any("未生成无效搬移建议" in w for w in same_loc.data_quality.warnings),
      f"warnings={same_loc.data_quality.warnings}")
result_no_current = suggest_reslot(
    [], reslot_skus, reslot_locations, top_n=1)
check("4b 无流水时不硬编 50.0 收益",
      "无可用流水样本" in "".join(result_no_current.data_quality.warnings))

# ---------- 5. transfer 预测缺口 ----------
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
check("5b 预测缺口：reason 明确写预测缺口口径",
      bool(transfers) and "预测缺口" in transfers[0]["reason"],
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

# ---------- 7. labor 权重配置化 ----------
labor_orders = [FulfillmentOrder(id=i, order_no=f"O-{i}", warehouse_code="WH1",
                                created_at=now - timedelta(days=10 - i)) for i in range(10)]
labor_result = forecast_labor(labor_orders, [], days=7,
                              params={"weight_per_order": 0.5, "weight_per_task": 0.4,
                                      "weight_per_pick_line": 0.1, "shift_hours": 8})
check("7a labor 权重从配置注入", "0.5" in labor_result["method"] and "0.4" in labor_result["method"],
      f"method={labor_result['method']}")
check("7b labor 标注权重来源", "algorithm_params.yaml" in labor_result.get("weight_source", ""))

# ---------- 8. render 双层数字比对 ----------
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

print(f"\n===== RESULT: {PASS} PASS / {FAIL} FAIL =====")
sys.exit(1 if FAIL else 0)
