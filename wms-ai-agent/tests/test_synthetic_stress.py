"""合成数据压力测试的回归锁定。

锁定三类事实：
1) 数据生成器确定性（同种子同结构）——保证报告可复跑；
2) 大样本确实产生策略区分度（回答"本地样例太小无区分度"保留项）；
3) 预测精度随噪声单调、SEED 多样本等价、权重模式差异真实生效。
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "synthetic_stress_test.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("synthetic_stress_test", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_generators_are_deterministic() -> None:
    mod = _load_module()
    locs = mod.make_locations(60)
    skus = mod.make_skus(20)
    o1 = mod.make_orders(30, locs, skus, seed=11)
    o2 = mod.make_orders(30, locs, skus, seed=11)
    assert [o.order_no for o in o1] == [o.order_no for o in o2]
    assert [[(l.sku_id, str(l.quantity)) for l in o.lines] for o in o1] == \
           [[(l.sku_id, str(l.quantity)) for l in o.lines] for o in o2]
    # 不同种子应产生不同数据
    o3 = mod.make_orders(30, locs, skus, seed=12)
    assert [o.order_no for o in o1] != [o.order_no for o in o3]
    # 约 10% 坐标缺失
    missing = sum(1 for loc in locs if loc.row_no is None)
    assert 0 < missing < len(locs)


def test_forecast_ceiling_monotonic_with_noise() -> None:
    """噪声越低精度越高——证明框架能学到规律（合成数据，不外推真实）。"""
    mod = _load_module()
    skus = mod.make_skus(12)
    results = []
    for noise in (0.0, 0.4, 0.8):
        moves = mod.make_movements(skus, days=56, seed=7000 + int(noise * 100), noise=noise)
        from datetime import datetime, time, timedelta
        max_day = max(m.occurred_at.date() for m in moves if m.occurred_at)
        cutoff = max_day - timedelta(days=14)
        train = [m for m in moves if m.occurred_at and m.occurred_at.date() <= cutoff]
        test = [m for m in moves if m.occurred_at and cutoff < m.occurred_at.date() <= max_day]
        from app.algorithms.intelligence import _is_outbound, forecast_demand
        from app.algorithms.params import load_algorithm_params
        fc = forecast_demand(train, days=14, params=load_algorithm_params().get("forecast") or {},
                             as_of=datetime.combine(cutoff, time.max))
        actual: dict[str, float] = {}
        for m in test:
            if _is_outbound(m):
                actual[str(m.sku_code)] = actual.get(str(m.sku_code), 0) + float(m.quantity)
        ape = [abs(float(x.get("forecast_qty") or 0) - actual[str(x.get("sku_code") or "")]) /
               actual[str(x.get("sku_code") or "")] for x in fc
               if str(x.get("sku_code") or "") in actual and actual[str(x.get("sku_code") or "")] > 0]
        results.append(sum(ape) / len(ape) if ape else 1.0)
    assert results[0] < results[1] < results[2], f"精度未随噪声单调下降：{results}"


def test_seed_equals_auto_on_synthetic_sample() -> None:
    """SEED 与 AUTO 在大样本上仍等价（0 换座下签名一致）。"""
    mod = _load_module()
    locs = mod.make_locations(120)
    skus = mod.make_skus(30)
    orders = mod.make_orders(80, locs, skus, seed=305)
    coords = {l.code: (float(l.row_no), float(l.col_no)) for l in locs if l.row_no is not None}
    from app.algorithms.wave import suggest_waves
    auto = suggest_waves(orders, coords, strategy="AUTO")
    seed = suggest_waves(orders, coords, strategy="SEED")
    assert [tuple(w.order_numbers) for w in auto] == [tuple(w.order_numbers) for w in seed]


def test_weight_modes_differ_with_batch_size() -> None:
    """total_urgent 权重随批量动态、max_wave 恒定——证明权重参与决策。"""
    mod = _load_module()
    locs = mod.make_locations(120)
    skus = mod.make_skus(30)
    cap = {"max_orders_per_wave": 5}
    for size in (30, 80):
        orders = mod.make_orders(size, locs, skus, seed=200 + size, urgent_ratio=0.25)
        exempt = mod.self_over_capacity_order_ids(orders, cap)
        from app.analytics.objective import wave_objective
        payload = mod._payload(mod.suggest_waves(orders, {}, strategy="AUTO", capacity=cap), orders)
        tu = wave_objective(payload, orders, exempt_order_ids=exempt,
                            params={"uncovered_weight_mode": "total_urgent"})
        mw = wave_objective(payload, orders, exempt_order_ids=exempt,
                            params={"uncovered_weight_mode": "max_wave"})
        assert tu["weights"]["uncovered"] >= 5
        assert mw["weights"]["uncovered"] == 16
        if size >= 80:
            assert tu["weights"]["uncovered"] > 5, "大批量下 total_urgent 权重应脱离下限"


def test_makespan_is_not_none_and_baseline_matches_1x() -> None:
    """防两个脚本 bug 回归：① makespan 读到 metrics 子字典（非 None）；
    ② 扰动单项时携带完整基准，基线 == 各参数 1.0× 值（防 meters_per_grid 回落 0）。"""
    mod = _load_module()
    locs = mod.make_locations(60)
    skus = mod.make_skus(20)
    devices = mod.make_devices()
    orders = mod.make_orders(40, locs, skus, seed=909)
    baseline = {
        "meters_per_grid": 1.0,
        "walk_speed_m_per_min": 60.0,
        "pick_minutes_per_stop": 2.0,
    }
    base_ms = mod._makespan_run(locs, orders, devices, calibration=dict(baseline))
    assert base_ms is not None, "makespan 不应为 None（须从 metrics.makespan_minutes 读取）"
    assert base_ms > 0
    for key in ("meters_per_grid", "walk_speed_m_per_min", "pick_minutes_per_stop"):
        curve = mod._sensitivity_curve(locs, orders, devices, baseline, key)
        one_x = [row for row in curve if row["factor"] == 1.0]
        assert len(one_x) == 1 and one_x[0]["makespan"] == base_ms, (
            f"{key} 的 1.0× 应等于基线（须携带完整校准基准，否则格距回落 0）"
        )


def test_weight_modes_reverse_verdict_on_uncovered_boundary() -> None:
    """构造漏单 vs 紧急单未靠前权衡：total_urgent 选不漏单，max_wave 选漏单。"""
    mod = _load_module()
    out = mod.exp_weight_decision_boundary(None)
    assert out["verdict_reversed"] is True
    assert out["total_urgent"]["chosen"] == "B"  # 不漏单
    assert out["max_wave"]["chosen"] == "A"  # 漏单换紧急靠前
    assert out["total_urgent"]["uncovered_weight"] == 25
    assert out["max_wave"]["uncovered_weight"] == 16


def test_seed_ls_diag_reports_rounds_and_diag() -> None:
    """SEED 等价性须披露 LS 是否真跑：轮数>0、换座可为 0、诊断非空。"""
    mod = _load_module()
    locs = mod.make_locations(120)
    skus = mod.make_skus(30)
    orders = mod.make_orders(80, locs, skus, seed=380)
    coords = {l.code: (float(l.row_no), float(l.col_no)) for l in locs if l.row_no is not None}
    cap = {"max_orders_per_wave": 5, "seed_min_local_search": 10}
    from app.algorithms.wave import suggest_waves
    seed = suggest_waves(orders, coords, strategy="SEED", capacity=cap)
    ls = mod._ls_diag(seed)
    assert ls["warehouse_count"] > 0
    assert ls["rounds"] >= 10 * ls["warehouse_count"], "LS 轮数须披露为真的执行了"
    assert ls["diag"], "SHIFT_LS_DIAG 须非空，用于区分 sim/cap/single/empty"
    assert "sim" in ls["diag"] or "cap" in ls["diag"], "诊断须含零换座主因分类"


def test_forecast_regime_step_spike_degrades_accuracy() -> None:
    """非算法假设数据（step/spike）的 MAPE 应高于同噪声的模型匹配口径。"""
    mod = _load_module()
    skus = mod.make_skus(12)
    base = mod._forecast_at_noise(skus, 0.15, 56, "trend_seasonal")
    step = mod._forecast_at_noise(skus, 0.15, 56, "step")
    spike = mod._forecast_at_noise(skus, 0.15, 56, "spike")
    assert base["MAPE"] is not None and step["MAPE"] is not None and spike["MAPE"] is not None
    assert step["MAPE"] > base["MAPE"], "阶跃突变应抬高 MAPE"
    assert spike["MAPE"] > base["MAPE"], "不可预测尖峰应显著抬高 MAPE"


def test_forecast_regime_sweeps_all_noise_levels() -> None:
    """三种生成模型均须扫全部噪声水平，以支持"突变本身 vs 突变+噪声"归因。"""
    mod = _load_module()
    args = type("A", (), {"history_days": 56, "noise_levels": [0.0, 0.15, 0.4, 0.8]})()
    out = mod.exp_forecast_ceiling(args)
    assert len(out) == 12, f"3 regime × 4 噪声应为 12 组，实际 {len(out)}"
    for regime in ("trend_seasonal", "step", "spike"):
        prefix = "noise_" if regime == "trend_seasonal" else f"regime_{regime}_noise_"
        keys = [k for k in out if k.startswith(prefix)]
        assert len(keys) == 4, f"{regime} 噪声 sweep 应覆盖 4 档，实际 {len(keys)}"
        assert all(out[k]["regime"] == regime for k in keys)


def test_sparse_layout_amplifies_meters_per_grid_sensitivity() -> None:
    """稀疏大仓场景下格距敏感性应显著大于密集场景。"""
    mod = _load_module()
    dense = mod.make_locations(120)
    sparse = mod.make_locations(120, sparse=True)
    dense_span = max(l.col_no for l in dense if l.col_no is not None)
    sparse_span = max(l.col_no for l in sparse if l.col_no is not None)
    assert sparse_span > dense_span, "稀疏布局列坐标跨度应更大"
    # 同种子订单在两种布局下格距换算的完工时间弹性：稀疏应更强
    baseline = {"meters_per_grid": 1.0, "walk_speed_m_per_min": 60.0, "pick_minutes_per_stop": 2.0}
    skus = mod.make_skus(20)
    devices = mod.make_devices()
    d_orders = mod.make_orders(40, dense, skus, seed=915)
    s_orders = mod.make_orders(40, sparse, skus, seed=915)
    d_curve = mod._sensitivity_curve(dense, d_orders, devices, baseline, "meters_per_grid")
    s_curve = mod._sensitivity_curve(sparse, s_orders, devices, baseline, "meters_per_grid")
    d_spread = max(r["makespan"] for r in d_curve) - min(r["makespan"] for r in d_curve)
    s_spread = max(r["makespan"] for r in s_curve) - min(r["makespan"] for r in s_curve)
    assert s_spread > d_spread, f"稀疏场景格距弹性应更大：{s_spread} vs {d_spread}"


def test_savings_breakdown_locates_merge_and_walk_not_split() -> None:
    """SAVINGS 分项须定位到未聚合波次/停留点，而非拆单（拆单全为 0）。"""
    mod = _load_module()
    out = mod.exp_strategy_discrimination(type("A", (), {"locations": 300,
                                                          "order_sizes": [150],
                                                          "urgent_ratio": 0.25})())
    row = out["150"]
    auto = row["breakdown"]["AUTO"]
    sav = row["breakdown"]["SAVINGS"]
    assert sav["split_penalty"] == auto["split_penalty"] == 0, "拆单应均为 0"
    assert sav["merge_penalty"] > auto["merge_penalty"], "SAVINGS 未聚合波次应更多"
    assert sav["total_walk_grid"] > auto["total_walk_grid"], "SAVINGS 停留点应更多"
    assert row["savings_vs_auto_pct"] > 0, "SAVINGS score 应高于 AUTO"
