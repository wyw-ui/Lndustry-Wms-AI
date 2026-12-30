#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""半年（180 天）合成数据全链路演练 —— SYNTHETIC_REHEARSAL_ONLY。

用途（严格限定）：
- 在无现场条件的阶段，用确定性种子的合成数据提前跑通「预测质量关口 → 下游建议 →
  波次策略 → 仿真 → 物理孪生 → SOP 影子统计」全链路，暴露算法与契约缺陷；
- 输出可复跑、带种子与数据哈希的演练报告，用于对比代码版本间的行为差异。

严禁用途（机器断言锁死）：
- 不得冒充 G-3 ≥20 条真实任务回放、G-4 ≥8 周真实历史回测、G-5 ≥100 条真实问法盲评；
- 不得点亮 decision_usable / release_allowed / U1~U5 upgrade_ready；
- 不得写入 config/release_gate.json、acceptance/ 或任何现场证据链；
- 不得据此宣称现场精度、误拦率、OEE/库存/履约收益。

用法：
  cd wms-ai-agent && python scripts/synthetic_half_year_rehearsal.py
  python scripts/synthetic_half_year_rehearsal.py --days 180 --seed 20261230
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from app.agent.sop_enforcement import (  # noqa: E402
    enforcement_mode,
    probe_sop_enforcement,
)
from app.algorithms.forecast_quality import (  # noqa: E402
    apply_degradation,
    evaluate_forecast_quality,
)
from app.algorithms.intelligence import forecast_demand  # noqa: E402
from app.algorithms.params import load_algorithm_params  # noqa: E402
from app.algorithms.wave import suggest_waves  # noqa: E402
from app.domain.models import OutboundOrder  # noqa: E402
from synthetic_stress_test import (  # noqa: E402
    BASE,
    make_devices,
    make_locations,
    make_movements,
    make_orders,
    make_skus,
)

GENERATOR_VERSION = "1.0.0"
OUT_DIR = ROOT / "docs" / "ai-fulltest"
OUT_FILE = OUT_DIR / "SYNTHETIC_REHEARSAL_ONLY_half_year.json"

_BOUNDARY = {
    "data_source": "synthetic",
    "synthetic": True,
    "synthetic_rehearsal_only": True,
    "decision_usable": False,
    "release_allowed": False,
    "upgrade_ready": False,
    "evidence_chain_eligible": False,
    "disclaimer": (
        "合成数据仅用于框架弹性与全链路演练，不是客户真实数据、不是现场精度承诺，"
        "不得替代 G-3/G-4/G-5 现场取证、U1~U5 影子样本或人工签字。"
    ),
    "forbidden_uses": [
        "G-3 ≥20 条真实任务回放",
        "G-4 ≥8 周真实历史回测",
        "G-5 ≥100 条真实问法误拦率盲评",
        "U1~U5 影子强制升级闸门",
        "config/release_gate.json 任何 evidence_ref",
    ],
}


def _digest(obj: Any) -> str:
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def assert_synthetic_isolation(payload: dict[str, Any]) -> dict[str, Any]:
    """硬断言：合成演练产物不得携带任何会被误读为现场通过的语义。"""
    forbidden = {"decision_usable": True, "release_allowed": True, "upgrade_ready": True,
                 "evidence_chain_eligible": True}
    violations: list[str] = []

    def walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                here = f"{path}.{key}" if path else str(key)
                if key in forbidden and value is True:
                    violations.append(f"{here}=true")
                if key == "data_source" and value != "synthetic":
                    violations.append(f"{here}={value!r}")
                if key == "synthetic" and value is not True:
                    violations.append(f"{here}={value!r}")
                walk(value, here)
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                walk(item, f"{path}[{idx}]")

    walk(payload, "")
    if violations:
        raise AssertionError("合成演练隔离失败：" + ", ".join(violations[:10]))
    return {"ok": True, "checked_flags": sorted(forbidden), "violations": []}


