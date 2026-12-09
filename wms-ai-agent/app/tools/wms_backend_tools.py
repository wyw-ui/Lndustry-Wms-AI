"""WMS 后台算法融合工具（只读）。

设计原则（用户明确要求）：
- 后台算法只是"参考和地基"，不是唯一真相；AI 自有算法继续保留。
- 本模块调用后台**只读推荐接口**，把后台权威口径（预占/满位/托盘承载/策略规则）
  与 AI 自有算法结果并列返回，由 LLM 解释差异，绝不偷偷替换任何一方。
- 鉴权：token 由前端请求头 X-WMS-Token 透传，AI 服务不保存后台账号密码。
- 无 token 时不报错中断，返回明确提示让 AI 只用自己的算法回答。
"""
from __future__ import annotations

import contextvars
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from ..domain.models import ToolResult
from .registry import ToolDefinition, ToolRegistry

# 由 /chat 端点在请求入口设置，工具执行时读取；不影响工具函数签名。
wms_token_var: contextvars.ContextVar[str] = contextvars.ContextVar("wms_token", default="")
wms_base_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "wms_base", default="http://127.0.0.1:5005"
)


def _get(path: str, params: dict[str, Any]) -> dict[str, Any]:
    token = wms_token_var.get("").strip()
    if not token:
        return {
            "ok": False,
            "error": "未收到 WMS 登录 token，无法调用后台权威推荐；请从已登录的前端发起请求。",
        }
    base = wms_base_var.get().rstrip("/")
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, "")})
    url = f"{base}{path}?{query}" if query else f"{base}{path}"
    req = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        return {"ok": False, "error": f"后台接口 HTTP {exc.code}: {detail}"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"后台接口调用失败: {exc}"}
    if str(body.get("code")) != "200":
        return {"ok": False, "error": f"后台业务错误: {body.get('message') or body.get('code')}"}
    return {"ok": True, "data": body.get("result") or []}


