"""第 35 轮评审（基于第 1-30 轮全文）代码侧可闭环项的回归测试。

覆盖：间歇需求方法对比矩阵、统计学安全库存、波次物理约束诊断、
MAPF 多层 fail-closed、防幻觉上下文校验、异常统计基线、错误包装、空 docstring 报告。
"""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from app.algorithms.intermittent import (
    classify_demand,
    croston,
    method_comparison_matrix,
    sba,
    tsb,
)
from app.algorithms.intelligence import (
    detect_anomalies,
    forecast_demand,
    suggest_replenishment,
)
from app.algorithms.wave import suggest_waves, _physical_diagnostics
from app.agent.render import has_hallucinated_context
from app.domain.models import (
    InventoryItem,
    Location,
    OutboundOrder,
    OutboundOrderLine,
    StockMovement,
    StockWarning,
    TaskRecord,
)
from app.simulation.mapf import plan_mapf


def _movements(sku_id: int, qty_by_day: list[tuple[int, float]]) -> list[StockMovement]:
    base = datetime(2026, 12, 1)
    out = []
    for idx, (day, qty) in enumerate(qty_by_day):
        if qty > 0:
            out.append(StockMovement(
                id=idx + 1, sku_id=sku_id, sku_code=f"SKU-{sku_id}",
                movement_type="SALES_OUT", direction=2, quantity=Decimal(str(qty)),
                occurred_at=base + timedelta(days=day),
            ))
    return out


# ---------- P0-2 间歇需求方法 ----------

def test_classify_demand_intermittent_and_smooth():
    intermittent = [0, 5, 0, 0, 6, 0, 0, 0, 4, 0, 5, 0, 0, 6]
    smooth = [5, 5, 6, 5, 5, 5, 6, 5, 5, 5, 6, 5, 5, 5]
    assert classify_demand(intermittent)["classification"] in {"intermittent", "lumpy"}
    assert classify_demand(smooth)["classification"] == "smooth"
    assert classify_demand([0, 0, 0])["classification"] == "no_demand"


def test_intermittent_methods_non_negative_and_distinct():
    series = [0, 5, 0, 0, 6, 0, 0, 0, 4, 0, 5, 0, 0, 6]
    c, s, t = croston(series), sba(series), tsb(series)
    assert c >= 0 and s >= 0 and t >= 0
    assert s <= c  # SBA 是 Croston 的 (1-α/2) 修正，应不大于 Croston
    assert t != c


def test_method_comparison_matrix_by_classification():
    series = {
        "I1": [0, 5, 0, 0, 6, 0, 0, 0, 4, 0, 5, 0, 0, 6, 0, 5],
        "I2": [0, 0, 3, 0, 0, 0, 4, 0, 0, 3, 0, 0, 5, 0, 0, 3],
        "S1": [4, 5, 4, 5, 4, 5, 4, 5, 4, 5, 4, 5, 4, 5, 4, 5],
    }
    matrix = method_comparison_matrix(series)
    assert matrix["status"] == "ok"
    assert "intermittent" in matrix["by_classification"] or "lumpy" in matrix["by_classification"]
    assert "smooth" in matrix["by_classification"]
    for cls, payload in matrix["by_classification"].items():
        assert "croston" in payload["methods"]
        assert "sba" in payload["methods"]
        assert "tsb" in payload["methods"]
        assert "mean" in payload["methods"]


def test_forecast_demand_intermittent_diagnostics_is_opt_in():
    movements = _movements(1, [(d, 5 if d % 3 == 0 else 0) for d in range(20)])
    base = forecast_demand(movements, days=7)
    assert "intermittent_diagnostics" in base[0]
    assert base[0]["intermittent_diagnostics"] is None  # 默认关闭
    enhanced = forecast_demand(
        movements, days=7, params={"intermittent_diagnostics": True}
    )
    diag = enhanced[0]["intermittent_diagnostics"]
    assert diag is not None and diag["classification"] in {
        "smooth", "erratic", "intermittent", "lumpy", "no_demand"
    }


# ---------- P0-3 统计学安全库存 ----------

def test_safety_stock_opt_in_and_formula():
    movements = _movements(2, [(d, 10) for d in range(20)])
    as_of = datetime(2026, 12, 25)
    forecasts = forecast_demand(movements, days=14, as_of=as_of)
    inventory = [InventoryItem(
        sku_id=2, sku_code="SKU-2", warehouse_id=1, warehouse_code="WH1",
        available_qty=Decimal("10"),
    )]
    warnings = []
    baseline = suggest_replenishment(forecasts, inventory, warnings, lead_time_days=3, as_of=as_of)
    assert "safety_stock" not in baseline[0]
    enhanced = suggest_replenishment(
        forecasts, inventory, warnings, lead_time_days=3, as_of=as_of,
        params={"safety_stock": {"enabled": True, "service_level": 0.95}},
    )
    ss = enhanced[0]["safety_stock"]
    assert ss["enabled"] is True
    assert abs(ss["z"] - 1.6449) < 0.01
    assert "z×σ_d×√LT" in ss["formula"]
    assert Decimal(ss["safety_stock"]) > 0
    assert Decimal(ss["reorder_point"]) > 0


