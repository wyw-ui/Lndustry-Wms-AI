"""第 88 轮：零基独立全量审查 + 独立委托审查确认缺陷的回归真值表。

覆盖：缓存写入/读取双向深拷贝、自动审批误导字段恒假、影子探测 enforcement_mode 一致性、
TwinValidator 批量部分行缺字段不伪称 PASS、ToolDefinition fail-closed 默认值、
异常原文脱敏、空拣货库位不虚构路径、仿真耗时可靠性与停机注入一致性、
预测质量关口统一、业务日时区转换、截断与浏览失败披露。

底线：只读披露，不代签 G-1~G-5、不伪造现场证据、不改单账号权限与 release_allowed。
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from fastapi import HTTPException

from app.agent import behavior_risk, llm_cache, sop_enforcement
from app.algorithms.business_day import business_day_of
from app.analytics.objective import wave_objective
from app.domain.models import Location, OutboundOrder
from app.main import _sse_error_frame
from app.twin.validator import validate_suggestion_pre_approval
from app.tools.registry import ToolDefinition


class _Registry:
    def __init__(self, names=None, side_effect_free=True):
        self._names = list(names or [])
        self._free = side_effect_free

    def get(self, name):
        class _Def:
            def __init__(self, free):
                self.side_effect_free = free
        return _Def(self._free)

    def names(self):
        return list(self._names)


def test_llm_cache_put_and_get_are_both_deepcopy_isolated():
    llm_cache.clear()
    msgs = [{"role": "system", "content": "S"}, {"role": "user", "content": "查库存"}]
    tools = []
    value = [{"id": "orig", "function": {"name": "query_inventory", "arguments": {"sku_code": "A"}}}]
    llm_cache.put(msgs, tools, {}, value)
    # 写入之后调用方原地改写，不得污染缓存条目
    value[0]["function"]["arguments"]["sku_code"] = "B"
    value[0]["id"] = "mutated"
    first = llm_cache.get(msgs, tools, {})
    assert first[0]["id"] == "orig"
    assert first[0]["function"]["arguments"] == {"sku_code": "A"}
    # 读取之后调用方原地改写，也不得污染后续读取
    first[0]["function"]["arguments"]["sku_code"] = "C"
    second = llm_cache.get(msgs, tools, {})
    assert second[0]["function"]["arguments"] == {"sku_code": "A"}
    llm_cache.clear()


def test_auto_approval_signal_is_never_true(monkeypatch):
    behavior_risk.TOOL_FREQUENCY.reset()
    behavior_risk.DRIFT_MONITOR.reset()
    reg = _Registry(["query_inventory"])
    low = behavior_risk.assess_behavior_risk("查一下库存", ["query_inventory"], registry=reg)
    assert low["risk_level"] == "low"
    assert low["auto_approval_allowed"] is False
    assert low["human_approval_required"] is True
    assert "composite_risk_inverse" in low and "composite_authorization_score" not in low

    monkeypatch.setenv("WMS_SOP_ENFORCEMENT", "shadow")
    probe = sop_enforcement.probe_sop_enforcement(
        "帮我做缺货补货建议", ["query_inventory"],
        intent_tool="suggest_replenishment",
        registry=_Registry(["query_inventory", "suggest_replenishment"]),
    )
    assert probe is not None
    assert probe["auto_approval_allowed"] is False
    assert probe["human_approval_required"] is True
    assert probe["enforcement_mode"] == probe["effective_mode"] == "shadow"


def test_enforce_probe_reports_effective_mode_not_hardcoded_shadow(monkeypatch):
    monkeypatch.setenv("WMS_SOP_ENFORCEMENT", "enforce")
    probe = sop_enforcement.probe_sop_enforcement(
        "帮我做缺货补货建议",
        ["query_inventory", "stock_movements", "forecast_demand", "suggest_replenishment"],
        intent_tool="suggest_replenishment",
        registry=_Registry(["query_inventory", "stock_movements", "forecast_demand", "suggest_replenishment"]),
    )
    assert probe is not None
    assert probe["configured_mode"] == "enforce"
    assert probe["effective_mode"] == "enforce"
    assert probe["enforcement_mode"] == "enforce"
    assert probe["auto_approval_allowed"] is False


def test_twin_field_validation_does_not_pass_partial_batch():
    replenish = validate_suggestion_pre_approval(
        {
            "data": [
                {"on_hand": 10, "suggested_qty": 20, "projected_demand_during_lead_time": 15},
                {"on_hand": 10, "suggested_qty": 20},  # 缺预计需求，整批不可宣称通过
            ]
        },
        suggestion_type="suggest_replenishment",
    )
    assert replenish["status"] == "UNAVAILABLE"
    assert replenish["verified"] is False
    assert replenish["blocking"] is False
    assert replenish["evidence"]["skipped_items"] == 1
    assert replenish["evidence"]["checked_items"] == 1
    assert replenish["auto_execution_allowed"] is False

    location = validate_suggestion_pre_approval(
        {
            "data": [
                {"from_layer_no": 1, "to_layer_no": 1, "lift_available": True},
                {"from_layer_no": 1, "to_layer_no": 2},  # 缺 lift_available
            ]
        },
        suggestion_type="suggest_reslot",
    )
    assert location["status"] == "UNAVAILABLE"
    assert location["evidence"]["skipped_locations"] == 1
    assert location["evidence"]["checked_locations"] == 1


def test_tool_definition_defaults_to_fail_closed_side_effect():
    d = ToolDefinition(name="new_tool", description="新增工具", parameters={})
    assert d.side_effect_free is False
    assert d.read_only is True


def test_chat_error_responses_do_not_leak_internal_details(monkeypatch):
    from types import SimpleNamespace
    from app import main as main_mod

    exc = RuntimeError("SELECT * FROM wms_secret_table at D:/internal/path")
    frame = _sse_error_frame(exc)
    assert "wms_secret_table" not in frame["message"]
    assert "D:/internal" not in frame["message"]
    assert frame["code"] == "AGENT_INTERNAL_ERROR"
    assert frame["recoverable"] is True

    class _Orch:
        async def answer(self, *args, **kwargs):
            raise exc

    class _Req:
        headers = {}
        state = SimpleNamespace(audit_context=None)

    monkeypatch.setattr(main_mod, "_chat_session_context", lambda request: ("sid", [], [], {}))
    async def _resolve(*a, **kw):
        return "查库存"
    monkeypatch.setattr(main_mod, "_resolve_chat_context", _resolve)
    monkeypatch.setattr(main_mod.app.state, "orchestrator", _Orch(), raising=False)
    monkeypatch.setattr(main_mod.app.state, "client", SimpleNamespace(), raising=False)
    monkeypatch.setattr(
        main_mod.app.state, "settings", SimpleNamespace(wms_backend_base_url=""), raising=False
    )
    try:
        asyncio.run(main_mod.chat(main_mod.ChatRequest(message="查库存"), _Req()))
    except HTTPException as e:
        assert e.status_code == 502
        assert "RuntimeError" in str(e.detail)
        assert "wms_secret_table" not in str(e.detail)
        assert "D:/internal" not in str(e.detail)
    else:
        raise AssertionError("预期抛出 502 HTTPException")


def test_suggest_pick_path_empty_pick_codes_is_hard_failure():
    from app.algorithms.intelligence import suggest_pick_path

    locations = [
        Location(id=i, warehouse_id=1, code=f"A-{i:02d}-01", row_no=i, col_no=1, layer_no=1)
        for i in range(1, 8)
    ]
    result = suggest_pick_path("W-EMPTY", locations, [], [], [])
    assert result["ok"] is False
    assert result["ordered_locations"] == []
    assert "虚构路径" in result["error"]


def test_simulation_reports_unreliable_durations_and_no_empty_breakdown():
    from app.simulation.engine import run_simulation

    order = OutboundOrder(
        id=1, order_no="O-1", sku_id=1, sku_code="SKU-1", qty=2,
        status=1, warehouse_id=1,
    )
    loc = Location(id=1, warehouse_id=1, code="A-01-01", row_no=1, col_no=1, layer_no=1)
    dev = type("D", (), {"id": 1, "code": "STK-1", "name": "堆垛机1", "device_type": 1, "status": 1})()
    result = run_simulation(
        orders=[order], locations=[loc], devices=[dev],
        order_multiplier=2.5, breakdown_duration_minutes=10,
    )
    assert result["metrics"]["durations_reliable"] is False
    assert result["metrics"]["unreliable_duration_wave_count"] >= 1
    assert result["scenario"]["breakdown_injected"] is False
    assert not [e for e in result["timeline"] if e["event"] == "设备停机"]
    assert any("2.5 倍" in a and "2 份" in a for a in result["data_source"]["assumptions"])


def test_business_day_zoneinfo_and_objective_params_passthrough():
    utc_20 = datetime(2026, 1, 1, 20, 0, tzinfo=timezone.utc)
    # Asia/Shanghai 为 UTC+8 → 2026-01-02 04:00；02:00 切日且 next_day 应归到 1月3日
    # （若错误地按 UTC 20:00 归日会得到 1月2日，可区分时区是否真正生效）
    result = business_day_of(
        utc_20, cutoff_hour=2, night_shift_policy="next_day", timezone_name="Asia/Shanghai"
    )
    assert result["status"] == "configured"
    assert result["business_day"] == "2026-01-03"
    bad = business_day_of(
        utc_20, cutoff_hour=2, night_shift_policy="next_day", timezone_name="Invalid/Zone"
    )
    assert bad["status"] == "unknown"

    obj = wave_objective([], [], params={"normalized_kpi_weights": {"walk_per_order": 9.0}})
    assert obj["params"]["normalized_kpi_weights"]["walk_per_order"] == 9.0


def test_downstream_forecast_consumers_share_quality_gate():
    from app.tools.intelligence_tools import register_intelligence_tools
    from app.tools.registry import ToolRegistry

    class _EmptyAdapter:
        def analysis_movements(self, since=None):
            return []

        def query_inventory(self, **kwargs):
            return []

        def inbound_receipts(self):
            return []

        def task_records(self, **kwargs):
            return []

        def stock_warnings(self):
            return []

    for tool in ("predict_stockout", "suggest_replenishment", "suggest_transfer"):
        registry = register_intelligence_tools(ToolRegistry(), _EmptyAdapter())
        out = asyncio.run(registry.call(tool, {}))
        assert out["ok"] is True
        assert out["meta"]["decision_usable"] is False
        assert out["meta"]["forecast_quality"]["status"] == "insufficient"


def test_behavior_category_truth_source_matches_registered_tools():
    """把监控层类别真源与注册工具清单的一致性固化为门禁，防新增工具静默落入 unclassified。"""
    import yaml
    from app.agent.behavior_drift import _CATEGORY_MAP
    from app.config import BASE_DIR

    data = yaml.safe_load((BASE_DIR / "config" / "intent_examples.yaml").read_text(encoding="utf-8")) or {}
    names = set((data.get("tools") or {}).keys())
    assert names == set(_CATEGORY_MAP.keys())
    assert set(_CATEGORY_MAP.values()) == {"query", "suggestion", "simulation", "verification"}