def _humanize_putaway_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把后台 VO 的歧义字段重命名，防止 LLM 把排序权重误读成 kg。

    后台 `aisleWeight` 是策略排序用的权重分（无单位），不是公斤；
    直接把原名交给 14B，它会写出"通道重量：1012 kg"这种编造单位的话。
    因此在工具层就换成明确中文键，让 LLM 逐字照抄即可。
    """
    out: list[dict[str, Any]] = []
    for row in rows or []:
        item = dict(row)
        candidates = item.get("candidates") or []
        cleaned: list[dict[str, Any]] = []
        for candidate in candidates:
            c = dict(candidate)
            weight = c.pop("aisleWeight", None)
            if weight is not None:
                c["策略排序权重"] = f"{weight}（无单位，非公斤）"
            remain_weight = c.pop("remainWeight", None)
            if remain_weight is not None and remain_weight >= 0:
                c["剩余承重kg"] = remain_weight
            c.pop("remainQty", None) if c.get("remainQty") in (None, -1) else None
            cleaned.append(c)
        if candidates:
            item["candidates"] = cleaned
        out.append(item)
    return out


def register_wms_backend_tools(registry: ToolRegistry) -> ToolRegistry:
    """注册两个后台只读推荐工具，供意图识别与 LLM 选择。"""

    def wms_recommend_putaway(
        inbound_order_id: int, top_n: int = 3, strategy_code: str | None = None
    ) -> dict[str, Any]:
        """后台上架库位推荐：仓库策略 + 预占/满位/托盘承载的权威口径。"""
        result = _get(
            "/api/wmsInboundOrder/recommendPutawayTargets",
            {"orderId": inbound_order_id, "topN": top_n, "strategyCode": strategy_code},
        )
        if not result.get("ok"):
            return ToolResult(
                ok=False, tool="wms_recommend_putaway", error=result.get("error", "")
            ).model_dump()
        rows = _humanize_putaway_rows(result["data"])
        return ToolResult(
            ok=True,
            tool="wms_recommend_putaway",
            data=rows,
            count=len(rows),
            meta={
                "source": "WMS 后台 RecommendPutawayTargets（只读）",
                "requires_confirmation": True,
                "note": "后台权威口径，含预占/满位/托盘承载/策略规则；与 AI 自有算法并列参考，不自动上架",
                "rules": sorted({r.get("allocationRule", "") for r in rows if r.get("allocationRule")}),
                "ai_caveat": "后台候选未做体积/尺寸校验，也未计算拣货路径距离；AI 自有算法可补充这两项",
            },
        ).model_dump()

    def wms_recommend_pick(
        wave_id: int | None = None,
        outbound_order_id: int | None = None,
        strategy_code: str | None = None,
    ) -> dict[str, Any]:
        """后台出库货源推荐：整托优先/FEFO/LIFO/波次拣选/最少任务口径。"""
        params: dict[str, Any] = {"StrategyCode": strategy_code}
        if wave_id and wave_id > 0:
            params["WaveId"] = wave_id
        elif outbound_order_id and outbound_order_id > 0:
            params["OrderId"] = outbound_order_id
        else:
            return ToolResult(
                ok=False,
                tool="wms_recommend_pick",
                error="请提供波次 ID 或已审核出库订单 ID",
            ).model_dump()
        result = _get("/api/wmsWave/recommendOutboundSources", params)
        if not result.get("ok"):
            return ToolResult(
                ok=False, tool="wms_recommend_pick", error=result.get("error", "")
            ).model_dump()
        rows = result["data"]
        return ToolResult(
            ok=True,
            tool="wms_recommend_pick",
            data=rows,
            count=len(rows),
            meta={
                "source": "WMS 后台 RecommendOutboundSources（只读）",
                "requires_confirmation": True,
                "note": "后台权威口径：策略排序 + 最少出库任务 + 整托/批次/库位；与 AI 自有算法并列参考",
                "rules": sorted({r.get("allocationRule", "") for r in rows if r.get("allocationRule")}),
                "ai_caveat": "后台不生成拣货行走路径；AI 的 suggest_pick_path 可补充最近邻路径与耗时估算",
            },
        ).model_dump()

    registry.register(
        ToolDefinition(
            name="wms_recommend_putaway",
            description=(
                "调用 WMS 后台的权威入库上架库位推荐（只读预览，需已登录 token）。"
                "返回后台按仓库策略、库位预占、满位、托盘承载算出的候选库位与命中策略。"
                "当用户说『后台推荐的上架库位』『WMS 建议放哪』『用系统策略推荐上架』时使用。"
                "注意：这是后台口径，不包含 AI 的体积校验与拣货距离，应与 suggest_locations 并列参考。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "inbound_order_id": {"type": "integer", "description": "真实入库单 ID，禁止编造"},
                    "top_n": {"type": "integer", "description": "每个明细返回候选库位数，默认3"},
                    "strategy_code": {"type": "string", "description": "可选：指定入库策略码切换推荐"},
                },
                "required": ["inbound_order_id"],
            },
        ),
        wms_recommend_putaway,
    )
    registry.register(
        ToolDefinition(
            name="wms_recommend_pick",
            description=(
                "调用 WMS 后台的权威出库货源推荐（只读预览，需已登录 token）。"
                "返回后台按策略（整托优先/FEFO/LIFO/波次拣选/补货清空）分配的库位、托盘、批次和数量。"
                "当用户说『后台推荐从哪拣』『WMS 建议出库货源』『用系统策略分配货源』时使用。"
                "波次 ID 或已审核出库订单 ID 二选一。注意：后台不生成行走路径，AI 的 suggest_pick_path 可补充。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "wave_id": {"type": "integer", "description": "待拣货波次 ID（与订单 ID 二选一）"},
                    "outbound_order_id": {"type": "integer", "description": "已审核出库订单 ID"},
                    "strategy_code": {"type": "string", "description": "可选：指定出库策略码切换推荐"},
                },
                "required": [],
            },
        ),
        wms_recommend_pick,
    )
    return registry
