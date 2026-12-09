"""回答数字不得幻觉：查询类确定性渲染 + 非查询类白名单兜底。"""
from __future__ import annotations

import asyncio
import json

from app.agent.ollama_client import message_content
from app.agent.orchestrator import Orchestrator
from app.agent.render import (
    extract_numbers,
    has_hallucinated_number,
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
        ToolDefinition(name=name, description="测试工具"),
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


def test_query_inventory_numbers_are_verbatim_and_no_follow_up():
    client = FakeClient([
        {"message": {"tool_calls": [_tool_call("query_inventory", {"limit": 100})]}},
        {"message": {"content": "query_inventory"}},  # 独立 LLM 意图分类
    ])
    orchestrator = Orchestrator(client, _registry("query_inventory", INVENTORY_RESULT))
    answer = asyncio.run(orchestrator.answer("查一下当前库存数量是多少"))["answer"]

    assert "400.0000" in answer and "383.0000" in answer
    assert "393" not in answer and "862" not in answer
    assert extract_numbers(answer) <= extract_numbers(
        json.dumps([INVENTORY_RESULT], ensure_ascii=False)
    )
    # 首轮工具选择 + 独立意图分类；查询类确定性渲染，未触发 follow_up 归纳
    assert len(client.calls) == 2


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


def test_suggestion_tool_still_uses_llm_summarization():
    suggestion = {
        "ok": True,
        "tool": "suggest_waves",
        "data": {"wave_index": 1, "sku_count": 12, "requires_confirmation": True},
    }
    summary = "生成的波次组合建议如下：只读草稿，需人工确认。"
    client = FakeClient(
        [
            {"message": {"tool_calls": [_tool_call("suggest_waves")]}},
            {"message": {"content": "suggest_waves"}},  # 独立 LLM 意图分类
            {"message": {"content": summary}},
        ]
    )
    registry = _registry("suggest_waves", suggestion)
    result = asyncio.run(Orchestrator(client, registry).answer("生成波次组合建议"))

    # 首轮选工具 + 独立意图分类 + follow_up LLM 归纳
    assert len(client.calls) == 3
    assert message_content({"message": {"content": result["answer"]}}) == summary
    assert result["tool_calls"][0]["name"] == "suggest_waves"
    assert result["mode"] == "native"
