from __future__ import annotations

import asyncio
import copy
import json
import logging
import os
import re
import time as _time
from collections.abc import Callable
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

from ..config import BASE_DIR
from ..adapters.sql_adapter import query_scope_var
from . import llm_cache
from .ep1_context_channel import ep1_context_channel
from .graph_execution_skeleton import graph_execution_skeleton
from ..tools.registry import ToolRegistry
from .intent_router import injection_policy, injection_settings, resolve_intent, suspects_injection
from .ollama_client import OllamaClient, message_content
# 工具执行超时硬失败：超时后不得把部分/空结果交给 LLM 编造答案。
_TOOL_CALL_TIMEOUT = max(1.0, float(os.environ.get("WMS_TOOL_CALL_TIMEOUT_SECONDS", "60")))

from .render import (
    collect_warnings,
    customer_view_executed,
    has_contradictory_order_status,
    has_contradictory_status,
    render_customer_fallback,
    has_hallucinated_context,
    has_hallucinated_entity,
    has_hallucinated_number,
    has_hallucinated_binding,
    has_hallucinated_warehouse_binding,
    humanize_datetime,
    humanize_technical_values,
    render_query_answer,
)

def _intent_examples_hint() -> str:
    """把意图样例压成少量典型问法注入主模型，避免每次都跑独立分类器。"""
    if yaml is None:
        return ""
    try:
        path = BASE_DIR / "config" / "intent_examples.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return ""
    lines: list[str] = []
    for name, examples in (data.get("tools") or {}).items():
        if not isinstance(examples, list):
            continue
        picks = [str(item) for item in examples[:2] if str(item).strip()]
        if picks:
            lines.append(f"用户这样问时选 {name}：{' / '.join(picks)}")
    return "\n".join(lines[:40])


SYSTEM_PROMPT = (
    "你是 WMS 仓储助手。用户用中文自然语言提问库存、波次组合、库位分配或货位优化。"
    "你必须先调用提供的工具查询真实数据，然后只根据工具返回的数字与建议回答，禁止编造或推测数量。"
    "所有结论性建议（建议采购、建议调拨、建议补货、优先处理、立即执行等）必须严格来自工具返回的 reason、suggestion、trigger 或 warning 字段；"
    "工具没有给出的业务原因或结论，一律不许自行推断、补充或发散。只陈述工具确实返回的数值与提示。"
    "算术、聚类、排序、匹配一律由工具完成，你不要自己计算或改写数字。"
    "不要编造仓库编码等参数；用户未明确指定仓库时不要传 warehouse_code。"
    "标准字段含义：sku_code 物料编码，sku_name 物料名称，warehouse_name 仓库名称，"
    "on_hand_qty 账面量，frozen_qty 冻结量，locked_qty 锁定量，available_qty 可用量。"
    "工具：query_inventory 查库存明细，inventory_summary 查库存汇总，stock_movements 查流水，"
    "suggest_waves 生成波次组合建议，suggest_locations 推荐库位，suggest_reslot 生成货位调整建议，"
    "forecast_demand 预测需求，predict_stockout 预测缺货，suggest_replenishment 动态补货，"
    "suggest_transfer 跨仓调拨，forecast_labor 人力预测，detect_anomalies 异常检测，"
    "predict_fulfillment_risk 履约风险，predict_maintenance 设备维护预测，suggest_pick_path 拣货路径。"
    "wms_recommend_putaway 给出入库单的最终上架库位，wms_recommend_pick 给出波次/出库单的最终拣货货源。"
    "这两个工具内部已完成后台合法性校验与 AI 优化仲裁，只返回一个最终推荐。"
    "普通回答禁止出现『后台口径』『AI 口径』『两套方案』『可以二选一』『仅供参考』等表达，"
    "也不要让用户比较、切换或自己判断谁对；直接给出工具返回的唯一结果。"
    "只有工具结果明确标注『测评对比模式』时，才说明那是算法核查用途，不是业务选项。"
    "本服务固定使用原生工具调用，不得用文字推测代替工具结果。"
    "回答用中文，简洁列出关键数字与建议；所有算法建议必须注明是只读草稿、需人工确认。"
    "引用订单号、物料编码、库位编码、数字时必须逐字照抄工具返回值，不得改写或缩写。"
    "若工具结果带 warning，必须用中文转述提示用户（如 location_unavailable 说成'库位坐标不可用'），不要输出英文技术值。"
    "工具返回的带 unit 字段必须原样读出单位，不得自行换算或改写。"
    "不要提及数据库、表名、字段名或任何技术细节。"
    "严禁向用户提及『工具』『工具列表』『函数』『function calling』『原生调用』等内部实现概念；"
    "用户问系统有哪些功能或菜单时，用客户能懂的话介绍支持的业务能力（如查库存、波次、上架、拣货、盘点、移库、预测与建议），不要说『工具列表里没有』。"
)

