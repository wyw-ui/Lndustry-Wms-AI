"""运行时可观测性：延迟 P95、工具成功率、幻觉分层拦截、采纳率、执行成功率。

无 Prometheus 客户端依赖，输出标准文本格式供 Prometheus / 日志采集。
所有指标进程内聚合，重启清零；长期留档由外部采集系统负责。

P3-8：所有暴露指标在 METRIC_CATALOG 中公开定义（名称/分组/类型/口径），
可通过 GET /metrics/catalog 与 /metrics/summary 一并获取，避免"有指标无字典"。
"""
from __future__ import annotations

import threading
from collections import deque
from typing import Any


class _Counter:
    def __init__(self) -> None:
        self.value = 0

    def inc(self, amount: int = 1) -> None:
        self.value += amount


class _Histogram:
    def __init__(self, max_samples: int = 2000) -> None:
        self.samples: deque[float] = deque(maxlen=max_samples)

    def observe(self, value: float) -> None:
        self.samples.append(value)

    def snapshot(self) -> dict[str, float]:
        if not self.samples:
            return {"count": 0, "p50": 0.0, "p95": 0.0, "avg": 0.0}
        ordered = sorted(self.samples)
        count = len(ordered)
        return {
            "count": count,
            "p50": round(ordered[int(count * 0.5)], 4),
            "p95": round(ordered[min(count - 1, int(count * 0.95))], 4),
            "avg": round(sum(ordered) / count, 4),
        }


# (分组, 指标名, 类型, 口径说明)
METRIC_CATALOG: tuple[tuple[str, str, str, str], ...] = (
    ("request", "total", "counter", "HTTP 请求总数"),
    ("request", "errors_5xx", "counter", "HTTP 5xx 响应数"),
    ("request", "p50", "histogram_seconds", "HTTP 请求延迟 P50（秒）"),
    ("request", "p95", "histogram_seconds", "HTTP 请求延迟 P95（秒）"),
    ("request", "avg", "histogram_seconds", "HTTP 请求平均延迟（秒）"),
    ("llm", "count", "counter", "LLM 调用次数（含分类与总结）"),
    ("llm", "p50", "histogram_seconds", "LLM 延迟 P50（秒）"),
    ("llm", "p95", "histogram_seconds", "LLM 延迟 P95（秒）"),
    ("llm", "avg", "histogram_seconds", "LLM 平均延迟（秒）"),
    ("tool", "total", "counter", "工具调用总数"),
    ("tool", "failures", "counter", "工具调用失败数"),
    ("tool", "success_rate", "ratio", "工具成功率 = (total-failures)/total"),
    ("tool", "p95", "histogram_seconds", "工具延迟 P95（秒）"),
    ("quality", "hallucination_fallbacks", "counter", "防幻觉命中后走确定性兜底总数"),
    ("quality", "hallucination_layer1_number", "counter", "第一层数字白名单拦截数"),
    ("quality", "hallucination_layer2_entity", "counter", "第二层实体/词表拦截数"),
    ("quality", "hallucination_layer3_status", "counter", "第三层状态枚举冲突拦截数"),
    ("quality", "hallucination_layer4_binding", "counter", "第四层上下文/实体-数值-仓名绑定拦截数"),
    ("quality", "llm_cache_hits", "counter", "LLM 工具调用缓存命中数"),
    ("quality", "known_tool_disagreement", "counter", "工具合法但语义分歧数（P1-3）"),
    ("quality", "intent_injection_suspected", "counter", "意图分类器疑似 Prompt 注入数（P0-5）"),
    ("quality", "tool_execution_guard_fallback", "counter", "工具执行失败硬失败跳过 LLM 解释次数"),
    ("quality", "sse_errors", "counter", "SSE 标准错误帧发送数（P3-5）"),
    ("quality", "forecast_accuracy_checks", "counter", "预测滚动准确率巡检次数（P1-9）"),
    ("quality", "blocking_suggestions_excluded", "counter", "立库物理约束 blocking 波次被排除出建议中心次数（P0-3）"),
    ("quality", "sop_shadow_matched", "counter", "影子强制：高置信度命中 SOP 的请求数"),
    ("quality", "sop_shadow_would_block", "counter", "影子强制：若强制将因图外工具阻断的次数"),
    ("quality", "sop_shadow_required_skipped", "counter", "影子强制：跳过必需节点仅披露的次数"),
    ("quality", "sop_shadow_would_block_rate", "ratio", "影子强制预计阻断率 = would_block/matched"),
    ("quality", "sop_enforce_blocked", "counter", "强制模式：因图外工具实际阻断的次数"),
    ("quality", "behavior_risk_elevated", "counter", "行为分布偏移监控：风险等级 elevated/high 的次数"),
    ("quality", "behavior_distribution_shift", "counter", "行为分布偏移监控：滑动窗口类别分布相对基线卡方检验显著偏离次数"),
    ("quality", "behavior_unclassified_tool_calls", "counter", "行为监控盲区计数：未登记类别真源、被排除出卡方检验的工具调用次数"),
    ("quality", "behavior_cold_start_novel_suppressed", "counter", "行为监控盲区计数：冷启动期 novel 维度失效被抑制计分的新工具信号次数"),
    ("quality", "chat_twin_suggestion_blocked", "counter", "对话路径自动登记建议：TwinValidator 字段级只读验证判定确定性物理不可行而排除的次数"),
    ("quality", "chat_twin_suggestion_unverified", "counter", "对话路径自动登记建议：TwinValidator 字段级只读验证 UNAVAILABLE、仅披露未验证的次数"),
    ("quality", "sop_shadow_near_miss", "counter", "影子强制覆盖偏差：意图工具落在 SOP 范围内但显式触发词未命中的疑似漏命中次数"),
    ("quality", "sop_shadow_trigger_only", "counter", "影子强制覆盖偏差：显式触发词命中但意图工具不在 SOP 范围内的次数"),
    ("suggestions", "created", "counter", "建议创建数"),
    ("suggestions", "approved", "counter", "建议审批通过数"),
    ("suggestions", "executed", "counter", "建议成功执行数"),
    ("suggestions", "execution_failures", "counter", "建议执行失败数"),
    ("suggestions", "adoption_rate", "ratio", "采纳率 = approved/created"),
    ("suggestions", "execution_success_rate", "ratio", "执行成功率 = executed/approved"),
    ("approval", "count", "counter", "审批完成数（成功或失败）"),
    ("approval", "p50", "histogram_seconds", "审批到执行完成耗时 P50（秒）"),
    ("approval", "p95", "histogram_seconds", "审批到执行完成耗时 P95（秒）"),
    ("approval", "retry_exhausted", "counter", "超过重试上限转人工次数（P3-12）"),
)