def _forecast_regimes(days: int, seed: int) -> dict[str, Any]:
    """180 天 × 3 种生成机制：验证质量关口对趋势/阶跃/不可预测尖峰的降级行为。"""
    skus = make_skus(30)
    forecast_cfg = load_algorithm_params().get("forecast") or {}
    out: dict[str, Any] = {}
    for regime in ("trend_seasonal", "step", "spike"):
        movements = make_movements(skus, days=days, seed=seed, regime=regime)
        quality = evaluate_forecast_quality(movements, BASE, params=forecast_cfg)
        # 与工具层 _quality_gated_forecasts 同源：forecast_demand → evaluate → apply_degradation
        rows = forecast_demand(movements, skus[0].code, days=14, params=forecast_cfg, as_of=BASE)
        gated = apply_degradation(rows, quality, movements, BASE)
        out[regime] = {
            "movement_count": len(movements),
            "quality_gate_layer": "algorithm_core_same_as_tool_layer",
            "quality_status": quality.get("status"),
            "quality_degraded": bool(quality.get("degraded")),
            "low_confidence_sku_count": sum(
                1 for row in (quality.get("by_sku") or []) if row.get("confidence") == "low"
            ),
            "gated_rows": len(gated),
            "gated_decision_usable_count": sum(1 for r in gated if r.get("decision_usable")),
            "degraded": bool(quality.get("degraded")),
            "mape": quality.get("mape"),
            "wmape": quality.get("wmape"),
        }
    return out