_INTENT_HINT = _intent_examples_hint()
if _INTENT_HINT:
    SYSTEM_PROMPT += "\n典型问法映射（内部参考，不要向用户复述）：\n" + _INTENT_HINT
logger = logging.getLogger(__name__)


def _answer_result(answer: str, executed: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    """统一结果出口：附带跨工具告警，供 UI 集中提示（不改动既有字段）。"""
    return {
        "answer": answer,
        "tool_calls": executed,
        "mode": "native",
        "warnings": collect_warnings(executed),
        **extra,
    }


EXTRACT_PROMPT = (
    "（仅作接口文档/调试用途，运行时禁用 prompt 降级）参数抽取器：只输出 JSON。"
    "可用 tool：query_inventory、inventory_summary、stock_movements、suggest_waves、"
    "suggest_locations、suggest_reslot、forecast_demand、predict_stockout、"
    "suggest_replenishment、suggest_transfer、forecast_labor、detect_anomalies、"
    "predict_fulfillment_risk、predict_maintenance、suggest_pick_path、null。"
    "格式：{\"tool\": \"工具名或null\", \"arguments\": {}}。不要自己计算任何数字。"
)

def _compact_tool_payload(executed: list[dict[str, Any]], max_items: int = 20) -> list[dict[str, Any]]:
    """大结果只送入前 N 条，避免撑爆 14B 上下文；原始完整结果仍保留在审计留痕里。"""
    view = customer_view_executed(executed)
    for call in view:
        result = call.get("result")
        if not isinstance(result, dict):
            continue
        data = result.get("data")
        if isinstance(data, list) and len(data) > max_items:
            result["data"] = data[:max_items]
            meta = result.get("meta") or {}
            meta["truncated"] = True
            meta["returned"] = max_items
            meta["total"] = len(data)
            result["meta"] = meta
    return view


def _synthesize_tool_call(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a deterministic tool call with arguments recovered from the question."""
    return {
        "id": f"semantic-{tool_name}",
        "function": {"name": tool_name, "arguments": arguments or {}},
    }


def _recover_intent_arguments(question: str, tool_name: str, registry: ToolRegistry) -> dict[str, Any]:
    """Recover obvious required arguments so semantic correction never calls blind."""
    try:
        definition = registry.get(tool_name)
    except KeyError:
        return {}
    properties = (definition.parameters or {}).get("properties") or {}
    required = (definition.parameters or {}).get("required") or []
    recovered: dict[str, Any] = {}
    for key in required:
        if key == "sku_code":
            value = _extract_sku_code(question)
        elif key == "wave_no":
            value = _extract_wave_no(question)
        elif key == "entity" and tool_name == "list_records":
            value = _infer_list_entity(question)
        else:
            value = None
        if value:
            recovered[key] = value
    if tool_name == "list_records" and "entity" in recovered and "keyword" in properties:
        keyword = _extract_list_keyword(question, str(recovered["entity"]))
        if keyword:
            recovered["keyword"] = keyword
    return recovered


async def _route_by_meaning(
    question: str,
    tool_calls: list[dict[str, Any]],
    registry: ToolRegistry,
    client: OllamaClient,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """主模型优先；分类器只在低置信度时兜底，且逐个调用纠正、不去重掉其他意图。"""
    valid_names = set(registry.names())
    calls = [call for call in tool_calls if isinstance(call, dict)]
    # P0-5 / P0-B（第 39 轮）：疑似 Prompt 注入时禁用分类器兜底，且与非注入路径同构地
    # 只保留已注册工具调用——绝不能因为「注入路径」反而放宽到未注册工具。
    # 决策点披露：注入疑似时 intent.tool=None，上层 answer() 走 irrelevant=True 拒答，
    # 不执行任何工具调用（含被劫持的 unknown 工具），也不回退到主模型原始 tool_calls。
    if suspects_injection(question):
        from ..observability import METRICS
        METRICS.inc("intent_injection_suspected")
        known_only = [
            call for call in calls
            if str((call.get("function") or {}).get("name") or "") in valid_names
        ]
        # 第 42 轮 P1-B：现场前 30 天观察期可显式设 injection_policy=observe（仅告警不拒答，
        # 用于采集真实问法误拦样本）；但仍丢弃未知工具、维持 <user_question> 隔离与工具白名单。
        # 默认 block：C-2 连已注册工具也一并丢弃，返回空列表本身即 fail-closed；
        # 上层 answer() 再按 intent.tool=None 走 irrelevant=True 拒答，形成双保险。
        if injection_policy() == "observe":
            return known_only, {
                "method": "injection_observe_only",
                "injection_suspected": True,
                "injection_observe_only": True,
                "observation_days": injection_settings()["observation_days"],
                "unknown_tool_calls_dropped": len(calls) - len(known_only),
            }
        return [], {
            "method": "injection_suspected",
            "injection_suspected": True,
            "tool": None,
            "known_tool_calls_dropped": len(known_only),
            "unknown_tool_calls_dropped": len(calls) - len(known_only),
        }
    known = [
        call for call in calls
        if str((call.get("function") or {}).get("name") or "") in valid_names
    ]
    unknown = [
        call for call in calls
        if str((call.get("function") or {}).get("name") or "") not in valid_names
    ]
    # 主模型已经给出合法工具调用：默认不再跑分类器，避免两套决策互相覆盖。
    # P1-3：known-but-wrong 语义一致性校验默认开启（仅显式关闭时关闭）——
    # 分类器与主模型结果不同时只打标 + 计数 known_tool_disagreement，绝不覆盖主模型。
    if known and not unknown:
        consistency_flag = os.environ.get("AI_KNOWN_TOOL_CONSISTENCY_CHECK", "1").strip().lower()
        if consistency_flag not in {"0", "false", "no", "off"}:
            try:
                check_intent = await resolve_intent(question, client, registry.names())
            except Exception:  # noqa: BLE001
                check_intent = None
            classifier_tool = str((check_intent or {}).get("tool") or "")
            known_names = [
                str((call.get("function") or {}).get("name") or "") for call in known
            ]
            if classifier_tool in valid_names and classifier_tool not in known_names:
                from ..observability import METRICS
                METRICS.inc("known_tool_disagreement")
                # P0-1：不以 next(iter(set)) 归因（受 hash 随机化影响、不可复现）；
                # 取主模型原始调用顺序中的首个合法工具名，仅用于 metric 归因，不影响实际执行。
                return known, {
                    "tool": known_names[0],
                    "method": "known-consistency-disagreement",
                    "disagreement": True,
                    "classifier_tool": classifier_tool,
                    "raw": (check_intent or {}).get("raw"),
                }
        return known, None

    intent = await resolve_intent(question, client, registry.names())
    best_tool = str((intent or {}).get("tool") or "")
    if best_tool not in valid_names:
        # 分类器无结论/判无关，但主模型有合法调用时，保留模型结果。
        return known, intent

    if not calls:
        arguments = _recover_intent_arguments(question, best_tool, registry)
        return [_synthesize_tool_call(best_tool, arguments)], intent

    try:
        best_params = (registry.get(best_tool).parameters or {}).get("properties") or {}
    except KeyError:
        return known, intent
    recovered = _recover_intent_arguments(question, best_tool, registry)
    corrected = list(known)
    seen = {
        str((call.get("function") or {}).get("name") or "") for call in corrected
    }
    for call in unknown:
        # 只纠正模型选错/未注册的调用，且同一工具只补一次，避免重复调用吞掉其他意图。
        if best_tool in seen:
            continue
        function = call.get("function") or {}
        old_args = dict(function.get("arguments") or {})
        compatible = {key: value for key, value in old_args.items() if key in best_params}
        for key, value in recovered.items():
            compatible.setdefault(key, value)
        corrected.append(
            {**call, "function": {**function, "name": best_tool, "arguments": compatible}}
        )
        seen.add(best_tool)
    return corrected, intent


MAX_TOOL_CALLS_PER_REQUEST = 3
# 工具并发上限：避免突发多工具查询打爆数据库连接池；默认 3 与单次调用上限一致。
TOOL_CONCURRENCY = max(1, int(os.environ.get("AI_TOOL_CONCURRENCY", "3")))
_tool_semaphore: asyncio.Semaphore | None = None


def _tool_gate() -> asyncio.Semaphore:
    """在事件循环内惰性创建信号量，避免导入期绑定错误的 loop。"""
    global _tool_semaphore
    if _tool_semaphore is None:
        _tool_semaphore = asyncio.Semaphore(TOOL_CONCURRENCY)
    return _tool_semaphore

_COMPOUND_ACTION = (
    r"(?:查|查询|查看|生成|做|建议|推荐|分析|预测|创建|新增|修改|安排|规划|计算|处理|补货|调拨|波次|上架|拣货|盘点|移库)"
)
_COMPOUND_PATTERN = re.compile(
    r"(?:先.{0,30}(?:然后|接着|随后|再|之后).{0,40}" + _COMPOUND_ACTION + r")"
    r"|(?:然后|接着|顺便|随后|再|之后)\s*(?:帮我|请|给我)?\s*" + _COMPOUND_ACTION
)

_PLACEHOLDER_HINTS = ("请提供", "请补充", "请填写", "请告诉我", "待提供", "待补充")
_PLACEHOLDER_VALUES = {
    "", "无", "未知", "none", "null", "n/a", "na", "string", "xxx", "todo", "example", "示例",
}
_FORBIDDEN_PUBLIC_PHRASES = ("后台口径", "AI 口径", "AI口径", "两套方案", "可以二选一", "二选一")
_PUBLIC_CONFIRMATION_TEXT = "以上为只读建议，需人工确认后执行。"


def _sanitize_public_answer(text: Any) -> str:
    """Replace model-written disclaimers with the product's single-result wording."""
    cleaned = str(text or "")
    cleaned = re.sub(
        r"[^。！\n]*仅供参考[^。！\n]*[。！]?",
        _PUBLIC_CONFIRMATION_TEXT,
        cleaned,
    )
    for phrase in _FORBIDDEN_PUBLIC_PHRASES:
        cleaned = cleaned.replace(phrase, "系统推荐")
    return cleaned


def _is_placeholder_argument(value: Any) -> bool:
    text = str(value or "").strip()
    if text.lower() in _PLACEHOLDER_VALUES:
        return True
    return any(hint in text for hint in _PLACEHOLDER_HINTS)


def _extract_sku_code(question: str) -> str | None:
    text = str(question or "").strip()
    patterns = (
        r"(?:物料|物料编码|物料名称|SKU|sku)\s*[:：]?\s*([A-Za-z0-9][A-Za-z0-9_\-]*)",
        r"名称是\s*([\u4e00-\u9fffA-Za-z0-9_\-]+?)\s*的物料",
        r"物料\s*([\u4e00-\u9fff]{2,12})\s*(?:推荐|放|上架|存放)",
    )
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            value = match.group(1).strip()
            if value and not _is_placeholder_argument(value):
                return value
    return None


def _extract_wave_no(question: str) -> str | None:
    match = re.search(r"(?:波次|wave)\s*[:：]?\s*([A-Za-z0-9_\-]{4,})", str(question or ""), re.IGNORECASE)
    if match:
        value = match.group(1).strip()
        if value and not _is_placeholder_argument(value):
            return value
    return None


# 全菜单清单问法兜底。14B 能正确选出 list_records，但偶尔漏填 entity/keyword；
# 别名、歧义优先级和关键词规则统一来自 config/list_query_aliases.yaml，新增菜单不改代码。
_LIST_ALIASES_PATH = BASE_DIR / "config" / "list_query_aliases.yaml"
_LIST_ALIAS_CACHE: dict[str, Any] = {}


def _load_list_query_aliases() -> dict[str, Any]:
    """Load menu query aliases with mtime-based hot reload."""
    try:
        stat = _LIST_ALIASES_PATH.stat()
        stamp = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        return {"rules": (), "keyword_patterns": (), "aliases": {}, "keyword_strip_suffixes": ()}
    cached = _LIST_ALIAS_CACHE.get("value")
    if cached is not None and _LIST_ALIAS_CACHE.get("stamp") == stamp:
        return cached
    try:
        data = yaml.safe_load(_LIST_ALIASES_PATH.read_text(encoding="utf-8")) if yaml else None
    except Exception:
        data = None
    rules: list[tuple[str, tuple[re.Pattern[str], ...], tuple[re.Pattern[str], ...]]] = []
    aliases: dict[str, tuple[str, ...]] = {}
    for raw in ((data or {}).get("rules") or []):
        if not isinstance(raw, dict):
            continue
        entity = str(raw.get("entity") or "").strip()
        if not entity:
            continue
        patterns: list[re.Pattern[str]] = []
        for value in raw.get("patterns") or []:
            try:
                patterns.append(re.compile(str(value), re.IGNORECASE))
            except re.error:
                continue
        excludes: list[re.Pattern[str]] = []
        for value in raw.get("exclude") or []:
            try:
                excludes.append(re.compile(str(value), re.IGNORECASE))
            except re.error:
                continue
        if not patterns:
            continue
        rules.append((entity, tuple(patterns), tuple(excludes)))
        aliases[entity] = tuple(
            str(value) for value in (raw.get("patterns") or []) if str(value).strip()
        )
    keyword_patterns: list[re.Pattern[str]] = []
    for value in ((data or {}).get("keyword_patterns") or []):
        try:
            keyword_patterns.append(re.compile(str(value), re.IGNORECASE))
        except re.error:
            continue
    loaded = {
        "rules": tuple(rules),
        "keyword_patterns": tuple(keyword_patterns),
        "aliases": aliases,
        "keyword_strip_suffixes": tuple(
            str(value) for value in ((data or {}).get("keyword_strip_suffixes") or []) if str(value).strip()
        ),
    }
    _LIST_ALIAS_CACHE["stamp"] = stamp
    _LIST_ALIAS_CACHE["value"] = loaded
    return loaded


def _infer_list_entity(question: str) -> str | None:
    text = str(question or "")
    for entity, patterns, excludes in _load_list_query_aliases()["rules"]:
        if any(pattern.search(text) for pattern in excludes):
            continue
        if any(pattern.search(text) for pattern in patterns):
            return entity
    return None


def _extract_list_keyword(question: str, entity: str) -> str | None:
    text = str(question or "").strip()
    config = _load_list_query_aliases()
    for pattern in config["keyword_patterns"]:
        match = pattern.search(text)
        if not match or not match.groups():
            continue
        punct = " ：:,，。？?！!；;"
        value = str(match.group(1) or "").strip(punct)
        suffixes = set(config["keyword_strip_suffixes"])
        suffixes.update(config["aliases"].get(entity, ()))
        for alias in sorted((item for item in suffixes if item), key=len, reverse=True):
            if value.endswith(alias) and len(value) > len(alias):
                value = value[: -len(alias)].strip(punct)
                break
        while value.endswith("的"):
            value = value[:-1].strip(punct)
        if value and not _is_placeholder_argument(value):
            return value
    return None


class Orchestrator:
    def __init__(self, client: OllamaClient, registry: ToolRegistry, mode: str = "auto") -> None:
        self.client = client
        self.registry = registry
        self.mode = mode

    def _normalize_arguments(self, question: str, tool_calls: list[dict[str, Any]]) -> None:
        """Remove model-written placeholders and recover obvious values from the question."""
        for call in tool_calls:
            function = call.get("function")
            if not isinstance(function, dict):
                continue
            name = str(function.get("name") or "")
            arguments = function.get("arguments")
            if not isinstance(arguments, dict):
                arguments = {}
            cleaned = {
                key: value for key, value in arguments.items() if not _is_placeholder_argument(value)
            }
            try:
                definition = self.registry.get(name)
            except KeyError:
                definition = None
            required = list((definition.parameters if definition else {}).get("required") or [])
            for key in required:
                if key in cleaned:
                    continue
                if key == "sku_code":
                    value = _extract_sku_code(question)
                elif key == "wave_no":
                    value = _extract_wave_no(question)
                elif key == "entity" and name == "list_records":
                    value = _infer_list_entity(question)
                else:
                    value = None
                if value:
                    cleaned[key] = value
            if name == "list_records":
                entity_value = str(cleaned.get("entity") or "")
                if entity_value and "keyword" not in cleaned:
                    keyword = _extract_list_keyword(question, entity_value)
                    if keyword:
                        cleaned["keyword"] = keyword
            function["arguments"] = cleaned

    async def _execute(self, tool_calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """并发执行多个工具，保持调用顺序；并发度受信号量限制。

        某些工具依赖 contextvars（query_scope_var / wms_token_var），
        asyncio.gather 在同一任务上下文中调度，子协程继承当前上下文，语义不变。
        """
        gate = _tool_gate()

        async def run_one(call: dict[str, Any]) -> dict[str, Any]:
            function = call.get("function") or {}
            name = str(function.get("name") or "")
            arguments = function.get("arguments") or {}
            if not isinstance(arguments, dict):
                arguments = {}
            from ..observability import METRICS
            started = _time.perf_counter()
            async with gate:
                try:
                    result = await asyncio.wait_for(
                        self.registry.call(name, arguments), timeout=_TOOL_CALL_TIMEOUT
                    )
                except asyncio.TimeoutError:
                    logger.warning("tool %s timed out after %.1fs", name, _TOOL_CALL_TIMEOUT)
                    try:
                        side_effect_free = bool(self.registry.get(name).side_effect_free)
                    except (KeyError, AttributeError):
                        side_effect_free = False  # 无定义元数据或未注册工具保守按副作用不确定处理
                    side_effect_uncertain = not side_effect_free
                    code = (
                        "TOOL_TIMEOUT_SIDE_EFFECT_UNCERTAIN" if side_effect_uncertain
                        else "TOOL_TIMEOUT"
                    )
                    from ..audit.api import session_context_var
                    session_ctx = session_context_var.get() or {}
                    fp_hash = str(session_ctx.get("session_fingerprint_sha256") or "") or None
                    fp_hint = f"（共享会话指纹 sha256={fp_hash}）" if fp_hash else ""
                    result = {
                        "ok": False,
                        "tool": name,
                        "timed_out": True,
                        "error_code": code,
                        "side_effect_free": side_effect_free,
                        "side_effect_uncertain": side_effect_uncertain,
                        "session_fingerprint": session_ctx.get("session_fingerprint"),
                        "session_fingerprint_sha256": fp_hash,
                        "error": (
                            f"工具 {name} 执行超时（>{_TOOL_CALL_TIMEOUT:g}s），"
                            "本次未取得完整真实数据，禁止依据部分结果作答，请稍后重试或联系管理员"
                            + ("；该工具存在可观测副作用，超时时刻之后可能继续执行，须人工核对系统状态"
                               f"{fp_hint}" if side_effect_uncertain else "")
                        ),
                    }
                except Exception as exc:
                    # 第 36 轮：底层异常原文可能含表名/路径/配置等内部细节，
                    # 只写日志、不回传给 LLM 汇总，避免泄露到客户回答。
                    logger.warning("tool %s failed [%s]: %s", name, type(exc).__name__, exc)
                    result = {
                        "ok": False,
                        "tool": name,
                        "error": (
                            f"查询执行失败（{type(exc).__name__}），已记录日志；"
                            "请稍后重试或联系管理员，勿依据本次结果做业务决策"
                        ),
                    }
            METRICS.observe_tool(_time.perf_counter() - started, bool(result.get("ok")))
            return {
                "id": call.get("id"),
                "name": name,
                "arguments": arguments,
                "result": result,
            }

        return await asyncio.gather(*(run_one(call) for call in tool_calls))

    async def _chat_timed(self, *args: Any, **kwargs: Any) -> Any:
        """统一 LLM 调用埋点：P3-8 公开调用次数与延迟分位。"""
        from ..observability import METRICS
        started = _time.perf_counter()
        try:
            return await self.client.chat(*args, **kwargs)
        finally:
            METRICS.observe_llm(_time.perf_counter() - started)
            METRICS.inc("llm_calls")

    async def _summarize(
        self,
        question: str,
        executed: list[dict[str, Any]],
        extra_system: str | None = None,
    ) -> str:
        system = extra_system or SYSTEM_PROMPT
        payload = json.dumps(executed, ensure_ascii=False)
        response = await self._chat_timed(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": question},
                {"role": "user", "content": f"工具返回结果（JSON）：{payload}\n请据此回答用户问题。"},
            ],
            options={"temperature": 0},
        )
        return message_content(response) or payload

    async def answer(
        self,
        question: str,
        on_progress: Callable[[str, str], None] | None = None,
        tool_call_guard: Callable[
            [str, list[dict[str, Any]], dict[str, Any] | None], dict[str, Any] | None
        ] | None = None,
    ) -> dict[str, Any]:
        def emit(stage: str, text: str) -> None:
            if on_progress is not None:
                on_progress(stage, text)

        intent: dict[str, Any] | None = None

        def _result(answer: str, executed: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
            # 第 99 轮：EP1 可达子图摘要可选消费数据通路；默认 off 返回 None，零行为变化。
            ep1_channel = ep1_context_channel(executed)
            # 第 100 轮：图引导多 Agent 执行骨架只读契约；默认 off 返回 None，不改 messages。
            graph_skeleton = graph_execution_skeleton(executed)
            return _answer_result(
                answer, executed,
                intent_tool=(intent or {}).get("tool"),
                # 第 91 轮 D8：把一致性分歧信号透出给 /chat 的行为风险评分，
                # 否则 behavior_risk.assess_behavior_risk 的 INTENT_DISAGREEMENT 永不触发。
                intent_disagreement=bool((intent or {}).get("disagreement")),
                **({"ep1_context_channel": ep1_channel} if ep1_channel is not None else {}),
                **({"graph_execution_skeleton": graph_skeleton} if graph_skeleton is not None else {}),
                **extra,
            )

        emit("intent", "正在理解您的问题…")
        if _COMPOUND_PATTERN.search(question):
            return {
                "answer": (
                    "我看到您一次提了两项仓储操作。为避免只完成一半，"
                    "请先告诉我先处理哪一项（例如先查库存，或先生成波次建议）；"
                    "完成后我会直接在结果里显示下一步入口。"
                ),
                "tool_calls": [],
                "mode": "native",
                "compound": True,
            }
        system_message = {"role": "system", "content": SYSTEM_PROMPT}
        user_message = {"role": "user", "content": question}
        tools = self.registry.ollama_tools()
        cache_messages = [system_message, user_message]
        scope = dict(query_scope_var.get() or {})
        cached_calls = llm_cache.get(cache_messages, tools, scope)
        if cached_calls is not None:
            from ..observability import METRICS
            METRICS.inc("cache_hits")
            # 缓存命中时必须深拷贝：后续 _normalize_arguments / 补 tool_call_id 会原地修改
            # tool_calls，直接复用缓存引用会污染后续同问题请求。
            tool_calls = [copy.deepcopy(c) for c in cached_calls if isinstance(c, dict)]
            response = {"message": {"role": "assistant", "tool_calls": tool_calls}, "cached": True}
            assistant_message = response["message"]
        else:
            response = await self._chat_timed(
                cache_messages, tools=tools, options={"temperature": 0}
            )
            assistant_message = dict(response.get("message") or {})
            assistant_message.setdefault("role", "assistant")
            tool_calls = list(assistant_message.get("tool_calls") or [])


        if not tool_calls:
            retry_message = {
                "role": "user",
                "content": f"{question}\n请直接调用已提供的工具查询真实数据，不要只用文字回答。",
            }
            response = await self._chat_timed(
                [system_message, user_message, retry_message],
                tools=tools,
                options={"temperature": 0},
            )
            assistant_message = dict(response.get("message") or {})
            assistant_message.setdefault("role", "assistant")
            tool_calls = list(assistant_message.get("tool_calls") or [])
            user_message = retry_message




        tool_calls, intent = await _route_by_meaning(question, tool_calls, self.registry, self.client)
        # 第 91 轮 D7：语义纠正/合成调用必须与 follow_up 送回 LLM 的 assistant 消息同步；
        # 否则 assistant.tool_calls 仍指向被丢弃的未注册工具，而 role=tool 返回纠正后的名称。
        if isinstance(assistant_message, dict):
            assistant_message["tool_calls"] = list(tool_calls)
        # 只缓存首轮模型直接给出的合法工具调用；经分类器纠正的结果不缓存，避免固化误判。
        if (
            cached_calls is None
            and tool_calls
            and not intent
            and all(
                str((call.get("function") or {}).get("name") or "") in set(self.registry.names())
                for call in tool_calls
            )
        ):
            llm_cache.put(cache_messages, tools, scope, tool_calls)
        if len(tool_calls) > MAX_TOOL_CALLS_PER_REQUEST:
            tool_calls = tool_calls[:MAX_TOOL_CALLS_PER_REQUEST]
            # OpenAI 兼容接口要求 assistant.tool_calls 与后续 role=tool 消息一一对应；
            # 只截断待执行列表而不截 assistant 消息会导致 400 或结果归属错乱。
            if isinstance(assistant_message, dict):
                assistant_message["tool_calls"] = list(tool_calls)

        # 仅在显式 WMS_SOP_ENFORCEMENT=enforce 且只读 SOP 时传入守卫；默认 shadow 为 None。
        if tool_call_guard is not None:
            rejection = tool_call_guard(question, tool_calls, intent)
            if rejection is not None:
                return _result(
                    rejection["answer"], [],
                    sop_enforcement_blocked=True,
                    sop_enforcement_probe=rejection["probe"],
                )

        if intent and not intent.get("tool"):
            return {
                "answer": (
                    "我是仓储助手，只能回答仓储相关问题（如查库存、波次、库位、预测与建议）。"
                    "请告诉我您要处理哪项仓储业务。"
                ),
                "tool_calls": [],
                "mode": "native",
                "irrelevant": True,
            }

        if not tool_calls:
            return {
                "answer": message_content(response) or "未得到回答",
                "tool_calls": [],
                "mode": "native",
            }

        emit("query", "正在查询真实仓储数据…")
        self._normalize_arguments(question, tool_calls)
        # 补齐 tool_call id，保证后续每个工具结果都能用匹配的 tool_call_id 回填给 OpenAI 兼容接口。
        for index, call in enumerate(tool_calls):
            if isinstance(call, dict) and not call.get("id"):
                call["id"] = f"call_{index}"
        executed = await self._execute(tool_calls)

        # 工具执行硬失败：跳过 LLM 解释，直接返回结构化失败，禁止用错误信息拼凑答案。
        from .tool_guard import guard_tool_execution
        from ..observability import METRICS as _GUARD_METRICS
        hard_failure = guard_tool_execution(executed)
        if hard_failure is not None:
            _GUARD_METRICS.inc("tool_execution_guard_fallback")
            return _result(hard_failure["answer"], executed,
                           hard_failure=True, tool_failure=hard_failure["tool_failure"])

        deterministic = render_query_answer(executed)
        if deterministic is not None:
            return _result(
                _sanitize_public_answer(humanize_datetime(deterministic)), executed
            )

        emit("summarize", "正在整理成客户能看懂的答案…")
        compacted = _compact_tool_payload(executed)
        # OpenAI 规范要求每条 tool_calls 各对应一条 role=tool 消息且 tool_call_id 精确匹配；
        # 多工具合并成一条会导致 vLLM/OpenAI 报 400 或模型无法分辨结果归属。
        tool_messages: list[dict[str, Any]] = []
        for index, item in enumerate(executed):
            call_id = str(item.get("id") or f"call_{index}")
            payload = compacted[index] if index < len(compacted) else item
            tool_messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call_id,
                    "name": str(item.get("name") or ""),
                    "content": json.dumps(payload, ensure_ascii=False),
                }
            )
        follow_up = await self._chat_timed(
            [
                system_message,
                user_message,
                assistant_message,
                *tool_messages,
            ],
            options={"temperature": 0},
        )
        answer = message_content(follow_up) or json.dumps(executed, ensure_ascii=False)


        # P3-8：逐层记录防幻觉拦截，便于公开四层各自拦截率（任一命中即确定性兜底）
        from ..observability import METRICS
        layer_checks = (
            ("layer1_number", has_hallucinated_number(answer, executed, allowed_text=question)),
            ("layer2_entity", has_hallucinated_entity(answer, executed, allowed_text=question)),
            ("layer3_status", has_contradictory_status(answer, executed, allowed_text=question)
             or has_contradictory_order_status(answer, executed, allowed_text=question)),
            ("layer4_binding", has_hallucinated_context(answer, executed, allowed_text=question)
             or has_hallucinated_binding(answer, executed, allowed_text=question)
             or has_hallucinated_warehouse_binding(answer, executed, allowed_text=question)),
        )
        if any(hit for _layer, hit in layer_checks):
            for layer, hit in layer_checks:
                if hit:
                    METRICS.inc(f"hallucination_{layer}")
            METRICS.inc("hallucination_fallbacks")
            answer = render_customer_fallback(executed)


        answer = humanize_technical_values(answer, executed)

        answer = humanize_datetime(answer)
        answer = _sanitize_public_answer(answer)
        return _result(answer, executed)
