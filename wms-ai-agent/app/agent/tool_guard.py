"""ToolExecutionGuard：工具执行失败时硬失败，禁止 LLM 解释或润色错误。

立库场景下工具失败（SQL 超时、适配器异常、算法返回空且要求显式失败）必须
原样上报，不得由 14B 用错误信息拼凑看似合理的回答；失败路径与成功路径
同等权重进入审计留痕（由 orchestrator 的 tool_calls 与 METRICS 记录）。
"""
from __future__ import annotations

import logging
from typing import Any

_logger = logging.getLogger(__name__)


def guard_tool_execution(executed: list[dict[str, Any]]) -> dict[str, Any] | None:
    """返回首个硬失败的结构化结果；无失败时返回 None 继续正常渲染。"""
    for item in executed or []:
        if not isinstance(item, dict):
            continue
        result = item.get("result")
        if not isinstance(result, dict):
            continue
        timed_out = (
            result.get("timed_out") is True
            or str(result.get("error_code") or "") == "TOOL_TIMEOUT"
        )
        empty_required = result.get("empty_required") is True
        # 超时独立于 ok/error 字段硬失败：即使工具返回部分结果或未标记失败，
        # 也不得交给 LLM 解释、润色或补全。
        if not timed_out and result.get("ok") is not False and not empty_required:
            continue
        tool = str(item.get("name") or result.get("tool") or "unknown")
        error_summary = str(
            result.get("error") or result.get("message") or "工具执行失败（无错误摘要）"
        )[:400]
        code = (
            "TOOL_EXECUTION_TIMEOUT" if timed_out
            else ("TOOL_EMPTY_REQUIRED" if empty_required else "TOOL_EXECUTION_FAILED")
        )
        _logger.warning("ToolExecutionGuard 硬失败: tool=%s code=%s summary=%s", tool, code, error_summary)
        return {
            "answer": (
                f"工具 {tool} 执行{'超时' if timed_out else '失败'}（{code}）：{error_summary}。"
                "本次未取得完整真实仓储数据，不得依据部分结果或推测做业务决策，请稍后重试或联系管理员。"
            ),
            "hard_failure": True,
            "tool_failure": {
                "error_code": code,
                "tool": tool,
                "error_summary": error_summary,
                "empty_required": empty_required,
                "timed_out": timed_out,
                "bypass_llm_explanation": True,
            },
        }
    return None
