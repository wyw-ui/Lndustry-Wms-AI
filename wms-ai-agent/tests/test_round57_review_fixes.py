"""第 57 轮 P1-A~P1-J 逐条核对回归门禁（源码/报告/前端/发布门禁）。"""
from __future__ import annotations

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent


def test_p1_a_forecast_labor_formula_and_labels():
    from app.algorithms.intelligence import forecast_labor

    src = (ROOT / "app" / "algorithms" / "intelligence.py").read_text(encoding="utf-8")
    assert '"suggested_headcount": round(labor_hours / shift_hours, 1)' in src
    assert "max(1, round(labor_hours / shift_hours" not in src
    result = forecast_labor([], [], days=14, params={}, as_of=None)
    assert result["suggested_headcount"] is None
    assert result["data_status"] == "insufficient_data"
    for path in (
        ROOT / "app" / "agent" / "render.py",
        ROOT / "config" / "field_labels.yaml",
        REPO / "Web" / "src" / "views" / "wms" / "aiCopilot" / "fieldLabels.ts",
    ):
        assert "日均人力当量FTE（非排班人数）" in path.read_text(encoding="utf-8"), path.name
    report = (ROOT / "docs" / "当前评测与证据基线.md").read_text(encoding="utf-8")
    assert "无 `max(1, ...)`" in report and "不是排班人数" in report


def test_p1_b_wmape_audit_and_no_old_value_drift():
    import scripts.check_algorithm_contract as cac

    c = yaml.safe_load((ROOT / "config" / "algorithm_contract.yaml").read_text(encoding="utf-8"))
    assert c["forecast"]["local_sample_wmape_pct"] == 18.7
    assert c["forecast"]["local_sample_mape_pct"] == 21.5
    report = (ROOT / "docs" / "当前评测与证据基线.md").read_text(encoding="utf-8")
    assert "302.41 / 1620.00 = 18.7%" in report
    assert "AI-MOTOR-01, AI-BATTERY-01, AI-GEAR-01" in report
    assert "含预测=0 行：否" in report
    assert "历史数字撤回审计记录" in report
    data = json.loads((ROOT / "docs" / "ai-fulltest" / "algorithm-backtest-2026-12-19.json").read_text(encoding="utf-8"))
    fd = data["sections"]["forecast_demand"]
    assert abs(fd["wape"] - 0.18667283950617286) < 1e-9
    assert fd["evaluated_actual"] == 1620.0 and fd["gap_qty"] == 0
    assert fd["global_decision_usable"] is False
    assert cac.check() == []


def test_p1_c_pinball_hard_verdict_and_global_decision_usable():
    c = yaml.safe_load((ROOT / "config" / "algorithm_contract.yaml").read_text(encoding="utf-8"))
    assert c["forecast"]["global_decision_usable"] is False
    assert float(c["forecast"]["interval_pinball_ratio_to_point"]) > 1
    report = (ROOT / "docs" / "当前评测与证据基线.md").read_text(encoding="utf-8")
    assert "当前区间按 pinball 口径劣于零宽参照（ratio=1.572>1）" in report
    assert "覆盖率 100% 不是优点" in report
    assert "仅作经验包络，不得用于决策" in report
    assert "全局决策可用性（P1-C，`decision_usable=false`）" in report
    guard = (REPO / "Web" / "src" / "utils" / "decisionGuard.ts").read_text(encoding="utf-8")
    assert "劣于零宽参照" in guard and "全局决策可用性=false" in guard


def test_p1_d_idempotency_scope_not_overclaimed():
    text = (ROOT / "docs" / "审查意见逐条核对结论.md").read_text(encoding="utf-8")
    assert "部分闭环" in text
    assert "refreshTotal" in text and "addWave" in text and "issue" in text and "createTask" in text
    assert "不得宣称 P0-2 已整体闭环" in text and "P0-2 全闭环" not in text


def test_p1_e_f_machine_release_blockers():
    from app.release_gate import load_release_gate, release_gate_status

    state = load_release_gate()
    assert state["release_allowed"] is False
    ids = state["machine_blocker_ids"]
    # 第 58 轮 P0-A：本期单账号口径下 M-1 为 NOT_APPLICABLE_SINGLE_ACCOUNT，不再自相矛盾；
    # 客户知情边界仍由 G-1 阻断，切换多账号即触发 M-1 恒 BLOCKED。
    assert "M-1" not in ids
    assert state["auth_scope"]["auth_mode"] == "single_service_account"
    # 第 60 轮：M-2 与 check_deployment_freshness.py 动态一致（重打包 PASS 后解除）
    import importlib.util as _ilu_r57
    _f_spec = _ilu_r57.spec_from_file_location("_r57_freshness", ROOT / "scripts" / "check_deployment_freshness.py")
    _f_mod = _ilu_r57.module_from_spec(_f_spec)
    _f_spec.loader.exec_module(_f_mod)
    freshness_ok = _f_mod.check()["ok"]
    assert ("M-2" in ids) is (not freshness_ok)
    assert state["blockers"] == ["G-1", "G-2", "G-3", "G-4", "G-5"]
    cfg = json.loads((ROOT / "config" / "release_gate.json").read_text(encoding="utf-8"))
    for g in cfg["gates"]:
        g.update({"status": "SIGNED", "signed_by": "张三", "signed_at": "2026-12-26",
                  "evidence_ref": "controlled://acceptance/G-5/sampling_log.json + controlled://acceptance/G-5/g5_sampling_verify.json(ok=true)"})
        if g["id"] == "G-5":
            g.update({"g5_sampling_method": "reproducible_hash", "g5_verify_ok": True})
    # 模拟全部现场签字通过：放行与否完全由 freshness 决定，验证机器门禁真实有效
    simulated = release_gate_status(cfg)
    assert simulated["release_allowed"] is freshness_ok
    assert ("M-2" in simulated["machine_blocker_ids"]) is (not freshness_ok)


