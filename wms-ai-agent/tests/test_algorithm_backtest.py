from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "algorithm_backtest.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("algorithm_backtest", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_backtest_helpers_are_deterministic() -> None:
    mod = _load_module()
    assert mod.num("1.25") == 1.25
    assert mod.num(None, 7.0) == 7.0
    table = mod.md_table(["a", "b"], [[1, "x|y"]])
    assert table.splitlines()[0] == "| a | b |"
    assert "x\\|y" in table


def test_merge_params_only_touches_target_section() -> None:
    mod = _load_module()
    base = {"forecast": {"a": 1}, "replenishment": {"lead_time_days": 3}}
    merged = mod.merge_params(base, "forecast", {"a": 2})
    assert merged["forecast"]["a"] == 2
    assert merged["replenishment"]["lead_time_days"] == 3
    assert base["forecast"]["a"] == 1  # 原对象不被修改


def test_collect_ls_diag_dedupes_warehouse_level_markers() -> None:
    """SHIFT_LS_* 是仓库级汇总，两个波次重复写入不得被累加两遍。"""
    from app.domain.models import OutboundOrder, WaveSuggestion

    waves = [
        WaveSuggestion(
            wave_index=1, warehouse_code="W1", order_numbers=["O-1"],
            sku_count=1, total_quantity=1, total_volume_cm3=1, total_weight_kg=1,
            clustering_basis=[
                "SEED_AND_SHIFT_LOCAL_SEARCH", "SHIFT_LS_ROUNDS=10",
                "SHIFT_LS_SWAPS=0", "SHIFT_LS_DIAG=empty0/single1/cap0/sim4",
            ],
            priority_distribution={}, location_status="available",
            capacity_status="available", warnings=[], requires_confirmation=True,
        ),
        WaveSuggestion(
            wave_index=2, warehouse_code="W1", order_numbers=["O-2"],
            sku_count=1, total_quantity=1, total_volume_cm3=1, total_weight_kg=1,
            clustering_basis=[
                "SEED_AND_SHIFT_LOCAL_SEARCH", "SHIFT_LS_ROUNDS=10",
                "SHIFT_LS_SWAPS=0", "SHIFT_LS_DIAG=empty0/single1/cap0/sim4",
            ],
            priority_distribution={}, location_status="available",
            capacity_status="available", warnings=[], requires_confirmation=True,
        ),
    ]
    mod = _load_module()
    diag = mod.collect_ls_diag(waves)
    assert diag == {"rounds": 10, "swaps": 0, "empty": 0, "single": 1, "cap": 0, "sim": 4}


def test_forecast_wmape_uses_same_scope_denominator() -> None:
    """WMAPE 分子分母必须同口径；无预测行 SKU 只进覆盖缺口，不进分母稀释误差。"""
    mod = _load_module()
    forecasts = [
        {"sku_code": "A", "forecast_qty": 105.76},
        {"sku_code": "B", "forecast_qty": 99.53},
        {"sku_code": "C", "forecast_qty": 93.48},
    ]
    actual = {"A": 645.0, "B": 882.0, "C": 1739.0, "D": 95.0, "E": 390.0}
    metrics = mod.compute_forecast_metrics(forecasts, actual, 0.8, 20.0)
    assert abs(metrics["wmape"] - 2967.23 / 3266.0) < 1e-9  # 90.85%，与表内三行可复算一致
    assert metrics["evaluated_actual"] == 3266.0
    assert metrics["total_actual"] == 3751.0
    assert metrics["gap_codes"] == ["D", "E"]
    assert metrics["gap_qty"] == 485.0
    assert abs(metrics["gap_qty"] / metrics["total_actual"] - 0.1293) < 0.0001  # 覆盖缺口占 12.9%
    assert abs(metrics["wmape_if_missing_as_zero"] - 3452.23 / 3751.0) < 0.0001  # 92.0%
    # 区间评估：bias/宽度/pinball 与覆盖率同报，避免 100% 覆盖被误读为精度
    assert abs(metrics["bias"] - (-2967.23 / 3266.0)) < 1e-9  # 严重低估
    assert abs(metrics["interval_width_ratio"] - 19.2) < 1e-6  # [0.8, 20] 宽度=19.2×点预测
    assert metrics["coverage"] == 1.0
    assert 0 < metrics["pinball_low"] < 0.2
    assert 0 < metrics["pinball_high"] < 0.3
    assert abs(metrics["pinball_mean"] - (metrics["pinball_low"] + metrics["pinball_high"]) / 2) < 1e-9
    # pinball 参照系：点预测零宽区间基准，当前区间相对基准应有改善（ratio<1）
    assert metrics["pinball_point_mean"] > metrics["pinball_mean"] > 0
    assert 0 < metrics["pinball_mean_ratio_to_point"] < 1.0
    assert abs(metrics["pinball_mean_ratio_to_point"] - metrics["pinball_mean"] / metrics["pinball_point_mean"]) < 1e-9


