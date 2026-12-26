"""模型升级回归矩阵的确定性校验（不依赖真实 LLM，永远可跑）。

真实模型命中率由 scripts/model_regression.py 在换模型时手动执行；
本测试保证矩阵文件本身结构正确、护栏命中的问法仍映射到预期工具，
防止矩阵文件损坏或护栏配置漂移而无人发现。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

yaml = pytest.importorskip("yaml")

from app.agent.intent_router import _apply_guardrails  # noqa: E402
from app.config import BASE_DIR  # noqa: E402

MATRIX_PATH = BASE_DIR / "config" / "model_regression_matrix.yaml"
INTENT_PATH = BASE_DIR / "config" / "intent_examples.yaml"


def _load(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), path
    return data


def _registered_tool_names() -> set[str]:
    """矩阵里的 expected_tool 必须是真实存在过的工具名（从 intent_examples 键 + 常见内置工具取并集）。"""
    examples = _load(INTENT_PATH).get("tools") or {}
    names = {str(k) for k in examples.keys()}
    names.add("none")  # 无关拒答用例的期望工具：分类器应输出 none
    names |= {
        "query_inventory", "inventory_summary", "stock_movements", "list_records",
        "suggest_waves", "suggest_locations", "suggest_reslot", "suggest_pick_path",
        "suggest_replenishment", "suggest_transfer", "forecast_demand", "forecast_labor",
        "predict_stockout", "predict_fulfillment_risk", "predict_maintenance", "detect_anomalies",
    }
    return names


def test_matrix_structure_and_expected_tools_are_real():
    matrix = _load(MATRIX_PATH)
    cases = matrix.get("cases")
    assert isinstance(cases, list) and len(cases) >= 10
    settings = matrix.get("settings") or {}
    assert 0 < float(settings.get("min_tool_hit_rate", 0)) <= 1
    known = _registered_tool_names()
    for case in cases:
        assert case.get("question"), case
        assert case.get("expected_tool") in known, case
        assert case.get("category"), case


def test_matrix_guardrail_cases_still_map_correctly():
    """护栏覆盖的问法（上架库位/清单兜底）必须仍由确定性护栏命中，防配置漂移。"""
    intent_cfg = _load(INTENT_PATH)
    matrix = _load(MATRIX_PATH)
    cases = matrix.get("cases") or []
    available = sorted(_registered_tool_names())
    guardrail_questions = [c for c in cases if c.get("expected_tool") == "list_records"]
    assert guardrail_questions, "矩阵缺少全菜单兜底问法"
    for case in guardrail_questions:
        mapped, _ = _apply_guardrails(case["question"], None, intent_cfg, available)
        assert mapped == "list_records", f"护栏未命中: {case['question']} -> {mapped}"


def test_model_regression_script_exists():
    """真实模型回归脚本必须存在，否则换模型时无可执行入口。"""
    script = BASE_DIR / "scripts" / "model_regression.py"
    assert script.exists(), "缺少 scripts/model_regression.py"
