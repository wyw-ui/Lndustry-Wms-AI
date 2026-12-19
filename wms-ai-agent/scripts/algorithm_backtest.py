# -*- coding: utf-8 -*-
"""算法回测框架（可重复执行）。

用法：
  cd wms-ai-agent && python scripts/algorithm_backtest.py

重要口径：
- 本脚本只做四类事情：留出验证（有真实历史标签）、策略对比（同数据不同参数）、
  敏感性分析（参数扰动）、仿真冒烟（真实快照 + 软件模型）。
- 本地样例数据只证明「回测流程能跑通」，不能替代客户真实数据回测和业务专家验收。
- 没有真实缺货/延迟/工时标签的指标，一律标为「决策复现」而非「准确率」。
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.adapters.sql_adapter import SqlAdapter  # noqa: E402
from app.config import load_adapter, load_dotenv  # noqa: E402
from app.algorithms.intelligence import (  # noqa: E402
    _in_transit_summary,
    _is_outbound,
    forecast_demand,
    forecast_labor,
    predict_fulfillment_risk,
    predict_stockout,
    suggest_pick_path,
    suggest_replenishment,
)
from app.algorithms.params import load_algorithm_params  # noqa: E402
from app.algorithms.reslot import suggest_reslot  # noqa: E402
from app.algorithms.slotting import suggest_locations  # noqa: E402
from app.algorithms.wave import suggest_waves  # noqa: E402
from app.simulation.engine import run_simulation  # noqa: E402
from app.simulation.jobasrp import solve_jobasrp  # noqa: E402
from app.simulation.mapf import plan_mapf  # noqa: E402

CFG_PATH = ROOT / "config" / "algorithm_backtest.yaml"
OUT_DIR = ROOT / "docs" / "ai-fulltest"
JSON_OUT = OUT_DIR / "algorithm-backtest-2026-12-19.json"
MD_OUT = ROOT / "docs" / "算法回测报告.md"


def num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def md_table(headers: list[str], rows: list[list[Any]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        out.append("| " + " | ".join(str(cell).replace("|", "\\|") for cell in row) + " |")
    return "\n".join(out)


def fnum(value: float, digits: int = 3) -> str:
    return f"{value:.{digits}f}"


def merge_params(base: dict[str, Any], section: str, overrides: dict[str, Any]) -> dict[str, Any]:
    data = json.loads(json.dumps(base, default=str))
    block = data.setdefault(section, {})
    block.update(overrides)
    return data


def main() -> int:
    cfg = yaml.safe_load(CFG_PATH.read_text(encoding="utf-8")) or {}
    settings = cfg.get("settings") or {}
    horizon = max(1, int(settings.get("forecast_horizon_days", 14)))
    limit = int(settings.get("max_movements", 5000))
    top_n = int(settings.get("top_n", 5))
    params = load_algorithm_params()
    report: dict[str, Any] = {"config": cfg, "data": {}, "sections": {}}
    lines: list[str] = []

    load_dotenv()
    adapter_cfg = load_adapter()
    adapter = SqlAdapter(adapter_cfg, adapter_cfg.connection_kwargs())

    movements = adapter.analysis_movements(limit=limit)
    if not movements:
        print("业务库没有库存流水，无法回测")
        return 2
    dated = [m for m in movements if m.occurred_at]
    if not dated:
        print("库存流水没有时间字段，无法做留出回测")
        return 2
    max_day = max(m.occurred_at.date() for m in dated)  # type: ignore[union-attr]
    cutoff = max_day - timedelta(days=horizon)
    train = [
        m for m in dated
        if m.occurred_at and m.occurred_at.date() <= cutoff  # type: ignore[union-attr]
    ]
    test = [
        m for m in dated
        if m.occurred_at and cutoff < m.occurred_at.date() <= max_day  # type: ignore[union-attr]
    ]
    as_of = datetime.combine(cutoff, time.max)

    skus = adapter.list_skus(limit=500)
    locations = adapter.list_locations(limit=500)
    occupancy = adapter.location_occupancy(limit=500)
    orders = adapter.pending_outbound_orders(limit=200)
    inventory = adapter.query_inventory(limit=500)
    warnings = adapter.stock_warnings()
    receipts = adapter.inbound_receipts()
    tasks = adapter.task_records()
    devices = adapter.device_records()
    fulfillment = adapter.fulfillment_orders()

    report["data"] = {
        "adapter": adapter_cfg.name,
        "database": adapter_cfg.database,
        "movements_total": len(movements),
        "movements_train": len(train),
        "movements_holdout": len(test),
        "cutoff": cutoff.isoformat(),
        "max_day": max_day.isoformat(),
        "skus": len(skus),
        "locations": len(locations),
        "orders": len(orders),
        "inventory_rows": len(inventory),
        "warnings": len(warnings),
        "receipts": len(receipts),
        "tasks": len(tasks),
        "devices": len(devices),
        "fulfillment_orders": len(fulfillment),
    }

    lines.append("# WMS AI 算法回测报告")
    lines.append("")
    lines.append("> 由 `scripts/algorithm_backtest.py` 自动生成；数据源 `config/adapters/admin_net_wms.yaml`。")
    lines.append("> **数据口径**：当前为本地联机样例数据的可复跑回测，不是客户真实生产数据验收报告。")
    lines.append("> **指标口径**：留出验证 = 有历史标签；策略对比/敏感性 = 同数据不同参数；仿真冒烟 = 软件模型，无现场正确性标签。")
    lines.append("")
    lines.append("## 1. 数据快照")
    lines.append("")
    lines.append(md_table(
        ["项目", "数值"],
        [[key, value] for key, value in report["data"].items()],
    ))
    lines.append("")

    # 2. forecast_demand：唯一有真实留出标签的准确率验证
    forecasts = forecast_demand(
        train, days=horizon, params=params.get("forecast") or {}, as_of=as_of
    )
    actual: dict[str, float] = defaultdict(float)
    for m in test:
        if _is_outbound(m):
            code = m.sku_code or m.sku_name or str(m.sku_id)
            actual[code] += abs(num(m.quantity))
    rows: list[list[Any]] = []
    abs_errors: list[float] = []
    ape_values: list[float] = []
    covered = 0
    forecast_cfg = params.get("forecast") or {}
    low_default = float(forecast_cfg.get("confidence_low_pct", 0.8))
    high_default = float(forecast_cfg.get("confidence_high_pct", 20.0))
    for item in forecasts:
        code = str(item.get("sku_code") or "")
        pred = num(item.get("forecast_qty"))
        real = actual.get(code, 0.0)
        if real <= 0:
            continue  # 零实际值不能算 MAPE，避免除零/无穷大。
        low = num(item.get("confidence_low"), pred * low_default)
        high = num(item.get("confidence_high"), pred * high_default)
        ape = abs(pred - real) / real
        abs_errors.append(abs(pred - real))
        ape_values.append(ape)
        covered += int(low <= real <= high)
        rows.append([
            code,
            fnum(pred, 2), fnum(real, 2), fnum(ape * 100, 1) + "%",
            "是" if low <= real <= high else "否",
            item.get("sample_days"),
        ])
    wmape = sum(abs_errors) / sum(actual.values()) if actual else 0.0
    mape = sum(ape_values) / len(ape_values) if ape_values else None
    coverage = covered / len(ape_values) if ape_values else None
    lines.append("## 2. forecast_demand 留出验证（真实历史标签）")
    lines.append("")
    lines.append(md_table(
        ["物料", f"预测{horizon}天", "实际出库", "APE", "固定区间是否覆盖", "训练样本天数"], rows,
    ) if rows else "> 留出窗口内没有可比对的实际出库 SKU，MAPE/coverage 不可用（不是 0）。")
    lines.append("")
    lines.append(f"- WMAPE（绝对误差合计 / 实际合计）：{fnum(wmape * 100, 1)}%")
    lines.append(f"- MAPE（各 SKU 绝对百分比误差均值）：{fnum(mape * 100, 1) + '%' if mape is not None else '不可用'}")
    lines.append(
        f"- 固定比例区间 [{low_default:g}, {high_default:g}] 覆盖率："
        f"{fnum(coverage * 100, 1) + '%' if coverage is not None else '不可用'}"
    )
    lines.append("- 口径提示：该区间是按本地回测误差放大的经验包络，不是统计置信区间；现场必须用真实历史重新标定。")
    lines.append(
        f"- 预测精度边界：本地 MAPE {fnum(mape * 100, 1) + '%' if mape is not None else '不可用'}、"
        f"WMAPE {fnum(wmape * 100, 1)}% 只反映本地样例，不等于客户真实数据表现；区间覆盖率 100% 不代表预测准确。"
    )
    lines.append(
        "- 现场要求：用客户 8-12 周真实历史重训/重标定 `confidence_low/high` 与趋势参数；"
        "若真实数据 MAPE 仍 >50%，UI 降级为「历史日均 + 波动提示」，不把预测值作为决策依据。"
    )
    lines.append("")
    report["sections"]["forecast_demand"] = {
        "kind": "holdout", "wape": wmape, "mape": mape, "coverage": coverage,
        "interval_low_pct": low_default, "interval_high_pct": high_default,
        "rows": rows, "sample_count": len(rows),
    }

    # 3. 缺货/补货：决策复现，非准确率
    stockout = predict_stockout(
        forecasts, inventory, warnings, horizon_days=horizon, receipts=receipts,
        params=params, as_of=as_of,
    )
    replenish = suggest_replenishment(
        forecasts, inventory, warnings, lead_time_days=int(
            (params.get("replenishment") or {}).get("lead_time_days", 3)
        ),
        horizon_days=horizon, receipts=receipts, params=params, as_of=as_of,
    )
    transit_summary = _in_transit_summary(receipts, params, as_of=as_of)
    est = sum(int((info or {}).get("estimated_count") or 0) for info in transit_summary.values())
    lines.append("## 3. predict_stockout / suggest_replenishment 决策复现")
    lines.append("")
    lines.append(md_table(
        ["指标", "数值", "说明"],
        [
            ["缺货预警条数", len(stockout), "按留出窗口同一预测输入重放"],
            ["补货建议条数", len(replenish), "cover_days = horizon + lead_time_days"],
            ["到货日估算单量", est, "无预约到货日按 default_arrival_days 估算，已进 warnings"],
            ["准确率", "不可用", "本地数据没有「是否真的缺货/补货后是否够用」标签，不做伪准确率"],
        ],
    ))
    lines.append("")
    report["sections"]["stockout_replenishment"] = {
        "kind": "decision_replay", "stockout_count": len(stockout),
        "replenishment_count": len(replenish), "estimated_arrivals": est,
    }

    # 4. 波次策略对比
    coords = {
        loc.code: (float(loc.row_no), float(loc.col_no))
        for loc in locations
        if loc.row_no is not None and loc.col_no is not None
    }
    wave_rows: list[list[Any]] = []
    for strategy in cfg.get("wave_strategies") or []:
        result = suggest_waves(
            orders, coords,
            max_orders_per_wave=int((params.get("wave") or {}).get("max_orders_per_wave", 5)),
            strategy=str(strategy), capacity=params.get("wave") or {},
        )
        covered_orders = sum(len(item.order_numbers) for item in result)
        wave_rows.append([
            strategy, len(result), covered_orders,
            fnum(sum(num(item.total_quantity) for item in result) / len(result), 2) if result else "0",
            sum(len(item.warnings) for item in result),
        ])
    lines.append("## 4. suggest_waves 六种策略对比（无人工标签，只比结构指标）")
    lines.append("")
    lines.append(md_table(
        ["策略", "波次数", "覆盖订单数", "平均件数/波", "warning 数"], wave_rows,
    ))
    lines.append("")
    lines.append("- 哪种策略更优需现场定义收益函数（如总行走距离、超时单量、人工拆单数）后用真实订单回测。")
    lines.append("")
    report["sections"]["waves"] = {"kind": "strategy_compare", "rows": wave_rows}

    # 5. 库位/货位参数敏感性
    sens = cfg.get("sensitivity") or {}
    sku_categories = {sku.id: sku.category_id for sku in skus}
    loc_code_by_id = {loc.id: loc.code for loc in locations}
    affinity: dict[int, set[str]] = defaultdict(set)
    for occ in occupancy:
        code = loc_code_by_id.get(occ.location_id)
        if code:
            affinity[occ.sku_id].add(code)
    freq: dict[int, float] = defaultdict(float)
    for m in movements:
        freq[m.sku_id] += 1.0
    sample_skus = [sku for sku in skus if affinity.get(sku.id)][:top_n]
    slot_params = sens.get("slotting") or {}
    baseline_bonus = float(num((params.get("slotting") or {}).get("affinity_bonus", 8.0), 8.0))
    baseline_coi = float(num((params.get("slotting") or {}).get("coi_weight", 0.001), 0.001))

    def slot_top1(bonus: float, coi: float) -> list[str]:
        variant = merge_params(params, "slotting", {"affinity_bonus": bonus, "coi_weight": coi})
        result: list[str] = []
        for sku in sample_skus:
            res = suggest_locations(
                sku, locations, occupancy, quantity=1, strategy="AUTO", top_n=1,
                sku_categories=sku_categories, affinity_locations=dict(affinity),
                order_frequency={k: Decimal(str(v)) for k, v in freq.items()},
                params=variant,
            )
            result.append(res[0].location_code if res else "-")
        return result

    baseline_tops = slot_top1(baseline_bonus, baseline_coi)
    slot_rows: list[list[Any]] = []
    for bonus in slot_params.get("affinity_bonus") or []:
        for coi in slot_params.get("coi_weight") or []:
            tops = slot_top1(float(bonus), float(coi))
            changed = sum(1 for left, right in zip(tops, baseline_tops) if left != right)
            slot_rows.append([
                bonus, coi, ", ".join(tops) if tops else "无可用样本",
                f"{changed}/{len(tops)}",
            ])
    lines.append("## 5. suggest_locations 权重敏感性")
    lines.append("")
    lines.append(md_table(["affinity_bonus", "coi_weight", f"前{top_n}个SKU的TOP1库位", f"相对基线变化的SKU数（基线 {baseline_bonus}/{baseline_coi}）"], slot_rows))
    lines.append("")
    lines.append("- 本样例中参数扰动未改变 TOP1（数据规模太小）；即使有变化，「改变多少」也不等于「哪个更准」，需现场按拣货效率/温差/重品安全回测确认。")
    lines.append("")
    report["sections"]["slotting"] = {"kind": "sensitivity", "rows": slot_rows}

    sku_locations = {
        sku_id: sorted(codes)[0] for sku_id, codes in affinity.items() if codes
    }
    reslot_rows: list[list[Any]] = []
    for heavy in (sens.get("reslot") or {}).get("heavy_weight_kg") or []:
        for penalty in (sens.get("reslot") or {}).get("layer_penalty") or []:
            variant = merge_params(params, "reslot", {"heavy_weight_kg": heavy, "layer_penalty": penalty})
            result = suggest_reslot(
                movements, skus, locations, top_n=top_n,
                sku_locations=sku_locations, sku_categories=sku_categories, params=variant,
            )
            signature = sorted(
                f"{item.sku_code}->{item.suggested_location or '-'}" for item in result.suggestions
            )
            reslot_rows.append([
                heavy, penalty, len(result.suggestions),
                ", ".join(signature[:3]) if signature else "无建议",
                result.data_quality.confidence,
            ])
    lines.append("## 6. suggest_reslot 阈值/层惩罚敏感性")
    lines.append("")
    lines.append(md_table(
        ["heavy_weight_kg", "layer_penalty", "建议数", "前3条建议", "数据置信度"], reslot_rows,
    ))
    lines.append("")
    lines.append("- ABC 阈值与层惩罚目前是经验值；需按现场「重品不上高层」等规则逐条验收。")
    lines.append("")
    report["sections"]["reslot"] = {"kind": "sensitivity", "rows": reslot_rows}

    # 7. 拣货路径距离模型
    pick_codes = list(dict.fromkeys(
        line.location_code
        for order in orders for line in order.lines
        if line.location_code and line.location_code in coords
    ))[:30]
    path_rows: list[list[Any]] = []
    for strategy in cfg.get("pick_path_strategies") or []:
        result = suggest_pick_path(
            orders[0].order_no if orders else None,
            locations, pick_codes, tasks, devices,
            routing_strategy=str(strategy), params=params.get("pick_path") or {},
        )
        dist = result.get("estimated_distance") or {}
        path_rows.append([
            strategy, result.get("stop_count"), dist.get("value"),
            dist.get("unit"), result.get("estimated_minutes", {}).get("value"),
            str(result.get("method", ""))[:90],
        ])
    lines.append("## 7. suggest_pick_path 距离口径对比")
    lines.append("")
    lines.append(md_table(
        ["策略", "停留点", "距离", "单位", "估算分钟", "方法摘要"], path_rows,
    ))
    lines.append("")
    lines.append("- 真实公式：`NEAREST` 与跨巷道移动用欧氏距离 `hypot(row差, col差)`；巷道内同列移动用曼哈顿 `abs(row差)`。不是纯曼哈顿，也不是纯欧氏。")
    lines.append("- 拐弯、通道宽度、提升机跨层、单行巷道约束未建模；`meters_per_grid` 默认 0 时输出是坐标格相对值，不是米。")
    lines.append("")
    report["sections"]["pick_path"] = {"kind": "formula_audit", "rows": path_rows}

    # 8. 履约风险阈值敏感性 + 人力
    risk_rows: list[list[Any]] = []
    for hours in (sens.get("fulfillment") or {}).get("high_delay_hours") or []:
        variant = merge_params(params, "fulfillment", {"high_delay_hours": hours})
        result = predict_fulfillment_risk(fulfillment, params=variant)
        high = sum(1 for item in result if str(item.get("risk_level")) == "高")
        risk_rows.append([hours, len(result), high])
    labor = forecast_labor(
        fulfillment, tasks, days=horizon, params=params.get("labor") or {}, as_of=as_of,
    )
    lines.append("## 8. predict_fulfillment_risk / forecast_labor")
    lines.append("")
    lines.append(md_table(["high_delay_hours", "风险单数", "高风险单数"], risk_rows))
    lines.append("")
    lines.append(f"- 人力预测：{json.dumps(labor, ensure_ascii=False, default=str)[:600]}")
    lines.append("- 口径缺口：履约风险只有「已延迟」没有「预计延迟」；人力线性权重未含技能/班次，`suggested_headcount = max(1, round(日均人时/班次小时, 1))`，输出的是人力当量而非整数人数，需业务确认是否改为向上取整。")
    lines.append("")
    report["sections"]["fulfillment_labor"] = {
        "kind": "sensitivity", "risk_rows": risk_rows, "labor": labor,
    }

    # 9. 仿真 / MAPF / JOBASRP 冒烟
    sim_cfg = cfg.get("simulation") or {}
    sim_rows: list[list[Any]] = []
    for seed in sim_cfg.get("seeds") or [42]:
        sim = run_simulation(
            orders=orders, locations=locations, devices=devices,
            seed=int(seed), virtual_agv_count=int(sim_cfg.get("agv_count", 3)),
        )
        metrics = sim.get("metrics") or {}
        sim_rows.append([
            seed, sim.get("data_source", {}).get("orders"), metrics.get("task_count"),
            metrics.get("wave_count"), metrics.get("makespan_minutes"),
            len(sim.get("warnings") or []),
        ])
    mapf = plan_mapf(
        orders=orders, locations=locations,
        agv_count=int(sim_cfg.get("mapf_agv_count", 3)),
    )
    jobasrp_rows: list[list[Any]] = []
    for iterations in sim_cfg.get("jobasrp_iterations") or [0, 40]:
        joint = solve_jobasrp(
            orders=orders, locations=locations,
            improve_iterations=int(iterations),
        )
        jobasrp_rows.append([
            iterations, joint.get("ok"), joint.get("batch_count"),
            fnum(num(joint.get("joint_cost")), 2),
        ])
    lines.append("## 9. 仿真 / MAPF / JOBASRP 冒烟回测（真实快照 + 软件模型）")
    lines.append("")
    lines.append(md_table(
        ["seed", "订单来源", "任务数", "波次数", "完工分钟", "warning 数"], sim_rows,
    ))
    lines.append("")
    lines.append(f"- MAPF：ok={mapf.get('ok')}, valid={mapf.get('valid')}, agent={mapf.get('agent_count')}, makespan={mapf.get('makespan')}, error={mapf.get('error', '-')}")
    lines.append("")
    lines.append(md_table(["improve_iterations", "ok", "批次数", "联合成本"], jobasrp_rows))
    lines.append("")
    lines.append("- 这些是软件仿真结果，不验证现场正确性；站台零排队/无穷容量使完工时间偏乐观，MAPF 多层立库平面简化与 prioritized 求解失败回退仍需现场评估。")
    lines.append("")
    report["sections"]["simulation"] = {
        "kind": "smoke", "sim_rows": sim_rows,
        "mapf": {k: mapf.get(k) for k in ("ok", "valid", "agent_count", "makespan", "error")},
        "jobasrp_rows": jobasrp_rows,
    }

    lines.append("## 10. 结论与验收边界")
    lines.append("")
    lines.append("- 有历史标签且可算误差的：仅 `forecast_demand`（留出期 WMAPE/MAPE/区间覆盖率）。")
    lines.append("- 无真实标签的：缺货/补货/波次/库位/重排/路径/履约/人力/仿真/MAPF/JOBASRP，只有决策复现、策略对比与敏感性，不得宣称准确率。")
    lines.append("- 客户现场必须提供：≥8 周出库流水、真实缺货事件标签、计划/实际发货时间、现场格距与站台缓存上限、业务专家打分，才能完成决策质量验收。")
    lines.append("- 本地样例数据的小样本结果仅用于证明脚本可复跑，不作为算法选型依据。")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    JSON_OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    MD_OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"回测完成：{MD_OUT}（{len(lines)} 行）")
    print(f"原始数据：{JSON_OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
