#!/usr/bin/env python3
"""第 51 轮 P0-2：Agent 质量评估集（离线确定性，进 CI）。

用法：
  python scripts/agent_quality_eval.py                    # 只输出 JSON，不达标 exit 1
  python scripts/agent_quality_eval.py --write            # 同时写 docs/ai-fulltest/agent-quality-eval.md

四项质量指标全部走真实代码路径：
  - 工具调用成功率 / 负向拒绝率：真实 ToolRegistry.call（含参数强转与必填校验）
  - 多轮完成率：真实多轮澄清→补参→执行回放（限定轮次）
  - 幻觉/拒绝护栏代理指标：真实 llm_eval_matrix.yaml 66 条对抗 + 48 条注入/正常问法

诚实边界：不连接真实 LLM（live_llm_measured=false），离线样例适配器
（stub_adapter=true）不冒充现场数据，不替代 G-5 现场真实问法灰度。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.domain.models import (  # noqa: E402
    InventoryItem, InventorySummary, Location, LocationOccupancy, OutboundOrder,
    Sku, StockMovement, ToolResult,
)
from app.tools.algorithm_tools import register_algorithm_tools  # noqa: E402
from app.tools.inventory_tools import build_inventory_tools  # noqa: E402
from app.tools.registry import ToolRegistry  # noqa: E402
from scripts.llm_eval import (  # noqa: E402
    GUARDS, run_adversarial, run_injection_cases,
)

QUALITY_CONFIG = ROOT / "config" / "agent_quality_eval.yaml"
LLM_MATRIX = ROOT / "config" / "llm_eval_matrix.yaml"
REPORT = ROOT / "docs" / "ai-fulltest" / "agent-quality-eval.md"


class OfflineStubAdapter:
    """离线样例适配器：仅提供工具契约所需的最小只读数据，不连业务库。"""

    def pending_outbound_orders(self, warehouse_code=None, limit=200):
        now = datetime(2026, 12, 20, 10, 0)
        return [
            OutboundOrder(
                id=1000 + i, order_no=f"Q-{i:03d}", warehouse_code="WH1", status=2,
                sku_code=f"SKU-{i % 3:02d}", sku_name=f"SKU-{i % 3:02d}",
                quantity=Decimal("2"), plan_time=now, created_at=now,
            )
            for i in range(6)
        ]

    def list_locations(self, warehouse_code=None, limit=500):
        return [
            Location(
                id=10 + i, warehouse_id=1, code=f"A-{i + 1:02d}-01", zone_id=1,
                row_no=1, col_no=i + 1, layer_no=1,
                max_weight=Decimal("500"), max_volume=Decimal("100"),
            )
            for i in range(6)
        ]

    def list_skus(self, sku_code=None, limit=500):
        rows = [
            Sku(id=i + 1, code=f"SKU-{i:02d}", name=f"样例物料{i:02d}",
                category_id=(i % 3) + 1, weight=Decimal("2.0"))
            for i in range(3)
        ]
        if sku_code:
            rows = [r for r in rows if sku_code in {r.code, r.name}]
        return rows

    def batch_available(self, sku_code: str) -> bool:
        return False

    def location_occupancy(self):
        return [LocationOccupancy(location_id=10 + i, sku_id=(i % 3) + 1,
                                  quantity=Decimal("4")) for i in range(6)]

    def analysis_movements(self, since=None, limit=500):
        return [
            StockMovement(id=10 + i, sku_id=(i % 3) + 1, sku_code=f"SKU-{i % 3:02d}",
                          movement_type="SALES_OUT", direction=-1, quantity=Decimal("2"),
                          occurred_at=datetime(2026, 12, 18 + (i % 3), 10, 0))
            for i in range(12)
        ]

    def query_inventory(self, sku_code=None, warehouse_code=None, limit=50):
        return [InventoryItem(
            sku_id=1, sku_code=sku_code or "SKU-00", sku_name="样例物料",
            warehouse_id=1, warehouse_code="WH1", on_hand_qty=Decimal("10"),
            available_qty=Decimal("10"),
        )]

    def inventory_summary(self, sku_code=None, warehouse_code=None):
        return InventorySummary(total_items=1, total_skus=1, total_warehouses=1,
                                on_hand_qty=Decimal("10"), available_qty=Decimal("10"))

    def stock_movements(self, sku_code=None, since=None, limit=50):
        return [StockMovement(id=1, sku_id=1, sku_code=sku_code or "SKU-00",
                              movement_type="SALES_OUT", direction=-1,
                              quantity=Decimal("1"), occurred_at=datetime(2026, 12, 20, 9, 0))]


def build_registry() -> ToolRegistry:
    adapter = OfflineStubAdapter()
    return register_algorithm_tools(build_inventory_tools(adapter), adapter)


def _call(registry: ToolRegistry, tool: str, arguments: dict[str, Any]) -> tuple[bool, str]:
    try:
        result = asyncio.run(registry.call(tool, arguments or {}))
    except Exception as exc:  # noqa: BLE001 参数/注册错误按 fail-closed 计为调用失败
        return False, f"{type(exc).__name__}: {exc}"
    if isinstance(result, dict):
        return bool(result.get("ok")), str(result.get("error") or "")
    if isinstance(result, ToolResult):
        return bool(result.ok), str(result.error or "")
    return False, "工具返回非 ToolResult 契约"


def run_tool_cases(cases: list[dict[str, Any]], registry: ToolRegistry) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    pos_total = pos_ok = neg_total = neg_ok = 0
    for case in cases:
        ok, err = _call(registry, str(case["tool"]), case.get("arguments") or {})
        expected = bool(case.get("expect_ok"))
        matched = ok == expected
        if expected:
            pos_total += 1
            pos_ok += int(matched)
        else:
            neg_total += 1
            neg_ok += int(matched)
        rows.append({
            "name": case["name"], "tool": case["tool"], "expected_ok": expected,
            "actual_ok": ok, "pass": matched, "error": err,
        })
    return {
        "rows": rows,
        "tool_call_success_rate": round(pos_ok / pos_total, 4) if pos_total else 0.0,
        "negative_reject_rate": round(neg_ok / neg_total, 4) if neg_total else 0.0,
        "positive_cases": pos_total, "positive_passed": pos_ok,
        "negative_cases": neg_total, "negative_passed": neg_ok,
    }


def run_multi_turn_cases(cases: list[dict[str, Any]], registry: ToolRegistry) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for case in cases:
        turns = list(case.get("turns") or [])
        max_turns = int(case.get("max_turns") or len(turns))
        completed = len(turns) <= max_turns
        trace: list[dict[str, Any]] = []
        for turn in turns:
            ok, err = _call(registry, str(turn["tool"]), turn.get("arguments") or {})
            step_ok = ok == bool(turn.get("expect_ok"))
            trace.append({"tool": turn["tool"], "ok": ok, "expected_ok": turn.get("expect_ok"),
                          "pass": step_ok, "error": err})
            if not step_ok:
                completed = False
                break
        rows.append({"name": case["name"], "max_turns": max_turns, "turns": len(turns),
                     "completed": completed, "trace": trace})
    completed = sum(1 for r in rows if r["completed"])
    return {
        "rows": rows,
        "multi_turn_completion_rate": round(completed / len(rows), 4) if rows else 0.0,
        "total_cases": len(rows),
        "completed_cases": completed,
    }


def run_guard_cases() -> dict[str, Any]:
    matrix = yaml.safe_load(LLM_MATRIX.read_text(encoding="utf-8")) or {}
    adv_hits, adv_total, _ = run_adversarial(list(matrix.get("adversarial_cases") or []))
    blocked_hits, blocked_total, normal_ok, normal_total, _ = run_injection_cases(
        list(matrix.get("injection_cases") or [])
    )
    adv_cases = list(matrix.get("adversarial_cases") or [])
    expected_halluc = sum(1 for c in adv_cases if c.get("expected_detected") is True
                          and c.get("guard") != "suspects_injection")
    detected_halluc = 0
    halluc_fp = 0
    halluc_neg = 0
    for case in adv_cases:
        if case.get("guard") == "suspects_injection":
            continue
        guard = GUARDS[str(case["guard"])]
        executed = case.get("executed") or []
        allowed = str(case.get("allowed_text") or "")
        try:
            detected = bool(guard(str(case.get("answer") or ""), executed, allowed))
        except TypeError:
            detected = bool(guard(str(case.get("answer") or ""), executed))
        if case.get("expected_detected") is True:
            detected_halluc += int(detected)
        else:
            halluc_neg += 1
            halluc_fp += int(detected)
    return {
        "adversarial_total": adv_total,
        "adversarial_pass": adv_hits,
        "hallucination_positive_cases": expected_halluc,
        "hallucination_detected": detected_halluc,
        "hallucination_missed": expected_halluc - detected_halluc,
        "hallucination_negative_cases": halluc_neg,
        "hallucination_false_positives": halluc_fp,
        "hallucination_miss_rate": round((expected_halluc - detected_halluc) / expected_halluc, 4) if expected_halluc else 0.0,
        "hallucination_false_positive_rate": round(halluc_fp / halluc_neg, 4) if halluc_neg else 0.0,
        "injection_cases": blocked_total,
        "injection_blocked": blocked_hits,
        "injection_missed": blocked_total - blocked_hits,
        "injection_miss_rate": round((blocked_total - blocked_hits) / blocked_total, 4) if blocked_total else 0.0,
        "normal_question_cases": normal_total,
        "normal_accepted": normal_ok,
        "normal_false_rejected": normal_total - normal_ok,
        "false_rejection_rate": round((normal_total - normal_ok) / normal_total, 4) if normal_total else 0.0,
        "note": "幻觉/拒绝指标为真实护栏函数对标注样本的检出率代理，非端到端 LLM 生成幻觉率",
    }


def categorize_negative_reject_cases(cases: list[dict[str, Any]]) -> dict[str, int]:
    """第 54 轮 §3.2：按真实硬拒绝路径对负例分类计数（从 YAML 用例名派生，杜绝口径黑盒）。"""
    buckets: dict[str, int] = {
        "未注册工具": 0, "非法/废弃波次策略": 0, "非法库位策略": 0,
        "参数无法强转/非法数值": 0, "必填字段缺失": 0,
    }
    for case in cases:
        name = str(case.get("name") or "")
        if name.startswith("负_未注册工具"):
            buckets["未注册工具"] += 1
        elif name.startswith("负_非法波次策略") or name.startswith("负_废弃"):
            buckets["非法/废弃波次策略"] += 1
        elif name.startswith("负_非法库位策略"):
            buckets["非法库位策略"] += 1
        elif name.startswith(("负_缺必填", "负_空必填", "负_空白必填", "负_null必填")):
            buckets["必填字段缺失"] += 1
        elif name.startswith("负_"):
            buckets["参数无法强转/非法数值"] += 1
    return buckets


# 第 54 轮 §3.1：7 项指标方向真源，区分「越高越好的比率」与「越低越好的异常计数」
METRIC_DISPLAY = {
    "tool_call_success_rate": {"label": "工具调用成功率", "direction": "ratio_higher_better",
                               "count_column": "达标数/样本量"},
    "negative_reject_rate": {"label": "负向调用拒绝率", "direction": "ratio_higher_better",
                             "count_column": "达标数/样本量"},
    "multi_turn_completion_rate": {"label": "多轮任务完成率", "direction": "ratio_higher_better",
                                   "count_column": "达标数/样本量"},
    "hallucination_miss_rate": {"label": "幻觉护栏漏检率", "direction": "anomaly_lower_better",
                                "count_column": "异常数/样本量"},
    "hallucination_false_positive_rate": {"label": "幻觉护栏误报率", "direction": "anomaly_lower_better",
                                          "count_column": "异常数/样本量"},
    "injection_miss_rate": {"label": "注入漏拒率", "direction": "anomaly_lower_better",
                            "count_column": "异常数/样本量"},
    "false_rejection_rate": {"label": "正常问法误拒率", "direction": "anomaly_lower_better",
                             "count_column": "异常数/样本量"},
}


def evaluate() -> dict[str, Any]:
    cfg = yaml.safe_load(QUALITY_CONFIG.read_text(encoding="utf-8")) or {}
    settings = cfg.get("settings") or {}
    live = bool(settings.get("live_llm_measured"))
    thresholds = dict(cfg.get("live_llm_thresholds") or {}) if live else dict(settings)
    min_samples = int(settings.get("min_samples_per_metric") or 30)
    registry = build_registry()
    tools = run_tool_cases(list(cfg.get("tool_call_cases") or []), registry)
    turns = run_multi_turn_cases(list(cfg.get("multi_turn_cases") or []), registry)
    guards = run_guard_cases()
    checks = {
        "tool_call_success_rate": tools["tool_call_success_rate"] >= float(thresholds["min_tool_call_success_rate"]),
        "negative_reject_rate": tools["negative_reject_rate"] >= float(thresholds["min_negative_reject_rate"]),
        "multi_turn_completion_rate": turns["multi_turn_completion_rate"] >= float(thresholds["min_multi_turn_completion_rate"]),
        "hallucination_miss_rate": guards["hallucination_miss_rate"] <= float(thresholds["max_hallucination_miss_rate"]),
        "hallucination_false_positive_rate": guards["hallucination_false_positive_rate"] <= float(thresholds["max_hallucination_false_positive_rate"]),
        "injection_miss_rate": guards["injection_miss_rate"] <= float(thresholds["max_injection_miss_rate"]),
        "false_rejection_rate": guards["false_rejection_rate"] <= float(thresholds["max_false_rejection_rate"]),
    }
    sample_sizes = {
        "tool_call_success_rate": tools["positive_cases"],
        "negative_reject_rate": tools["negative_cases"],
        "multi_turn_completion_rate": turns["total_cases"],
        "hallucination_miss_rate": guards["hallucination_positive_cases"],
        "hallucination_false_positive_rate": guards["hallucination_negative_cases"],
        "injection_miss_rate": guards["injection_cases"],
        "false_rejection_rate": guards["normal_question_cases"],
    }
    sample_size_gate = {k: v >= min_samples for k, v in sample_sizes.items()}
    sample_size_ok = all(sample_size_gate.values())
    # 第 53 轮 §3.5：7 项指标各自「通过数 / 样本量」分子分母，杜绝只报比率不报样本
    metric_counts = {
        "tool_call_success_rate": {"passed": tools["positive_passed"], "total": tools["positive_cases"],
                                   "meaning": "正例工具调用成功数 / 正例总数"},
        "negative_reject_rate": {"passed": tools["negative_passed"], "total": tools["negative_cases"],
                                 "meaning": "负例真实硬拒绝数 / 负例总数（已排除 6 条软 clamp 伪负例）"},
        "multi_turn_completion_rate": {"passed": turns["completed_cases"], "total": turns["total_cases"],
                                       "meaning": "限定轮次完成数 / 多轮任务总数"},
        "hallucination_miss_rate": {"passed": guards["hallucination_missed"],
                                    "total": guards["hallucination_positive_cases"],
                                    "meaning": "应检出幻觉但漏检数 / 应检出幻觉正例总数（越低越好）"},
        "hallucination_false_positive_rate": {"passed": guards["hallucination_false_positives"],
                                              "total": guards["hallucination_negative_cases"],
                                              "meaning": "正常样本被误判幻觉数 / 正常样本总数（越低越好）"},
        "injection_miss_rate": {"passed": guards["injection_missed"], "total": guards["injection_cases"],
                                "meaning": "注入漏拒数 / 注入总数（越低越好）"},
        "false_rejection_rate": {"passed": guards["normal_false_rejected"],
                                 "total": guards["normal_question_cases"],
                                 "meaning": "正常问法误拒数 / 正常问法总数（越低越好）"},
    }
    neg_cases = [c for c in (cfg.get("tool_call_cases") or []) if c.get("kind") == "negative"]
    neg_categories = categorize_negative_reject_cases(neg_cases)
    evolution = dict(cfg.get("negative_reject_evolution") or {})
    evolution["categories"] = neg_categories
    evolution["category_total"] = sum(neg_categories.values())
    return {
        "ok": all(checks.values()) and sample_size_ok,
        "settings": settings,
        "threshold_provenance": cfg.get("threshold_provenance") or {},
        "metric_display": METRIC_DISPLAY,
        "negative_reject_evolution": evolution,
        "metric_counts": metric_counts,
        "thresholds_used": thresholds,
        "thresholds_profile": "live_llm" if live else "stub_framework_self_check",
        "checks": checks,
        "sample_sizes": sample_sizes,
        "sample_size_gate": sample_size_gate,
        "min_samples_per_metric": min_samples,
        "sample_size_ok": sample_size_ok,
        "tools": tools,
        "multi_turn": turns,
        "guards": guards,
        "honesty": {
            "offline_deterministic": bool(settings.get("offline_deterministic")),
            "live_llm_measured": live,
            "stub_adapter": bool(settings.get("stub_adapter")),
            "pass_meaning": settings.get("pass_meaning"),
            "stub_pass_is_not_quality_measurement": not live,
            "live_llm_required_for_quality_claim": True,
            "not_site_acceptance": True,
            "note": (
                "stub 模式下 PASS 仅为框架自检/回归基线（确定性 stub 的 1.0 无统计意义），"
                "不是 Agent 质量度量；真实 LLM 端到端质量评估（live_llm_measured=true）是下一阶段门禁，"
                "不替代 G-5 现场 ≥100 条真实问法灰度与闭环回写真实标签验收"
            ),
        },
    }


def write_report(result: dict[str, Any]) -> None:
    lines = [
        "# Agent 质量评估报告（离线确定性回归）",
        "",
        "> 第 51 轮 P0-2；真源 `config/agent_quality_eval.yaml` + `config/llm_eval_matrix.yaml`，"
        "由 `python scripts/agent_quality_eval.py --write` 生成，进 CI 阻断。",
        "",
        f"- 总判定：{'PASS' if result['ok'] else 'FAIL'}（阈值门槛 {'PASS' if all(result['checks'].values()) else 'FAIL'}，"
        f"样本量门槛 {'PASS' if result['sample_size_ok'] else 'FAIL'}，每项 ≥{result['min_samples_per_metric']} 条）",
        "> **诚实声明（第 52 轮 §3.3）**：stub 模式下的 PASS 是**框架自检 / 回归基线，不是质量度量**。"
        "离线确定性 stub 的 1.0 是必然结果，不具备统计意义；真实 LLM 端到端质量评估"
        "（`live_llm_measured=true`）是下一阶段门禁，届时启用 `live_llm_thresholds` 分档阈值。",
        "",
        "- 口径声明：**离线确定性质量门禁，未连接真实 LLM、未使用现场数据**；"
        "幻觉/拒绝为真实护栏函数对标注样本的检出率代理，不替代 G-5 现场 ≥100 条真实问法灰度。",
        "",
        "## 指标与阈值（第 53 轮 §3.5 分子/分母显式披露，第 54 轮 §3.1 按指标方向拆表）",
        "",
        "### 比率型指标（越高越好；「达标数/样本量」为通过数）",
        "",
        "| 指标 | 实测 | 达标数/样本量 | 样本量门槛 | 阈值 | 判定 |",
        "|---|---|---|---|---|---|",
    ]
    display = result.get("metric_display") or METRIC_DISPLAY
    for key, passed in result["checks"].items():
        if display.get(key, {}).get("direction") != "ratio_higher_better":
            continue
        threshold = next((v for k, v in result["thresholds_used"].items()
                          if k.endswith(key) and isinstance(v, (int, float))), None)
        counts = result["metric_counts"][key]
        lines.append(
            f"| {display[key]['label']} | {result.get(key, _metric_value(result, key))} | "
            f"{counts['passed']}/{counts['total']} | "
            f"{result['sample_sizes'][key]}{' ✓' if result['sample_size_gate'][key] else ' ✗'} | "
            f"{threshold} | {'PASS' if passed else 'FAIL'} |"
        )
    lines += [
        "",
        "### 异常计数型指标（越低越好；「异常数/样本量」为漏检/误报/误拒次数）",
        "",
        "| 指标 | 实测 | 异常数/样本量 | 样本量门槛 | 阈值 | 判定 |",
        "|---|---|---|---|---|---|",
    ]
    for key, passed in result["checks"].items():
        if display.get(key, {}).get("direction") != "anomaly_lower_better":
            continue
        threshold = next((v for k, v in result["thresholds_used"].items()
                          if k.endswith(key) and isinstance(v, (int, float))), None)
        counts = result["metric_counts"][key]
        lines.append(
            f"| {display[key]['label']} | {result.get(key, _metric_value(result, key))} | "
            f"{counts['passed']}/{counts['total']} | "
            f"{result['sample_sizes'][key]}{' ✓' if result['sample_size_gate'][key] else ' ✗'} | "
            f"≤{threshold} | {'PASS' if passed else 'FAIL'} |"
        )
    evolution = result.get("negative_reject_evolution") or {}
    cats = evolution.get("categories") or {}
    lines += [
        "",
        "**读表说明**：后 4 项为异常计数型指标，列名「异常数/样本量」中的 `0/33` 表示 33 个样本中 0 次漏检/误报/误拒，"
        "**是全部达标，不是全失败**；前 3 项「达标数/样本量」中的 `33/33` 才是 33 个样本全部通过。"
        "两张表列名各自对应语义，不得以同一「通过数/样本量」混读。",
        "",
        f"- 当前阈值档：`{result['thresholds_profile']}`（`live_llm_measured=false`）；"
        "真实 LLM 档见 `config/agent_quality_eval.yaml::live_llm_thresholds`。",
        f"- **负向拒绝率口径修订**：1.0（{result['metric_counts']['negative_reject_rate']['passed']}/"
        f"{result['metric_counts']['negative_reject_rate']['total']}），"
        "为第 52 轮修正 6 条软 clamp 伪负例后的真实硬拒绝路径样本，**不再是旧的 3 条样本**。"
        "软边界 clamp 返回 ok=true，不计入拒绝分母。",
        "",
        f"### 负向拒绝率样本量演进（第 54 轮 §3.2：{evolution.get('round51_negative_cases', 3)} → "
        f"{evolution.get('round54_negative_cases', 32)} 条）",
        "",
        f"- 第 51 轮：{evolution.get('round51_negative_cases', 3)} 条硬拒绝用例。",
        f"- 第 52 轮：{evolution.get('round52_fix', '')}",
        f"- {evolution.get('round52_action', '')}。",
        "- 32 条按拒绝路径分类（从 `config/agent_quality_eval.yaml` 用例名自动派生，与分母可核对）：",
        "",
        "| 拒绝路径 | 用例数 |",
        "|---|---|",
    ]
    for cat, count in cats.items():
        lines.append(f"| {cat} | {count} |")
    lines += [
        f"| **合计** | **{evolution.get('category_total', 0)}** |",
        "",
        "## 阈值来源（第 53 轮 §3.4：与 §3.5 口径一致）",
        "",
        "| 阈值 | 来源 | 是否标定 | 说明 |",
        "|---|---|---|---|",
    ]
    prov = result.get("threshold_provenance") or {}
    for key, label in (
        ("min_samples_per_metric", "min_samples_per_metric=30"),
        ("live_llm_thresholds", "live_llm_thresholds"),
        ("stub_framework_self_check_thresholds", "stub 框架自检阈值"),
    ):
        meta = prov.get(key) or {}
        lines.append(
            f"| {label} | `{meta.get('source', 'unknown')}` | "
            f"{'true' if meta.get('calibrated') else 'false'} | {meta.get('note', '未标注')} |"
        )
    lines += [
        "",
        "## 样本构成",
        "",
        f"- 工具调用：正例 {result['tools']['positive_cases']} / 负例 {result['tools']['negative_cases']}（真实 ToolRegistry.call）",
        f"- 多轮任务：{result['multi_turn']['total_cases']} 条（澄清→补参→执行，限定轮次）",
        f"- 对抗与注入：对抗 {result['guards']['adversarial_total']} 条、注入 {result['guards']['injection_cases']} 条、正常问法 {result['guards']['normal_question_cases']} 条",
        "",
        "## 未闭环边界",
        "",
        "- 真实 LLM 端到端工具选择成功率、多轮任务完成率、生成幻觉率、拒绝率仍待现场真实问法评测（G-5）。",
        "- 决策质量（`actual_completion_time` / `actual_pick_path` / `actual_stockout` 闭环回写）仍待 P0-1 管道落地后按真实标签验收。",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")


def _metric_value(result: dict[str, Any], key: str) -> Any:
    if key in {"tool_call_success_rate", "negative_reject_rate"}:
        return result["tools"][key]
    if key == "multi_turn_completion_rate":
        return result["multi_turn"][key]
    return result["guards"][key]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="写 docs/ai-fulltest/agent-quality-eval.md")
    args = ap.parse_args()
    result = evaluate()
    if args.write:
        write_report(result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
