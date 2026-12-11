"""Tests for deterministic recovery of tool arguments from natural language."""
from __future__ import annotations

from typing import Any

from app.agent.orchestrator import Orchestrator, _sanitize_public_answer
from app.tools.registry import ToolDefinition, ToolRegistry


def _registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="suggest_locations",
            description="推荐上架库位",
            parameters={
                "type": "object",
                "properties": {"sku_code": {"type": "string"}},
                "required": ["sku_code"],
            },
        ),
        lambda sku_code: {"ok": True},
    )
    registry.register(
        ToolDefinition(
            name="suggest_pick_path",
            description="拣货路径",
            parameters={
                "type": "object",
                "properties": {
                    "wave_no": {"type": "string"},
                    "warehouse_code": {"type": "string"},
                },
                "required": [],
            },
        ),
        lambda **kwargs: {"ok": True},
    )
    registry.register(
        ToolDefinition(
            name="list_records",
            description="查询档案清单",
            parameters={
                "type": "object",
                "properties": {"entity": {"type": "string"}},
                "required": ["entity"],
            },
        ),
        lambda **kwargs: {"ok": True},
    )
    return registry


def test_normalize_arguments_recovers_sku_code_from_question() -> None:
    orchestrator = Orchestrator(client=object(), registry=_registry())  # type: ignore[arg-type]
    calls: list[dict[str, Any]] = [
        {"function": {"name": "suggest_locations", "arguments": {}}}
    ]
    orchestrator._normalize_arguments("物料 AI-MOTOR-01 推荐上架库位", calls)
    assert calls[0]["function"]["arguments"]["sku_code"] == "AI-MOTOR-01"


def test_normalize_arguments_removes_model_placeholders() -> None:
    orchestrator = Orchestrator(client=object(), registry=_registry())  # type: ignore[arg-type]
    calls: list[dict[str, Any]] = [
        {
            "function": {
                "name": "suggest_pick_path",
                "arguments": {
                    "wave_no": "请提供波次号",
                    "warehouse_code": "请提供仓库编码",
                },
            }
        }
    ]
    orchestrator._normalize_arguments("拣货路径怎么走", calls)
    assert calls[0]["function"]["arguments"] == {}


def test_normalize_arguments_recovers_list_entity_from_question() -> None:
    orchestrator = Orchestrator(client=object(), registry=_registry())  # type: ignore[arg-type]
    cases = [
        ("当前物料都配置了什么", "item_sku"),
        ("配置的物料都有什么分类", "item_category"),
        ("有哪些库存预警", "item_stock_warning"),
        ("作业策略有哪些", "strategy"),
        ("库位列表", "location"),
    ]
    for question, expected in cases:
        calls: list[dict[str, Any]] = [
            {"function": {"name": "list_records", "arguments": {}}}
        ]
        orchestrator._normalize_arguments(question, calls)
        assert calls[0]["function"]["arguments"]["entity"] == expected, question


def test_public_answer_replaces_forbidden_disclaimer() -> None:
    answer = _sanitize_public_answer(
        "日均35件，总计775件。以上预测仅供参考，建议根据实际情况进行调整。"
    )
    assert "仅供参考" not in answer
    assert "以上为只读建议，需人工确认后执行。" in answer
    assert "日均35件，总计775件。" in answer
