""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

from ..config import BASE_DIR
from ..tools.registry import ToolRegistry
from .intent_router import resolve_intent
from .ollama_client import OllamaClient, message_content
from .render import (
    collect_warnings,
    customer_view_executed,
    has_contradictory_status,
    render_customer_fallback,
    has_hallucinated_entity,
    has_hallucinated_number,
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
    known = [
        call for call in calls
        if str((call.get("function") or {}).get("name") or "") in valid_names
    ]
    unknown = [
        call for call in calls
        if str((call.get("function") or {}).get("name") or "") not in valid_names
    ]
    # 主模型已经给出合法工具调用：不再跑分类器，避免两套决策互相覆盖。
    if known and not unknown:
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
        executed: list[dict[str, Any]] = []
        for call in tool_calls:
            function = call.get("function") or {}
            name = str(function.get("name") or "")
            arguments = function.get("arguments") or {}
            if not isinstance(arguments, dict):
                arguments = {}
            try:
                result = await self.registry.call(name, arguments)
            except Exception as exc:
                result = {"ok": False, "tool": name, "error": str(exc)}
            executed.append(
                {
                    "id": call.get("id"),
                    "name": name,
                    "arguments": arguments,
                    "result": result,
                }
            )
        return executed

    async def _summarize(
        self,
        question: str,
        executed: list[dict[str, Any]],
        extra_system: str | None = None,
    ) -> str:
        system = extra_system or SYSTEM_PROMPT
        payload = json.dumps(executed, ensure_ascii=False)
        response = await self.client.chat(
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
    ) -> dict[str, Any]:
        ""
        def emit(stage: str, text: str) -> None:
            if on_progress is not None:
                on_progress(stage, text)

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
        response = await self.client.chat(
            [system_message, user_message], tools=tools, options={"temperature": 0}
        )
        assistant_message = response.get("message") or {}
        tool_calls = assistant_message.get("tool_calls") or []


        if not tool_calls:
            retry_message = {
                "role": "user",
                "content": f"{question}\n请直接调用已提供的工具查询真实数据，不要只用文字回答。",
            }
            response = await self.client.chat(
                [system_message, user_message, retry_message],
                tools=tools,
                options={"temperature": 0},
            )
            assistant_message = response.get("message") or {}
            tool_calls = assistant_message.get("tool_calls") or []
            user_message = retry_message




        tool_calls, intent = await _route_by_meaning(question, tool_calls, self.registry, self.client)
        if len(tool_calls) > MAX_TOOL_CALLS_PER_REQUEST:
            tool_calls = tool_calls[:MAX_TOOL_CALLS_PER_REQUEST]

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
        executed = await self._execute(tool_calls)


        deterministic = render_query_answer(executed)
        if deterministic is not None:
            return _answer_result(
                _sanitize_public_answer(humanize_datetime(deterministic)), executed
            )

        emit("summarize", "正在整理成客户能看懂的答案…")
        follow_up = await self.client.chat(
            [
                system_message,
                user_message,
                assistant_message,
                {"role": "tool", "content": json.dumps(_compact_tool_payload(executed), ensure_ascii=False)},
            ],
            options={"temperature": 0},
        )
        answer = message_content(follow_up) or json.dumps(executed, ensure_ascii=False)


        if (
            has_hallucinated_number(answer, executed)
            or has_hallucinated_entity(answer, executed, allowed_text=question)
            or has_contradictory_status(answer, executed, allowed_text=question)
        ):
            answer = render_customer_fallback(executed)


        answer = humanize_technical_values(answer, executed)

        answer = humanize_datetime(answer)
        answer = _sanitize_public_answer(answer)
        return _answer_result(answer, executed)