def _wave_and_simulation(days: int, seed: int) -> dict[str, Any]:
    """周批次波次策略对比 + 物理仿真 + TwinValidator 字段级预检。"""
    locations = make_locations(180, warehouses=2)
    skus = make_skus(40)
    devices = make_devices(8, warehouses=2)
    coords = {
        loc.code: (float(loc.row_no or 0), float(loc.col_no or 0))
        for loc in locations if loc.row_no is not None and loc.col_no is not None
    }
    weekly_batches = max(1, days // 7)
    wave_rows: list[dict[str, Any]] = []
    for week in range(min(4, weekly_batches)):
        orders = make_orders(48, locations, skus, seed + week * 101)
        auto = suggest_waves(orders, location_coords=coords, strategy="AUTO")
        savings = suggest_waves(orders, location_coords=coords, strategy="SAVINGS")
        wave_rows.append({
            "week_index": week + 1,
            "order_count": len(orders),
            "urgent_order_count": sum(1 for o in orders if o.priority == 1),
            "auto_wave_count": len(auto),
            "savings_wave_count": len(savings),
        })

    sample_orders: list[OutboundOrder] = make_orders(48, locations, skus, seed + 999)
    try:
        from app.simulation.engine import run_simulation  # noqa: PLC0415
        sim: dict[str, Any] = run_simulation(
            orders=sample_orders, locations=locations, devices=devices,
            warehouse_code="WH1", wave_strategy="AUTO", seed=seed,
        )
        simulation_block = {
            "status": sim.get("status"),
            "durations_reliable": (sim.get("metrics") or {}).get("durations_reliable"),
            "breakdown_injected": (sim.get("data_source") or {}).get("breakdown_injected"),
            "assumptions_count": len((sim.get("data_source") or {}).get("assumptions") or []),
        }
    except ImportError as exc:
        # 缺依赖时显式声明仿真不可用，绝不伪造仿真结果或耗时指标。
        simulation_block = {
            "status": "unavailable_missing_dependency",
            "detail": f"{type(exc).__name__}: {exc}",
            "decision_usable": False,
        }
    try:
        from app.twin.validator import validate_suggestion_pre_approval  # noqa: PLC0415
        twin = validate_suggestion_pre_approval(
            {"suggestion_type": "replenishment",
             "data": [{"on_hand": 10, "suggested_qty": 5,
                       "projected_demand_during_lead_time": 40}]},
            field_only=True,
        )
        twin_block = {
            "status": twin.get("status"),
            "auto_execution_allowed": twin.get("auto_execution_allowed"),
            "human_approval_required": twin.get("human_approval_required"),
            "unavailable_policy": twin.get("unavailable_policy"),
        }
    except ImportError as exc:
        twin_block = {
            "status": "unavailable_missing_dependency",
            "detail": f"{type(exc).__name__}: {exc}",
            "decision_usable": False,
            "human_approval_required": True,
        }
    return {
        "weekly_batches_in_half_year": weekly_batches,
        "sampled_weeks": wave_rows,
        "simulation": simulation_block,
        "twin_field_check": twin_block,
        "approve_queue_note": (
            "算法层 auto_approve_allowed 仅表示允许进入人工审批队列，"
            "requires_confirmation=true 恒定，不是自动审批授权。"
        ),
    }


def _sop_shadow_rehearsal() -> dict[str, Any]:
    """仅验证影子统计口径与恒假审批语义；绝不写入升级闸门计数或置 U1~U5 为 met。"""
    cases = [
        {"question": "预测缺货并建议补货", "tools": ["query_inventory", "stock_movements",
         "forecast_demand", "suggest_replenishment"], "intent": "suggest_replenishment"},
        {"question": "生成波次建议", "tools": ["suggest_waves"], "intent": "suggest_waves"},
        {"question": "预测缺货并建议补货", "tools": ["query_inventory"],
         "intent": "suggest_replenishment"},
    ]
    probes: list[dict[str, Any]] = []
    for case in cases:
        probe = probe_sop_enforcement(
            case["question"], case["tools"], intent_tool=case["intent"], record=False
        )
        probes.append({
            "question": case["question"],
            "executed_tools": case["tools"],
            "effective_mode": (probe or {}).get("effective_mode"),
            "matched_sop": (probe or {}).get("matched_sop"),
            "would_block": (probe or {}).get("would_block"),
            "auto_approval_allowed": (probe or {}).get("auto_approval_allowed"),
            "human_approval_required": (probe or {}).get("human_approval_required"),
            "recorded_to_shadow_stats": (probe or {}).get("recorded_to_shadow_stats"),
        })
    return {
        "configured_enforcement_mode": enforcement_mode(),
        "probes": probes,
        "all_auto_approval_false": all(
            p["auto_approval_allowed"] is False for p in probes
        ),
        "all_not_recorded_to_shadow_stats": all(
            p["recorded_to_shadow_stats"] is False for p in probes
        ),
        "shadow_days": 0,
        "matched_samples": 0,
        "upgrade_ready": False,
        "note": "合成请求不进入 SHADOW_STATS，不计入 U1 影子样本与误拦率。",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="半年合成数据全链路演练（不得充当现场证据）")
    parser.add_argument("--days", type=int, default=180)
    parser.add_argument("--seed", type=int, default=20261230)
    args = parser.parse_args()
    if args.days < 30:
        raise SystemExit("--days 至少 30 天，半年口径默认 180 天")

    movements = make_movements(make_skus(30), days=args.days, seed=args.seed)
    dataset_sha256 = _digest({
        "days": args.days, "seed": args.seed, "generator_version": GENERATOR_VERSION,
        "movement_count": len(movements),
        "first": str(movements[0]), "last": str(movements[-1]),
    })
    payload: dict[str, Any] = {
        **_BOUNDARY,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "generator_version": GENERATOR_VERSION,
        "days": args.days,
        "seed": args.seed,
        "dataset_sha256": dataset_sha256,
        "forecast_quality_regimes": _forecast_regimes(args.days, args.seed),
        "wave_simulation_twin": _wave_and_simulation(args.days, args.seed),
        "sop_shadow_rehearsal": _sop_shadow_rehearsal(),
    }
    payload["isolation_check"] = assert_synthetic_isolation(payload)
    payload["report_sha256"] = _digest(payload)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    print(f"[SYNTHETIC_REHEARSAL_ONLY] {args.days} 天合成演练完成：{OUT_FILE}")
    print(f"dataset_sha256={dataset_sha256}  report_sha256={payload['report_sha256']}")
    print("边界：decision_usable=false / release_allowed=false / upgrade_ready=false；"
          "不得替代 G-3/G-4/G-5 现场取证。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
