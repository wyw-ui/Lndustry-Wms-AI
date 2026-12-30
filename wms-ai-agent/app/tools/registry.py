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
    # 超时语义：True 表示 handler 在被 asyncio.to_thread 取消后仍不会留下可观测副作用；
    # 默认 False（fail-closed）：新增工具若忘记标注，超时按「副作用不确定」披露，
    # 只有经逐项确认纯只读的工具才显式声明 side_effect_free=True。
    side_effect_free: bool = False
    # P3-1：工具声明渲染提示/模板名，渲染层查表而非按工具名硬编码。
    render_hint: str = ""


def _coerce_value(key: str, value: Any, schema: Mapping[str, Any]) -> Any:
    """Coerce common LLM scalar slips without widening tool contracts.

    P1-6：强转失败显式报错，不再静默回退默认值/原值；数字型参数做范围校验。
    """
    expected = schema.get("type")
    if expected == "integer" and not isinstance(value, bool):
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.lstrip("+-").isdigit():
                value = int(stripped)
            else:
                raise ValueError(f"参数 {key} 需要整数，收到 {value!r}，无法转换")
        elif not isinstance(value, int):
            raise ValueError(f"参数 {key} 需要整数，收到 {value!r}，无法转换")
    elif expected == "number" and not isinstance(value, bool):
        if isinstance(value, str):
            try:
                value = float(value.strip())
            except ValueError as exc:
                raise ValueError(f"参数 {key} 需要数字，收到 {value!r}，无法转换") from exc
        elif not isinstance(value, (int, float)):
            raise ValueError(f"参数 {key} 需要数字，收到 {value!r}，无法转换")
    elif expected == "string" and value is not None and not isinstance(value, str):
        value = str(value)
    elif expected == "boolean" and isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "1", "yes"}:
            value = True
        elif lowered in {"false", "0", "no"}:
            value = False
        else:
            raise ValueError(f"参数 {key} 需要布尔值，收到 {value!r}，无法转换")
    enum = schema.get("enum")
    if isinstance(enum, list) and enum and value not in enum:
        raise ValueError(
            f"参数 {key}={value!r} 非法，可选：{'、'.join(str(item) for item in enum)}"
        )
    # 数字范围校验：clamp 前先拒绝明显越界，避免静默用错参数。
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        minimum = schema.get("minimum")
        maximum = schema.get("maximum")
        if minimum is not None and value < minimum:
            raise ValueError(f"参数 {key} 不得小于 {minimum}，收到 {value}")
        if maximum is not None and value > maximum:
            raise ValueError(f"参数 {key} 不得大于 {maximum}，收到 {value}")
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
        # P3-3：软边界统一 clamp + warnings；硬边界 minimum/maximum 仍严格报错不静默改值。
        coercion_warnings: list[str] = []
        # 第 91 轮 D1：先按 schema 强转，再执行软边界 clamp。
        # 旧实现只对原始 int/float 做 clamp，LLM 传字符串数字（如 "999"）会绕过
        # soft_maximum 直接进入 handler，造成参数校验绕过；强转后再 clamp 消除该缝隙。
        args: dict[str, Any] = {}
        for key, value in raw_args.items():
            if key not in properties:
                continue
            schema = properties.get(key) or {}
            coerced = _coerce_value(key, value, schema)
            if isinstance(coerced, (int, float)) and not isinstance(coerced, bool):
                soft_min = schema.get("soft_minimum")
                soft_max = schema.get("soft_maximum")
                if soft_min is not None and coerced < soft_min:
                    coercion_warnings.append(f"参数 {key}={coerced} 低于软下限 {soft_min}，已 clamp 到 {soft_min}")
                    coerced = soft_min
                if soft_max is not None and coerced > soft_max:
                    coercion_warnings.append(f"参数 {key}={coerced} 高于软上限 {soft_max}，已 clamp 到 {soft_max}")
                    coerced = soft_max
            args[key] = coerced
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
            result = await handler(**args)
        else:
            result = await asyncio.to_thread(handler, **args)
        # P1-6 参数回显：让 LLM/审计看到实际用了哪些参数（强转/剔除幻觉字段之后）。
        # 只注入到带 meta 的 ToolResult 结果（写入 meta.arguments_used），
        # 不改变简单 handler 的返回结构，避免污染既有精确断言与非 dict 返回类型。
        if isinstance(result, dict) and isinstance(result.get("meta"), dict):
            meta = dict(result["meta"])
            meta.setdefault("arguments_used", dict(args))
            if coercion_warnings:
                meta["coercion_warnings"] = coercion_warnings
            result = {**result, "meta": meta}
        return result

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
                "side_effect_free": d.side_effect_free,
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
