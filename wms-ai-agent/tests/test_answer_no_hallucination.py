""
from __future__ import annotations

import asyncio
import json

from app.agent.ollama_client import message_content
from app.agent.orchestrator import Orchestrator
from app.agent.render import (
    customer_view_executed,
    extract_numbers,
    has_hallucinated_number,
    humanize_technical_values,
    render_customer_fallback,
    render_query_answer,
)
from app.tools.registry import ToolDefinition, ToolRegistry

INVENTORY_RESULT = {
    "ok": True,
    "tool": "query_inventory",
    "data": [
        {
            "sku_code": "456",
            "warehouse_name": "仓库1",
            "on_hand_qty": "110.0000",
            "available_qty": "10.0000",
        },
        {
            "sku_code": "AI-BATTERY-01",
            "warehouse_name": "仓库1",
            "on_hand_qty": "400.0000",
            "available_qty": "383.0000",
        },
        {
            "sku_code": "AI-MOTOR-01",
            "warehouse_name": "测试一",
            "on_hand_qty": "50.0000",
            "available_qty": "50.0000",
        },
    ],
    "count": 3,
}


class FakeClient:
    def __init__(self, responses: list[dict]) -> None:
        self.responses = list(responses)
        self.calls: list[dict] = []

    async def chat(self, messages: list[dict], **kwargs) -> dict:
        self.calls.append({"messages": messages, "kwargs": kwargs})
        if not self.responses:
            raise AssertionError("LLM 被意外调用：查询类回答应跳过 follow_up")
        return self.responses.pop(0)


def _tool_call(name: str, arguments: dict | None = None) -> dict:
    return {
        "id": "call-1",
        "function": {"name": name, "arguments": arguments or {}},
    }


def _registry(name: str, result: dict) -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name=name,
            description="测试工具",
            parameters={
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "description": "行数"},
                    "days": {"type": "integer", "description": "天数"},
                    "keyword": {"type": "string", "description": "关键词"},
                },
                "required": [],
            },
        ),
        lambda **_: result,
    )
    return registry


def _execute_result(name: str, result: dict, arguments: dict | None = None) -> list[dict]:
    return [
        {
            "id": "call-1",
            "name": name,
            "arguments": arguments or {},
            "result": result,
        }
    ]


def test_query_inventory_numbers_are_verbatim_and_no_follow_up(monkeypatch):
    # P1-3 一致性校验默认开启（只打标不干预）；本测试锁定显式关闭时的单 LLM 调用语义。
    monkeypatch.setenv("AI_KNOWN_TOOL_CONSISTENCY_CHECK", "0")
    client = FakeClient([
        {"message": {"tool_calls": [_tool_call("query_inventory", {"limit": 100})]}},
    ])
    orchestrator = Orchestrator(client, _registry("query_inventory", INVENTORY_RESULT))
    answer = asyncio.run(orchestrator.answer("查一下当前库存数量是多少"))["answer"]

    assert "400.0000" in answer and "383.0000" in answer
    assert "393" not in answer and "862" not in answer
    assert extract_numbers(answer) <= extract_numbers(
        json.dumps([INVENTORY_RESULT], ensure_ascii=False)
    )
    
    assert len(client.calls) == 1


def test_query_inventory_render_every_row_and_truncation_hint():
    answer = render_query_answer(
        _execute_result("query_inventory", INVENTORY_RESULT, {"limit": 100})
    )
    assert answer is not None
    for item in INVENTORY_RESULT["data"]:
        assert f"{item['warehouse_name']} / {item['sku_code']}" in answer
        assert f"账面量 {item['on_hand_qty']}" in answer
        assert f"可用量 {item['available_qty']}" in answer
    assert "共 3 条" in answer
    assert "可能仅显示部分数据" not in answer

    limited = dict(INVENTORY_RESULT, count=2)
    truncated = render_query_answer(
        _execute_result("query_inventory", limited, {"limit": 2})
    )
    assert truncated is not None and "可能仅显示部分数据" in truncated


def test_inventory_summary_values_match_tool():
    summary = {
        "ok": True,
        "tool": "inventory_summary",
        "data": {
            "total_items": 10,
            "total_skus": 7,
            "total_warehouses": 3,
            "on_hand_qty": "1810.0000",
            "frozen_qty": "38.0000",
            "locked_qty": "162.0000",
            "available_qty": "1610.0000",
        },
    }
    answer = render_query_answer(_execute_result("inventory_summary", summary))
    assert answer is not None
    for value in summary["data"].values():
        assert str(value) in answer
    assert not has_hallucinated_number(answer, _execute_result("inventory_summary", summary))


