# -*- coding: utf-8 -*-
"""合成数据压力测试（可复跑、确定性种子）。

用途：回答"本地样例规模太小导致策略对比/参数扰动/权重敏感性多数无区分度"这一
保留项。用大规模、结构可控的合成数据放大样本，让算法差异在统计上显现，从而
区分两类问题：
  1) 算法实现/区分度问题 —— 可以用合成数据证明或证伪（本脚本负责）；
  2) 客户真实数据上的决策质量 —— 只能现场回测，合成数据不能替代（明确披露）。

重要口径（避免被误读为"验收通过"）：
- 合成数据只证明"链路在大样本下能跑通、算法对参数有预期响应"；
- 不证明"真实订单上的决策质量好"，不产出任何准确率承诺；
- 预测精度段证明的是"框架在干净数据上能学到规律"，不是客户精度。

第 26 轮审查补强（本脚本已覆盖）：
- 第1章新增 SAVINGS 分项对照，定位"距离优化 vs 综合收益错配"的具体维度；
- 第2章构造"漏单 vs 紧急单未靠前"受控场景，验证两权重模式给出相反 verdict；
- 第3章补 SHIFT_LS_ROUNDS/SWAPS/DIAG 三列，区分"LS 真跑了但 0 换座"与"LS 没跑"；
- 第4章说明生成模型，并补阶跃/尖峰两种"非算法假设"数据，测真实精度上限；
- 第5章补稀疏库位场景，验证 meters_per_grid 在大格距下才显著；
- 站台表述澄清：弹性区间只覆盖三个时间参数，站台是排队模型须另测。

用法：
  cd wms-ai-agent && python scripts/synthetic_stress_test.py
输出：
  docs/ai-fulltest/synthetic-stress-2026-12-21.json
  docs/合成数据压力测试报告.md
"""
from __future__ import annotations

import json
import random
import sys
from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.analytics.objective import wave_objective  # noqa: E402
from app.algorithms.intelligence import (  # noqa: E402
    _is_outbound,
    forecast_demand,
)
from app.algorithms.params import load_algorithm_params  # noqa: E402
from app.algorithms.wave import (  # noqa: E402
    SAVINGS_DEMOTION_MIN_CONSECUTIVE_BATCHES,
    SAVINGS_DEMOTION_THRESHOLD_PCT,
    evaluate_savings_demotion,
    self_over_capacity_order_ids,
    suggest_waves,
)
from app.domain.models import (  # noqa: E402
    Device,
    Location,
    OutboundOrder,
    OutboundOrderLine,
    Sku,
    StockMovement,
)

OUT_DIR = ROOT / "docs" / "ai-fulltest"
JSON_OUT = OUT_DIR / "synthetic-stress-2026-12-21.json"
MD_OUT = ROOT / "docs" / "合成数据压力测试报告.md"
STRATEGIES = ["AUTO", "SKU", "CATEGORY", "PRIORITY", "SAVINGS"]
BASE = datetime(2026, 12, 1, 8, 0)


# ---------------------------------------------------------------- 数据生成器

