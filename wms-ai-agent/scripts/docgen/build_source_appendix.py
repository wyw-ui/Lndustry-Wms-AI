# -*- coding: utf-8 -*-
"""生成《核心算法完整源码》附录：与总览的节选片段不同，这里不截断。"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # wms-ai-agent
OUTPUT = ROOT / "docs" / "核心算法完整源码.md"

SPEC: dict[str, list[str]] = {
    "app/algorithms/wave.py": [
        "_distance", "_order_distance", "_capacity_ok", "_similarity",
        "_self_over_capacity_reason", "self_over_capacity_order_ids",
        "_greedy_batches", "_savings_batches", "_seed_batches", "suggest_waves",
    ],
    "app/analytics/objective.py": ["wave_objective"],
    "app/algorithms/slotting.py": ["_sku_volume", "_risk_penalty", "suggest_locations"],
    "app/algorithms/reslot.py": ["_distance", "suggest_reslot"],
    "app/algorithms/intelligence.py": [
        "forecast_demand", "_in_transit_summary", "predict_stockout",
        "suggest_replenishment", "suggest_transfer", "forecast_labor",
        "detect_anomalies", "predict_fulfillment_risk", "predict_maintenance",
        "suggest_pick_path", "_nearest_route", "_aisle_route",
    ],
    "app/simulation/engine.py": ["run_simulation"],
    "app/simulation/mapf.py": ["plan_mapf"],
    "app/simulation/jobasrp.py": ["solve_jobasrp"],
    "app/agent/render.py": [
        "has_hallucinated_number", "has_hallucinated_entity",
        "has_contradictory_status", "collect_warnings",
    ],
    "app/audit/executor.py": ["ApiExecutor"],
}

TITLES = {
    "app/algorithms/wave.py": "波次组合算法",
    "app/analytics/objective.py": "波次收益函数（漏单口径与权重）",
    "app/algorithms/slotting.py": "库位分配算法",
    "app/algorithms/reslot.py": "货位重排算法",
    "app/algorithms/intelligence.py": "预测/风险/路径算法",
    "app/simulation/engine.py": "离散事件仿真",
    "app/simulation/mapf.py": "MAPF 时序拥堵",
    "app/simulation/jobasrp.py": "JOBASRP 联合建模",
    "app/agent/render.py": "防幻觉渲染与告警汇总",
    "app/audit/executor.py": "真实 API 执行器",
}


def extract(path: str, names: list[str]) -> list[dict[str, object]]:
    src = (ROOT / path).read_text(encoding="utf-8")
    lines = src.splitlines()
    tree = ast.parse(src)
    found: dict[str, dict[str, object]] = {}
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if node.name not in names:
            continue
        start = node.lineno
        for deco in getattr(node, "decorator_list", []):
            start = min(start, deco.lineno)
        end = node.end_lineno or start
        found[node.name] = {
            "name": node.name,
            "start": start,
            "end": end,
            "text": "\n".join(line.rstrip() for line in lines[start - 1:end]),
        }
    return [found[name] for name in names if name in found]


def main() -> None:
    out: list[str] = [
        "# 核心算法完整源码附录",
        "",
        "> 自动生成：`python scripts/docgen/build_source_appendix.py`。",
        "> 与《WMS-AI全能力总览.md》的节选片段不同，本附录**不截断**，便于逐行审查。",
        "> 真实源码路径与行号以本文件标注为准；代码更新后重新生成，不手改。",
        "",
    ]
    for path, names in SPEC.items():
        out.append(f"## {TITLES.get(path, path)}")
        out.append("")
        out.append(f"**源码文件**：`wms-ai-agent/{path}`")
        out.append("")
        for item in extract(path, names):
            out.append(f"### `{item['name']}`（{item['start']}-{item['end']} 行）")
            out.append("")
            out.append("```python")
            out.append(str(item["text"]))
            out.append("```")
            out.append("")
    OUTPUT.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
    print(f"生成：{OUTPUT}  行数={len(OUTPUT.read_text(encoding='utf-8').splitlines())}")


if __name__ == "__main__":
    main()