def test_p1_g_reslot_deprecated_machine_readable():
    from app.domain.models import DataQuality

    dq = DataQuality()
    assert dq.deprecated is True
    assert "confidence" in dq.deprecated_fields and "recommendation_confidence" in dq.deprecated_fields
    assert "不是推荐正确率" in dq.interpretation_warning
    labels = (REPO / "Web" / "src" / "views" / "wms" / "aiCopilot" / "fieldLabels.ts").read_text(encoding="utf-8")
    assert "'recommendation_confidence'" in labels
    guard = (REPO / "Web" / "src" / "utils" / "decisionGuard.ts").read_text(encoding="utf-8")
    assert "reslotNotice" in guard and "0 建议 + 1.00" in guard


def test_p1_h_experimental_diagnostic_and_multi_seed():
    cfg = yaml.safe_load((ROOT / "config" / "algorithm_backtest.yaml").read_text(encoding="utf-8"))
    assert len(cfg["simulation"]["seeds"]) >= 10
    report = (ROOT / "docs" / "当前评测与证据基线.md").read_text(encoding="utf-8")
    for token in ("P1-H 多种子分布", "唯一值=[7.3]", "P1-H JOBASRP 实验/诊断标注",
                  "S_SHAPE 与 RETURN", "实验/诊断，不默认推荐"):
        assert token in report


def test_p1_i_mapf_projection_requires_manual_approval(monkeypatch):
    from app.simulation.mapf import plan_mapf
    from app.tools.simulation_tools import register_simulation_tools
    from app.tools.registry import ToolRegistry
    from app.domain.models import Location

    locations = [
        Location(id=i, code=f"K{i}", warehouse_id=1, row_no=i, col_no=1, layer_no=layer)
        for i, layer in enumerate([1, 1, 2, 2], start=1)
    ]
    denied = plan_mapf(orders=[], locations=locations)
    assert denied["ok"] is False and denied["projection_accepted"] is False
    allowed = plan_mapf(orders=[], locations=locations, allow_multilevel_projection=True)
    assert allowed.get("projection_accepted") is True
    assert allowed.get("projection_risk_warning")

    # 第 58 轮 P0-I：LLM 工具 schema 不暴露 allow_multilevel_projection，
    # 即便 LLM 传 true 也被 ToolRegistry 过滤，恒 fail-closed。
    monkeypatch.delenv("WMS_ALLOW_MULTILEVEL_PROJECTION", raising=False)
    monkeypatch.setenv("WMS_DECISION_TIMEZONE", "Asia/Shanghai")
    import app.tools.simulation_tools as st

    monkeypatch.setattr(st, "_snapshot", lambda adapter, code: {"orders": [], "locations": locations})
    import asyncio

    registry = register_simulation_tools(ToolRegistry(), object())
    schema = registry.get("plan_mapf").parameters["properties"]
    assert "allow_multilevel_projection" not in schema
    args = {"warehouse_type": "multilevel", "allow_multilevel_projection": True}
    res = asyncio.run(registry.call("plan_mapf", args))
    if not isinstance(res, dict):
        res = res.model_dump()
    assert res["ok"] is False and res["meta"]["projection_accepted"] is False
    assert "二维巷道投影" in res["error"]

    # 显式人工审批开关 + 人工直调（非 LLM schema）才带 projection_accepted=true 与风险 warning
    monkeypatch.setenv("WMS_ALLOW_MULTILEVEL_PROJECTION", "true")
    handler = registry._handlers["plan_mapf"]
    approved = handler(warehouse_type="multilevel", allow_multilevel_projection=True)
    if not isinstance(approved, dict):
        approved = approved.model_dump()
    assert approved["meta"]["projection_accepted"] is True
    assert any("系统性低估行程" in w for w in approved["meta"]["warnings"])


def test_p1_j_business_day_and_source_default_safe(monkeypatch):
    from datetime import datetime
    from app.algorithms.business_day import business_day_of
    from app.twin.adapters import OpcUaSignalAdapter
    from app.twin.adapters import wms_base_var, wms_token_var

    assert business_day_of(datetime(2026, 12, 26, 2, 30))["status"] == "unknown"
    assert business_day_of(datetime(2026, 12, 26, 2, 30))["business_day"] is None

    monkeypatch.setattr(
        OpcUaSignalAdapter, "_post",
        lambda self, path, body: {"ok": True, "data": {"connected": True, "endpoint": "opc.tcp://127.0.0.1:53530/X"}},
    )
    wms_base_var.set("http://127.0.0.1:5005")
    wms_token_var.set("")
    status = OpcUaSignalAdapter().read_status()
    assert status["source"] == "unknown" and status["source_explicitly_declared"] is False