def test_wave_normalized_kpis_independent_of_weight_mode() -> None:
    """归一化 KPI 跨批可比较，不随 dynamic uncovered_weight 模式变化。"""
    from datetime import datetime

    from app.analytics.objective import wave_normalized_kpis, wave_objective
    from app.domain.models import OutboundOrder

    orders = [
        OutboundOrder(id=1, order_no="O1", plan_time=datetime(2026, 1, 1, 8, 0)),
        OutboundOrder(id=2, order_no="O2", plan_time=datetime(2026, 1, 1, 9, 0)),
        OutboundOrder(id=3, order_no="O3", plan_time=datetime(2026, 1, 1, 10, 0)),
        OutboundOrder(id=4, order_no="O4"),
    ]
    waves = [
        {"orders": [{"id": 1, "sku_code": "A"}], "stop_count": 2},
        {"orders": [{"id": 2, "sku_code": "B"}, {"id": 3, "sku_code": "C"}, {"id": 4, "sku_code": "D"}], "stop_count": 3},
    ]
    kpi = wave_normalized_kpis(waves, orders, max_orders_per_wave=5)
    o_total = wave_objective(waves, orders, max_orders_per_wave=5, params={"uncovered_weight_mode": "total_urgent"})
    o_max = wave_objective(waves, orders, max_orders_per_wave=5, params={"uncovered_weight_mode": "max_wave"})
    assert o_total["normalized_kpis"] == kpi
    assert o_max["normalized_kpis"] == kpi  # 权重模式不影响归一化 KPI
    assert o_total["weights"]["uncovered"] != o_max["weights"]["uncovered"]  # 但 score 权重确实不同
    assert kpi["walk_per_order"] == 1.25
    assert kpi["capacity_utilization_rate"] == 0.4
    assert kpi["urgent_front_rate"] == 1.0
    assert kpi["uncovered_rate"] == 0.0


def test_compare_objectives_cross_batch_uses_normalized_kpi():
    """跨批（漏单权重口径不同）强制走归一化 KPI，禁止用动态 score 冒充跨批结论。"""
    from datetime import datetime

    from app.analytics.objective import compare_objectives, wave_objective
    from app.domain.models import OutboundOrder

    orders_a = [OutboundOrder(id=i, order_no=f"A{i}", plan_time=datetime(2026, 1, 1, 8, 0)) for i in range(1, 4)]
    orders_b = [OutboundOrder(id=i, order_no=f"B{i}", plan_time=datetime(2026, 1, 1, 8, 0)) for i in range(1, 19)]
    waves_a = [{"orders": [{"id": i, "sku_code": "A"} for i in range(1, 4)], "stop_count": 3}]
    waves_b = [{"orders": [{"id": i, "sku_code": "A"} for i in range(1, 19)], "stop_count": 18}]
    obj_a = wave_objective(waves_a, orders_a, params={"uncovered_weight_mode": "total_urgent"})
    obj_b = wave_objective(waves_b, orders_b, params={"uncovered_weight_mode": "total_urgent"})
    verdict = compare_objectives(obj_a, obj_b)
    assert verdict["cross_batch"] is True  # 两批 max_urgent_count 不同
    assert verdict["metric"] == "normalized_kpi"  # 已切换，不是 score

    # 同批内（权重口径一致）仍用 score，不触发跨批约束。
    obj_a2 = wave_objective(waves_a, orders_a, params={"uncovered_weight_mode": "total_urgent"})
    same = compare_objectives(obj_a, obj_a2)
    assert same.get("cross_batch", False) is False
    assert same["metric"] == "score"


def test_forecast_residual_interval_and_short_window_slope_are_optional():
    """P0-1：残差分位数区间与短窗斜率可启用；默认 envelope/短窗关闭保持既有基线。"""
    from datetime import datetime, timedelta
    from decimal import Decimal

    from app.algorithms.intelligence import forecast_demand
    from app.domain.models import StockMovement

    base = datetime(2026, 1, 1)
    movements = []
    for day in range(0, 40):
        # 前高—中低—近期回升：长窗趋势被中段稀释，短窗应更快捕捉回升。
        qty = 20 if day < 20 else (2 if day < 30 else 20)
        movements.append(StockMovement(
            id=day + 1, movement_no=f"M{day}", sku_id=1, sku_code="S1",
            quantity=Decimal(str(qty)), movement_type="SALES_OUT", direction=2,
            occurred_at=base + timedelta(days=day),
        ))

    # P1-2：默认 auto 在样本充足（40≥14）时自动启用残差统计区间。
    auto = forecast_demand(movements, days=7, as_of=base + timedelta(days=40))[0]
    assert "残差" in auto["interval_source"] and auto["interval_degraded"] is False

    # 显式 envelope 保持历史包络口径（旧断言语义）。
    default = forecast_demand(
        movements, days=7, as_of=base + timedelta(days=40),
        params={"interval_mode": "envelope"},
    )[0]
    assert default["interval_source"] == "经验包络"
    assert abs(float(default["confidence_high"]) - float(default["forecast_qty"]) * 20.0) < 0.1

    residual = forecast_demand(
        movements, days=7, as_of=base + timedelta(days=40),
        params={"interval_mode": "residual", "residual_tau_low": 0.1, "residual_tau_high": 0.9},
    )[0]
    assert "残差" in residual["interval_source"]
    # 残差分位数区间应显著窄于固定 20× 包络（数据驱动，不再"覆盖一切"）。
    residual_ratio = float(residual["confidence_high"]) / float(residual["forecast_qty"])
    assert residual_ratio < 20.0

    short_window = forecast_demand(
        movements, days=7, as_of=base + timedelta(days=40),
        params={"short_window_weight": 1.0, "short_window_days": 7},
    )[0]
    # 短窗权重 1.0 时完全用短窗斜率，应比默认长窗更贴近近期爆发（点预测更高）。
    assert float(short_window["forecast_qty"]) > float(default["forecast_qty"])
