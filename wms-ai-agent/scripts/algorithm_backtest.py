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
from app.algorithms.wave import (  # noqa: E402
    self_over_capacity_order_ids,
    suggest_waves,
)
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


def collect_ls_diag(waves: list[Any]) -> dict[str, int]:
    """汇总 SEED 的 SHIFT_LS_* 标记（仓库级标记，按仓库去重，不能逐波累加）。

    suggest_waves 在每个波次的 clustering_basis 上重复写入同一份仓库级统计；
    之前逐波累加会把 2 波样例的 single1/sim4 误报成 single2/sim8。
    """
    totals = {"rounds": 0, "swaps": 0, "empty": 0, "single": 0, "cap": 0, "sim": 0}
    seen: set[tuple[str, str, str]] = set()
    for wave in waves:
        warehouse = str(getattr(wave, "warehouse_code", "UNKNOWN"))
        for basis in getattr(wave, "clustering_basis", []) or []:
            text = str(basis)
            for prefix, key in (
                ("SHIFT_LS_ROUNDS=", "rounds"),
                ("SHIFT_LS_SWAPS=", "swaps"),
                ("SHIFT_LS_DIAG=", "diag"),
            ):
                if not text.startswith(prefix):
                    continue
                payload = text.split("=", 1)[1]
                identity = (warehouse, key, payload)
                if identity in seen:
                    break
                seen.add(identity)
                if key == "diag":
                    for part in payload.split("/"):
                        for tag, diag_key in (
                            ("empty", "empty"), ("single", "single"),
                            ("cap", "cap"), ("sim", "sim"),
                        ):
                            if part.startswith(tag) and part[len(tag):].isdigit():
                                totals[diag_key] += int(part[len(tag):])
                else:
                    totals[key] += int(payload)
                break
    return totals


def build_wave_payload(result: list[Any], orders: list[Any]) -> list[dict[str, Any]]:
    """把分波结果转成收益函数输入；必须逐单带 id，否则漏单统计静默失效。"""
    ids_by_no = {order.order_no: order.id for order in orders}
    return [
        {
            "orders": [
                {"id": ids_by_no.get(no), "order_no": no}
                for no in item.order_numbers
            ],
            "stop_count": int(item.sku_count),
            "clustering_basis": list(item.clustering_basis or []),
            "priority_distribution": dict(item.priority_distribution or {}),
        }
        for item in result
    ]


def objective_params() -> dict[str, str]:
    """从 config 单一开关读取漏单权重模式，显式注入纯函数 wave_objective。

    objective 本身不读 config；不传 params 的调用点也能靠 config 回退，
    前提是调用点统一走这个函数（回测脚本三处已统一）。
    """
    objective_cfg = (load_algorithm_params().get("objective") or {})
    mode = str(objective_cfg.get("uncovered_weight_mode") or "total_urgent").strip().lower()
    if mode not in {"total_urgent", "max_wave"}:
        mode = "total_urgent"
    return {"uncovered_weight_mode": mode}


def merge_params(base: dict[str, Any], section: str, overrides: dict[str, Any]) -> dict[str, Any]:
    data = json.loads(json.dumps(base, default=str))
    block = data.setdefault(section, {})
    block.update(overrides)
    return data


def compute_forecast_metrics(
    forecasts: list[dict[str, Any]],
    actual: dict[str, float],
    low_default: float,
    high_default: float,
) -> dict[str, Any]:
    """计算留出期预测指标；WMAPE 分子分母严格同口径（仅参与评估 SKU）。

    同时披露「有实际出库但无预测行」的覆盖缺口，并输出逐 SKU 分子/分母审计明细，
    使每一次 WMAPE 撤回或变更都可复算、可追溯（P1-B）。
    """
    rows: list[list[Any]] = []
    audit_terms: list[dict[str, Any]] = []
    abs_errors: list[float] = []
    signed_errors: list[float] = []
    ape_values: list[float] = []
    pinball_low_vals: list[float] = []
    pinball_high_vals: list[float] = []
    pinball_point_low_vals: list[float] = []
    pinball_point_high_vals: list[float] = []
    evaluated: set[str] = set()
    covered = 0
    total_pred = 0.0
    total_width = 0.0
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
        signed_errors.append(pred - real)
        ape_values.append(ape)
        # 相对 pinball loss（除以实际量做量纲归一），τ=0.1 对应下界、τ=0.9 对应上界。
        # 经验包络并非标定分位，此口径仅用于「覆盖率-宽度」权衡，不是统计置信度评估。
        pinball_low_vals.append(max(0.1 * (real - low), -0.9 * (real - low)) / real)
        pinball_high_vals.append(max(0.9 * (real - high), -0.1 * (real - high)) / real)
        # 参照基准：点预测作为零宽区间 [pred, pred] 的同 τ pinball，用于判断区间是否带来改善。
        pinball_point_low_vals.append(max(0.1 * (real - pred), -0.9 * (real - pred)) / real)
        pinball_point_high_vals.append(max(0.9 * (real - pred), -0.1 * (real - pred)) / real)
        total_pred += pred
        total_width += max(high - low, 0.0)
        covered += int(low <= real <= high)
        evaluated.add(code)
        rows.append([
            code,
            fnum(pred, 2), fnum(real, 2), fnum(ape * 100, 1) + "%",
            "是" if low <= real <= high else "否",
            item.get("sample_days"),
        ])
        audit_terms.append({
            "sku_code": code, "predicted": pred, "actual": real,
            "abs_error": abs(pred - real), "pred_is_zero": pred == 0,
        })
    evaluated_actual = sum(actual[c] for c in evaluated)
    total_actual = sum(actual.values())
    gap_codes = sorted(c for c, qty in actual.items() if qty > 0 and c not in evaluated)
    gap_qty = sum(actual[c] for c in gap_codes)
    pinball_low = sum(pinball_low_vals) / len(pinball_low_vals) if pinball_low_vals else None
    pinball_high = sum(pinball_high_vals) / len(pinball_high_vals) if pinball_high_vals else None
    pinball_point_low = sum(pinball_point_low_vals) / len(pinball_point_low_vals) if pinball_point_low_vals else None
    pinball_point_high = sum(pinball_point_high_vals) / len(pinball_point_high_vals) if pinball_point_high_vals else None
    pinball_point_mean = (
        (pinball_point_low + pinball_point_high) / 2
        if pinball_point_low is not None and pinball_point_high is not None else None
    )
    pinball_mean = (pinball_low + pinball_high) / 2 if pinball_low is not None and pinball_high is not None else None
    return {
        "rows": rows,
        "wmape": sum(abs_errors) / evaluated_actual if evaluated_actual else 0.0,
        "mape": sum(ape_values) / len(ape_values) if ape_values else None,
        "bias": sum(signed_errors) / evaluated_actual if evaluated_actual else 0.0,
        "coverage": covered / len(ape_values) if ape_values else None,
        "interval_width_ratio": total_width / total_pred if total_pred else None,
        "pinball_low": pinball_low,
        "pinball_high": pinball_high,
        "pinball_mean": pinball_mean,
        "pinball_point_low": pinball_point_low,
        "pinball_point_high": pinball_point_high,
        "pinball_point_mean": pinball_point_mean,
        "pinball_mean_ratio_to_point": (
            pinball_mean / pinball_point_mean
            if pinball_mean is not None and pinball_point_mean else None
        ),
        "evaluated_actual": evaluated_actual,
        "total_actual": total_actual,
        "abs_error_sum": sum(abs_errors),
        "audit_terms": audit_terms,
        "zero_prediction_in_evaluated": any(t["pred_is_zero"] for t in audit_terms),
        "gap_codes": gap_codes,
        "gap_qty": gap_qty,
        # 把「无预测行」视作预测 0 时的全量 WMAPE，作为覆盖缺口的保守上界。
        "wmape_if_missing_as_zero": (sum(abs_errors) + gap_qty) / total_actual if total_actual else 0.0,
    }


