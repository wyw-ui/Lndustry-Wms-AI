"""盘点复盘、任务对账与回退核查的只读 AI 工具。

边界（不可越界）：
1. 四个工具全部只读：不写业务表、不改库存、不做审批、不下发作业。
2. 数据来自真实适配器与审计库；审计库不可用时明确说明，不返回伪结论。
3. 返回精简中文摘要（meta.final_answer），客户看不到工具名、英文字段和代码。
4. 不加入 SUGGESTION_TOOLS：这些是核查报告，不是可审批的业务建议。
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable

from ..adapters.sql_adapter import SqlAdapter
from ..algorithms.params import algorithm_meta
from ..domain.models import ToolResult
from .registry import ToolDefinition, ToolRegistry

_MAX_ROWS = 20


def _jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _num(value: Any, suffix: str = "") -> str:
    if value is None or isinstance(value, bool):
        return "不可用"
    if isinstance(value, (int, float)):
        return f"{value:g}{suffix}"
    return f"{value}{suffix}"


def _trace_matches_task(trace: dict[str, Any], task_no: str) -> bool:
    """按证据字段精确匹配，避免短号（如 '1'）字符串包含导致误报重复回执。"""
    if not task_no:
        return False
    external = str(trace.get("external_no") or trace.get("external_id") or "").strip()
    if external == task_no:
        return True
    detail = trace.get("detail")
    if isinstance(detail, dict):
        for key in ("task_no", "external_no", "taskNo", "trace_id"):
            if str(detail.get(key) or "").strip() == task_no:
                return True
    return False


def register_reconciliation_tools(
    registry: ToolRegistry,
    adapter: SqlAdapter,
    store_getter: Callable[[], Any] | None = None,
) -> ToolRegistry:
    """注册盘点/对账/回退核查工具；store 延迟读取，避免启动时审计库未就绪。"""

    def _store() -> Any:
        return store_getter() if store_getter is not None else None

    def check_blind_input_tool(
        check_order_no: str = "",
        warehouse_code: str = "",
        limit: int = _MAX_ROWS,
    ) -> dict[str, Any]:
        try:
            rows = adapter.check_results()
            keyword = (check_order_no or "").strip()
            wh = (warehouse_code or "").strip()
            selected = [
                row for row in rows
                if (not keyword or keyword in str(row.order_no))
                and (not wh or (row.warehouse_code or "") == wh)
            ]
            blind = [row for row in selected if row.real_qty is None]
            matched = [row for row in selected if row.real_qty is not None and row.real_qty == row.book_qty]
            diff = [row for row in selected if row.real_qty is not None and row.real_qty != row.book_qty]
            cap = max(1, min(int(limit or _MAX_ROWS), 100))
            detail = [
                {
                    "盘点单号": row.order_no,
                    "仓库": row.warehouse_code or "",
                    "物料": row.sku_code or row.sku_name or str(row.sku_id),
                    "库位": row.location_code or "",
                    "录入状态": "待盲盘录入" if row.real_qty is None else "已录入",
                }
                for row in (blind + diff)[:cap]
            ]
            notes = [
                "盲盘要求先录入实盘数量再看账面差异；本工具只核查录入进度，不修改任何盘点数据。",
                "未录入行不展示账面数，避免破坏盲盘；差异行需进入独立复盘后再决定是否调整。",
            ]
            if not selected:
                notes.append("当前筛选条件下没有盘点明细，请核对盘点单号或仓库编码。")
            lines = [
                "盘点盲盘录入核查（只读，不修改盘点单）：",
                (
                    f"选中 {len(selected)} 行：待盲盘录入 {len(blind)} 行，"
                    f"已录入相符 {len(matched)} 行，已录入有差异 {len(diff)} 行。"
                ),
                "待录入与差异明细：" + ("、".join(f"{r['盘点单号']}/{r['物料']}" for r in detail) if detail else "无"),
            ]
            return ToolResult(
                ok=True,
                tool="check_blind_input",
                data={
                    "summary": {"selected": len(selected), "blind": len(blind), "matched": len(matched), "diff": len(diff)},
                    "detail": detail,
                    "notes": notes,
                },
                count=len(detail),
                meta=algorithm_meta(
                    data_source="real_snapshot",
                    read_only=True,
                    final_answer="\n".join(lines + ["说明：" + "；".join(notes)]),
                ),
            ).model_dump()
        except Exception as exc:  # noqa: BLE001
            return ToolResult(ok=False, tool="check_blind_input", error=str(exc)).model_dump()

    def check_recheck_tool(
        check_order_no: str = "",
        warehouse_code: str = "",
        limit: int = _MAX_ROWS,
    ) -> dict[str, Any]:
        try:
            rows = adapter.check_results()
            keyword = (check_order_no or "").strip()
            wh = (warehouse_code or "").strip()
            selected = [
                row for row in rows
                if (not keyword or keyword in str(row.order_no))
                and (not wh or (row.warehouse_code or "") == wh)
                and row.real_qty is not None
            ]
            diff = [row for row in selected if row.real_qty != row.book_qty]
            cap = max(1, min(int(limit or _MAX_ROWS), 100))
            detail = [
                {
                    "盘点单号": row.order_no,
                    "仓库": row.warehouse_code or "",
                    "物料": row.sku_code or row.sku_name or str(row.sku_id),
                    "库位": row.location_code or "",
                    "账面数": _jsonable(row.book_qty),
                    "实盘数": _jsonable(row.real_qty),
                    "差异数": _jsonable(Decimal(str(row.real_qty)) - Decimal(str(row.book_qty))),
                    "复盘要求": "需独立复盘并核对交易时点",
                }
                for row in diff[:cap]
            ]
            notes = [
                "复盘必须由另一人独立执行，先查交易时点，再决定是否生成调整审批单。",
                # P2-6：单账号现场无法在系统层强制「另一人」，留下显式可审计提示，
                # 由客户知情签字与事后审计兜底（与现场单账号口径一致）。
                "审计提示：现场为单账号，系统无法强制盲盘与复盘为不同操作人；"
                "须由客户知情签字确认独立复盘，并在事后审计中留痕核对操作人。",
                "本工具只列差异，不做库存调整、不生成审批单；请通过原生表单完成后续动作。",
            ]
            if selected and not diff:
                notes.append("本次筛选范围内已录入实盘行全部与账面相符，无需复盘。")
            lines = [
                "盘点差异复盘核查（只读，不调整库存）：",
                f"已录入 {len(selected)} 行，其中差异 {len(diff)} 行。",
                "差异明细：" + ("、".join(f"{r['盘点单号']}/{r['物料']} 差{r['差异数']}" for r in detail) if detail else "无"),
            ]
            return ToolResult(
                ok=True,
                tool="check_recheck",
                data={"summary": {"input": len(selected), "diff": len(diff)}, "detail": detail, "notes": notes},
                count=len(detail),
                meta=algorithm_meta(
                    data_source="real_snapshot",
                    read_only=True,
                    final_answer="\n".join(lines + ["说明：" + "；".join(notes)]),
                ),
            ).model_dump()
        except Exception as exc:  # noqa: BLE001
            return ToolResult(ok=False, tool="check_recheck", error=str(exc)).model_dump()

    def trace_reconcile_tool(
        task_no: str = "",
        warehouse_code: str = "",
        limit: int = _MAX_ROWS,
    ) -> dict[str, Any]:
        try:
            keyword = (task_no or "").strip()
            wh = (warehouse_code or "").strip()
            tasks = adapter.task_records(warehouse_code=wh or None, limit=1000)
            if keyword:
                tasks = [row for row in tasks if keyword in (row.task_no or "") or keyword in str(row.order_id or "")]
            store = _store()
            traces: list[dict[str, Any]] = []
            audit_note = ""
            if store is None:
                audit_note = "审计库未就绪，无法核对执行留痕；以下只列任务侧信息。"
            else:
                try:
                    traces = store.all_execution_traces(limit=500) or []
                except Exception as exc:  # noqa: BLE001
                    audit_note = f"执行留痕读取失败：{exc}；以下只列任务侧信息。"
            cap = max(1, min(int(limit or _MAX_ROWS), 100))
            linked: list[dict[str, Any]] = []
            unlinked: list[str] = []
            duplicate: list[str] = []
            seen: dict[str, int] = {}
            for task in tasks:
                no = task.task_no or str(task.id)
                matches = [
                    trace for trace in traces
                    if _trace_matches_task(trace, no)
                ]
                if matches:
                    for trace in matches:
                        ext = str(trace.get("external_no") or trace.get("external_id") or "")
                        if ext:
                            seen[ext] = seen.get(ext, 0) + 1
                    linked.append({"任务号": no, "留痕条数": len(matches), "状态": task.status})
                else:
                    unlinked.append(no)
            duplicate = [key for key, count in seen.items() if count > 1]
            detail = linked[:cap]
            lines = [
                "任务号对账核查（只读，不补记流水）：",
                f"任务 {len(tasks)} 条；有执行留痕 {len(linked)} 条，未见留痕 {len(unlinked)} 条；"
                f"疑似重复回执 {len(duplicate)} 个。",
            ]
            if detail:
                lines.append("已关联：" + "、".join(f"{r['任务号']}({r['留痕条数']}条)" for r in detail))
            if unlinked:
                lines.append("未见留痕：" + "、".join(unlinked[:cap]))
            if duplicate:
                lines.append("疑似重复回执：" + "、".join(duplicate[:cap]))
            notes = [
                "对账用任务号关联业务单据、车辆回执和库存过账；未见留痕不等于未执行，需现场核对纸质回执。",
                "疑似重复回执只做提示，系统不会自动补记或冲销，避免重复过账。",
            ]
            if audit_note:
                notes.append(audit_note)
            if len(tasks) >= 1000 or len(traces) >= 500:
                notes.append(
                    f"查询已达读取上限（任务 1000 / 执行留痕 500；本次 {len(tasks)}/{len(traces)}），"
                    "结果可能被截断，『未见留痕』不能作为确定结论，请按精确单号复查"
                )
            return ToolResult(
                ok=True,
                tool="trace_reconcile",
                data={
                    "summary": {
                        "tasks": len(tasks), "linked": len(linked),
                        "unlinked": len(unlinked), "duplicate": len(duplicate),
                    },
                    "linked": detail,
                    "unlinked": unlinked[:cap],
                    "duplicate": duplicate[:cap],
                    "notes": notes,
                },
                count=len(tasks),
                meta=algorithm_meta(
                    data_source="real_snapshot+audit" if store is not None else "real_snapshot",
                    read_only=True,
                    final_answer="\n".join(lines + ["说明：" + "；".join(notes)]),
                ),
            ).model_dump()
        except Exception as exc:  # noqa: BLE001
            return ToolResult(ok=False, tool="trace_reconcile", error=str(exc)).model_dump()

    def rollback_checklist_tool(warehouse_code: str = "") -> dict[str, Any]:
        try:
            wh = (warehouse_code or "").strip()
            tasks = adapter.task_records(warehouse_code=wh or None, limit=1000)
            unfinished = [row for row in tasks if row.finish_time is None]
            pending_orders = adapter.pending_outbound_orders(warehouse_code=wh or None, limit=200)
            store = _store()
            executed: list[dict[str, Any]] = []
            audit_note = ""
            if store is None:
                audit_note = "审计库未就绪，无法核对已执行建议；请人工确认回退范围。"
            else:
                try:
                    executed = store.list("executed", 200) or []
                except Exception as exc:  # noqa: BLE001
                    audit_note = f"已执行建议读取失败：{exc}；请人工确认回退范围。"
            items = [
                {"核查项": "在途未结任务", "数量": len(unfinished), "回退前要求": "核实托盘位置与最后确认节点"},
                {"核查项": "待处理出库单", "数量": len(pending_orders), "回退前要求": "确认是否继续占用库存"},
                {"核查项": "已执行建议", "数量": len(executed), "回退前要求": "确认是否需先撤销审批或回滚"},
            ]
            lines = [
                "回退前状态核查清单（只读，不执行回退）：",
                "；".join(f"{r['核查项']} {r['数量']} 条（{r['回退前要求']}）" for r in items),
                "以上仅为核查提示，实际回退需在业务系统按流程执行，并保留演练记录。",
            ]
            notes = [
                "回退前必须核实在途托盘、未结任务和库存状态；本工具不改动任何状态。",
                "未结任务按'无完工时间'口径统计，若现场以状态码为准，请人工复核。",
            ]
            if audit_note:
                notes.append(audit_note)
            if len(tasks) >= 1000 or len(executed) >= 200:
                notes.append(
                    f"查询已达读取上限（任务 1000 / 已执行建议 200；本次 {len(tasks)}/{len(executed)}），"
                    "清单可能不完整，不得据『未列出』断言无在途任务或已执行建议"
                )
            return ToolResult(
                ok=True,
                tool="rollback_checklist",
                data={"items": items, "notes": notes},
                count=len(items),
                meta=algorithm_meta(
                    data_source="real_snapshot+audit" if store is not None else "real_snapshot",
                    read_only=True,
                    final_answer="\n".join(lines + ["说明：" + "；".join(notes)]),
                ),
            ).model_dump()
        except Exception as exc:  # noqa: BLE001
            return ToolResult(ok=False, tool="rollback_checklist", error=str(exc)).model_dump()

    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="check_blind_input",
            description=(
                "核查盘点单的盲盘录入进度：哪些行还没录实盘、哪些已录相符/有差异。"
                "只读，不修改盘点单；未录入行不展示账面数，避免破坏盲盘。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "check_order_no": {"type": "string", "description": "盘点单号；空表示全部盘点单"},
                    "warehouse_code": {"type": "string", "description": "真实仓库编码；未明确指定时不要填写，禁止编造"},
                    "limit": {"type": "integer", "description": "返回明细条数，默认20"},
                },
                "required": [],
            },
        ),
        check_blind_input_tool,
    )
    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="check_recheck",
            description=(
                "列出盘点已录入实盘但与账面不符的行，供独立复盘与核对交易时点。"
                "只读，不做库存调整、不生成审批单；调整需通过原生表单完成。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "check_order_no": {"type": "string", "description": "盘点单号；空表示全部盘点单"},
                    "warehouse_code": {"type": "string", "description": "真实仓库编码；未明确指定时不要填写，禁止编造"},
                    "limit": {"type": "integer", "description": "返回明细条数，默认20"},
                },
                "required": [],
            },
        ),
        check_recheck_tool,
    )
    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="trace_reconcile",
            description=(
                "用任务号关联任务与执行留痕，列出未见留痕的任务和疑似重复回执，供系统对账。"
                "只读，不补记流水、不冲销；审计库不可用时明确说明。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "task_no": {"type": "string", "description": "任务号；空表示全部任务"},
                    "warehouse_code": {"type": "string", "description": "真实仓库编码；未明确指定时不要填写，禁止编造"},
                    "limit": {"type": "integer", "description": "返回明细条数，默认20"},
                },
                "required": [],
            },
        ),
        trace_reconcile_tool,
    )
    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="rollback_checklist",
            description=(
                "回退前状态核查：统计在途未结任务、待处理出库单和已执行建议，给出回退前必须核实的事项。"
                "只读，不执行回退、不改动状态。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "warehouse_code": {"type": "string", "description": "真实仓库编码；未明确指定时不要填写，禁止编造"},
                },
                "required": [],
            },
        ),
        rollback_checklist_tool,
    )
    return registry
