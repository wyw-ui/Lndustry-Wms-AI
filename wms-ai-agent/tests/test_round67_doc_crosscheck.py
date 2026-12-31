"""第 67 轮：六份当前态文档交叉核对口径的机器锁定（pytest 数 / 对抗集 / 撤回旧值 / 幂等 / 覆盖脚本 / 降级阈值）。"""
from __future__ import annotations

import re

import yaml

from app.algorithms.wave import evaluate_savings_demotion

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OVERVIEW = DOCS / "WMS-AI全能力总览.md"
EVIDENCE = DOCS / "当前评测与证据基线.md"
ASSUMPTIONS = DOCS / "算法假设与业务确认清单.md"
INTERFACES = DOCS / "接口总览.md"


def test_pytest_count_is_consistent_across_active_docs():
    """总览 4 处与当前评测统一为当期实测，历史批次仅作历史标注。"""
    overview = OVERVIEW.read_text(encoding="utf-8")
    evidence = EVIDENCE.read_text(encoding="utf-8")
    assert overview.count("881 passed") == 4
    assert "464 passed" not in overview and "464 passed" not in evidence
    assert "697 passed" not in evidence and "703 passed" not in evidence and "714 passed" not in evidence
    assert "历史批次 388 / 464" in overview
    # 当前评测基线中的当期实测数字随全量测试增长，只锁定格式而不硬编码历史批次值
    assert re.search(r"\d+ passed, 1 warning", evidence)
    builder = (ROOT / "scripts/docgen/build_doc.py").read_text(encoding="utf-8")
    assert "'PYTEST_COUNT', '721'" in builder


def test_adversarial_66_equals_four_layer_46_plus_chinese_proper_noun_20():
    """66/66 与 46/46 不是冲突：66 = 四层白名单 46 + 中文专名 20（真源 llm_eval_matrix.yaml）。"""
    matrix = yaml.safe_load((ROOT / "config/llm_eval_matrix.yaml").read_text(encoding="utf-8"))
    cases = matrix["adversarial_cases"]
    cn = [c for c in cases if c["name"].startswith("中文专名_")]
    assert len(cases) == 66
    assert len(cn) == 20
    assert len(cases) - len(cn) == 46
    assert sum(1 for c in cn if c["expected_detected"]) == 10
    assert sum(1 for c in cn if not c["expected_detected"]) == 10

    overview = OVERVIEW.read_text(encoding="utf-8")
    evidence = EVIDENCE.read_text(encoding="utf-8")
    assumptions = ASSUMPTIONS.read_text(encoding="utf-8")
    for text in (overview, evidence, assumptions):
        assert "66/66" in text
        assert "46" in text and "20" in text
    assert "46 + 20 = 66" in overview or "46 + 20" in overview
    assert "防幻觉四层对抗集 66/66" not in evidence


def test_withdrawn_mape_89_only_remains_in_retraction_audit():
    """已撤回旧值 79.1% / 90.9% / 89.0% 不得出现在其他活动文档。"""
    evidence = EVIDENCE.read_text(encoding="utf-8")
    assert "历史数字撤回审计记录" in evidence
    assert "79.1%" in evidence and "90.9%" in evidence and "89.0%" in evidence
    for doc in DOCS.glob("*.md"):
        text = doc.read_text(encoding="utf-8")
        if doc != EVIDENCE:
            assert "MAPE 89%" not in text, doc.name
            assert "79.1%" not in text and "90.9%" not in text, doc.name
            assert "89.0%" not in text, doc.name

    assumptions = ASSUMPTIONS.read_text(encoding="utf-8")
    row1 = next(line for line in assumptions.splitlines() if line.startswith("| 1 | 需求预测区间 |"))
    assert "历史旧值已撤回" in row1 and "撤回审计记录" in row1
    assert "18.7%" in row1 and "21.5%" in row1
    assert "1.572" in row1 and "decision_usable=false" in row1


def test_interface_overview_renders_execution_idempotency_scope():
    """接口总览必须按 api-contract.json 渲染 executionIdempotency，避免误读为全端点幂等。"""
    text = INTERFACES.read_text(encoding="utf-8")
    assert "`supported`: `true`" in text
    assert '`scope`: ["wmsAiExecution.create"]' in text
    assert "仅覆盖该端点，不代表全端点统一幂等" in text
    assert "不覆盖 `wmsInventory.refreshTotal`" in text
    assert "不覆盖 `wmsWave.addWave / wmsRack3D.createTask`" in text


def test_two_coverage_scripts_coexist_with_distinct_roles():
    """test_coverage_report.py（分类统计）与 core_algorithm_coverage.py（行覆盖率）并存。"""
    evidence = EVIDENCE.read_text(encoding="utf-8")
    overview = OVERVIEW.read_text(encoding="utf-8")
    for text in (evidence, overview):
        assert "scripts/test_coverage_report.py" in text
        assert "scripts/core_algorithm_coverage.py" in text
    assert "非代码行覆盖率" in evidence
    assert "87.28%" in evidence


def test_savings_demotion_is_consecutive_per_batch_strictly_over_10():
    """6%-18% 劣化中仅连续 ≥2 批各自 >10% 触发降级，6% 批次不触发。"""
    assert evaluate_savings_demotion({"150": 6.0, "300": 12.0})["demoted"] is False
    assert evaluate_savings_demotion({"150": 12.0, "300": 15.0})["demoted"] is True
    assumptions = ASSUMPTIONS.read_text(encoding="utf-8")
    overview = OVERVIEW.read_text(encoding="utf-8")
    for text in (assumptions, overview):
        assert "连续 ≥2 个批次各自严格 >10%" in text
        assert "6% 批次不触发" in text