class Metrics:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.request_latency = _Histogram()
        self.llm_latency = _Histogram()
        self.tool_latency = _Histogram()
        self.approval_latency = _Histogram()
        self.requests = _Counter()
        self.requests_5xx = _Counter()
        self.tool_calls = _Counter()
        self.tool_failures = _Counter()
        self.hallucination_fallbacks = _Counter()
        self.hallucination_layer1_number = _Counter()
        self.hallucination_layer2_entity = _Counter()
        self.hallucination_layer3_status = _Counter()
        self.hallucination_layer4_binding = _Counter()
        self.llm_calls = _Counter()
        self.cache_hits = _Counter()
        self.known_tool_disagreement = _Counter()
        self.intent_injection_suspected = _Counter()
        self.tool_execution_guard_fallback = _Counter()
        self.sse_errors = _Counter()
        self.forecast_accuracy_checks = _Counter()
        self.suggestions_created = _Counter()
        self.suggestions_approved = _Counter()
        self.suggestions_executed = _Counter()
        self.execution_failures = _Counter()
        self.approvals = _Counter()
        self.retry_exhausted = _Counter()
        self.blocking_suggestions_excluded = _Counter()
        self.sop_shadow_matched = _Counter()
        self.sop_shadow_would_block = _Counter()
        self.sop_shadow_required_skipped = _Counter()
        self.sop_enforce_blocked = _Counter()
        self.behavior_risk_elevated = _Counter()
        self.behavior_distribution_shift = _Counter()
        self.behavior_unclassified_tool_calls = _Counter()
        self.behavior_cold_start_novel_suppressed = _Counter()
        self.chat_twin_suggestion_blocked = _Counter()
        self.chat_twin_suggestion_unverified = _Counter()
        self.sop_shadow_near_miss = _Counter()
        self.sop_shadow_trigger_only = _Counter()

    def observe_request(self, seconds: float, status_code: int) -> None:
        with self.lock:
            self.request_latency.observe(seconds)
            self.requests.inc()
            if status_code >= 500:
                self.requests_5xx.inc()

    def observe_llm(self, seconds: float) -> None:
        with self.lock:
            self.llm_latency.observe(seconds)

    def observe_tool(self, seconds: float, ok: bool) -> None:
        with self.lock:
            self.tool_latency.observe(seconds)
            self.tool_calls.inc()
            if not ok:
                self.tool_failures.inc()

    def observe_approval(self, seconds: float) -> None:
        with self.lock:
            self.approval_latency.observe(seconds)
            self.approvals.inc()

    def inc(self, name: str, amount: int = 1) -> None:
        with self.lock:
            counter = getattr(self, name, None)
            if isinstance(counter, _Counter):
                counter.inc(amount)

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            def rate(numerator: int, denominator: int) -> float:
                return round(numerator / denominator, 4) if denominator else 0.0
            tool_total = self.tool_calls.value
            suggestion_total = self.suggestions_created.value
            fallback_total = self.hallucination_fallbacks.value
            return {
                "request": {
                    **self.request_latency.snapshot(),
                    "total": self.requests.value,
                    "errors_5xx": self.requests_5xx.value,
                },
                "llm": {
                    **self.llm_latency.snapshot(),
                    "count": self.llm_calls.value,
                },
                "tool": {
                    **self.tool_latency.snapshot(),
                    "total": tool_total,
                    "failures": self.tool_failures.value,
                    "success_rate": rate(tool_total - self.tool_failures.value, tool_total),
                },
                "quality": {
                    "hallucination_fallbacks": fallback_total,
                    "hallucination_layer1_number": self.hallucination_layer1_number.value,
                    "hallucination_layer2_entity": self.hallucination_layer2_entity.value,
                    "hallucination_layer3_status": self.hallucination_layer3_status.value,
                    "hallucination_layer4_binding": self.hallucination_layer4_binding.value,
                    "hallucination_layer_rate": rate(
                        fallback_total, self.llm_calls.value + fallback_total
                    ),
                    "llm_cache_hits": self.cache_hits.value,
                    "llm_cache_hit_rate": rate(
                        self.cache_hits.value, self.llm_calls.value + self.cache_hits.value
                    ),
                    "known_tool_disagreement": self.known_tool_disagreement.value,
                    "intent_injection_suspected": self.intent_injection_suspected.value,
                    "tool_execution_guard_fallback": self.tool_execution_guard_fallback.value,
                    "sse_errors": self.sse_errors.value,
                    "forecast_accuracy_checks": self.forecast_accuracy_checks.value,
                    "blocking_suggestions_excluded": self.blocking_suggestions_excluded.value,
                    "sop_shadow_matched": self.sop_shadow_matched.value,
                    "sop_shadow_would_block": self.sop_shadow_would_block.value,
                    "sop_shadow_required_skipped": self.sop_shadow_required_skipped.value,
                    "sop_shadow_would_block_rate": rate(
                        self.sop_shadow_would_block.value, self.sop_shadow_matched.value
                    ),
                    "sop_enforce_blocked": self.sop_enforce_blocked.value,
                    "behavior_risk_elevated": self.behavior_risk_elevated.value,
                    "behavior_distribution_shift": self.behavior_distribution_shift.value,
                    "behavior_unclassified_tool_calls": self.behavior_unclassified_tool_calls.value,
                    "behavior_cold_start_novel_suppressed": self.behavior_cold_start_novel_suppressed.value,
                    "chat_twin_suggestion_blocked": self.chat_twin_suggestion_blocked.value,
                    "chat_twin_suggestion_unverified": self.chat_twin_suggestion_unverified.value,
                    "sop_shadow_near_miss": self.sop_shadow_near_miss.value,
                    "sop_shadow_trigger_only": self.sop_shadow_trigger_only.value,
                },
                "suggestions": {
                    "created": suggestion_total,
                    "approved": self.suggestions_approved.value,
                    "executed": self.suggestions_executed.value,
                    "adoption_rate": rate(self.suggestions_approved.value, suggestion_total),
                    "execution_success_rate": rate(
                        self.suggestions_executed.value, self.suggestions_approved.value
                    ),
                    "execution_failures": self.execution_failures.value,
                },
                "approval": {
                    **self.approval_latency.snapshot(),
                    "count": self.approvals.value,
                    "retry_exhausted": self.retry_exhausted.value,
                },
            }

    def catalog(self) -> list[dict[str, str]]:
        return [
            {"name": f"wms_ai_{group}_{key}", "group": group, "type": kind, "description": desc}
            for group, key, kind, desc in METRIC_CATALOG
        ]

    def prometheus(self) -> str:
        data = self.snapshot()
        lines: list[str] = []
        for group, values in data.items():
            for key, value in values.items():
                if isinstance(value, (dict, list)):
                    continue
                metric = f"wms_ai_{group}_{key}".replace(".", "_")
                lines.append(f"# TYPE {metric} gauge")
                lines.append(f"{metric} {value}")
        return "\n".join(lines) + "\n"


METRICS = Metrics()