def test_hallucinated_numbers_are_rejected():
    executed = _execute_result("query_inventory", INVENTORY_RESULT, {"limit": 100})
    hallucinated = (
        "仓库1的库存如下：AI-BATTERY-01: 393个；仓库1和仓库2的总库存为862个。"
    )
    assert has_hallucinated_number(hallucinated, executed) is True
    assert "393" not in extract_numbers(json.dumps(executed, ensure_ascii=False))
    assert "862" not in extract_numbers(json.dumps(executed, ensure_ascii=False))
    assert has_hallucinated_number("账面量 400.0000，可用量 383.0000", executed) is False


def test_suggestion_tool_still_uses_llm_summarization(monkeypatch):
    monkeypatch.setenv("AI_KNOWN_TOOL_CONSISTENCY_CHECK", "0")
    suggestion = {
        "ok": True,
        "tool": "suggest_waves",
        "data": {"wave_index": 1, "sku_count": 12, "requires_confirmation": True},
    }
    summary = "生成的波次组合建议如下：只读草稿，需人工确认。"
    client = FakeClient(
        [
            {"message": {"tool_calls": [_tool_call("suggest_waves")]}},
            {"message": {"content": summary}},
        ]
    )
    registry = _registry("suggest_waves", suggestion)
    result = asyncio.run(Orchestrator(client, registry).answer("生成波次组合建议"))

    
    assert len(client.calls) == 2
    assert message_content({"message": {"content": result["answer"]}}) == summary
    assert result["tool_calls"][0]["name"] == "suggest_waves"
    assert result["mode"] == "native"


def test_customer_view_strips_algorithm_method_but_keeps_numbers():
    executed = [{
        "name": "forecast_demand",
        "arguments": {"days": 7},
        "result": {
            "ok": True,
            "tool": "forecast_demand",
            "data": [{
                "sku_code": "AI-MOTOR-01",
                "forecast_qty": "1011.82",
                "confidence_low": "809.46",
                "confidence_high": "1214.18",
                "method": "按日聚合出库量 + 前后半段移动平均 + 平滑趋势（分母 early+1.0，钳制 [-0.9,2.0]，区间 [0.8,1.2]）",
            }],
        },
    }]
    view = customer_view_executed(executed)
    item = view[0]["result"]["data"][0]
    assert "method" not in item
    assert item["sku_code"] == "AI-MOTOR-01"
    assert item["forecast_qty"] == "1011.82"
    assert item["confidence_low"] == "809.46"
    # original must stay intact for audit
    assert "method" in executed[0]["result"]["data"][0]


def test_customer_view_uses_display_field_when_present():
    executed = [{
        "result": {
            "data": [{
                "method": "分母 early+1.0，钳制 [-0.9,2.0]",
                "method_display": "依据近期出库需求趋势估算，仅供参考。",
                "forecast_qty": "100",
            }]
        }
    }]
    item = customer_view_executed(executed)[0]["result"]["data"][0]
    assert item["method"] == "依据近期出库需求趋势估算，仅供参考。"
    assert "method_display" not in item
    assert item["forecast_qty"] == "100"


def test_customer_view_strips_tool_identity():
    executed = [{
        "id": "semantic-suggest_reslot",
        "name": "suggest_reslot",
        "arguments": {"top_n": 3},
        "result": {"ok": True, "data": [{"sku_code": "A"}]},
    }]
    view = customer_view_executed(executed)[0]
    assert "name" not in view
    assert "tool" not in view
    assert "arguments" not in view
    assert "id" not in view
    assert view["result"]["data"][0]["sku_code"] == "A"


def test_customer_fallback_is_chinese_without_tool_name():
    executed = [{
        "name": "predict_fulfillment_risk",
        "result": {
            "ok": True,
            "count": 1,
            "data": [{"order_no": "AI-DLY-001", "plan_time": "2026-01-01", "delay_hours": 48.0}],
        },
    }]
    text = render_customer_fallback(executed)
    assert "predict_fulfillment_risk" not in text
    assert "工具：" not in text
    assert "执行结果：" not in text
    assert "订单号" in text and "计划时间" in text and "延迟小时数" in text
    assert "48.0" in text


def test_markdown_and_english_meta_are_humanized():
    text = "根据 `AI-MOTOR-01`：**建议补货量** 0.00，forecast_window_qty：819.06，lead_time_days：3。"
    out = humanize_technical_values(text)
    assert "`" not in out
    assert "**" not in out
    assert "预测窗口需求量" in out
    assert "采购提前期天数" in out