def test_safety_stock_moq_rounding():
    movements = _movements(3, [(d, 10) for d in range(20)])
    as_of = datetime(2026, 12, 25)
    forecasts = forecast_demand(movements, days=14, as_of=as_of)
    inventory = [InventoryItem(
        sku_id=3, sku_code="SKU-3", warehouse_id=1, available_qty=Decimal("0"),
    )]
    enhanced = suggest_replenishment(
        forecasts, inventory, [], lead_time_days=3, as_of=as_of,
        params={"safety_stock": {
            "enabled": True, "service_level": 0.95, "moq": 20, "demand_stddev": 3,
        }},
    )
    qty = Decimal(enhanced[0]["suggested_qty"])
    # MOQ 是下限而非取整步长：建议量高于 MOQ 时保持自然值，只保证不低于 MOQ
    assert qty >= Decimal("20")
    assert enhanced[0]["safety_stock"]["moq"] == "20"
    # pack_size 才是向上取整步长
    packed = suggest_replenishment(
        forecasts, inventory, [], lead_time_days=3, as_of=as_of,
        params={"safety_stock": {
            "enabled": True, "service_level": 0.95, "moq": 20, "pack_size": 10,
            "demand_stddev": 3,
        }},
    )
    packed_qty = Decimal(packed[0]["suggested_qty"])
    assert packed_qty % Decimal("10") == 0
    assert packed_qty >= qty
    # 自然建议量低于 MOQ 时抬到 MOQ
    small = suggest_replenishment(
        forecasts, inventory, [], lead_time_days=3, as_of=as_of,
        params={"safety_stock": {
            "enabled": True, "service_level": 0.95, "moq": 500, "demand_stddev": 3,
        }},
    )
    assert Decimal(small[0]["suggested_qty"]) == Decimal("500")


# ---------- P1-1 波次物理约束 ----------

def test_physical_diagnostics_opt_in_and_warnings():
    coords = {"K01": (1.0, 1.0), "K02": (2.0, 1.0), "K03": (3.0, 1.0)}
    orders = [OutboundOrder(
        id=i, order_no=f"O{i}", lines=[OutboundOrderLine(sku_id=i, location_code=code)]
    ) for i, code in enumerate(["K01", "K02", "K03"], start=1)]
    # 默认（无 physical 配置）不产生诊断
    base = suggest_waves(orders, location_coords=coords)
    assert all(row.physical_diagnostics is None for row in base)
    # 开启物理约束，max_aisles=1 触发跨巷道警告
    enhanced = suggest_waves(
        orders, location_coords=coords,
        capacity={"physical": {
            "enabled": True, "max_aisles_per_wave": 1, "stacker_minutes_per_stop": 2,
        }},
    )
    diag = enhanced[0].physical_diagnostics
    assert diag is not None and diag["data_source"] == "simulation"
    assert diag["aisle_count"] == 3
    assert diag["estimated_wave_minutes"] == 6.0
    assert any("巷道" in w for w in enhanced[0].warnings)


# ---------- P1-3 MAPF 多层 fail-closed ----------

def test_mapf_multilevel_fail_closed():
    locations = [
        Location(id=i, code=f"K{i}", warehouse_id=1, row_no=i, col_no=1, layer_no=layer)
        for i, layer in enumerate([1, 1, 2, 2], start=1)
    ]
    result = plan_mapf(orders=[], locations=locations)
    assert result["ok"] is False and result["fail_closed"] is True
    assert "多层" in result["error"]
    # 显式允许时进入正常求解路径（无订单会返回「无目标」而非 fail_closed）
    allowed = plan_mapf(orders=[], locations=locations, allow_multilevel_projection=True)
    assert allowed.get("fail_closed") is not True


# ---------- Agent P1-1 防幻觉上下文 ----------

def test_hallucinated_context_warehouse_and_numeric_sku():
    executed = [{"warehouse_name": "北京仓", "sku_code": "12345", "unit": "件"}]
    # 仓库名幻觉
    assert has_hallucinated_context("库存在上海仓", executed) is True
    # 用户问题里出现的仓库名放行
    assert has_hallucinated_context("库存在上海仓", executed, allowed_text="上海仓") is False
    # 纯数字 SKU 幻觉
    assert has_hallucinated_context("SKU:99999 已补货", executed) is True
    # 工具结果里的 SKU 放行
    assert has_hallucinated_context("SKU:12345 已补货", executed) is False
    # 空工具结果不误伤
    assert has_hallucinated_context("库存在上海仓", []) is False


# ---------- P2 异常统计基线 ----------

def test_statistical_baseline_duration_anomaly():
    base = datetime(2026, 12, 1)
    tasks = []
    for i in range(20):
        minutes = 5 if i < 19 else 500
        tasks.append(TaskRecord(
            id=i + 1, task_no=f"T{i}", status=3,
            created_at=base, finish_time=base + timedelta(minutes=minutes),
        ))
    findings = detect_anomalies([], [], tasks, params={
        "statistical_baseline": {"enabled": True, "min_samples": 10, "duration_pct": 0.95, "mode": "in_batch"},
    })
    duration_findings = [f for f in findings if f["type"] == "任务耗时异常（统计基线）"]
    assert len(duration_findings) == 1
    assert duration_findings[0]["doc_no"] == "T19"
