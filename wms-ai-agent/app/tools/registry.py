""
from __future__ import annotations

import asyncio
from collections.abc import Mapping
from typing import Any, Callable

from pydantic import BaseModel, Field


class ToolDefinition(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    read_only: bool = True


def _coerce_value(key: str, value: Any, schema: Mapping[str, Any]) -> Any:
    """Coerce common LLM scalar slips without widening tool contracts."""
    expected = schema.get("type")
    if expected == "integer" and not isinstance(value, bool):
        if isinstance(value, str) and value.strip().lstrip("+-").isdigit():
            return int(value.strip())
    elif expected == "number" and not isinstance(value, bool):
        if isinstance(value, str):
            try:
                return float(value.strip())
            except ValueError:
                pass
    elif expected == "string" and value is not None and not isinstance(value, str):
        return str(value)
    elif expected == "boolean" and isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "1", "yes"}:
            return True
        if lowered in {"false", "0", "no"}:
            return False
    enum = schema.get("enum")
    if isinstance(enum, list) and enum and value not in enum:
        raise ValueError(f"参数 {key} 只能取以下值：{'、'.join(str(item) for item in enum)}")
    return value


class ToolRegistry:
    def __init__(self) -> None:
        self._definitions: dict[str, ToolDefinition] = {}
        self._handlers: dict[str, Callable[..., Any]] = {}

    def register(self, definition: ToolDefinition, handler: Callable[..., Any]) -> None:
        if definition.name in self._definitions:
            raise ValueError(f"工具重复注册: {definition.name}")
        self._definitions[definition.name] = definition
        self._handlers[definition.name] = handler

    def names(self) -> list[str]:
        return sorted(self._definitions)

    def definitions(self) -> list[ToolDefinition]:
        return [self._definitions[name] for name in self.names()]

    def get(self, name: str) -> ToolDefinition:
        return self._definitions[name]

    async def call(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        if name not in self._handlers:
            raise KeyError(f"未注册工具: {name}")
        raw_args = arguments or {}
        if not isinstance(raw_args, dict):
            raise ValueError("工具参数必须是对象")

        definition = self._definitions[name]
        parameters = definition.parameters or {}
        required = parameters.get("required") or []
        properties = parameters.get("properties") or {}
        # 没有声明参数 schema 的工具不接受任何 LLM 传参，避免幻觉字段透传到 handler。
        if not properties and raw_args:
            raise ValueError("该能力不接受参数，请直接提问或按表单填写后再提交。")
        # LLM 偶尔会补出不存在的参数或把数字写成字符串；先按声明收敛，再校验必填。
        args = {
            key: _coerce_value(key, value, properties.get(key) or {})
            for key, value in raw_args.items()
            if key in properties
        }
        missing: list[str] = []
        for key in required:
            value = args.get(key)
            if value is None or (isinstance(value, str) and not value.strip()):
                missing.append(key)
        if missing:
            labels: list[str] = []
            for key in missing:
                schema = properties.get(key) or {}
                description = str(schema.get("description") or "").strip()
                labels.append(description or key)
            raise ValueError("缺少必填信息：" + "、".join(labels) + "，请补充后再试。")

        handler = self._handlers[name]
        if asyncio.iscoroutinefunction(handler):
            return await handler(**args)
        return await asyncio.to_thread(handler, **args)

    def ollama_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": definition.name,
                    "description": definition.description,
                    "parameters": definition.parameters,
                },
            }
            for definition in self.definitions()
        ]

    def describe(self) -> list[dict[str, Any]]:
        return [
            {
                "name": d.name,
                "description": d.description,
                "parameters": d.parameters,
                "read_only": d.read_only,
            }
            for d in self.definitions()
        ]




WRITE_TOOL_STUBS: dict[str, dict[str, Any]] = {
    "adjust_inventory": {
        "enabled": False,
        "description": "写操作占位，未实现；需人工审批后经业务 API 执行",
    },
    "create_outbound_order": {
        "enabled": False,
        "description": "写操作占位，未实现；AI 只生成草稿，不直接下单",
    },
}
