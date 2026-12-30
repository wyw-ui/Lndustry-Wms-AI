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
        error_code = str(result.get("error_code") or "")
        side_effect_uncertain = (
            result.get("side_effect_uncertain") is True
            or error_code == "TOOL_TIMEOUT_SIDE_EFFECT_UNCERTAIN"
        )
        timed_out = (
            result.get("timed_out") is True
            or error_code in {"TOOL_TIMEOUT", "TOOL_TIMEOUT_SIDE_EFFECT_UNCERTAIN"}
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
            "TOOL_TIMEOUT_SIDE_EFFECT_UNCERTAIN" if side_effect_uncertain
            else ("TOOL_EXECUTION_TIMEOUT" if timed_out
                  else ("TOOL_EMPTY_REQUIRED" if empty_required else "TOOL_EXECUTION_FAILED"))
        )
        # 共享会话上下文指纹（与 approval_log.detail_json 同口径），供现场在共享审计流中定位超时来源
        fp = result.get("session_fingerprint")
        fp_hash = str(result.get("session_fingerprint_sha256") or "").strip() or None
        if fp_hash is None and isinstance(fp, dict) and fp:
            from ..audit.api import fingerprint_hash
            fp_hash = fingerprint_hash(fp)
        fp_hint = f"（共享会话指纹 sha256={fp_hash}）" if fp_hash else ""
        _logger.warning("ToolExecutionGuard 硬失败: tool=%s code=%s summary=%s%s", tool, code, error_summary, fp_hint)
        return {
            "answer": (
                f"工具 {tool} 执行{'超时' if timed_out else '失败'}（{code}）：{error_summary}。"
                "本次未取得完整真实仓储数据，不得依据部分结果或推测做业务决策，请稍后重试或联系管理员。"
                + ("超时时刻之后可能发生的副作用须人工核对，不得假定系统状态未变更，"
                   f"请按共享会话指纹定位本次请求{fp_hint}。"
                   if side_effect_uncertain else "")
            ),
            "hard_failure": True,
            "tool_failure": {
                "error_code": code,
                "tool": tool,
                "error_summary": error_summary,
                "empty_required": empty_required,
                "timed_out": timed_out,
                "side_effect_uncertain": side_effect_uncertain,
                "session_fingerprint": fp,
                "session_fingerprint_sha256": fp_hash,
                "bypass_llm_explanation": True,
            },
        }
    return None
