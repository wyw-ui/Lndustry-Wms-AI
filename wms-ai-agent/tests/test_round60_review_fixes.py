"""第 60 轮：总览源码片段实时化与 P0-B/C/E/F/G/I 口径闭环回归门禁。"""
from __future__ import annotations

import importlib.util
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OVERVIEW = ROOT / "docs" / "WMS-AI全能力总览.md"


def _live_snippets() -> dict[str, dict[str, dict]]:
    spec = importlib.util.spec_from_file_location(
        "_r60_extract_code", ROOT / "scripts" / "docgen" / "extract_code.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cache = json.loads((ROOT / "scripts" / "docgen" / "code_snippets.json").read_text(encoding="utf-8"))
    prev = Path.cwd()
    os.chdir(ROOT)
    try:
        return {
            path: mod.extract_all(path, set(entries.keys()))
            for path, entries in cache.items()
        }
    finally:
        os.chdir(prev)


def test_overview_all_source_snippets_match_live_code():
    """系统性根因：总览所有源码片段必须逐字等于当前源码 AST 实时抽取，杜绝缓存漂移。"""
    text = OVERVIEW.read_text(encoding="utf-8")
    live = _live_snippets()
    trunc = "\n> （下略，完整实现见源码文件）"
    blocks = re.findall(
        r"\*\*源码\*\*：`wms-ai-agent/([^`]+):\d+-\d+`[^\n]*\n\n```python\n(.*?)\n```",
        text, re.S,
    )
    assert len(blocks) >= 30
    for path, body in blocks:
        if body.endswith(trunc):
            body = body[: -len(trunc)]
        candidates = {info["text"] for info in live.get(path, {}).values()}
        assert body in candidates, f"总览源码片段漂移：{path}"


def test_p0_b_p0_c_overview_snippets_and_wording_aligned():
    """P0-B/C：总览 5.1.1/5.1.2 源码片段与 blocking/fail_closed 文案完全一致。"""
    text = OVERVIEW.read_text(encoding="utf-8")
    live = _live_snippets()
    phys_doc = live["app/algorithms/wave.py"]["_physical_diagnostics"]["text"]
    guard_src = live["app/algorithms/params.py"]["asrs_distance_guard"]["text"]
    assert "blocking=True" in phys_doc and "不可审批执行" in phys_doc
    assert 'cfg.get("asrs_uncalibrated_policy", "fail_closed")' in guard_src
    assert "超过配置上限时给出 warning（供人工确认/拆分）" not in text
    assert 'asrs_uncalibrated_policy", "warn"' not in text
    assert "默认均为 `asrs_uncalibrated_policy=fail_closed`" in text
    assert "仅显式回退 `warn` 时降级 `flat` 平面参考" in text
    assert "`auto_approve_allowed=false`" in text
    assert "只有真正 `calibrated=true`" in text


def test_p0_b_blocking_waves_never_enter_suggestion_center_or_approve():
    """P0-B：blocking 波次不写入建议中心、不可审批，且计数与响应可见。"""
    import asyncio
    from fastapi.testclient import TestClient
    from app.main import _record_suggestion_calls, app
    from app.observability import METRICS

    class _Store:
        def list(self, status, limit):
            return []
        def create(self, *args, **kwargs):
            raise AssertionError("blocking 波次不得写入建议中心")
        def approve(self, *args, **kwargs):
            raise AssertionError("blocking 波次不得审批执行")

    with TestClient(app):
        before = METRICS.blocking_suggestions_excluded.value
        result = {
            "tool_calls": [{
                "name": "suggest_waves",
                "arguments": {"strategy": "AUTO"},
                "result": {
                    "ok": True,
                    "data": [{
                        "wave_index": 7,
                        "order_numbers": ["SO-BLOCK"],
                        "physical_diagnostics": {
                            "blocking": True,
                            "suggestion_center_whitelisted": False,
                            "fail_closed": True,
                            "warnings": ["立库物理约束超限"],
                        },
                    }],
                    "meta": {
                        "auto_approve_allowed": False,
                        "warnings": ["波次 [7] 因立库物理约束超限被标 blocking=true"],
                    },
                },
            }]
        }
        asyncio.run(_record_suggestion_calls(result))
        assert METRICS.blocking_suggestions_excluded.value == before + 1
        assert result["blocking_excluded"][0]["waves"] == [7]
        assert "不是 0 条建议" in result["blocking_excluded"][0]["notice"]
        assert result["tool_calls"][0]["result"]["meta"]["auto_approve_allowed"] is False


def test_p0_e_f_g_i_overview_wording_aligned_with_live_source():
    """P0-E/F/G/I：总览就地边界与源码、报告、三层门禁一致。"""
    text = OVERVIEW.read_text(encoding="utf-8")
    live = _live_snippets()
    assert "`dock_capacity` 唯一决定是否建模" in text
    assert "`dock_queue_model` 为派生输出标签" in text
    assert "站台/出入库口按零排队、无穷容量接入点建模" not in text
    assert 'dock_capacity: int = 0' in live["app/simulation/engine.py"]["run_simulation"]["text"]
    assert 'dock_queue_model: str = "infinite"' in live["app/simulation/engine.py"]["run_simulation"]["text"]
    assert 'dock_queue_model = "finite" if dock_capacity > 0 else "infinite"' in (
        ROOT / "app" / "simulation" / "engine.py"
    ).read_text(encoding="utf-8")
    assert "shortage_details = _warehouse_shortage_details" in text
    intel_src = (ROOT / "app" / "algorithms" / "intelligence.py").read_text(encoding="utf-8")
    assert "shortage_details = _warehouse_shortage_details(sku_id, inventory, warnings)" in intel_src
    assert "max_gap = max((gap for _text, gap in shortage_details)" in intel_src
    assert "不是参数化统计置信区间" in text
    assert "残差 τ 分位数**统计区间**" not in text
    assert "全局 `decision_usable=false`" in text
    assert "HTTP `/twin/mapf` 请求模型均不暴露该参数" in text
    assert "allow_multilevel_projection: bool = False" in live["app/simulation/mapf.py"]["plan_mapf"]["text"]


def test_p0_g_report_header_and_json_actual_fields():
    """P0-G：报告头与 JSON 实际输出区间来源，且当前 [0.8,20] 明确为配置经验包络。"""
    report = (ROOT / "docs" / "算法回测报告.md").read_text(encoding="utf-8")
    assert "effective_interval_mode=" in report
    assert "interval_source=" in report
    assert "interval_degraded=true" in report
    assert "sample_count=" in report
    assert "global_decision_usable=false" in report
    data = json.loads((ROOT / "docs" / "ai-fulltest" / "algorithm-backtest-2026-12-19.json")
                      .read_text(encoding="utf-8"))
    origin = data["interval_origin"]
    for key in ("interval_mode", "effective_interval_mode", "interval_source",
                "interval_degraded", "sample_count", "evaluated_sample_count"):
        assert key in origin
    assert data["global_decision_usable"] is False
    assert data["statistical_power"] == "insufficient_power"


def test_frontend_coverage_boundary_machine_readable():
    """前端覆盖边界机器可读且不得宣称全量类型安全。"""
    web = ROOT.parent / "Web"
    debt_zero = (web / "scripts" / "check_frontend_debt_zero.mjs").read_text(encoding="utf-8")
    gate = (web / "scripts" / "frontend-gate.mjs").read_text(encoding="utf-8")
    boundary = "options_api_7_excluded_from_tsc;ts7_not_rerun;human_signoff_pending;lint_and_tsc_only"
    assert "options_api_${excludedCount}_excluded_from_tsc;ts7_not_rerun;human_signoff_pending;lint_and_tsc_only" in debt_zero
    assert boundary in gate
    exclusions = json.loads((web / "scripts" / "options_api_sfc_exclusions.json").read_text(encoding="utf-8"))
    assert len(exclusions["files"]) == 7
    checklist = (ROOT / "docs" / "前端技术债清单.md").read_text(encoding="utf-8")
    assert ("第 60 轮" in checklist or "第 61 轮" in checklist) and boundary in checklist
