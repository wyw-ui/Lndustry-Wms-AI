""
from __future__ import annotations

import asyncio
from typing import Any, Callable

from pydantic import BaseModel, Field


class ToolDefinition(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    read_only: bool = True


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
        args = arguments or {}
        if not isinstance(args, dict):
            raise ValueError("工具参数必须是对象")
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
