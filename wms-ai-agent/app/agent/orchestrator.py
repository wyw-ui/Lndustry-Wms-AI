"""Agent 编排：意图识别 -> 工具调用 -> 标准查询 -> LLM 归纳。

本层只认识标准概念（库存、物料、仓库、流水），不认识任何具体数据源结构。
"""
from __future__ import annotations

import json
from typing import Any

from ..tools.registry import ToolRegistry
from .intent_router import resolve_intent
from .ollama_client import OllamaClient, message_content
from .render import (
    has_hallucinated_number,
    humanize_datetime,
    humanize_technical_values,
    render_executed_fallback,
    render_query_answer,
)

SYSTEM_PROMPT = (
    "你是 WMS 仓储助手。用户用中文自然语言提问库存、波次组合、库位分配或货位优化。"
    "你必须先调用提供的工具查询真实数据，然后只根据工具返回的数字与建议回答，禁止编造或推测数量。"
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
)

EXTRACT_PROMPT = (
    "（仅作接口文档/调试用途，运行时禁用 prompt 降级）参数抽取器：只输出 JSON。"
    "可用 tool：query_inventory、inventory_summary、stock_movements、suggest_waves、"
    "suggest_locations、suggest_reslot、forecast_demand、predict_stockout、"
    "suggest_replenishment、suggest_transfer、forecast_labor、detect_anomalies、"
    "predict_fulfillment_risk、predict_maintenance、suggest_pick_path、null。"
    "格式：{\"tool\": \"工具名或null\", \"arguments\": {}}。不要自己计算任何数字。"
)

def _synthesize_tool_call(tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    """为语义路由识别出的意图构造一条原生工具调用（走正常 _execute 通路）。"""
    return {
        "id": f"semantic-{tool_name}",
        "function": {"name": tool_name, "arguments": arguments or {}},
    }


async def _route_by_meaning(
    question: str,
    tool_calls: list[dict[str, Any]],
    registry: ToolRegistry,
    client: OllamaClient,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """意图校验层：用独立的 LLM 分类结果纠正 function calling 的工具选择错误。

    规则：
    - 意图分类器（受控输出、单一任务）识别出明确工具 → 采信；
    - 模型选错工具 → 把第一个调用换成分类器选中的工具（参数尽量透传）；
    - 模型没调用任何工具但分类器有明确意图 → 主动补一次调用（仍走原生工具链）；
    - 分类失败或模型已选中正确工具 → 原样返回，不做任何改动。
    """
    intent = await resolve_intent(question, client, registry.names())
    if not intent:
        return tool_calls, None

    best_tool = intent["tool"]

    if not tool_calls:
        return [_synthesize_tool_call(best_tool)], intent

    current_names = [str((c.get("function") or {}).get("name") or "") for c in tool_calls]
    if best_tool in current_names:
        return tool_calls, intent  # 模型已选中正确工具，无需纠正

    # 把第一个调用纠正为分类器选中的工具；参数只在两工具都接受同名参数时透传
    corrected = list(tool_calls)
    first = corrected[0]
    function = first.get("function") or {}
    old_args = dict(function.get("arguments") or {})
    best_params = (registry.get(best_tool).parameters or {}).get("properties") or {}
    compatible = {k: v for k, v in old_args.items() if k in best_params}
    corrected[0] = {**first, "function": {**function, "name": best_tool, "arguments": compatible}}
    return corrected, intent


class Orchestrator:
    def __init__(self, client: OllamaClient, registry: ToolRegistry, mode: str = "auto") -> None:
        self.client = client
        self.registry = registry
        self.mode = mode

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
                result = {"ok": False, "error": str(exc)}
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

    async def answer(self, question: str) -> dict[str, Any]:
        """固定原生 function calling；prompt 降级路径已移除，不允许降级。"""
        system_message = {"role": "system", "content": SYSTEM_PROMPT}
        user_message = {"role": "user", "content": question}
        tools = self.registry.ollama_tools()
        response = await self.client.chat(
            [system_message, user_message], tools=tools, options={"temperature": 0}
        )
        assistant_message = response.get("message") or {}
        tool_calls = assistant_message.get("tool_calls") or []

        # 原生模式下若模型首轮未调用工具，追加一次强约束重试（仍是原生工具调用）。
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

        # 语义意图校验：用 embedding 相似度判断用户真正要哪个工具，纠正 3B 模型的选错/漏选。
        # 这是路由纠偏而非 prompt 降级——仍走原生工具调用，数字仍来自真实查询。
        # 样例库在 config/intent_examples.yaml，新增问法只改配置不改代码。
        tool_calls, intent = await _route_by_meaning(question, tool_calls, self.registry, self.client)

        if not tool_calls:
            return {
                "answer": message_content(response) or "未得到回答",
                "tool_calls": [],
                "mode": "native",
            }

        executed = await self._execute(tool_calls)

        # 查询类工具：确定性渲染，不让 LLM 对明细做算术（SYSTEM_PROMPT 的约束对 3B 不可靠）。
        deterministic = render_query_answer(executed)
        if deterministic is not None:
            # 查询类的发生时间/记录时间也统一成中文"年月日时分秒"
            return {
                "answer": humanize_datetime(deterministic),
                "tool_calls": executed,
                "mode": "native",
            }

        follow_up = await self.client.chat(
            [
                system_message,
                user_message,
                assistant_message,
                {"role": "tool", "content": json.dumps(executed, ensure_ascii=False)},
            ],
            options={"temperature": 0},
        )
        answer = message_content(follow_up) or json.dumps(executed, ensure_ascii=False)
        # 建议类/算法类仍走 LLM 归纳，但数字必须全部能在工具结果里逐字找到。
        # 发现白名单外数字时不让 LLM 二次修正（会再幻觉），直接返回工具结果原文。
        if has_hallucinated_number(answer, executed):
            answer = render_executed_fallback(executed)
        # 展示层中文化：把 LLM 从工具 JSON 搬出的英文状态值/仓库编码换成中文。
        # 放在数字白名单校验之后，确保不引入白名单外的"数字"（如 ck1 -> 仓库1 的 1）。
        answer = humanize_technical_values(answer, executed)
        # 日期时间统一中文格式（放在数字白名单校验之后，不引入新数字）
        answer = humanize_datetime(answer)
        return {"answer": answer, "tool_calls": executed, "mode": "native"}