def main() -> int:
    cfg = yaml.safe_load(CFG_PATH.read_text(encoding="utf-8")) or {}
    settings = cfg.get("settings") or {}
    horizon = max(1, int(settings.get("forecast_horizon_days", 14)))
    limit = int(settings.get("max_movements", 5000))
    top_n = int(settings.get("top_n", 5))
    params = load_algorithm_params()
    obj_head = params.get("objective") or {}
    report: dict[str, Any] = {
        "config": cfg,
        "data": {},
        "sections": {},
        # P1-C：样本不足/统计功效不足时全局 decision_usable=false（不仅逐 SKU 降级）
        "global_decision_usable": False,
        "statistical_power": "insufficient_power",
        "global_decision_reason": "留出仅 3 个可评估 SKU / 11 条标签 < min_samples_per_metric=30；禁止把预测值/区间/策略得分作为决策依据",
        # P1-3：报告头机器可读当前值
        "p1_3_weight_cap": {
            "uncovered_weight_cap": obj_head.get("uncovered_weight_cap"),
            "large_batch_veto_threshold": obj_head.get("large_batch_veto_threshold", 50.0),
        },
    }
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
    lines.append(
        "> **全局决策可用性（P1-C，`decision_usable=false`）**：本次留出仅 3 个可评估 SKU / 11 条标签，"
        "低于 `statistical_thresholds.min_samples_per_metric=30`，统计功效不足"
        "（`insufficient_power`）；全局禁止把预测值、区间或策略得分作为补货/选型决策依据，"
        "不仅逐 SKU 低置信降级。"
    )
    lines.append(
        f"> **P1-3 权重上限当前值**：`objective.uncovered_weight_cap="
        f"{'null' if obj_head.get('uncovered_weight_cap') is None else obj_head.get('uncovered_weight_cap')}`"
        "（null=未设上限，不静默改语义）、"
        f"`large_batch_veto_threshold={obj_head.get('large_batch_veto_threshold', 50.0)}`"
        "；`weights.large_batch_veto_risk` 与 `large_batch_veto_risk` 随结果输出，须业务确认接受或设上限/分段。"
    )
    lines.append(
        "> **区间来源（P0-G）**：`interval_mode`、`interval_source`、`interval_degraded`、`sample_count` "
        "由 `forecast_demand` 逐行输出并汇总至报告头与 JSON `interval_origin`；"
        "留出评估固定区间 `[0.8, 20]` 来自配置经验包络（非统计置信区间），逐 SKU 区间来源见 `interval_source` 列表，"
        "`interval_degraded=true` 表示样本不足降级为启发式包络；全局 `decision_usable=false`（明细见第 2 节）。"
    )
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
    forecast_cfg = params.get("forecast") or {}
    low_default = float(forecast_cfg.get("confidence_low_pct", 0.8))
    high_default = float(forecast_cfg.get("confidence_high_pct", 20.0))
    metrics = compute_forecast_metrics(forecasts, actual, low_default, high_default)
    rows = metrics["rows"]
    wmape = metrics["wmape"]
    mape = metrics["mape"]
    coverage = metrics["coverage"]
    # 第 58 轮 P0-G：显式披露区间来源（auto/residual/envelope、降级、样本数），
    # 让读者可核对 [low, high] 是统计区间还是样本不足降级经验包络。
    interval_mode = str(forecast_cfg.get("interval_mode", "auto")).strip().lower()
    if interval_mode not in {"auto", "residual", "envelope"}:
        interval_mode = "auto"
    _sources = sorted({str(f.get("interval_source") or "") for f in forecasts})
    _eff_modes = sorted({str(f.get("effective_interval_mode") or "") for f in forecasts})
    _sample_counts = sorted({int(f.get("sample_count") or 0) for f in forecasts})
    interval_degraded = any(bool(f.get("interval_degraded")) for f in forecasts)
    interval_origin = {
        "interval_mode": interval_mode,
        "effective_interval_mode": _eff_modes[0] if len(_eff_modes) == 1 else _eff_modes,
        "interval_source": _sources[0] if len(_sources) == 1 else _sources,
        "interval_degraded": interval_degraded,
        "sample_count": len(train),
        "evaluated_sample_count": len(rows),
        "forecast_sample_counts": _sample_counts,
        "interval_low_pct": low_default,
        "interval_high_pct": high_default,
        "verdict": (
            "留出评估固定区间 [0.8,20] 为配置经验包络；存在样本不足降级为启发式包络的 SKU"
            "（interval_degraded=true）；全部非统计置信区间，不得用于决策；全局 decision_usable=false"
            if interval_degraded else
            "留出评估固定区间 [0.8,20] 为配置经验包络；逐 SKU 为滚动留出残差分位数区间，"
            "须现场留出回测标定；全局 decision_usable=false"
        ),
    }
    report["interval_origin"] = interval_origin
    lines.append("## 2. forecast_demand 留出验证（真实历史标签）")
    lines.append("")
    lines.append(md_table(
        ["物料", f"预测{horizon}天", "实际出库", "APE", "固定区间是否覆盖", "训练样本天数"], rows,
    ) if rows else "> 留出窗口内没有可比对的实际出库 SKU，MAPE/coverage 不可用（不是 0）。")
    lines.append("")
    lines.append(f"- WMAPE（仅参与评估 SKU：绝对误差合计 / 同口径实际合计）：{fnum(wmape * 100, 1)}%")
    terms = metrics["audit_terms"]
    numerator_expr = " + ".join(f"|{t['predicted']:.2f}−{t['actual']:.2f}|" for t in terms)
    denominator_expr = " + ".join(f"{t['actual']:.2f}" for t in terms)
    sku_list = ", ".join(str(t["sku_code"]) for t in terms) or "无"
    zero_pred_count = sum(1 for t in terms if t["pred_is_zero"])
    wmape_audit_line = (
        "- **WMAPE 分子/分母可复算审计（P1-B）**："
        f"分子 = {numerator_expr} = {fnum(metrics['abs_error_sum'], 2)}；"
        f"分母 = {denominator_expr} = {fnum(metrics['evaluated_actual'], 2)}；"
        f"{fnum(metrics['abs_error_sum'], 2)} / {fnum(metrics['evaluated_actual'], 2)} = {fnum(wmape * 100, 1)}%。"
        f"参与 SKU 清单（{len(terms)} 个）：{sku_list}；"
        f"含预测=0 行：{'是' if zero_pred_count else '否'}（预测=0 行数 {zero_pred_count}）；"
        f"无预测行 SKU {len(metrics['gap_codes'])} 个（实际量 {fnum(metrics['gap_qty'], 2)}），"
        f"按预测=0 计入全量 WMAPE = {fnum(metrics['wmape_if_missing_as_zero'] * 100, 1)}%。"
    )
    lines.append(wmape_audit_line)
    lines.append(
        "- **历史数字撤回审计记录（P1-B，2026-12-26）**：旧版报告曾出现 WMAPE **79.1%**、"
        "**90.9%** 及 MAPE **89.0%**，来自不同历史数据快照与旧分母口径；当时原始分子、分母与参与 "
        "SKU 清单未随报告归档，无法复算，故撤回此前「混入 0 个无预测行 SKU」的事后推断。"
        "三值仅在本审计记录中作为已撤回历史事实保留，**不得作为验收依据，也不得在其他总览、"
        "接口总览、前端或测试中作为当前值引用**；当前有效口径以本轮 "
        f"WMAPE {fnum(wmape * 100, 1)}% / MAPE {fnum((mape or 0) * 100, 1)}% 为准，"
        "CI 由 `scripts/check_algorithm_contract.py` 防漂移。"
    )
    if metrics["gap_codes"]:
        gap_ratio = metrics["gap_qty"] / metrics["total_actual"] * 100 if metrics["total_actual"] else 0.0
        lines.append(
            f"- 预测覆盖缺口：留出期 {len(metrics['gap_codes'])} 个 SKU 有出库但无预测行"
            f"（实际量 {fnum(metrics['gap_qty'], 2)}，占留出全量 {fnum(gap_ratio, 1)}%；"
            f"若按预测=0 计入，全量 WMAPE 为 {fnum(metrics['wmape_if_missing_as_zero'] * 100, 1)}%）。"
            "WMAPE 分母已与分子同口径，不再把未预测 SKU 混入分母稀释误差。"
        )
    lines.append(f"- MAPE（各 SKU 绝对百分比误差均值）：{fnum(mape * 100, 1) + '%' if mape is not None else '不可用'}")
    lines.append(
        "- **区间来源明细（P0-G）**：`interval_mode="
        f"{interval_origin['interval_mode']}` / `effective_interval_mode="
        f"{interval_origin['effective_interval_mode']}` / `interval_source="
        f"{interval_origin['interval_source']}` / `interval_degraded="
        f"{str(interval_origin['interval_degraded']).lower()}` / `sample_count="
        f"{interval_origin['sample_count']}`（训练样本）/ `evaluated_sample_count="
        f"{interval_origin['evaluated_sample_count']}`（留出标签）/ `global_decision_usable=false`；"
        f"{interval_origin['verdict']}。"
        "`interval_source` 为多值时表示不同 SKU 命中不同来源（滚动留出残差分位数 / 经验包络），"
        "须逐 SKU 合读，不可把固定区间 `[0.8,20]` 误读为统计置信区间。"
    )
    lines.append(
        f"- 区间评估（[{low_default:g}, {high_default:g}]）：bias {fnum(metrics['bias'] * 100, 1)}%（负=低估）；"
        f"区间宽度 {fnum(metrics['interval_width_ratio'] or 0, 2)}×点预测；"
        f"相对 pinball loss（τ=0.1/0.9）下界 {fnum(metrics['pinball_low'] or 0, 3)} / "
        f"上界 {fnum(metrics['pinball_high'] or 0, 3)} / 均值 {fnum(metrics['pinball_mean'] or 0, 3)}；"
        f"覆盖率 {fnum(coverage * 100, 1) + '%' if coverage is not None else '不可用'}。"
    )
    ratio = metrics.get("pinball_mean_ratio_to_point")
    ratio_text = fnum(ratio, 3) if ratio is not None else "不可用"
    if ratio is not None and ratio > 1:
        pinball_verdict = (
            f"**当前区间按 pinball 口径劣于零宽参照（ratio={ratio_text}>1）**："
            f"上界 {fnum(metrics['pinball_high'] or 0, 3)} vs 基准 "
            f"{fnum(metrics['pinball_point_high'] or 0, 3)} 尤甚；"
            "覆盖率 100% 不是优点，而是「区间太宽、无信息量」的表现。"
            "**当前区间仅作经验包络，不得用于决策**，须以客户真实历史重新标定。"
        )
    else:
        pinball_verdict = (
            f"当前区间均值 / 基准 = {ratio_text}（<1 表示比零宽区间降低了 pinball 损失，"
            "但不等同于统计校准；仍须以客户真实历史重新标定）。"
        )
    lines.append(
        "- **pinball 参照系**：基准是「点预测零宽区间 [pred, pred]」在**与当前区间相同的 τ=0.1/0.9** "
        "下的相对 pinball（下界 0.9×max(real−pred,0)+0.1×max(pred−real,0)，上界 0.9×max(pred−real,0)+0.1×max(real−pred,0)，"
        "均按 real 归一化），**不是 τ=0.5 的中位数 pinball**。零宽区间在 τ≠0.5 时退化为非对称绝对误差，"
        "含义是「不提供任何区间信息」的保守参照，不能当作统计校准基准。"
        f"基准下界 {fnum(metrics['pinball_point_low'] or 0, 3)} / 上界 "
        f"{fnum(metrics['pinball_point_high'] or 0, 3)} / 均值 {fnum(metrics['pinball_point_mean'] or 0, 3)}；"
        f"当前区间均值 / 基准 = {ratio_text}。"
    )
    lines.append(
        f"- **区间决策信息量（P1-C）**：宽度达点预测的 "
        f"{fnum(metrics['interval_width_ratio'] or 0, 2)}×，几乎覆盖所有实际值；{pinball_verdict}"
        "覆盖率须与宽度、pinball 合读，不是统计置信区间；样本 <30 或统计功效不足时全局 "
        "`decision_usable=false`（不仅逐 SKU 低置信降级），现场重标定前 UI 不得把区间当置信区间展示。"
    )
    lines.append(
        f"- 预测精度边界：本地 MAPE {fnum(mape * 100, 1) + '%' if mape is not None else '不可用'}、"
        f"WMAPE {fnum(wmape * 100, 1)}% 只反映本地样例，不等于客户真实数据表现；区间覆盖率 100% 不代表预测准确。"
    )
    lines.append(
        "- 模型适用边界（合成受控实验佐证，详见《合成数据压力测试报告》第 4 章）：`forecast_demand` 的"
        "「近期趋势 + 周季节」基线可跟随趋势型变化，但对训练期无信号、留出期才突发的信号无能为力——"
        "step（第 54 天起 3 倍阶跃、训练期后段可见）噪声 0→0.8 的 MAPE 为 6.66%→9.99%，阶跃可被部分学习、噪声是残余主因；"
        "spike（留出期 2 倍尖峰、训练期无信号）在全部噪声水平下 MAPE 稳定在约 50%（50.51%→50.35%），"
        "高误差来自口径本身、噪声几乎不放大。即：对趋势变化可跟，对新品爆发/突发促销不可跟（须靠外部因子，框架已建、未接真实数据）。"
        "上述为合成口径的机制区分，不是客户精度承诺。"
    )
    lines.append(
        "- 现场要求：用客户 8-12 周真实历史重训/重标定 `confidence_low/high` 与趋势参数；"
        "若真实数据 MAPE 仍 >50%，UI 降级为「历史日均 + 波动提示」，不把预测值作为决策依据。"
    )
    lines.append(
        "- 第 49 轮契约化降级：预测结果逐行输出 `confidence` / `decision_usable` / `unpredicted`；"
        "留出评估 `degraded=true`、逐 SKU 低置信或无真实标签时一律 `decision_usable=false`，"
        "留出期有出库但训练期无信号/预测失败的 SKU 显式输出 `unpredicted=true` 行（不得静默按 0 需求处理）；"
        "手调权重 `weight_calibration.calibrated=false` 随 meta 输出，业务签字与实际成本标定前不得改 true。"
    )
    lines.append("")
    report["sections"]["forecast_demand"] = {
        "kind": "holdout", "wape": wmape, "mape": mape, "coverage": coverage,
        "interval_low_pct": low_default, "interval_high_pct": high_default,
        "interval_mode": interval_origin["interval_mode"],
        "effective_interval_mode": interval_origin["effective_interval_mode"],
        "interval_source": interval_origin["interval_source"],
        "interval_degraded": interval_origin["interval_degraded"],
        "train_sample_count": interval_origin["sample_count"],
        "forecast_sample_counts": interval_origin["forecast_sample_counts"],
        "rows": rows, "sample_count": len(rows),
        "evaluated_actual": metrics["evaluated_actual"], "total_actual": metrics["total_actual"],
        "gap_codes": metrics["gap_codes"], "gap_qty": metrics["gap_qty"],
        "wape_if_missing_as_zero": metrics["wmape_if_missing_as_zero"],
        "bias": metrics["bias"], "interval_width_ratio": metrics["interval_width_ratio"],
        "pinball_low": metrics["pinball_low"], "pinball_high": metrics["pinball_high"],
        "pinball_mean": metrics["pinball_mean"],
        "pinball_point_low": metrics["pinball_point_low"],
        "pinball_point_high": metrics["pinball_point_high"],
        "pinball_point_mean": metrics["pinball_point_mean"],
        "pinball_mean_ratio_to_point": metrics["pinball_mean_ratio_to_point"],
        "wmape_audit": {
            "abs_error_sum": metrics["abs_error_sum"],
            "evaluated_actual": metrics["evaluated_actual"],
            "terms": metrics["audit_terms"],
            "zero_prediction_in_evaluated": metrics["zero_prediction_in_evaluated"],
            "withdrawn_historical_values": ["79.1%", "90.9%", "89.0%"],
        },
        "global_decision_usable": False,
        "statistical_power": "insufficient_power",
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
    from app.analytics.objective import compare_objectives, wave_objective
    wave_rows: list[list[Any]] = []
    objective_rows: list[list[Any]] = []
    objectives: dict[str, dict[str, Any]] = {}
    ls_compare: dict[str, dict[str, Any]] = {}
    wave_params = params.get("wave") or {}
    wave_max_orders = int(wave_params.get("max_orders_per_wave", 5))
    # 漏单权重模式从 config 单一开关读取；三处 wave_objective 调用统一注入。
    obj_params = objective_params()
    # A 类 skipped_out（订单自身超容量、需人工拆单）是数据约束，不是算法漏单；
    # 收益函数按豁免集排除，避免把"必须拆单的大单"误判为算法劣质。
    over_capacity_ids = self_over_capacity_order_ids(orders, wave_params)
    for strategy in cfg.get("wave_strategies") or []:
        result = suggest_waves(
            orders, coords,
            max_orders_per_wave=wave_max_orders,
            strategy=str(strategy), capacity=wave_params,
        )
        covered_orders = sum(len(item.order_numbers) for item in result)
        wave_rows.append([
            strategy, len(result), covered_orders,
            fnum(sum(num(item.total_quantity) for item in result) / len(result), 2) if result else "0",
            sum(len(item.warnings) for item in result),
        ])
        # 收益函数：结构指标无差异时，用拆单数/紧急单靠前程度/停留点数拉开差距。
        # 停留点用 sku_count（同波 SKU 数）：SKU 越分散，拣货面越广、行走越长；
        # order_numbers 用于拆单判定；priority_distribution/basis 反映紧急度与聚合质量。
        obj = wave_objective(
            build_wave_payload(result, orders), orders,
            max_orders_per_wave=wave_max_orders, exempt_order_ids=over_capacity_ids,
            params=obj_params,
        )
        objectives[str(strategy)] = obj
        if str(strategy) == "AUTO":
            # 等价性基线：SEED 的 seed 键已与 AUTO 的 _priority_key 完全一致，
            # 因此当 LS 零换座时两者分波签名必须逐波相同；不同即为仍有隐式偏置。
            ls_compare["AUTO"] = {"signature": [tuple(item.order_numbers) for item in result]}
        # fail-closed：id 缺失时 score=None，不可拿 None 做数值化（会抛异常或伪 0 分）。
        objective_rows.append([
            strategy, obj["total_walk_grid"],
            "-" if obj.get("split_penalty") is None else obj["split_penalty"],
            "-" if obj.get("deadline_risk") is None else obj["deadline_risk"],
            "-" if obj.get("uncovered") is None else obj["uncovered"],
            "N/A" if obj.get("score") is None else fnum(Decimal(str(obj["score"])), 2),
        ])
    # SEED 已废弃，不再进入常规策略对比；但保留独立的等价性/LS 诊断证据。
    seed_result = suggest_waves(
        orders, coords, max_orders_per_wave=wave_max_orders,
        strategy="SEED", capacity=wave_params,
    )
    seed_obj = wave_objective(
        build_wave_payload(seed_result, orders), orders,
        max_orders_per_wave=wave_max_orders, exempt_order_ids=over_capacity_ids,
        params=obj_params,
    )
    ls_compare["SEED_LS_DEFAULT"] = {
        "signature": [tuple(item.order_numbers) for item in seed_result],
        "score": seed_obj["score"],
        "swaps": collect_ls_diag(seed_result)["swaps"],
        "diag": collect_ls_diag(seed_result),
    }
    zero_cfg = dict(wave_params)
    zero_cfg["seed_min_local_search"] = 0
    zero_result = suggest_waves(
        orders, coords, max_orders_per_wave=wave_max_orders,
        strategy="SEED", capacity=zero_cfg, local_search_iterations=0,
    )
    zero_obj = wave_objective(
        build_wave_payload(zero_result, orders), orders,
        max_orders_per_wave=wave_max_orders, exempt_order_ids=over_capacity_ids,
        params=obj_params,
    )
    ls_compare["SEED_LS_ZERO"] = {
        "signature": [tuple(item.order_numbers) for item in zero_result],
        "score": zero_obj["score"],
        "swaps": 0,
    }
    if "AUTO" not in ls_compare:
        auto_result = suggest_waves(
            orders, coords, max_orders_per_wave=wave_max_orders,
            strategy="AUTO", capacity=wave_params,
        )
        ls_compare["AUTO"] = {
            "signature": [tuple(item.order_numbers) for item in auto_result]
        }

    lines.append("## 4. suggest_waves 五种策略对比（结构指标 + 收益函数）")
    lines.append("")
    lines.append(md_table(
        ["策略", "波次数", "覆盖订单数", "平均件数/波", "warning 数"], wave_rows,
    ))
    lines.append("")
    # 口径直接从收益函数返回值读取（去掉此前独立重算的第二真源，避免报告与 score 不一致）。
    ref_weights = (objectives.get("AUTO") or {}).get("weights") or {}
    uncovered_weight = ref_weights.get("uncovered", 5.0)
    weight_mode = ref_weights.get("uncovered_weight_mode", "total_urgent")
    max_urgent_count = ref_weights.get("max_urgent_count", 1)
    plan_time_order_count = ref_weights.get("plan_time_order_count", 0)
    urgent_source = ref_weights.get("urgent_source", "floor")
    weight_floor_applied = ref_weights.get("weight_floor_applied", False)
    lines.append(
        "收益函数口径：score = SKU停留点数/订单数 + 2×拆单数 + 3×紧急单未靠前 "
        f"+ 1×未聚合波次数 + {uncovered_weight:g}×漏单 + 3×漏掉的紧急单（越低越好）。"
    )
    lines.append("")
    lines.append(md_table(
        ["策略", "SKU停留点数", "拆单数", "紧急单未靠前", "漏单", "score"], objective_rows,
    ))
    lines.append("")
    kpi_rows: list[list[Any]] = []
    for strategy in cfg.get("wave_strategies") or []:
        kpi = (objectives.get(str(strategy)) or {}).get("normalized_kpis") or {}
        if not kpi.get("comparable"):
            kpi_rows.append([strategy, "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A"])
            continue
        kpi_rows.append([
            strategy, kpi["total_walk_grid"], kpi["walk_per_order"],
            kpi["overdue_risk_order_count"], kpi["split_order_count"],
            f"{kpi['capacity_utilization_rate'] * 100:.1f}%",
            f"{kpi['urgent_front_rate'] * 100:.1f}%",
            f"{kpi['uncovered_rate'] * 100:.1f}%",
        ])
    lines.append("**归一化 KPI（跨批可比较，不依赖动态 uncovered_weight；上方 score 仅作批内排序）**：")
    lines.append("")
    lines.append(md_table(
        ["策略", "行走距离(坐标格)", "停留点/单", "超时风险单数", "拆单数", "容量利用率", "紧急单靠前率", "漏单率"],
        kpi_rows,
    ))
    lines.append("")
    lines.append("> 口径：当前无实际完成时间标签，超时风险单数=「紧急单未靠前」代理，不是真实超时单数；容量利用率=覆盖订单数/(波次数×单波容量上限)；行走距离以同波 SKU 数近似停留点，须现场标定格距换算米。")
    lines.append("> **本地样例区分度**：本批仅 6 单 / 2 波，五策略的归一化 KPI 很可能全持平（与 score 一样），这是样本量不足而非新指标无区分度；策略区分度与 SAVINGS 分项差异见《合成数据压力测试报告》第 1 章（60/150/300/500 单）。")
    lines.append("")
    if weight_mode == "total_urgent":
        lines.append(
            f"权重模式：total_urgent（选①精确，config 单一开关）；本批有 plan_time 订单 "
            f"{plan_time_order_count} 单 → 紧急单数 max_urgent = "
            f"max(1, {plan_time_order_count}//3) = {max_urgent_count}（来源：{urgent_source}）；"
            f"uncovered_weight = max(5, 3×{max_urgent_count}+1)={uncovered_weight:g}，"
            f"严格大于本批所有紧急单未靠前（3×{max_urgent_count}）；"
            "漏单永远最贵，当前批次不存在跨波反超边界。"
        )
        if weight_floor_applied:
            lines.append(
                f"下限语义：本批紧急单 ≤1（plan_time 订单 {plan_time_order_count} 单），"
                "3×1+1=4<5 故权重落在下限 5——这是漏单的基本惩罚、与 deadline 无关，"
                "不是「没算」；max_wave 模式权重恒为 16，下限 5 从不触发。"
            )
        lines.append(
            "跨批对比注意：权重按各批紧急单数动态计算，跨批次 score 不可直接比较；"
            "对比须同时核对各批 weights.uncovered_weight_mode / weights.max_urgent_count / "
            "weights.plan_time_order_count / weights.urgent_source / weight_floor_applied。"
        )
    else:
        lines.append(
            f"权重模式：max_wave（选②回退，config 单一开关）；漏单基线 max(5, "
            f"3×单波最大订单数={wave_max_orders}+1)={uncovered_weight:g}、漏掉的紧急单额外 ×3，"
            f"严格大于「一整波订单全部未靠前」(3×{wave_max_orders}={3 * wave_max_orders})。"
        )
        break_even = (int(uncovered_weight) + 3 - 1) // 3  # ceil(uncovered_weight/3)
        trigger_total = break_even * 3
        lines.append(
            "跨波累计边界（仅 max_wave 模式，已知业务边界）：deadline_risk 为全局累计——"
            "紧急单（plan_time 前 1/3）只要不在第一波就各计一次、每次 ×3。"
            f"临界点：需紧急单 ≥ceil({uncovered_weight:g}/3)={break_even} 个才反超；"
            f"紧急单取总单量//3 向下取整，故总单量 ≥{trigger_total} 才触发"
            f"（{trigger_total - 1} 单及以下只有 ≤{break_even - 1} 个紧急单，不触发）。"
            "如需消除该边界，改 config objective.uncovered_weight_mode: total_urgent（无需改代码）；"
            "详见《算法假设与业务确认清单》第 30 项。"
        )
    lines.append(
        f"漏单口径豁免：{len(over_capacity_ids)} 张订单自身超出单波容量、需人工拆单，"
        "属数据/业务约束而非算法漏单，已从漏单扣分中排除；"
        "仅统计「eligible 但未进任何波次」的真漏单。"
    )
    lines.append(
        "数据完整度 fail-closed：wave_payload 任一订单行缺 id/order_id 时收益函数返回 "
        "score=None 并标记 comparable=False，compare_objectives 跳过该对比（不再静默给 0 分假象）；"
        "本回测 wave_payload 已逐单携带 order.id，完整度由 data_completeness 字段记录。"
    )
    lines.append(
        "策略列表口径：SEED 已废弃（seed 键与 AUTO 一致，当前样例无有效换座）、"
        "SAVINGS 已自动降级为仅诊断策略（实验/仅诊断，与 SEED 同等待遇，不参与默认推荐）；"
        "后端保留兼容并每次返回显式 warning，下方单独保留等价性与 LS 诊断证据。"
    )
    lines.append(
        "**SAVINGS vs AUTO（单列对比行，不与「极差」混读）**：合成大样本 150 单 +18.1%、"
        "300 单 +14.4%、500 单 +6.0%（60 单 -5.1%）；分项拆解见《合成数据压力测试报告》"
        "1.2（拆单/漏单全为 0，劣化来自 merge_penalty 未聚合波次与 total_walk_grid 停留点，"
        "其次 deadline_risk）；连续 ≥2 批劣化 >10% 已触发自动降级（diagnostic_only，"
        "basis=synthetic_stress_test、calibrated=false）。是否仅适用于「节约步行优先、"
        "允许拆单/延迟」场景须业务签字，不得由算法默认替客户做价值判断。"
    )
    lines.append(
        "**P1-2/P1-3 权重口径（UI/报告必须同步展示）**："
        f"weights.max_urgent_count={max_urgent_count}、"
        f"uncovered_weight_mode={weight_mode}、"
        f"weight_floor_applied={weight_floor_applied}；"
        "权重按批动态、禁止跨批直接比 score；大单量漏单一票否决风险须业务确认接受或设上限/分段"
        "（objective.uncovered_weight_cap）。"
    )
    lines.append(
        "**P1-4/P1-5 合成与仿真边界**：合成数据只证明框架弹性，不是客户精度承诺；"
        "站台/出入库口零排队与 AGV 台数不敏感属合成场景假设，须现场采集站台队列、AGV 节拍后再标定。"
    )
    if objectives:
        base_name = str((cfg.get("wave_strategies") or ["AUTO"])[0])
        base_obj = objectives.get(base_name)
        for strategy, obj in objectives.items():
            if strategy == base_name or base_obj is None:
                continue
            verdict = compare_objectives(base_obj, obj)
            lines.append(
                f"- 本地样例 {strategy} vs {base_name}：{verdict.get('verdict')}，"
                f"改善 {verdict.get('improvement')}（{verdict.get('improvement_pct')}%）"
            )
    lines.append("")
    lines.append("- 收益函数用本地样例快照计算，现场必须用真实订单与现场标定格距重跑。")
    lines.append(
        "- SEED（已废弃，仅兼容旧调用与诊断）口径：seed_min_local_search 默认 10，"
        "调用方即使传 local_search_iterations=0 "
        "也会执行至少 10 轮 SHIFT 局部搜索（波次 clustering_basis 标注 SHIFT_LS_ROUNDS）；"
        "best_gain 用 -inf 起步选出候选，但换座必须过 seed_ls_gain_tolerance=1e-9 门槛，"
        "负增益/平局都会被拒绝（LS 不后退、不平局震荡）；换出订单放回 remaining（避免漏单），"
        "实际换座次数见 SHIFT_LS_SWAPS；seed 排序键已与 AUTO 的 _priority_key 完全一致。"
    )
    if "SEED_LS_ZERO" in ls_compare and "SEED_LS_DEFAULT" in ls_compare:
        zero = ls_compare["SEED_LS_ZERO"]
        default = ls_compare["SEED_LS_DEFAULT"]
        changed = sum(
            1 for a, b in zip(zero["signature"], default["signature"]) if a != b
        )
        zs = "N/A" if zero.get("score") is None else fnum(Decimal(str(zero["score"])), 2)
        ds = "N/A" if default.get("score") is None else fnum(Decimal(str(default["score"])), 2)
        lines.append(
            "- SEED LS=0 vs LS=10 结构对比：簇内容变化 "
            f"{changed} 个波次；LS=0 换座 0 次，LS=10 实际换座 {default['swaps']} 次；"
            f"score {zs} → {ds}"
        )
        diag = default.get("diag") or {}
        if diag.get("swaps", 0) == 0:
            # 零换座必须给原因，区分"没得换"与"换不动"，避免误读为 LS 失效。
            reason_parts = []
            if diag.get("empty", 0):
                reason_parts.append(f"簇有成员但 remaining 已空({diag['empty']} 簇，无可换入单)")
            if diag.get("single", 0):
                reason_parts.append(
                    f"簇太小(len<=1，range(1,1) 为空，LS 循环没进)({diag['single']} 簇)"
                )
            if diag.get("cap", 0):
                reason_parts.append(f"候选全部超容量({diag['cap']} 次尝试)")
            if diag.get("sim", 0):
                reason_parts.append(f"有容量可行候选但相似度增益均<阈值({diag['sim']} 次尝试)")
            lines.append(
                "- LS=10 换座 0 次原因分解（SHIFT_LS_DIAG）："
                + ("；".join(reason_parts) if reason_parts else "无记录")
                + "。据此区分「簇太小/没得换」(single/empty/cap) 与「换不动·贪心已优」(sim)。"
            )
    if "AUTO" in ls_compare and "SEED_LS_DEFAULT" in ls_compare:
        auto_sig = ls_compare["AUTO"]["signature"]
        seed_sig = ls_compare["SEED_LS_DEFAULT"]["signature"]
        divergent = sum(1 for a, b in zip(auto_sig, seed_sig) if a != b)
        lines.append(
            f"- SEED vs AUTO 分波签名对比：{len(auto_sig)} 个波次中 {divergent} 个不同"
            f"（AUTO={auto_sig}；SEED={seed_sig}）。"
        )
        if divergent == 0:
            lines.append(
                "- SEED 与 AUTO 零换座下已等价：此前 1.50 vs 1.33 的差异根因是 seed 键的 "
                "-件量 tiebreaker 让 30 件大单成为首波 seed（priority 相同且 plan_time 缺失时接管），"
                "并非 LS 后退；移除额外 tiebreaker 后差异只可能来自实际换座。"
            )
        else:
            lines.append(
                "- 注意：SEED 与 AUTO 在 LS 零换座下仍不等价，需继续排查 seed 排序或 LS 副作用，"
                "不得用「实验性策略」标签盖过。"
            )
    else:
        lines.append("- SEED vs AUTO 分波签名对比：本次策略列表未同时包含 AUTO/SEED，无法等价性验证。")
    lines.append("")
    report["sections"]["waves"] = {
        "kind": "strategy_compare", "rows": wave_rows,
        "objective": objectives,
    }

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
                f"{result.data_quality.data_completeness} / {result.data_quality.recommendation_confidence:.2f}",
            ])
    lines.append("## 6. suggest_reslot 阈值/层惩罚敏感性")
    lines.append("")
    lines.append(md_table(
        ["heavy_weight_kg", "layer_penalty", "建议数", "前3条建议", "数据完整度 / 输入数据质量置信度（非推荐正确率）"], reslot_rows,
    ))
    lines.append("")
    lines.append("- **`0 建议 + input_quality_confidence=1.00` 强提示（P1-G）**：`data_completeness` 仅反映样本跨度与流水规模；`input_quality_confidence`（0~1）是随样本量与缺重量比例变化的**输入数据质量**经验分档，**不是推荐正确率或统计置信度**。0 条建议 + 1.00 只表示输入数据完整但样本不足/无满足规则的建议，**不得解读为「数据质量高所以无建议可靠」**；须现场按「重品不上高层」等规则逐条验收。")
    lines.append("- 旧字段 `recommendation_confidence` 与 `confidence`：API 响应带 `data_quality.deprecated=true` 与 `deprecated_fields=[\"confidence\",\"recommendation_confidence\"]` 机器可读标记；前端不渲染旧字段，仅展示 `input_quality_confidence` 与强提示。旧字段保留一个版本兼容旧报表，不得被第三方解读为「推荐可信」或「正确率 100%」。")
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
    s_shape = [r for r in path_rows if str(r[0]) == "S_SHAPE"]
    return_rows = [r for r in path_rows if str(r[0]) == "RETURN"]
    nearest = [r for r in path_rows if str(r[0]) == "NEAREST"]
    if s_shape and return_rows and s_shape[0][2:5] == return_rows[0][2:5]:
        lines.append(
            f"- **P1-H 实验/诊断标注**：本地样例 S_SHAPE 与 RETURN 距离/分钟完全相同"
            f"（{s_shape[0][2]} / {s_shape[0][4]}），无区分度；"
            "两策略标为「实验/诊断，不默认推荐」，须现场真实巷道与多订单样本重测后再选型。"
        )
    if nearest and s_shape:
        lines.append(
            f"- 本地样例 NEAREST（{nearest[0][2]} / {nearest[0][4]}）优于 S_SHAPE/RETURN，"
            "但仅 6 单快照，不构成策略选型结论。"
        )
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
    lines.append(
        "- 口径缺口（P1-A 源码真源核对）：履约风险只有「已延迟」没有「预计延迟」；"
        "人力线性权重未含技能/班次。源码 `app/algorithms/intelligence.py::forecast_labor` 公式为 "
        "`suggested_headcount = round(日均人时 / shift_hours, 1) if labor_hours > 0 else None`"
        "（**无 `max(1, ...)`**）；输出的是**日均人力当量 FTE，可小于 1，不是排班人数**，"
        "实际排班须按班次向上取整；历史工作量不足时输出 `null` + `data_status=insufficient_data`，"
        "不得解读为「不需要人」。字段标签统一为「日均人力当量FTE（非排班人数）」。"
    )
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
    makespans = [float(r[4]) for r in sim_rows if isinstance(r[4], (int, float))]
    distinct_makespans = sorted({round(v, 2) for v in makespans})
    mean_makespan = sum(makespans) / len(makespans) if makespans else None
    var_makespan = (
        sum((v - mean_makespan) ** 2 for v in makespans) / len(makespans)
        if makespans else None
    )
    std_makespan = var_makespan ** 0.5 if var_makespan is not None else None
    lines.append(
        f"- **P1-H 多种子分布（{len(makespans)} 个种子，不再以 3 点当稳定结论）**："
        f"完工分钟 min={fnum(min(makespans), 2) if makespans else 'N/A'} / "
        f"max={fnum(max(makespans), 2) if makespans else 'N/A'} / "
        f"mean={fnum(mean_makespan, 2) if mean_makespan is not None else 'N/A'} / "
        f"std={fnum(std_makespan, 2) if std_makespan is not None else 'N/A'}；"
        f"唯一值={distinct_makespans}。本地样例种子间完工时间无区分度，"
        "仿真与站台零排队假设须现场采集后再标定，不默认推荐为排程依据。"
    )
    lines.append(f"- MAPF：ok={mapf.get('ok')}, valid={mapf.get('valid')}, agent={mapf.get('agent_count')}, makespan={mapf.get('makespan')}, error={mapf.get('error', '-')}；多层默认 `allow_multilevel_projection=false` fail-closed，显式开启须人工审批/配置、响应带 `projection_accepted=true` 与风险 warning，禁止 LLM/工具自动传 true。")
    lines.append("")
    lines.append(md_table(["improve_iterations", "ok", "批次数", "联合成本"], jobasrp_rows))
    lines.append("")
    jobasrp_costs = [r[3] for r in jobasrp_rows]
    if len(set(jobasrp_costs)) <= 1:
        lines.append(
            "- **P1-H JOBASRP 实验/诊断标注**：`improve_iterations=0` 与 `40` 联合成本均为 "
            f"{jobasrp_costs[0] if jobasrp_costs else 'N/A'}，本地样例无收益，"
            "**不得宣称联合优化有效**；JOBASRP 标为「实验/诊断，不默认推荐」，"
            "须现场真实订单与标定成本后验证。"
        )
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
    lines.append(
        "- 区间对比样本量与统计功效（`scripts/compare_interval_modes.py`）：仅 3 个可评估 SKU、"
        "11 条留出标签 < 最低建议 30 条，`statistical_significance=insufficient_power`；"
        "覆盖 100% vs 66.7%、pinball 0.1748 vs 1.1249 仅作描述性对比，"
        "不可外推为普遍结论，不得宣称 residual 显著优于固定包络。"
    )

    # 回放报告归因与统计功效顶层字段（真源：config/algorithm_contract.yaml +
    # scripts/check_algorithm_contract.py::_algorithm_code_hash / _backtest_script_hash），禁止另写一套哈希口径。
    from importlib.util import module_from_spec, spec_from_file_location
    spec = spec_from_file_location(
        "check_algorithm_contract", ROOT / "scripts" / "check_algorithm_contract.py"
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载算法契约门禁模块，拒绝生成无代码归因的回放报告")
    contract_gate = module_from_spec(spec)
    spec.loader.exec_module(contract_gate)
    algorithm_contract = yaml.safe_load(
        (ROOT / "config" / "algorithm_contract.yaml").read_text(encoding="utf-8")
    ) or {}
    # 留出期真实出库流水标签（SKU @ 日期 # 流水ID:业务单号），与「11 条留出标签」口径一致
    holdout_labels = sorted({
        f"{m.sku_code or ''}@{m.occurred_at.date().isoformat()}#{m.id}:{m.biz_no or ''}"
        for m in test if m.occurred_at
    })  # type: ignore[union-attr]
    skus_covered = sorted({str(row[0]) for row in rows})
    min_samples = int(
        ((algorithm_contract.get("statistical_thresholds") or {}).get("min_samples_per_metric")) or 30
    )
    report.update({
        "wmape_pct": round(wmape * 100, 4),
        "mape_pct": round(mape * 100, 4) if mape is not None else None,
        "sample_size": len(holdout_labels),
        "skus_covered": skus_covered,
        "holdout_labels": holdout_labels,
        "min_samples_per_metric_met": len(holdout_labels) >= min_samples,
        "algorithm_params_hash": str(algorithm_contract.get("algorithm_params_hash") or ""),
        "algorithm_code_hash": contract_gate._algorithm_code_hash(),
        "backtest_script_hash": contract_gate._backtest_script_hash(),
        "backtest_metrics_hash": contract_gate._backtest_computation_ast_hash(),
    })

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    JSON_OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    MD_OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"回测完成：{MD_OUT}（{len(lines)} 行）")
    print(f"原始数据：{JSON_OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
