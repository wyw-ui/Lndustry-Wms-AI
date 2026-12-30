"""第 87 轮：全量代码审查确认缺陷的回归真值表。

覆盖：LLM follow_up 协议一致性、缓存引用污染与 schema 键、TwinValidator 字段级口径与
未来时间戳、对话路径自动登记建议的 TwinValidator 只读预检。
底线：只读披露，不默认强制、不改 release_allowed 与 G-1~G-5、不触碰单账号权限。
"""
from __future__ import annotations

import asyncio
import time

from app.agent import llm_cache, orchestrator as orch
from app.agent.orchestrator import Orchestrator
from app.main import _record_suggestion_calls
from app.observability import METRICS
from app.twin.validator import _snapshot_freshness, validate_suggestion_pre_approval
from app.tools.registry import ToolDefinition, ToolRegistry


class _FakeClient:
    def __init__(self, responses: list[dict] | None = None) -> None:
        self.responses = responses or []
        self.calls: list[list[dict]] = []

    async def chat(self, messages, **kwargs):
        self.calls.append(list(messages))
        if self.responses:
            return self.responses.pop(0)
        return {"message": {"role": "assistant", "content": "只读测试回答"}}


class _ToolDef:
    def __init__(self, side_effect_free: bool = True) -> None:
        self.side_effect_free = side_effect_free


class _Registry:
    def __init__(self, names: list[str] | None = None) -> None:
        self._names = names or []

    def get(self, name: str) -> _ToolDef:
        return _ToolDef()

    def names(self) -> list[str]:
        return list(self._names)


def _make_cached_tool_calls(count: int = 4) -> list[dict]:
    return [
        {
            "id": f"orig_{i}",
            "function": {
                "name": "query_inventory",
                "arguments": {"sku_code": "SKU-1"},
            },
        }
        for i in range(count)
    ]


def test_orchestrator_followup_protocol_and_cache_isolation(monkeypatch):
    llm_cache.clear()
    monkeypatch.setattr(orch, "render_query_answer", lambda executed: None)
    cached = _make_cached_tool_calls(4)
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="query_inventory",
            description="查库存",
            parameters={"type": "object", "properties": {"sku_code": {"type": "string"}}},
            side_effect_free=True,
        ),
        lambda sku_code="": {"ok": True, "data": [{"qty": 10}]},
    )
    llm_cache.put(
        [{"role": "system", "content": orch.SYSTEM_PROMPT}, {"role": "user", "content": "查库存"}],
        registry.ollama_tools(),
        {},
        cached,
    )
    client = _FakeClient()
    result = asyncio.run(Orchestrator(client, registry).answer("查库存"))

    assert len(result["tool_calls"]) == orch.MAX_TOOL_CALLS_PER_REQUEST == 3
    # 缓存对象未被 _normalize_arguments / 补 tool_call_id 原地污染
    assert cached[0]["id"] == "orig_0"
    assert cached[0]["function"]["arguments"] == {"sku_code": "SKU-1"}
    # follow_up 请求中 assistant.tool_calls 与实际执行的 3 条 tool 消息一一对应且 role 完整
    follow_up = client.calls[-1]
    assistant_msgs = [m for m in follow_up if m.get("role") == "assistant"]
    assert len(assistant_msgs) == 1
    assert assistant_msgs[0]["role"] == "assistant"
    assert len(assistant_msgs[0]["tool_calls"]) == 3
    tool_msgs = [m for m in follow_up if m.get("role") == "tool"]
    assert len(tool_msgs) == 3
    assert [m["tool_call_id"] for m in tool_msgs] == [
        c["id"] for c in assistant_msgs[0]["tool_calls"]
    ]
    llm_cache.clear()


def test_llm_cache_key_includes_tool_schema():
    llm_cache.clear()
    msg = [{"role": "system", "content": "S"}, {"role": "user", "content": "查库存"}]
    tools_v1 = [{"type": "function", "function": {"name": "query_inventory", "description": "v1", "parameters": {}}}]
    tools_v2 = [{"type": "function", "function": {"name": "query_inventory", "description": "v2", "parameters": {"required": ["sku_code"]}}}]
    llm_cache.put(msg, tools_v1, {}, [{"function": {"name": "query_inventory", "arguments": {}}}])
    assert llm_cache.get(msg, tools_v1, {}) is not None
    assert llm_cache.get(msg, tools_v2, {}) is None
    llm_cache.clear()


