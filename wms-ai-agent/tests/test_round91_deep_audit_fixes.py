"""第 91 轮：全量 BUG/算法/智能体功能零基审查确认缺陷的回归真值表。

覆盖：
- D1 工具参数软边界对字符串数字绕过；
- D2 间歇需求方法对比矩阵 cfg.method_route=None 崩溃；
- D3 配对 A/B bootstrap 改善率 CI 分子分母不同次抽样；
- D4 预测降级「近 28 天」窗口锚点错误；
- D5 forecast_demand 方法文案回显已被覆盖的配置区间倍率；
- D6 路径 A outbox payload 缺 applied 导致中继补投审计明细丢失；
- D7 语义纠正后 follow_up assistant.tool_calls 与 tool 消息不同步；
- D8 intent_disagreement 未透出导致行为风险评分 INTENT_DISAGREEMENT 永不触发。
底线：只读披露，不默认强制、不改 release_allowed 与 G-1~G-5、不触碰单账号权限。
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta
from decimal import Decimal

from app.agent import llm_cache, orchestrator as orch
from app.agent.orchestrator import Orchestrator
from app.algorithms import intermittent
from app.algorithms.forecast_quality import apply_degradation
from app.algorithms.intelligence import forecast_demand
from app.analytics.significance import paired_ab_test
from app.audit.rollback_outbox import load_outbox_payload, update_outbox_payload
from app.domain.models import StockMovement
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


def _movement(sku_id: int, qty: any, occurred_at: datetime) -> StockMovement:
    return StockMovement(
        id=1,
        sku_id=sku_id,
        sku_code="SKU-A",
        quantity=Decimal(str(qty)),
        movement_type="SALES_OUT",
        direction=2,
        occurred_at=occurred_at,
    )


def test_d1_soft_bound_applies_to_string_numbers():
    reg = ToolRegistry()
    reg.register(
        ToolDefinition(
            name="demo",
            description="demo",
            parameters={
                "properties": {
                    "limit": {"type": "integer", "soft_maximum": 10, "maximum": 1000}
                }
            },
            side_effect_free=True,
        ),
        lambda limit: {"ok": True, "meta": {}, "limit_seen": limit},
    )
    as_str = asyncio.run(reg.call("demo", {"limit": "999"}))
    as_int = asyncio.run(reg.call("demo", {"limit": 999}))
    assert as_str["limit_seen"] == as_int["limit_seen"] == 10
    assert any("软上限" in w for w in as_str["meta"]["coercion_warnings"])


def test_d2_method_comparison_matrix_tolerates_none_route():
    series = {"A": [float(1 + i % 3) for i in range(12)]}
    result = intermittent.method_comparison_matrix(series, {"method_route": None})
    assert result["status"] == "ok"
    assert "smooth" in result["by_classification"] or "erratic" in result["by_classification"]


def test_d3_bootstrap_improvement_ci_uses_same_resample_indices():
    # 相同成对差值 +1：基线 100 时改善率恒为 1%；基线 0 时改善率无定义，不得伪 0 区间。
    r100 = paired_ab_test([100.0] * 30, [101.0] * 30, bootstrap_iterations=500)
    assert r100["ci95_mean_diff"] == [1.0, 1.0]
    assert r100["ci95_improvement_pct"] == [1.0, 1.0]
    r0 = paired_ab_test([0.0] * 30, [1.0] * 30, bootstrap_iterations=500)
    assert r0["ci95_mean_diff"] == [1.0, 1.0]
    assert r0["ci95_improvement_pct"] is None


def test_d4_degradation_window_anchored_to_as_of():
    as_of = datetime(2026, 12, 30, 12, 0)
    old = datetime(2026, 10, 1, 12, 0)
    movements = [_movement(1, 10, old), _movement(1, 5, as_of)]
    rows = forecast_demand(movements, "SKU-A", days=7, as_of=as_of)
    quality = {"status": "ok", "degraded": True, "degrade_reason": "test", "by_sku": []}
    out = apply_degradation(rows, quality, movements, as_of)
    assert len(out) == 1
    # 5 / 28 = 0.17857... → 0.18；旧实现锚定 90 天前首条出库得 10/28=0.36
    assert out[0]["avg_daily_demand"] == "0.18"
    assert out[0]["decision_usable"] is False


def test_d5_forecast_method_reports_effective_interval_multipliers():
    as_of = datetime(2026, 12, 30, 12, 0)
    movements = [_movement(1, 3 + i % 4, as_of - timedelta(days=30 - i)) for i in range(30)]
    row = forecast_demand(movements, "SKU-A", days=7, as_of=as_of)[0]
    assert "残差" in row["interval_source"]
    assert "区间倍率 [" in row["method"]
    assert "[0.8,20.0]" not in row["method"]


def test_d6_outbox_payload_update_preserves_applied_and_identity():
    base = {
        "suggestion_id": 1,
        "actor": "tester",
        "note": "恢复库存",
        "from_status": "executed",
        "applied": [],
    }
    row = {"id": 7, "suggestion_id": 1, "action": "rollback", "payload_json": json.dumps(base)}
    cursor_calls = []

    class _Cursor:
        def execute(self, sql, params=None):
            cursor_calls.append((sql, params))
            row["payload_json"] = params[0]

    update_outbox_payload(_Cursor(), None, 7, {**base, "applied": [{"table": "wms_inventory", "key": 10}]})
    event = load_outbox_payload(row)
    assert event["applied"] == [{"table": "wms_inventory", "key": 10}]
    assert event["actor"] == "tester"
    assert event["note"] == "恢复库存"
    assert event["from_status"] == "executed"
    assert "AND `status` = %s" in cursor_calls[0][0]


def test_d7_semantic_correction_syncs_followup_assistant_message(monkeypatch):
    llm_cache.clear()
    monkeypatch.setattr(orch, "render_query_answer", lambda executed: None)
    monkeypatch.setattr(
        orch,
        "resolve_intent",
        lambda *a, **kw: asyncio.sleep(0, result={"tool": "query_inventory"}),
    )
    reg = ToolRegistry()
    reg.register(
        ToolDefinition(
            name="query_inventory",
            description="查库存",
            parameters={"type": "object", "properties": {"sku_code": {"type": "string"}}},
            side_effect_free=True,
        ),
        lambda sku_code="": {"ok": True, "data": [{"qty": 10}]},
    )
    client = _FakeClient([
        {
            "message": {
                "role": "assistant",
                "tool_calls": [{
                    "id": "c0",
                    "function": {"name": "unknown_tool", "arguments": {"sku_code": "SKU-A"}},
                }],
            }
        }
    ])
    asyncio.run(Orchestrator(client, reg).answer("查库存 SKU-A"))
    follow_up = client.calls[-1]
    assistant = next(m for m in follow_up if m.get("role") == "assistant")
    tool_msgs = [m for m in follow_up if m.get("role") == "tool"]
    assert len(assistant["tool_calls"]) == len(tool_msgs) == 1
    assert assistant["tool_calls"][0]["function"]["name"] == "query_inventory"
    assert tool_msgs[0]["tool_call_id"] == assistant["tool_calls"][0]["id"]
    assert tool_msgs[0]["name"] == "query_inventory"
    llm_cache.clear()


def test_d8_intent_disagreement_surfaced_and_feeds_behavior_risk(monkeypatch):
    from app.agent.behavior_risk import assess_behavior_risk

    llm_cache.clear()
    monkeypatch.setattr(orch, "render_query_answer", lambda executed: None)
    monkeypatch.setattr(
        orch,
        "resolve_intent",
        lambda *a, **kw: asyncio.sleep(0, result={"tool": "inventory_summary"}),
    )
    reg = ToolRegistry()
    for name in ("query_inventory", "inventory_summary"):
        reg.register(
            ToolDefinition(name=name, description=name, side_effect_free=True),
            lambda: {"ok": True, "data": [{"qty": 10}]},
        )
    client = _FakeClient([
        {
            "message": {
                "role": "assistant",
                "tool_calls": [{"id": "c0", "function": {"name": "query_inventory", "arguments": {}}}],
            }
        }
    ])
    result = asyncio.run(Orchestrator(client, reg).answer("查库存"))
    assert result["intent_disagreement"] is True
    risk = assess_behavior_risk(
        "查库存",
        ["query_inventory"],
        registry=reg,
        intent={"tool": result.get("intent_tool"), "disagreement": result.get("intent_disagreement")},
    )
    assert "INTENT_DISAGREEMENT" in risk["signals"]
    llm_cache.clear()