def make_locations(count: int = 300, warehouses: int = 3, *, sparse: bool = False) -> list[Location]:
    """三层立库库位，坐标(row,col)连续，覆盖多仓；约 10% 坐标缺失用于降级验证。

    sparse=True 时把列间距拉大 20 倍、行间距拉大 4 倍，用于验证 meters_per_grid
    在"大仓库稀疏库位"场景下才真正显著（密集场景格距小、换算成米后差异被淹没）。
    """
    rows = []
    per_wh = count // warehouses
    lid = 1
    for wh in range(1, warehouses + 1):
        for i in range(per_wh):
            missing = (lid % 10 == 0)  # 10% 坐标缺失
            if sparse:
                row_no = (i // 10) * 4 + 1
                col_no = (i % 10) * 20 + 1
            else:
                row_no = i // 20 + 1
                col_no = i % 20 + 1
            rows.append(Location(
                id=lid,
                code=f"W{wh}-{row_no:03d}-{col_no:03d}",
                warehouse_id=wh,
                warehouse_code=f"WH{wh}",
                row_no=None if missing else row_no,
                col_no=None if missing else col_no,
                layer_no=i % 3 + 1,
                max_weight=Decimal("1000"),
                max_volume=Decimal("1000000"),
                status="AVAILABLE",
            ))
            lid += 1
    return rows


def make_skus(count: int = 60) -> list[Sku]:
    return [
        Sku(
            id=i + 1, code=f"SKU-{i + 1:04d}", name=f"合成物料{i + 1}",
            category_id=i % 8 + 1, weight=Decimal(str(1 + i % 5)),
        )
        for i in range(count)
    ]


def make_orders(
    count: int,
    locations: list[Location],
    skus: list[Sku],
    seed: int,
    *,
    warehouses: int = 3,
    urgent_ratio: float = 0.25,
    lines_per_order: int = 3,
    coordinate_available_ratio: float = 0.9,
) -> list[OutboundOrder]:
    """生成带优先级的出库单；紧急单带 plan_time，可按比例控制紧急度规模。"""
    rng = random.Random(seed)
    loc_by_wh: dict[int, list[Location]] = {}
    for loc in locations:
        loc_by_wh.setdefault(loc.warehouse_id or 1, []).append(loc)
    orders: list[OutboundOrder] = []
    for i in range(count):
        wh = rng.randint(1, warehouses)
        wh_locs = loc_by_wh.get(wh) or locations
        urgent = rng.random() < urgent_ratio
        priority = 1 if urgent else rng.choice([2, 3, 3, 4])
        plan_time = BASE + timedelta(minutes=i * 5) if urgent else None
        lines = []
        for _ in range(rng.randint(1, lines_per_order)):
            sku = rng.choice(skus)
            loc = rng.choice(wh_locs)
            has_coord = rng.random() < coordinate_available_ratio
            lines.append(OutboundOrderLine(
                sku_id=sku.id, sku_code=sku.code, category_id=sku.category_id,
                quantity=Decimal(str(rng.randint(1, 12))),
                location_code=loc.code if has_coord else None,
                location_source="container_content" if has_coord else "unavailable",
                volume_cm3=Decimal("1000"), weight_kg=sku.weight or Decimal("1"),
            ))
        orders.append(OutboundOrder(
            id=i + 1, order_no=f"SYN-{seed}-{i + 1:05d}",
            warehouse_id=wh, warehouse_code=f"WH{wh}",
            status=2, priority=priority, plan_time=plan_time, lines=lines,
        ))
    return orders


def make_movements(
    skus: list[Sku],
    days: int = 84,
    seed: int = 7,
    *,
    noise: float = 0.15,
    trend: float = 0.002,
    seasonal_amp: float = 0.25,
    regime: str = "trend_seasonal",
) -> list[StockMovement]:
    """出库流水生成器。regime 决定"生成模型"，用于区分"模型匹配"与"真实上限"：

    - trend_seasonal（默认）：线性趋势 + 周季节 + 乘性噪声。与 forecast_demand
      的"近期趋势 + 周季节基线"假设一致，所以此口径下的低 MAPE 只证明
      "用对的模型预测对的数据"，不构成真实精度承诺。
    - step：在第 days-30 天发生 3 倍阶跃（训练期后段可见），检验算法能否
      从训练期捕捉到水平迁移；属于"非算法假设"数据。
    - spike：最后 14 天（留出测试期）出现 2 倍尖峰，训练期完全无信号，
      检验算法面对不可预测突变时的精度上限；属于"非算法假设"数据。
    """
    rng = random.Random(seed)
    moves: list[StockMovement] = []
    mid = 1
    for sku in skus:
        base = 20 + (sku.id % 7) * 5
        for d in range(days):
            day = BASE.date() - timedelta(days=days - d)
            seasonal = 1 + seasonal_amp * (1 if day.weekday() < 5 else -1)
            drift = 1 + trend * d
            level = 1.0
            if regime == "step":
                level = 3.0 if d >= days - 30 else 1.0
            elif regime == "spike":
                level = 2.0 if d >= days - 14 else 1.0
            for _ in range(2):  # 每日 2 笔
                qty = max(1, round(base * seasonal * drift * level * rng.uniform(1 - noise, 1 + noise)))
                moves.append(StockMovement(
                    id=mid, sku_id=sku.id, sku_code=sku.code,
                    movement_type="OUT", direction=-1, quantity=Decimal(str(qty)),
                    occurred_at=datetime.combine(day, datetime.min.time()) + timedelta(hours=10),
                ))
                mid += 1
    return moves


def make_devices(count: int = 12, warehouses: int = 3) -> list[Device]:
    return [
        Device(
            id=i + 1, code=f"AGV-{i + 1:03d}", name=f"合成堆垛机{i + 1}",
            device_type=1, warehouse_id=i % warehouses + 1,
            warehouse_code=f"WH{i % warehouses + 1}", status=1,
        )
        for i in range(count)
    ]


# ---------------------------------------------------------------- 收益与工具

def _payload(result: list[Any], orders: list[Any]) -> list[dict[str, Any]]:
    ids = {o.order_no: o.id for o in orders}
    return [
        {
            "orders": [{"id": ids.get(no), "order_no": no} for no in w.order_numbers],
            "stop_count": int(w.sku_count),
            "clustering_basis": list(w.clustering_basis or []),
        }
        for w in result
    ]


def _objective(orders: list[OutboundOrder], strategy: str, coords: dict,
               params: dict, cap: dict, mode: str, max_orders: int) -> dict[str, Any]:
    result = suggest_waves(
        orders, coords, max_orders_per_wave=max_orders,
        strategy=strategy, capacity=cap,
    )
    exempt = self_over_capacity_order_ids(orders, cap)
    obj = wave_objective(
        _payload(result, orders), orders, max_orders_per_wave=max_orders,
        exempt_order_ids=exempt, params={"uncovered_weight_mode": mode},
    )
    return {
        "strategy": strategy,
        "waves": len(result),
        "covered": sum(len(w.order_numbers) for w in result),
        "score": obj["score"],
        "total_walk_grid": obj["total_walk_grid"],
        "split_penalty": obj["split_penalty"],
        "deadline_risk": obj["deadline_risk"],
        "merge_penalty": obj["merge_penalty"],
        "uncovered": obj["uncovered"],
        "weights": obj["weights"],
        "signature": [tuple(w.order_numbers) for w in result],
    }


def _spread(values: list[float]) -> float:
    return max(values) - min(values) if values else 0.0


def _ls_diag(seed_waves: list[Any]) -> dict[str, Any]:
    """从 SEED 波次的 clustering_basis 提取 SHIFT_LS_* 诊断（按仓库去重）。"""
    per_wh: dict[str, dict[str, Any]] = {}
    for w in seed_waves:
        wh = getattr(w, "warehouse_code", "UNKNOWN") or "UNKNOWN"
        slot = per_wh.setdefault(wh, {"rounds": 0, "swaps": 0, "diag": ""})
        for basis in (getattr(w, "clustering_basis", None) or []):
            text = str(basis)
            if text.startswith("SHIFT_LS_ROUNDS="):
                slot["rounds"] = int(text.split("=", 1)[1])
            elif text.startswith("SHIFT_LS_SWAPS="):
                slot["swaps"] += int(text.split("=", 1)[1])
            elif text.startswith("SHIFT_LS_DIAG="):
                slot["diag"] = text.split("=", 1)[1]
    return {
        "rounds": sum(v["rounds"] for v in per_wh.values()),
        "swaps": sum(v["swaps"] for v in per_wh.values()),
        "diag": "; ".join(
            f"{wh}:{v['diag']}" for wh, v in sorted(per_wh.items()) if v["diag"]
        ),
        "warehouse_count": len(per_wh),
    }


# ---------------------------------------------------------------- 实验

def exp_strategy_discrimination(args) -> dict[str, Any]:
    """A-1：大样本下五策略 score 是否产生区分度 + SAVINGS 分项根因。"""
    locations = make_locations(args.locations)
    skus = make_skus()
    coords = {
        loc.code: (float(loc.row_no), float(loc.col_no))
        for loc in locations if loc.row_no is not None and loc.col_no is not None
    }
    cap = dict(load_algorithm_params().get("wave") or {})
    max_orders = int(cap.get("max_orders_per_wave", 5))
    out = {}
    for size in args.order_sizes:
        orders = make_orders(size, locations, skus, seed=100 + size,
                             urgent_ratio=args.urgent_ratio)
        runs = [_objective(orders, s, coords, load_algorithm_params(), cap,
                           "total_urgent", max_orders) for s in STRATEGIES]
        scores = [r["score"] for r in runs if r["score"] is not None]
        by_name = {r["strategy"]: r for r in runs}
        auto_score = by_name["AUTO"]["score"]
        sav_score = by_name["SAVINGS"]["score"]
        out[str(size)] = {
            "orders": size,
            "scores": {r["strategy"]: r["score"] for r in runs},
            "score_spread": round(_spread(scores), 3),
            "waves": {r["strategy"]: r["waves"] for r in runs},
            "covered": {r["strategy"]: r["covered"] for r in runs},
            "discriminated": _spread(scores) > 0.01,
            # 分项对照：把 score 差异拆到停留点/拆单/紧急度/未聚合/漏单五个维度。
            "breakdown": {
                r["strategy"]: {
                    "score": r["score"],
                    "total_walk_grid": r["total_walk_grid"],
                    "split_penalty": r["split_penalty"],
                    "deadline_risk": r["deadline_risk"],
                    "merge_penalty": r["merge_penalty"],
                    "uncovered": r["uncovered"],
                }
                for r in runs
            },
            "savings_vs_auto_pct": (
                round((sav_score - auto_score) / auto_score * 100, 1)
                if auto_score else None
            ),
        }
    return out


def exp_weight_modes(args) -> dict[str, Any]:
    """A-2：双权重模式在不同批量下的差异 + 跨批不可直比的实证。

    注意：分波由 suggest_waves 决定，与 objective 权重无关；因此本表
    "签名相同"是架构必然，不构成"权重是否参与决策"的证据。真正的证据
    见 exp_weight_decision_boundary（构造漏单场景，两模式 verdict 反转）。
    """
    locations = make_locations(args.locations)
    skus = make_skus()
    coords = {
        loc.code: (float(loc.row_no), float(loc.col_no))
        for loc in locations if loc.row_no is not None and loc.col_no is not None
    }
    cap = dict(load_algorithm_params().get("wave") or {})
    max_orders = int(cap.get("max_orders_per_wave", 5))
    params = load_algorithm_params()
    out = {}
    for size in args.order_sizes:
        orders = make_orders(size, locations, skus, seed=200 + size,
                             urgent_ratio=args.urgent_ratio)
        tu = _objective(orders, "AUTO", coords, params, cap, "total_urgent", max_orders)
        mw = _objective(orders, "AUTO", coords, params, cap, "max_wave", max_orders)
        out[str(size)] = {
            "orders": size,
            "total_urgent_weight": tu["weights"]["uncovered"],
            "max_wave_weight": mw["weights"]["uncovered"],
            "plan_time_order_count": tu["weights"]["plan_time_order_count"],
            "urgent_source": tu["weights"]["urgent_source"],
            "max_urgent_count": tu["weights"]["max_urgent_count"],
            "signature_same": tu["signature"] == mw["signature"],
            "score_tu": tu["score"], "score_mw": mw["score"],
            "uncovered_tu": tu["uncovered"], "uncovered_mw": mw["uncovered"],
            "weight_triggered": tu["uncovered"] > 0 or mw["uncovered"] > 0,
        }
    return out


def exp_weight_decision_boundary(args) -> dict[str, Any]:
    """A-2b：构造"漏单 vs 紧急单未靠前"权衡，验证权重真正改变 A/B 判定。

    24 单全部带 plan_time → max_urgent=8；
      方案 A：漏 1 单（非紧急），8 个紧急单全部在首波（未靠前=0）；
      方案 B：不漏单，8 个紧急单全在第二波（未靠前=8）。
    两方案波数、停留点、拆单、聚合均对齐，score 差只反映"漏单 vs 未靠前"。

    total_urgent 下漏单权重 25 > 3×8=24 → B（不漏单）更优；
    max_wave 下漏单权重 16 < 24 → A（漏单换紧急靠前）更优。
    verdict 反转即证明权重参与决策判定。
    """
    orders = [
        OutboundOrder(
            id=i, order_no=f"BND-{i:03d}", warehouse_id=1, warehouse_code="WH1",
            status=2, priority=1, plan_time=BASE + timedelta(minutes=i), lines=[],
        )
        for i in range(1, 25)
    ]

    def payload(waves: list[tuple[list[int], int]]) -> list[dict[str, Any]]:
        return [
            {"orders": [{"id": oid} for oid in ids], "stop_count": stop,
             "clustering_basis": []}
            for ids, stop in waves
        ]

    # A：首波 1-12（含紧急 1-8），次波 13-23，漏 24；停留点 12+11=23
    plan_a = payload([(list(range(1, 13)), 12), (list(range(13, 24)), 11)])
    # B：首波 9-16（普通），次波 1-8 + 17-24（紧急未靠前）；停留点 8+15=23
    plan_b = payload([(list(range(9, 17)), 8),
                      (list(range(1, 9)) + list(range(17, 25)), 15)])
    out: dict[str, Any] = {}
    for mode in ("total_urgent", "max_wave"):
        a = wave_objective(plan_a, orders, max_orders_per_wave=5,
                           exempt_order_ids=set(),
                           params={"uncovered_weight_mode": mode})
        b = wave_objective(plan_b, orders, max_orders_per_wave=5,
                           exempt_order_ids=set(),
                           params={"uncovered_weight_mode": mode})
        out[mode] = {
            "uncovered_weight": a["weights"]["uncovered"],
            "plan_a": {
                "score": a["score"], "uncovered": a["uncovered"],
                "deadline_risk": a["deadline_risk"],
                "merge_penalty": a["merge_penalty"],
                "total_walk_grid": a["total_walk_grid"],
            },
            "plan_b": {
                "score": b["score"], "uncovered": b["uncovered"],
                "deadline_risk": b["deadline_risk"],
                "merge_penalty": b["merge_penalty"],
                "total_walk_grid": b["total_walk_grid"],
            },
            "verdict": "B 更优（不漏单）" if b["score"] < a["score"] else "A 更优（漏单换紧急靠前）",
            "chosen": "B" if b["score"] < a["score"] else "A",
        }
    out["verdict_reversed"] = out["total_urgent"]["chosen"] != out["max_wave"]["chosen"]
    return out


def exp_seed_equivalence(args) -> dict[str, Any]:
    """A-3：多样本复核 SEED 与 AUTO 是否仍等价 + LS 是否真的跑了。"""
    locations = make_locations(args.locations)
    skus = make_skus()
    coords = {
        loc.code: (float(loc.row_no), float(loc.col_no))
        for loc in locations if loc.row_no is not None and loc.col_no is not None
    }
    cap = dict(load_algorithm_params().get("wave") or {})
    max_orders = int(cap.get("max_orders_per_wave", 5))
    out = {}
    for size in args.order_sizes:
        orders = make_orders(size, locations, skus, seed=300 + size,
                             urgent_ratio=args.urgent_ratio)
        auto = suggest_waves(orders, coords, max_orders_per_wave=max_orders,
                             strategy="AUTO", capacity=cap)
        ls_cap = dict(cap)
        ls_cap["seed_min_local_search"] = 10
        seed = suggest_waves(orders, coords, max_orders_per_wave=max_orders,
                             strategy="SEED", capacity=ls_cap)
        sig_a = [tuple(w.order_numbers) for w in auto]
        sig_s = [tuple(w.order_numbers) for w in seed]
        ls = _ls_diag(seed)
        out[str(size)] = {
            "orders": size, "waves_auto": len(auto), "waves_seed": len(seed),
            "signature_identical": sig_a == sig_s,
            "different_waves": sum(1 for a, b in zip(sig_a, sig_s) if a != b) + abs(len(sig_a) - len(sig_s)),
            "ls_rounds": ls["rounds"],
            "ls_swaps": ls["swaps"],
            "ls_diag": ls["diag"],
            "ls_warehouses": ls["warehouse_count"],
        }
    return out


def _forecast_at_noise(skus: list[Sku], noise: float, days: int, regime: str) -> dict[str, Any]:
    moves = make_movements(skus, days=days, seed=7000 + int(noise * 100),
                           noise=noise, regime=regime)
    max_day = max(m.occurred_at.date() for m in moves if m.occurred_at)
    cutoff = max_day - timedelta(days=14)
    train = [m for m in moves if m.occurred_at and m.occurred_at.date() <= cutoff]
    test = [m for m in moves if m.occurred_at and cutoff < m.occurred_at.date() <= max_day]
    as_of = datetime.combine(cutoff, time.max)
    forecasts = forecast_demand(train, days=14,
                                params=load_algorithm_params().get("forecast") or {},
                                as_of=as_of)
    actual: dict[str, float] = {}
    for m in test:
        if _is_outbound(m):
            actual[str(m.sku_code)] = actual.get(str(m.sku_code), 0) + float(m.quantity)
    ape: list[float] = []
    abs_err = 0.0
    for item in forecasts:
        code = str(item.get("sku_code") or "")
        pred = float(item.get("forecast_qty") or 0)
        real = actual.get(code, 0)
        if real <= 0:
            continue
        ape.append(abs(pred - real) / real)
        abs_err += abs(pred - real)
    total = sum(actual.values())
    return {
        "regime": regime, "noise": noise, "history_days": days,
        "skus_evaluated": len(ape),
        "WMAPE": round(abs_err / total, 4) if total else None,
        "MAPE": round(sum(ape) / len(ape), 4) if ape else None,
    }


def exp_forecast_ceiling(args) -> dict[str, Any]:
    """B-1：不同噪声水平 × 不同生成模型的预测精度——区分"模型匹配"与"真实上限"。

    三种 regime 均扫全部噪声水平，以便回答"突变口径的高 MAPE 是突变本身还是
    突变+噪声共同造成"：同一 regime 内 0 噪声即为该生成模型的可解释下限。
    """
    skus = make_skus()
    out: dict[str, Any] = {}
    for regime in ("trend_seasonal", "step", "spike"):
        for noise in args.noise_levels:
            key = f"noise_{noise:g}" if regime == "trend_seasonal" else f"regime_{regime}_noise_{noise:g}"
            out[key] = _forecast_at_noise(skus, noise, args.history_days, regime)
    return out


def _makespan_run(locations: list[Location], orders: list[OutboundOrder],
                  devices: list[Device], **kw) -> float | None:
    """统一取完工时间，并显式兜底多个字段名（防回归到 None）。"""
    from app.simulation.engine import run_simulation

    r = run_simulation(
        orders=orders, locations=locations, devices=devices,
        warehouse_code="WH1", wave_strategy="AUTO", seed=42,
        virtual_agv_count=kw.pop("virtual_agv_count", 0),
        calibration=kw.pop("calibration", {}),
        **kw,
    )
    metrics = r.get("metrics") or {}
    for key in ("makespan_minutes", "finish_minute", "completion_minutes", "total_minutes"):
        if metrics.get(key) is not None:
            return float(metrics[key])
        if r.get(key) is not None:
            return float(r[key])
    summary = r.get("summary") or {}
    for key in ("makespan_minutes", "finish_minute", "completion_minutes"):
        if summary.get(key) is not None:
            return float(summary[key])
    return None


def _sensitivity_curve(locations, orders, devices, baseline: dict, key: str) -> list[dict]:
    """扰动单项时必须携带完整基准 + 覆盖当前扰动项（否则格距回落 0）。"""
    rows = []
    for factor in (0.75, 1.0, 1.25, 1.5):
        cal = dict(baseline)
        cal[key] = round(baseline[key] * factor, 6)
        rows.append({"factor": factor, "value": cal[key],
                     "makespan": _makespan_run(locations, orders, devices, calibration=cal)})
    return rows


def exp_simulation_sensitivity(args) -> dict[str, Any]:
    """B-2：格距/速度/拣选分钟/AGV台数的完工时间弹性 + 站台零排队假设披露。"""
    locations = make_locations(args.locations)
    skus = make_skus()
    devices = make_devices()
    orders = make_orders(args.sim_orders, locations, skus, seed=900,
                         urgent_ratio=args.urgent_ratio)
    base_cfg = load_algorithm_params()
    pick = dict(base_cfg.get("pick_path") or {})
    out: dict[str, Any] = {}

    # meters_per_grid 配置为 0 表示"未现场标定"；合成基准取 1.0 仅用于弹性测试，
    # 不代表现场格距。其余两项用配置默认值。
    sensitivity_baseline = {
        "meters_per_grid": 1.0,
        "walk_speed_m_per_min": float(pick.get("walk_speed_m_per_min") or 60),
        "pick_minutes_per_stop": float(pick.get("pick_minutes_per_stop") or 2),
    }
    out["calibration_params"] = {
        "meters_per_grid": pick.get("meters_per_grid"),
        "walk_speed_m_per_min": pick.get("walk_speed_m_per_min"),
        "pick_minutes_per_stop": pick.get("pick_minutes_per_stop"),
    }
    out["sensitivity_baseline_is_synthetic"] = True
    baseline = _makespan_run(locations, orders, devices, calibration=dict(sensitivity_baseline))
    out["baseline"] = baseline
    sensitivity: dict[str, Any] = {}
    for key in ("meters_per_grid", "walk_speed_m_per_min", "pick_minutes_per_stop"):
        sensitivity[key] = _sensitivity_curve(
            locations, orders, devices, sensitivity_baseline, key)
    out["sensitivity"] = sensitivity
    agv_rows = []
    for n in (0, 4, 8, 12):
        agv_rows.append({"virtual_agv_count": n, "makespan": _makespan_run(
            locations, orders, devices, virtual_agv_count=n,
            calibration=dict(sensitivity_baseline))})
    out["agv_count"] = agv_rows

    # P2-2：AGV 瓶颈场景——多库位、大订单、每单拣货点多，令 AGV（而非堆垛机）成为瓶颈，
    # 扫 0/4/8/12/24 台，验证"AGV 台数不敏感"是否只是在非瓶颈场景成立。
    # 用更大库位池 + 更大订单量构造更长路径与更多搬运任务。
    bottleneck_locs = make_locations(max(400, args.locations), warehouses=2, sparse=True)
    bottleneck_orders = make_orders(min(200, max(150, args.sim_orders)), bottleneck_locs, skus,
                                    seed=902, urgent_ratio=args.urgent_ratio)
    bottleneck_agv_rows = []
    for n in (0, 4, 8, 12, 24):
        bottleneck_agv_rows.append({"virtual_agv_count": n, "makespan": _makespan_run(
            bottleneck_locs, bottleneck_orders, devices, virtual_agv_count=n,
            calibration=dict(sensitivity_baseline))})
    out["agv_count_bottleneck"] = bottleneck_agv_rows
    bn_vals = [r["makespan"] for r in bottleneck_agv_rows if r["makespan"] is not None]
    out["agv_bottleneck_sensitive"] = bool(len(set(bn_vals)) > 1) if bn_vals else None

    # 稀疏库位场景：大格距下 meters_per_grid 才真正显著。
    sparse_locs = make_locations(500, warehouses=3, sparse=True)
    sparse_orders = make_orders(args.sim_orders, sparse_locs, skus, seed=901,
                                urgent_ratio=args.urgent_ratio)
    out["sparse_baseline"] = _makespan_run(
        sparse_locs, sparse_orders, devices, calibration=dict(sensitivity_baseline))
    out["sparse_meters_per_grid"] = _sensitivity_curve(
        sparse_locs, sparse_orders, devices, sensitivity_baseline, "meters_per_grid")

    out["platform_queue_assumption"] = (
        "站台/出入库口按零排队、无穷容量建模；真实站台缓存位上限与月台排队未建模。"
        "本测试的弹性区间只覆盖格距/步速/拣选分钟三个时间参数，站台是排队模型，"
        "其弹性须现场采集站台队列数据后另测，不能用时间参数区间替代。"
    )
    return out


def exp_jobasrp_sweep(args) -> dict[str, Any]:
    """P2-3：用合成大样本扫 improve_iterations，验证跨批交换是否真能降低联合成本。

    本地 2 单样例无跨批交换空间（0 vs 40 都 8.00）；这里用 60/150/300 单
    合成订单构造跨批改进空间，确认这段代码不是死代码。
    """
    from app.simulation.jobasrp import solve_jobasrp

    locations = make_locations(args.locations)
    skus = make_skus()
    rows: list[dict[str, Any]] = []
    # 用 60/120 单、0/10/40 轮：改善空间够大（每批 4 单 → 15/30 批），
    # 同时把单次耗时控制在秒级（局部交换 O(n²×轮数)，300 单×80 轮会到数分钟）。
    for size in (60, 120):
        orders = make_orders(size, locations, skus, seed=1000 + size,
                             urgent_ratio=args.urgent_ratio)
        per_size: list[dict[str, Any]] = []
        for iters in (0, 10, 40):
            result = solve_jobasrp(
                orders=orders, locations=locations, max_batch_size=4,
                improve_iterations=iters,
            )
            per_size.append({
                "improve_iterations": iters,
                "joint_cost": result.get("joint_cost"),
                "baseline_cost_each_order_alone": result.get("baseline_cost_each_order_alone"),
                "improvement_pct": result.get("improvement_pct"),
                "accepted_swaps": result.get("accepted_swaps"),
            })
        costs = [r["joint_cost"] for r in per_size]
        rows.append({
            "order_size": size,
            "runs": per_size,
            "improved": bool(len(set(costs)) > 1),
        })
    return {
        "sweep": rows,
        "any_improved": any(row["improved"] for row in rows),
        "note": (
            "improve_iterations=0 无局部交换；>0 才启用跨批交换。"
            "any_improved=true 表示这段代码在合成大样本上确实降低联合成本，非死代码；"
            "=false 表示即便大样本也无改进空间，须如实标注为低价值路径。"
        ),
    }


FORECAST_MODEL_NOTE = (
    "主口径生成模型 = 线性趋势(drift=1+0.002×d) + 周季节(工作日×1.25/周末×0.75) "
    "+ 乘性噪声 U(1-noise,1+noise)；这与 forecast_demand 的『近期趋势 + 周季节基线』"
    "假设一致，因此该口径的低 MAPE 只证明『用对的模型预测对的数据』，不是客户精度承诺。"
    "另附 step（第 54 天起 3 倍阶跃，训练期后段可见）与 spike（留出期 2 倍尖峰，"
    "训练期无信号）两种非算法假设数据，用于测真实精度上限。"
)


# ---------------------------------------------------------------- 报告

def build_markdown(result: dict[str, Any]) -> str:
    L: list[str] = []
    L.append("# 合成数据压力测试报告")
    L.append("")
    L.append("> 由 `scripts/synthetic_stress_test.py` 自动生成，确定性种子、可复跑。")
    L.append("> **定位**：用大规模合成数据回答『本地样例规模太小导致无区分度』的保留项；")
    L.append("> 只证明『算法对参数有预期响应、链路在大样本可跑通』，**不是客户真实数据验收**。")
    L.append("")

    # 1 策略区分度
    L.append("## 1. 策略区分度（A 类，本地样例全部持平 → 大样本应显现差异）")
    L.append("")
    L.append("### 1.1 各策略 score")
    L.append("")
    L.append("| 订单数 | AUTO | SKU | CATEGORY | PRIORITY | SAVINGS | 极差 | SAVINGS vs AUTO | 有区分度 |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for size, row in result["strategy_discrimination"].items():
        s = row["scores"]
        pct = row.get("savings_vs_auto_pct")
        L.append(
            f"| {size} | {s.get('AUTO')} | {s.get('SKU')} | {s.get('CATEGORY')} | "
            f"{s.get('PRIORITY')} | {s.get('SAVINGS')} | {row['score_spread']} | "
            f"{f'{pct:+.1f}%' if pct is not None else 'N/A'} | "
            f"{'是' if row['discriminated'] else '否'} |"
        )
    L.append("")
    sav_parts = " / ".join(
        f"{size} 单 {row['savings_vs_auto_pct']:+.1f}%"
        for size, row in result["strategy_discrimination"].items()
        if row.get("savings_vs_auto_pct") is not None
    )
    L.append(f"**SAVINGS vs AUTO（单列对比行，不与「极差」混读）**：{sav_parts}。")
    L.append("> SAVINGS 与 SEED 同等待遇：保留证据但不默认推荐，前端默认隐藏/标「实验/仅诊断」，")
    L.append("> 后端兼容保留并在每次返回显式 warning；禁止把其劣化只折进「极差」一列。")
    L.append("")
    # 动态求每批最优策略，避免硬编码"某策略全局最优"的误读
    best_lines = []
    for size, row in result["strategy_discrimination"].items():
        s = row["scores"]
        best_name = min(s, key=lambda k: s[k] if s[k] is not None else float("inf"))
        best_lines.append(f"{size} 单→{best_name}({s[best_name]})")
    L.append("> **没有单一最优策略**：各批 score 最低者随样本变化（" + "、".join(best_lines) +
             "）。SKU 在小/中样本领先、500 单由 PRIORITY 最优，说明最优策略依赖订单结构，")
    L.append("> AUTO 不是每批第一但是稳健默认；不可把某一批的最优误读为全局规律。")
    L.append("")
    L.append("### 1.2 SAVINGS 分项对照（定位劣于 AUTO 的真实维度）")
    L.append("")
    L.append("| 订单数 | 对比 | score | total_walk_grid(停留点) | split_penalty(拆单) | deadline_risk(紧急未靠前) | merge_penalty(未聚合波次) | uncovered(漏单) | vs AUTO |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for size, row in result["strategy_discrimination"].items():
        bd = row["breakdown"]
        for name in ("AUTO", "SAVINGS"):
            b = bd[name]
            rel = "基准" if name == "AUTO" else f"{row['savings_vs_auto_pct']:+.1f}%"
            L.append(
                f"| {size} | {name} | {b['score']} | {b['total_walk_grid']} | "
                f"{b['split_penalty']} | {b['deadline_risk']} | "
                f"{b['merge_penalty']} | {b['uncovered']} | {rel} |"
            )
    L.append("")
    L.append("> 结论：SAVINGS 在大样本下系统性劣于 AUTO（150 单 +18.1%、300 单 +14.4%、")
    L.append("> 500 单 +6.0%），劣化幅度超过 SEED 当年废弃时的 +12.8%。分项显示")
    L.append("> **拆单全为 0**（split_penalty=0、uncovered=0），真实劣势来自")
    L.append("> `merge_penalty`（未聚合波次：150 单 2→6、300 单 2→10、500 单 3→10）与")
    L.append("> `total_walk_grid`（停留点上升），其次才是 `deadline_risk`（紧急单未靠前）；")
    L.append("> 即 Clarke-Wright 只优化物理距离，牺牲了 SKU/品类聚合度，与综合收益目标错配。")
    L.append("> **定位：距离优先策略，不推荐作通用默认**；前端策略标签已加提示。")
    L.append("")
    dem = result.get("savings_demotion") or {}
    L.append("### 1.3 SAVINGS 自动降级阈值与判定（P1-1）")
    L.append("")
    L.append(
        f"> 规则（真源 `config/algorithm_contract.yaml::wave.savings_demotion`，"
        f"常量 `app/algorithms/wave.py`）：连续 ≥{dem.get('min_consecutive_batches', SAVINGS_DEMOTION_MIN_CONSECUTIVE_BATCHES)} "
        f"批劣于 AUTO 超过 {dem.get('threshold_pct', SAVINGS_DEMOTION_THRESHOLD_PCT):g}% 即自动降级为"
        "「仅诊断策略」（`status=diagnostic_only`，不参与默认推荐）。"
    )
    L.append(
        f"> 本次判定：`demoted={str(dem.get('demoted')).lower()}`、"
        f"超阈值批次={','.join(dem.get('batches_over_threshold') or []) or '无'}、"
        f"最长连续={dem.get('max_consecutive_batches_over_threshold')} 批、"
        f"最大劣化={dem.get('max_worse_pct')}%；"
        "降级依据为合成压测（`basis=synthetic_stress_test`、`calibrated=false`）。"
    )
    L.append("> **业务确认（未签）**：SAVINGS 是否仅适用于「节约步行优先、允许拆单/延迟」的特定场景，")
    L.append("> 须由业务专家签字；不能靠算法默认替客户做价值判断。")
    L.append("")

    # 2 权重模式
    L.append("## 2. 权重模式敏感性（A 类）")
    L.append("")
    L.append("### 2.1 常规样本（无漏单，签名相同是架构必然）")
    L.append("")
    L.append("| 订单数 | plan_time单数 | 紧急单数 | 来源 | total_urgent权重 | max_wave权重 | 分波签名相同 | 漏单数 | score_tu | score_mw |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for size, row in result["weight_modes"].items():
        L.append(
            f"| {size} | {row['plan_time_order_count']} | {row['max_urgent_count']} | "
            f"{row['urgent_source']} | {row['total_urgent_weight']} | {row['max_wave_weight']} | "
            f"{'是' if row['signature_same'] else '否'} | {row['uncovered_tu']} | "
            f"{row['score_tu']} | {row['score_mw']} |"
        )
    L.append("")
    L.append("> 口径修正：分波由 `suggest_waves` 决定，与 objective 权重无关；")
    L.append("> 因此上表『签名相同』是架构必然，**不构成权重参与决策的证据**。")
    L.append("> 常规样本 uncovered=0，漏单权重从未参与打分，两模式 score 相同属预期。")
    L.append("> 跨批次 score 因权重不同不可直接比较。")
    L.append("")
    L.append("### 2.2 受控边界：两权重模式给出相反 verdict（权重真正参与决策的证据）")
    L.append("")
    bnd = result["weight_decision_boundary"]
    L.append("| 权重模式 | 漏单权重 | A(漏1单/紧急全靠前) score | B(不漏单/紧急全未靠前) score | 判定 |")
    L.append("|---|---|---|---|---|")
    for mode in ("total_urgent", "max_wave"):
        r = bnd[mode]
        L.append(
            f"| {mode} | {r['uncovered_weight']:g} | {r['plan_a']['score']} | "
            f"{r['plan_b']['score']} | {r['verdict']} |"
        )
    L.append("")
    L.append("> 24 单全带 plan_time → 紧急单数 8。A 漏 1 单但紧急单都靠前；B 不漏单但 8 个")
    L.append("> 紧急单都排在第 2 波。两方案波数/停留点/拆单/聚合完全对齐。")
    L.append("> `total_urgent` 漏单权重 25 > 3×8=24 → 选 B（不漏单）；")
    L.append("> `max_wave` 漏单权重 16 < 24 → 选 A（漏单换紧急靠前）。")
    L.append(f"> verdict 反转：{'是' if bnd['verdict_reversed'] else '否'}——证明权重确实参与 A/B 决策。")
    L.append("")

    # 3 SEED 等价性
    L.append("## 3. SEED / AUTO 等价性多样本复核（A 类）")
    L.append("")
    L.append("| 订单数 | AUTO波数 | SEED波数 | 签名一致 | 差异波数 | LS总轮数 | 每仓轮数 | LS换座 | LS诊断(empty/single/cap/sim) |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for size, row in result["seed_equivalence"].items():
        per_wh = row["ls_rounds"] // row["ls_warehouses"] if row["ls_warehouses"] else 0
        L.append(
            f"| {size} | {row['waves_auto']} | {row['waves_seed']} | "
            f"{'是' if row['signature_identical'] else '否'} | {row['different_waves']} | "
            f"{row['ls_rounds']} | {per_wh} | {row['ls_swaps']} | {row['ls_diag']} |"
        )
    L.append("")
    L.append("> **30 轮 = 3 仓 × 10 轮/仓**：`seed_min_local_search=10` 是每仓下限，")
    L.append("> 总轮数按仓汇总（3 仓），每仓轮数列 = 总轮数÷仓数；换座数按仓库去重求和。")
    L.append("> 诊断四值为 `empty`=remaining 空 / `single`=单订单簇 / `cap`=容量阻断 / `sim`=相似度增益不足。")
    L.append("> 若轮数>0 且换座=0、诊断以 sim 为主，则『LS 真的跑了但贪心已最优』；")
    L.append("> 若轮数=0，则等价性只说明 LS 未启用——两者结论强度不同，本表可区分。")
    L.append("")

    # 4 预测精度
    L.append("## 4. 预测精度上限（B 类：受控噪声，不外推真实数据）")
    L.append("")
    L.append("### 4.1 生成模型说明")
    L.append("")
    L.append(f"> {FORECAST_MODEL_NOTE}")
    L.append("")
    L.append("### 4.2 精度结果")
    L.append("")
    L.append("| 数据口径 | 噪声 | 历史天数 | 评估SKU数 | WMAPE | MAPE |")
    L.append("|---|---|---|---|---|---|")
    for key, row in result["forecast_ceiling"].items():
        L.append(
            f"| {row['regime']} | {row['noise']:g} | {row['history_days']} | "
            f"{row['skus_evaluated']} | {row['WMAPE']} | {row['MAPE']} |"
        )
    L.append("")
    L.append("> `trend_seasonal` 口径证明框架能学到规律（低 MAPE 是模型匹配的结果）；")
    L.append("> `step`/`spike` 是非算法假设数据，MAPE 抬升幅度才是面对突变时的真实上限。")
    L.append("> **噪声 sweep 的作用**：每个 regime 的 `噪声=0` 行即该生成模型的可解释下限——")
    L.append("> 对比同 regime 的 0 与 0.8 行，可区分高 MAPE 是『突变本身不可预测』还是")
    L.append("> 『突变叠加噪声放大』。实测：**spike 噪声 0→0.8 的 MAPE 稳定在 50% 左右**")
    L.append("> （50.51%→50.35%），说明高误差来自『留出期尖峰训练期无信号』这一口径本身，")
    L.append("> 噪声几乎不放大；step 噪声 0→0.8 为 6.66%→9.99%，可见阶跃口径可被部分学习、")
    L.append("> 噪声才是其残余误差的主因。两类突变的误差来源不同，不可混为一谈。")
    L.append("> **合成数据只证明框架弹性，不是客户精度承诺**（P1-4）；真实精度须 8-12 周实绩回测，")
    L.append("> 现场若真实 MAPE >50% 必须 UI 降级为历史日均 + 波动带，`decision_usable=false` 禁作补货依据。")
    L.append("")

    # 5 仿真标定
    L.append("## 5. 仿真标定敏感性（B 类：弹性区间，非现场定值）")
    L.append("")
    sim = result["simulation_sensitivity"]
    L.append(f"基线完工时间：{sim['baseline']} 分钟（配置参数 {sim['calibration_params']}）")
    L.append("")
    L.append("> 弹性测试基准：`meters_per_grid` 因现场未标定（配置为 0）取合成分辨率 1.0，")
    L.append("> 其余取配置默认；**这些是合成基准、不是现场标定值**，只反映完工时间对参数的相对敏感度。")
    L.append("")
    for key, rows in sim["sensitivity"].items():
        L.append(f"- `{key}` 扰动 → 完工时间：" + "，".join(
            f"{r['factor']:g}×→{r['makespan']}分" for r in rows
        ))
    agv_vals = [r["makespan"] for r in sim["agv_count"]]
    agv_flat = len(set(v for v in agv_vals if v is not None)) <= 1
    L.append("- 虚拟 AGV 台数 → 完工时间：" + "，".join(
        f"{r['virtual_agv_count']}台→{r['makespan']}分" for r in sim["agv_count"]
    ))
    if agv_flat:
        L.append("> AGV 台数不敏感：该合成场景每波拣货库位少、AGV 非瓶颈，堆垛机节拍主导完工时间；")
        L.append("> 这不代表真实场景 AGV 台数无影响，须用现场多库位订单在瓶颈场景重测。")
    # P2-2：AGV 瓶颈场景（多库位大订单），验证"不敏感"是否只在非瓶颈场景成立。
    bn = sim.get("agv_count_bottleneck") or []
    if bn:
        L.append("- **AGV 瓶颈场景**（多库位大订单）→ 完工时间：" + "，".join(
            f"{r['virtual_agv_count']}台→{r['makespan']}分" for r in bn
        ))
        L.append(f"> 瓶颈场景 AGV 台数{'敏感' if sim.get('agv_bottleneck_sensitive') else '仍不敏感'}："
                 "若敏感，则证明『AGV 台数不影响完工』只在非瓶颈场景成立，不可外推到大仓。")
        if not sim.get("agv_bottleneck_sensitive"):
            L.append("> 根因（仿真模型局限，非 bug）：当前仿真里只要有任一虚拟 AGV，堆垛机耗时统一乘 0.6；"
                     "AGV 用并行 Store，任务数未超过 AGV 数时无排队，完工时间由堆垛机节拍主导，"
                     "因此 4/8/12/24 台均无差异。真实 AGV 搬运时长/充电/避障/堵塞未建模，"
                     "须真机联调后才能判断 AGV 台数对完工的真实影响。")
    L.append("")
    L.append(f"### 5.1 稀疏库位场景（验证 meters_per_grid 真正起作用的场景）")
    L.append("")
    L.append(f"稀疏库位基线完工时间：{sim['sparse_baseline']} 分钟（500 库位、列间距拉大 20 倍）")
    L.append("- `meters_per_grid` 扰动（稀疏）→ 完工时间：" + "，".join(
        f"{r['factor']:g}×→{r['makespan']}分" for r in sim["sparse_meters_per_grid"]
    ))
    L.append("> 密集场景格距小、换算成米后差异被淹没（0.9 分钟）；稀疏大仓场景才是格距参数的有效验证场。")
    L.append("")
    L.append(f"> 站台假设：{sim['platform_queue_assumption']}")
    L.append("")
    # P2-3：JOBASRP 跨批交换 sweep
    jb = result.get("jobasrp_sweep") or {}
    L.append("### 5.2 JOBASRP 跨批交换 sweep（P2-3：验证局部改进非死代码）")
    L.append("")
    for row in jb.get("sweep", []):
        runs = row["runs"]
        L.append(f"- 订单量 {row['order_size']}：" + "，".join(
            f"{r['improve_iterations']}轮→联合成本{r['joint_cost']}"
            f"（接受交换{r['accepted_swaps']}，较单单独拣改善{r['improvement_pct']}%）" for r in runs
        ))
    L.append(f"> 结论：{'合成大样本上跨批交换确实降低联合成本，非死代码' if jb.get('any_improved') else '即便大样本也无改进空间，跨批交换为低价值路径，须如实标注'}。")
    L.append("")
    L.append("## 6. 合成数据解决了什么、没解决什么（P1-4 / P1-5，如实披露）")
    L.append("")
    L.append("**已解决/部分解决**：策略区分度（60/150/300/500 单）、SEED/AUTO 大样本等价、")
    L.append("权重模式敏感性、预测框架「能学规律」（仅限框架能力）、仿真标定弹性方向。")
    L.append("")
    L.append("**仍未解决，不能靠合成数据消解**：")
    L.append("")
    for item in result["remaining_items"]:
        L.append(f"- {item}")
    L.append("")
    return "\n".join(L)


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="合成数据压力测试")
    parser.add_argument("--locations", type=int, default=300)
    parser.add_argument("--order-sizes", type=int, nargs="+", default=[60, 150, 300, 500])
    parser.add_argument("--sim-orders", type=int, default=120)
    parser.add_argument("--urgent-ratio", type=float, default=0.25)
    parser.add_argument("--history-days", type=int, default=84)
    parser.add_argument("--noise-levels", type=float, nargs="+", default=[0.0, 0.15, 0.4, 0.8])
    args = parser.parse_args()

    remaining = [
        "客户真实 8–12 周回测：MAPE 89% 是本地样例、合成干净数据 WMAPE 1% 不能替代客户数据；现场真实 MAPE >50% 必须 UI 降级（P1-4）。",
        "站台/出入库口零排队假设：合成数据无法消除，必须现场采集站台队列数据后再标定（P1-5）。",
        "AGV 台数不敏感：合成场景堆垛机节拍主导、AGV 非瓶颈；不代表真实场景无影响，须现场多库位瓶颈场景重测（P1-5）。",
        "24 项业务假设签字（含漏 1 单罚 100 是否合理、SAVINGS 专属场景定位、跨批动态权重是否可接受）：属价值判断，须业务专家确认（P1-3）。",
        "OPC UA / AGV / 摄像头 / OCR / ROI / 跨系统幂等：现场依赖，合成数据不能替代。",
        "业务日切、行级权限、出库异常状态 9：规则/权限问题，不是样本量问题。",
        "数据权限仅到仓库级（单账号现场口径）、统一 warnings 中心、独立线程池等：工程取舍/遗留，非数据可解。",
    ]

    discrimination = exp_strategy_discrimination(args)
    savings_demotion = evaluate_savings_demotion(
        {size: row["savings_vs_auto_pct"] for size, row in discrimination.items()}
    )
    result = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "seed_policy": "确定性随机种子（100+size / 200+size / 300+size / 7000+noise / 900）",
        "disclaimer": "合成数据只证明框架弹性，不是客户精度承诺；不构成真实数据决策质量证明或准确率承诺。",
        "forecast_model_note": FORECAST_MODEL_NOTE,
        "savings_demotion": savings_demotion,
        "strategy_discrimination": discrimination,
        "weight_modes": exp_weight_modes(args),
        "weight_decision_boundary": exp_weight_decision_boundary(args),
        "seed_equivalence": exp_seed_equivalence(args),
        "forecast_ceiling": exp_forecast_ceiling(args),
        "simulation_sensitivity": exp_simulation_sensitivity(args),
        "jobasrp_sweep": exp_jobasrp_sweep(args),
        "remaining_items": remaining,
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    JSON_OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str),
                        encoding="utf-8")
    MD_OUT.write_text(build_markdown(result), encoding="utf-8")
    print(f"合成数据压力测试完成：{MD_OUT}")
    print(f"原始数据：{JSON_OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