def test_twin_field_only_scope_and_future_snapshot():
    def explode(**kwargs):
        raise AssertionError("field_only 不应调用 SimPy")

    wave = validate_suggestion_pre_approval(
        {"estimated_wave_minutes": 10}, suggestion_type="wave",
        sim_runner=explode, field_only=True,
    )
    assert wave["status"] == "UNAVAILABLE"
    assert any("TWIN_CHAT_FIELD_ONLY_SCOPE" in r for r in wave["reasons"])
    assert wave["auto_execution_allowed"] is False

    shortage = validate_suggestion_pre_approval(
        {"data": [{"on_hand": 5, "suggested_qty": 1, "projected_demand_during_lead_time": 10}]},
        suggestion_type="suggest_replenishment",
        field_only=True,
    )
    assert shortage["status"] == "BLOCKED" and shortage["blocking"] is True
    assert any("TWIN_REPLENISHMENT_LEADTIME_SHORTAGE" in r for r in shortage["reasons"])

    enough = validate_suggestion_pre_approval(
        {"data": [{"on_hand": 5, "suggested_qty": 10, "projected_demand_during_lead_time": 10}]},
        suggestion_type="suggest_replenishment",
        field_only=True,
    )
    assert enough["status"] == "PASS" and enough["evidence"]["checked_items"] == 1

    future, err = _snapshot_freshness({"captured_at": time.time() + 100}, max_age_seconds=300)
    assert "TWIN_SNAPSHOT_FUTURE_TIMESTAMP" in (err or "")
    assert future["snapshot_freshness"] == "unverified"


class _FakeStore:
    def __init__(self) -> None:
        self.created: list[tuple] = []

    def list(self, *args, **kwargs):
        return []

    def create(self, *args, **kwargs):
        self.created.append(args)
        return {"id": len(self.created), "status": "pending"}


def test_chat_suggestion_registration_twin_precheck(monkeypatch):
    from app.main import app as fastapi_app

    store = _FakeStore()
    from fastapi.testclient import TestClient
    with TestClient(fastapi_app):
        monkeypatch.setattr(fastapi_app.state, "store", store, raising=False)
        monkeypatch.setattr(fastapi_app.state, "audit_error", None, raising=False)
        blocked_before = METRICS.snapshot()["quality"]["chat_twin_suggestion_blocked"]
        unverified_before = METRICS.snapshot()["quality"]["chat_twin_suggestion_unverified"]

        result = {
            "tool_calls": [
                {
                    "name": "suggest_replenishment",
                    "arguments": {},
                    "result": {
                        "ok": True,
                        "data": [{"on_hand": 5, "suggested_qty": 1, "projected_demand_during_lead_time": 10}],
                        "meta": {},
                    },
                },
                {
                    "name": "suggest_waves",
                    "arguments": {"strategy": "AUTO"},
                    "result": {
                        "ok": True,
                        "data": [{"wave_index": 1, "order_numbers": ["SO001"], "estimated_wave_minutes": 40}],
                        "meta": {},
                    },
                },
            ]
        }
        recorded, audit_error = asyncio.run(_record_suggestion_calls(result))
        assert audit_error is None
        assert len(store.created) == 1  # 确定性缺货补货被 TwinValidator 排除
        assert len(recorded) == 1
        excluded = result["blocking_excluded"]
        assert len(excluded) == 1
        assert excluded[0]["twin_validation"]["status"] == "BLOCKED"
        assert METRICS.snapshot()["quality"]["chat_twin_suggestion_blocked"] == blocked_before + 1
        assert METRICS.snapshot()["quality"]["chat_twin_suggestion_unverified"] == unverified_before + 1
        tv = recorded[0]["twin_validation"]
        assert tv["status"] == "UNAVAILABLE" and tv["severity"] == "WARNING_UNVERIFIED"
        assert tv["auto_execution_allowed"] is False and tv["human_approval_required"] is True


def test_four_bottom_lines():
    from fastapi.testclient import TestClient
    from app.main import app as fastapi_app

    with TestClient(fastapi_app) as client:
        gate = client.get("/release-gate").json()
        assert gate["release_allowed"] is False
        assert {"G-1", "G-2", "G-3", "G-4", "G-5"}.issubset(set(gate["blockers"]))
        summary = client.get("/metrics/summary").json()["quality"]
        assert "chat_twin_suggestion_blocked" in summary
        assert "chat_twin_suggestion_unverified" in summary
        assert client.get("/sop/graphs").json()["shadow_report"]["upgrade_readiness"]["ready"] is False
