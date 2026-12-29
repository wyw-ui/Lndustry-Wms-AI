"""P3-7 测试覆盖度量化报告：按类别给出当前批次真实用例数。

不把"500 passed"笼统当覆盖度；明确拆分：
- 算法边界用例
- 执行器幂等/并发/黑名单用例
- 防幻觉四层各自用例（源码引用计数 + 对抗集用例数）
- 混沌用例（DB 断、LLM 超时、API 5xx、断连/取消、并发冲突）
- 其余工程回归

用法：python scripts/test_coverage_report.py [--write]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

CATEGORIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("算法边界", (
        "test_algorithms", "test_algorithm_backtest", "test_algorithm_review",
        "test_intelligence", "test_mapf", "test_jobasrp", "test_simulation",
        "test_forecast_ml", "test_reslot_and_mock_api", "test_round35_review_fixes",
        "test_round36_review_fixes", "test_round37_review_fixes",
    )),
    ("执行器幂等与并发", (
        "test_api_executor", "test_executor_safety", "test_execution_trace",
        "test_approval_flow", "test_audit", "test_staleness",
        "test_suggestion_identity", "test_event_queue", "test_archive",
    )),
    ("防幻觉与对抗", (
        "test_answer_no_hallucination", "test_llm_eval", "test_model_regression_matrix",
        "test_argument_guard", "test_registry", "test_hardening",
    )),
    ("安全与权限", ("test_security_auth",)),
    ("OCR与单据核对", ("test_ocr", "test_reconciliation")),
    ("配置与契约", (
        "test_api_contract", "test_architecture", "test_display_values",
        "test_field_labels_config", "test_intent_examples_config",
        "test_list_query_aliases", "test_round38_p3_closure",
    )),
)
CHAOS_KEYWORDS = (
    "timeout", "5xx", "500", "503", "fail_closed", "failure", "cancel", "disconnect",
    "conflict", "retry", "chaos", "down", "unavailable", "exception",
    "race", "concurrent", "forbidden", "idempotent", "rollback",
)
LAYER_GUARDS: dict[str, tuple[str, ...]] = {
    "第一层·数字白名单": ("has_hallucinated_number",),
    "第二层·实体词表": ("has_hallucinated_entity",),
    "第三层·状态枚举": ("has_contradictory_status", "has_contradictory_order_status"),
    "第四层·上下文与绑定": (
        "has_hallucinated_context", "has_hallucinated_binding",
        "has_hallucinated_warehouse_binding",
    ),
}


def collect_node_ids() -> list[str]:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"pytest 收集失败：\n{proc.stderr[-2000:]}")
    return [
        line.strip() for line in proc.stdout.splitlines()
        if line.strip().startswith("tests/") and "::" in line
    ]


def classify(node_ids: list[str]) -> dict[str, Any]:
    by_category: dict[str, list[str]] = defaultdict(list)
    chaos: list[str] = []
    for node in node_ids:
        file_part = node.split("::", 1)[0].replace("\\", "/")
        stem = Path(file_part).stem
        matched = "其它工程回归"
        for name, prefixes in CATEGORIES:
            if any(stem == p or stem.startswith(p) for p in prefixes):
                matched = name
                break
        by_category[matched].append(node)
        low = node.lower()
        if any(word in low for word in CHAOS_KEYWORDS):
            chaos.append(node)
    return {
        "total_collected": len(node_ids),
        "by_category": {name: {"count": len(by_category[name]), "examples": by_category[name][:5]}
                        for name, *_ in CATEGORIES} | {
            "其它工程回归": {"count": len(by_category["其它工程回归"]),
                         "examples": by_category["其它工程回归"][:5]}
        },
        "chaos_cases": {"count": len(chaos), "examples": chaos[:10]},
    }


def hallucination_layer_counts() -> dict[str, Any]:
    """源码引用计数 + config/llm_eval_matrix.yaml 对抗用例守卫分布。"""
    tests_dir = ROOT / "tests"
    source_hits: dict[str, int] = {}
    for layer, guards in LAYER_GUARDS.items():
        count = 0
        for path in tests_dir.glob("test_*.py"):
            text = path.read_text(encoding="utf-8", errors="ignore")
            count += sum(len(re.findall(rf"\b{re.escape(guard)}\b", text)) for guard in guards)
        source_hits[layer] = count
    matrix = yaml.safe_load((ROOT / "config" / "llm_eval_matrix.yaml").read_text(encoding="utf-8")) or {}
    by_guard: Counter[str] = Counter()
    for case in matrix.get("adversarial_cases") or []:
        if isinstance(case, dict):
            by_guard[str(case.get("guard") or "")] += 1
    adversarial_by_layer = {
        layer: sum(by_guard[g] for g in guards) for layer, guards in LAYER_GUARDS.items()
    }
    return {
        "source_reference_hits_by_layer": source_hits,
        "adversarial_cases_by_layer": adversarial_by_layer,
        "adversarial_total": sum(adversarial_by_layer.values()),
    }


def build_report() -> dict[str, Any]:
    nodes = collect_node_ids()
    return {
        "batch": "当前批次（与 docs/当前评测与证据基线.md 同步）",
        "metric_definition": "pytest --collect-only 用例数分类统计 + 防幻觉守卫源码引用与对抗集分布；非代码行覆盖率",
        "collection": classify(nodes),
        "hallucination_layers": hallucination_layer_counts(),
        "historical_batches_note": (
            "文档 1.3 节的 14/14、29/29 为历史批次专项验收数，不代表当前批次全量覆盖；"
            "当前批次以本报告的 collect 数与分类数为准。"
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", help="写入 docs/测试覆盖度量化报告.md")
    args = parser.parse_args()
    report = build_report()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.write:
        c = report["collection"]
        lines = [
            "# 测试覆盖度量化报告（当前批次）",
            "",
            f"- 批次：{report['batch']}",
            f"- 统计口径：{report['metric_definition']}",
            f"- 全量收集用例数：**{c['total_collected']}**",
            "",
            "## 分类用例数",
            "",
            "| 分类 | 用例数 | 示例（前 5 条） |",
            "| --- | ---: | --- |",
        ]
        for name, item in c["by_category"].items():
            lines.append(f"| {name} | {item['count']} | {', '.join(item['examples'][:2])} |")
        lines.extend([
            "",
            f"- 混沌/故障路径用例：**{c['chaos_cases']['count']}**"
            "（含超时、5xx、断连、并发冲突、幂等重放、黑名单/阻断）",
            "",
            "## 防幻觉四层各自用例",
            "",
            "| 层级 | 源码引用次数 | 对抗集用例数 |",
            "| --- | ---: | ---: |",
        ])
        h = report["hallucination_layers"]
        for layer, hits in h["source_reference_hits_by_layer"].items():
            lines.append(f"| {layer} | {hits} | {h['adversarial_cases_by_layer'][layer]} |")
        lines.extend([
            "",
            f"对抗集用例总数：{h['adversarial_total']}（`scripts/llm_eval.py` 实跑结果见 `docs/llm评测报告.md`）",
            "",
            "## 口径边界",
            "",
            report["historical_batches_note"],
            "核心算法真实行覆盖率（标准库 trace + 字节码 co_lines，无需 pytest-cov）见"
            "《核心算法行覆盖率报告.md》（脚本 scripts/core_algorithm_coverage.py）；"
            "本环境无 PyPI 可达性，不虚报 pytest-cov 行覆盖率数字。",
            "",
        ])
        out = ROOT / "docs" / "测试覆盖度量化报告.md"
        out.write_text("\n".join(lines), encoding="utf-8")
        print(f"\n已写入 {out}")


if __name__ == "__main__":
    main()
