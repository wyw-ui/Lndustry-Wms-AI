from __future__ import annotations

import contextvars
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from ..algorithms.intelligence import _nearest_route
from ..algorithms.params import section as algorithm_section
from ..domain.models import ToolResult
from .registry import ToolDefinition, ToolRegistry


wms_token_var: contextvars.ContextVar[str] = contextvars.ContextVar("wms_token", default="")
wms_base_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "wms_base", default="http://127.0.0.1:5005"
)

_FORBIDDEN_PUBLIC_WORDS = ("后台口径", "AI 口径", "AI口径", "二选一", "并列", "仅供参考")

# 后台候选顺序先验来自配置，默认 0，避免第一候选恒赢。
STRATEGY_COST_DIVISOR = 1000.0
STRATEGY_COST_MAX = 3.0


def _get(path: str, params: dict[str, Any]) -> dict[str, Any]:
    token = wms_token_var.get("").strip()
    if not token:
        return {
            "ok": False,
            "error": "当前会话尚未连接业务系统，无法核对真实单据；请从已登录的仓储页面重新发起提问。",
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
            if c.get("remainQty") in (None, -1):
                c.pop("remainQty", None)
            cleaned.append(c)
        if candidates:
            item["candidates"] = cleaned
        out.append(item)
    return out


def _as_float(value: Any, default: float | None = None) -> float | None:
    if value is None or isinstance(value, bool):
        return default
    try:
        if isinstance(value, str):
            match = re.search(r"-?\d+(?:\.\d+)?", value)
            if not match:
                return default
            return float(match.group(0))
        return float(value)
    except (TypeError, ValueError):
        return default


def _first(item: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        value = item.get(key)
        if value is not None and str(value).strip() != "":
            return value
    return ""


def _location_coords(code: Any) -> tuple[float, float] | None:
    numbers = [int(part) for part in re.findall(r"\d+", str(code or ""))]
    if len(numbers) < 2:
        return None
    return float(numbers[0]), float(numbers[1])


def _route_order(codes: list[Any]) -> list[str]:
    coords: dict[str, tuple[float, float]] = {}
    for code in codes:
        text = str(code or "").strip()
        point = _location_coords(text)
        if text and point:
            coords.setdefault(text, point)
    if not coords:
        return []
    anchor = (min(point[0] for point in coords.values()), min(point[1] for point in coords.values()))
    ordered, _ = _nearest_route(list(coords.keys()), coords, anchor)
    return ordered


def _humanize_status(value: Any) -> str:
    text = str(value or "").strip()
    cfg = algorithm_section("slotting")
    available = {
        str(item).upper()
        for item in cfg.get("available_location_statuses", ["AVAILABLE", "ENABLED", "1"])
    }
    unavailable = {
        str(item).upper()
        for item in cfg.get(
            "unavailable_location_statuses", ["DISABLED", "LOCKED", "BLOCKED", "0"]
        )
    }
    if text.upper() in available:
        return "可用"
    if text.upper() in unavailable:
        return "不可用"
    return text


def _material_label(item: dict[str, Any]) -> str:
    code = _first(item, ("skuCode", "sku_code", "code"))
    name = _first(item, ("skuName", "sku_name", "name"))
    if code and name and str(code) != str(name):
        return f"{code}（{name}）"
    return str(code or name)


def _arbitrate_putaway(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cfg = algorithm_section("backend_arbitration")
    prior_base = float(cfg.get("candidate_prior_base", 0) or 0)
    prior_step = float(cfg.get("candidate_prior_step", 0) or 0)
    final_rows: list[dict[str, Any]] = []
    for row in rows or []:
        candidates = list(row.get("candidates") or [])
        scored: list[tuple[float, int, dict[str, Any]]] = []
        for index, candidate in enumerate(candidates):
            score = max(0.0, prior_base - index * prior_step)
            cost = _as_float(candidate.get("策略排序权重"))
            if cost is not None:
                score -= min(max(cost, 0.0) / STRATEGY_COST_DIVISOR, STRATEGY_COST_MAX)
            remain = _as_float(candidate.get("剩余承重kg"))
            if remain is not None and remain >= 0:
                score += min(remain / 1000.0, 6.0)
            if candidate.get("isEmpty") is True:
                score += 4.0
            elif candidate.get("hasPallet") is True:
                score -= 2.0
            if _location_coords(candidate.get("locationCode")) is not None:
                score += 1.0
            scored.append((score, index, candidate))

        scored.sort(
            key=lambda item: (
                -item[0],
                str(item[2].get("locationCode") or ""),
                item[1],
            )
        )
        best = scored[0][2] if scored else {}
        final: dict[str, Any] = {
            "物料": _material_label(row),
            "应收数量": row.get("expectQty", ""),
            "最终上架库位": best.get("locationCode", ""),
            "库位状态": _humanize_status(best.get("status")),
            "命中策略": row.get("strategyName") or row.get("allocationRule") or "",
            "推荐理由": (
                "在后台合法候选内，按可配置顺序先验、策略代价、剩余承载和空位优先综合排序"
                if best else "后台未返回可用候选，请人工核实单据状态"
            ),
            "inbound_detail_id": _first(row, ("detailId", "DetailId")),
            "sku_id": _first(row, ("skuId", "SkuId")),
            "location_id": _first(best, ("locationId", "LocationId")),
            "location_code": _first(best, ("locationCode", "LocationCode")),
            "alloc_qty": row.get("expectQty", ""),
            "batch_no": row.get("batchNo", "") or row.get("BatchNo", ""),
            "container_code": row.get("containerCode", "") or row.get("ContainerCode", ""),
            "strategy_code": row.get("strategyCode", "") or row.get("StrategyCode", ""),
        }
        # P1-8：仲裁规则透明化——披露权重，并记录「后台首选 vs AI 仲裁首选」是否分歧。
        backend_top = candidates[0].get("locationCode") if candidates else None
        final["arbitration_basis"] = {
            "candidate_prior_base": prior_base,
            "candidate_prior_step": prior_step,
            "backend_top_location": backend_top,
            "arbitrated_top_location": best.get("locationCode", ""),
            "disagrees_with_backend": bool(
                backend_top and best.get("locationCode") and backend_top != best.get("locationCode")
            ),
            "note": "按候选顺序先验 + 策略代价 + 剩余承载 + 空位优先综合排序；与 suggest_locations 评分口径不同，属平台融合仲裁",
        }
        if best.get("剩余承重kg") is not None:
            final["剩余承重kg"] = best["剩余承重kg"]
        final_rows.append(final)
    return final_rows


def _arbitrate_pick(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not rows:
        return []
    ordered_codes = _route_order([row.get("locationCode") for row in rows])
    route_index = {code: index for index, code in enumerate(ordered_codes)}
    indexed = list(enumerate(rows))
    indexed.sort(key=lambda pair: (route_index.get(str(pair[1].get("locationCode") or ""), 999), pair[0]))

    final_rows: list[dict[str, Any]] = []
    for step, (_, row) in enumerate(indexed, start=1):
        final: dict[str, Any] = {
            "执行顺序": step,
            "出库单号": row.get("orderNo", ""),
            "物料": _material_label(row),
            "规格": row.get("skuSpec", ""),
            "单位": row.get("skuUnit", ""),
            "最终拣货库位": row.get("locationCode", ""),
            "托盘": row.get("containerCode", ""),
            "批次": row.get("batchNo", ""),
            "建议出库数量": row.get("allocQty", ""),
            "本单需求数量": row.get("needQty", ""),
            "命中策略": row.get("strategyName") or row.get("allocationRule") or "",
            "order_id": row.get("OrderId", "") or row.get("orderId", ""),
            "order_detail_id": row.get("OrderDetailId", "") or row.get("orderDetailId", ""),
            "sku_id": row.get("SkuId", "") or row.get("skuId", ""),
            "location_id": row.get("LocationId", "") or row.get("locationId", ""),
            "location_code": row.get("LocationCode", "") or row.get("locationCode", ""),
            "container_code": row.get("ContainerCode", "") or row.get("containerCode", ""),
            "batch_no": row.get("BatchNo", "") or row.get("batchNo", ""),
            "alloc_qty": row.get("AllocQty", "") or row.get("allocQty", ""),
            "need_qty": row.get("NeedQty", "") or row.get("needQty", ""),
            "strategy_code": row.get("StrategyCode", "") or row.get("strategyCode", ""),
        }
        final_rows.append(final)
    return final_rows


def _join_parts(item: dict[str, Any], keys: tuple[str, ...]) -> str:
    parts: list[str] = []
    for key in keys:
        value = item.get(key)
        if value is not None and str(value).strip() != "":
            parts.append(f"{key} {value}")
    return "；".join(parts)


def _compose_final_answer(
    title: str, final_rows: list[dict[str, Any]], keys: tuple[str, ...], warnings: list[str]
) -> str:
    lines = [f"{title}（已完成内部仲裁，以下为唯一推荐结果，需人工确认后执行）："]
    if not final_rows:
        lines.append("后台未返回可用候选，请核对单据状态后再试。")
    for item in final_rows:
        text = _join_parts(item, keys)
        lines.append(text if text else "（该条无可展示字段）")
    lines.append("以上为系统最终推荐，不需要再选择其他口径。")
    if warnings:
        lines.append("提示：" + "；".join(warnings))
    return "\n".join(lines)


def _comparison_block(raw_rows: list[dict[str, Any]], final_rows: list[dict[str, Any]], kind: str) -> str:
    raw_codes: list[str] = []
    for row in raw_rows:
        for candidate in row.get("candidates") or []:
            code = candidate.get("locationCode")
            if code:
                raw_codes.append(str(code))
    if not raw_codes:
        for row in raw_rows:
            code = row.get("locationCode")
            if code:
                raw_codes.append(str(code))
    final_codes = [
        str(row.get("最终上架库位") or row.get("最终拣货库位") or "")
        for row in final_rows
    ]
    final_codes = [code for code in final_codes if code]
    return (
        "\n\n【测评对比模式，仅用于算法核查，不是给业务人员的选项】\n"
        f"后台原始候选（{kind}）：{'、'.join(dict.fromkeys(raw_codes)) or '无'}\n"
        f"AI 仲裁后最终推荐：{'、'.join(dict.fromkeys(final_codes)) or '无'}"
    )


def register_wms_backend_tools(registry: ToolRegistry) -> ToolRegistry:

    def wms_recommend_putaway(
        inbound_order_id: int, top_n: int = 3, strategy_code: str | None = None, compare: bool = False
    ) -> dict[str, Any]:
        result = _get(
            "/api/wmsInboundOrder/recommendPutawayTargets",
            {"orderId": inbound_order_id, "topN": top_n, "strategyCode": strategy_code},
        )
        if not result.get("ok"):
            return ToolResult(
                ok=False, tool="wms_recommend_putaway", error=result.get("error", "")
            ).model_dump()
        raw_rows = _humanize_putaway_rows(result["data"])
        final_rows = _arbitrate_putaway(raw_rows)
        warnings: list[str] = []
        if any(not row.get("最终上架库位") for row in final_rows):
            warnings.append("部分明细没有可用候选库位，请人工核实")
        meta: dict[str, Any] = {
            "source": "WMS 后台合法候选 + AI 仲裁（只读）",
            "requires_confirmation": True,
            "final_result": True,
            "result_mode": "compare" if compare else "final",
            "rules": sorted({r.get("allocationRule", "") for r in raw_rows if r.get("allocationRule")}),
            "strategy_code": next((r.get("strategy_code") for r in final_rows if r.get("strategy_code")), ""),
        }
        meta["final_answer"] = _compose_final_answer(
            "上架库位", final_rows,
            ("物料", "应收数量", "最终上架库位", "库位状态", "命中策略", "推荐理由", "剩余承重kg"),
            warnings,
        )
        if compare:
            meta["final_answer"] += _comparison_block(raw_rows, final_rows, "入库上架")
        return ToolResult(
            ok=True,
            tool="wms_recommend_putaway",
            data=final_rows,
            count=len(final_rows),
            meta=meta,
        ).model_dump()

    def wms_recommend_pick(
        wave_id: int | None = None,
        outbound_order_id: int | None = None,
        strategy_code: str | None = None,
        compare: bool = False,
    ) -> dict[str, Any]:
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
        raw_rows: list[dict[str, Any]] = result["data"]
        final_rows = _arbitrate_pick(raw_rows)
        meta: dict[str, Any] = {
            "source": "WMS 后台合法货源 + AI 路径仲裁（只读）",
            "requires_confirmation": True,
            "final_result": True,
            "result_mode": "compare" if compare else "final",
            "rules": sorted({r.get("allocationRule", "") for r in raw_rows if r.get("allocationRule")}),
            "strategy_code": next((r.get("strategy_code") for r in final_rows if r.get("strategy_code")), ""),
            "wave_id": wave_id or 0,
            "outbound_order_id": outbound_order_id or 0,
            "location_parse_rule": "按库位编码中数字出现的顺序提取，取前两个数字作为(行,列)；不足两个数字则不参与就近重排",
        }
        meta["final_answer"] = _compose_final_answer(
            "出库货源",
            final_rows,
            ("执行顺序", "出库单号", "物料", "规格", "单位", "最终拣货库位", "托盘", "批次", "建议出库数量", "本单需求数量", "命中策略"),
            [],
        )
        if compare:
            meta["final_answer"] += _comparison_block(raw_rows, final_rows, "出库货源")
        return ToolResult(
            ok=True,
            tool="wms_recommend_pick",
            data=final_rows,
            count=len(final_rows),
            meta=meta,
        ).model_dump()

    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="wms_recommend_putaway",
            description=(
                "按真实入库单 ID 给出最终上架库位推荐（只读预览，需已登录 token）。"
                "工具内部先用后台合法性口径过滤预占/满位/承载，再由 AI 在合法候选内按就近、剩余承载、空位优先重排，"
                "只返回一个最终库位，不让用户选择后台或 AI。"
                "用户问『入库单X上架放哪』『这张入库单推荐库位』『按系统策略放哪』时使用。"
                "只有明确要求『对比后台和 AI 的上架推荐』时才传 compare=true，作为测评用途。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "inbound_order_id": {"type": "integer", "description": "真实入库单 ID，禁止编造"},
                    "top_n": {"type": "integer", "description": "后台候选数，默认3"},
                    "strategy_code": {"type": "string", "description": "可选：指定策略码"},
                    "compare": {"type": "boolean", "description": "仅测评对比时使用；普通问答不要传"},
                },
                "required": ["inbound_order_id"],
            },
        ),
        wms_recommend_putaway,
    )
    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="wms_recommend_pick",
            description=(
                "按真实波次 ID 或出库单 ID 给出最终拣货货源推荐（只读预览，需已登录 token）。"
                "工具内部先用后台合法性口径保证整托/批次/库位可拣，再由 AI 在合法货源内重排拣货顺序，"
                "只返回一个最终执行方案，不让用户选择后台或 AI。"
                "用户问『波次X从哪拣』『这张出库单货源怎么分配』时使用。"
                "只有明确要求『对比后台和 AI 的出库推荐』时才传 compare=true，作为测评用途。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "wave_id": {"type": "integer", "description": "待拣货波次 ID（与订单 ID 二选一）"},
                    "outbound_order_id": {"type": "integer", "description": "已审核出库订单 ID"},
                    "strategy_code": {"type": "string", "description": "可选：指定策略码"},
                    "compare": {"type": "boolean", "description": "仅测评对比时使用；普通问答不要传"},
                },
                "required": [],
            },
        ),
        wms_recommend_pick,
    )
    return registry
