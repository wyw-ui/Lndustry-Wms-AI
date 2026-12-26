from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import threading
from dataclasses import asdict, dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Mapping

import httpx
import pymysql

from .config import ExecutionConfig

# P1-8 代码级硬黑名单：覆盖重算、批量生成、全局自动切换、不可逆作废/核销、
# 设备回调等语义的端点，AI 任何代码路径都不得调用。YAML 配置正确只是第二道防线。
FORBIDDEN_EXECUTION_REASONS: dict[str, str] = {
    "wmsInventory.refreshTotal": "覆盖重算全库存，非幂等，单次误调可毁掉账面库存",
    "wmsInventorySn.generateCodes": "批量生成序列号，重复调用产生不可逆编码膨胀",
    "wmsLocation.batchAdd": "批量建库位，重复调用造成主数据重复污染",
    "wmsContainer.batchAdd": "批量建容器，重复调用造成主数据重复污染",
    "wmsWaveStrategyConfig.setAutoSwitch": "全局自动分波策略开关，影响全仓作业，不允许 AI 改动",
    "wmsTask.deviceCallback": "设备回调入口，应由 PLC/设备直连，AI 伪造将破坏任务状态机",
    "wmsTaskDispatch.clearPalletForInbound": "清托操作不可逆，可能丢失在库托盘关联",
    "wmsInventorySn.writeOff": "序列号核销不可逆，禁止 AI 自动写库",
    "wmsCheckOrder.inputRealQty": "盘点实盘数覆盖，需人工双人复核，禁止 AI 直接覆盖",
    "wmsCheckOrder.boardCheck": "复盘看板覆盖写入，需人工复核",
    "wmsWave.void": "波次作废不可逆，禁止 AI 自动下发",
    "wmsOutboundOrder.void": "出库单作废不可逆，禁止 AI 自动下发",
}
# P1-8 CI 门禁白名单：新增写端点必须在此显式登记分类（并在 api-contract.json 声明 risk=write），
# 否则启动配置校验与 scripts/check_executor_endpoints.py 均拒绝放行。
ALLOWED_EXECUTION_CONTRACT_REFS: frozenset[str] = frozenset({
    "wmsAiExecution.create",
    "wmsRack3D.createTask",
    "wmsWave.addWave",
    "wmsWave.issue",
})
FORBIDDEN_EXECUTION_CONTRACT_REFS = frozenset(FORBIDDEN_EXECUTION_REASONS)
FORBIDDEN_EXECUTION_PATH_MARKERS = tuple(
    f"/{ref.lower().replace('.', '/')}" for ref in FORBIDDEN_EXECUTION_REASONS
)


def check_endpoint_classification(config_dir: Any) -> list[str]:
    """P1-8 门禁：执行器配置中新增写端点必须在 api-contract.json 声明且已分类登记。"""
    import json
    from pathlib import Path

    root = Path(config_dir)
    contract_path = root / "api-contract.json"
    if not contract_path.exists():
        return ["执行器端点门禁缺少 api-contract.json"]
    try:
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return [f"api-contract.json 解析失败: {exc}"]
    endpoints = ((contract.get("services") or {}).get("wms") or {}).get("endpoints") or {}

    def walk(node: Any) -> list[str]:
        refs: list[str] = []
        if isinstance(node, Mapping):
            if "contract_ref" in node:
                refs.append(str(node["contract_ref"]))
            for value in node.values():
                refs.extend(walk(value))
        elif isinstance(node, (list, tuple)):
            for value in node:
                refs.extend(walk(value))
        return refs

    errors: list[str] = []
    import yaml
    for path in sorted(root.glob("execution*.yaml")):
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{path.name} 解析失败: {exc}")
            continue
        for ref in dict.fromkeys(walk(data)):
            spec = endpoints.get(ref)
            if not isinstance(spec, Mapping):
                errors.append(f"{path.name} 引用 {ref} 未声明于 api-contract.json")
                continue
            risk = str(spec.get("risk") or "unknown")
            method = str(spec.get("method") or "")
            if ref in FORBIDDEN_EXECUTION_CONTRACT_REFS:
                errors.append(f"{path.name} 引用黑名单高危端点 {ref}，禁止配置")
            elif risk == "destructive":
                errors.append(
                    f"{path.name} 引用 destructive 端点 {ref}（{method}），须登记 FORBIDDEN_EXECUTION_REASONS"
                )
            elif method.upper() in {"POST", "PUT", "PATCH", "DELETE"}:
                if ref not in ALLOWED_EXECUTION_CONTRACT_REFS:
                    errors.append(
                        f"{path.name} 新增写端点 {ref}（{risk}/{method}）未登记 ALLOWED_EXECUTION_CONTRACT_REFS"
                    )
            elif risk != "read":
                errors.append(f"{path.name} 引用 {ref} 的 risk={risk} 未分类")
    for ref in sorted(FORBIDDEN_EXECUTION_CONTRACT_REFS):
        if ref not in endpoints:
            errors.append(f"FORBIDDEN_EXECUTION_CONTRACT_REFS 中的 {ref} 在 api-contract.json 不存在")
    return errors


class ForbiddenExecutionTarget(RuntimeError):
    """执行目标命中代码级黑名单。"""


class IdempotencyUnavailable(RuntimeError):
    """api 真实写库模式下幂等护栏不可用，必须 fail-closed。"""


@dataclass(frozen=True)
class ExecutionOutcome:
    status: str
    message: str
    detail: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _ident(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(name)):
        raise ValueError(f"非法执行标识符: {name}")
    return f"`{name}`"


def _extract(data: Any, path: str) -> Any:
    current = data
    for part in str(path).split("."):
        if not part:
            continue
        if isinstance(current, Mapping):
            current = current.get(part)
        else:
            return None
    return current


def _jsonable(value: Any) -> Any:
    """把审计建议里的 Decimal/日期等转成 httpx.json 可序列化的结构。"""
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_jsonable(item) for item in value]
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _first_value(source: Any, paths: tuple[str, ...]) -> Any:
    for path in paths:
        value = _extract(source, path)
        if value not in (None, "", 0, [], {}):
            return value
    return None


_IDEM_BUSINESS_PATHS = (
    "input_params.sku_code",
    "input_params.skuCode",
    "input_params.item_code",
    "input_params.material_code",
    "content.sku_code",
    "content.item_code",
    "input_params.device_code",
    "input_params.deviceCode",
    "input_params.order_no",
    "input_params.orderNo",
    "input_params.wave_no",
    "input_params.waveNo",
    "input_params.doc_no",
)


def _execution_idem_key(suggestion: Mapping[str, Any], suggestion_type: str) -> str:
    """契约口径：suggestionId:executionType:业务键，总长不超过后端 128 列。"""
    suggestion_id = suggestion.get("id") or ""
    business_key = _first_value(suggestion, _IDEM_BUSINESS_PATHS) or ""
    return f"{suggestion_id}:{suggestion_type}:{business_key}"[:128]


def _execution_order_body(
    suggestion: Mapping[str, Any], suggestion_type: str, idem_key: str
) -> dict[str, Any]:
    """为 wmsAiExecution.create 构造后端 DTO；未配置 body_template 时兜底。"""
    raw_id = suggestion.get("id")
    try:
        suggestion_id = int(raw_id)
    except (TypeError, ValueError):
        suggestion_id = 0
    warehouse_id = _first_value(
        suggestion, ("input_params.warehouse_id", "input_params.warehouseId")
    )
    qty = _first_value(
        suggestion,
        ("content.suggested_qty", "content.qty", "input_params.qty", "input_params.quantity"),
    )
    payload = _first_value(suggestion, ("content", "payload")) or suggestion
    return _jsonable(
        {
            "idemKey": idem_key,
            "suggestionId": suggestion_id,
            "suggestionType": suggestion_type,
            "executionType": suggestion_type,
            "warehouseId": warehouse_id,
            "skuCode": _first_value(suggestion, _IDEM_BUSINESS_PATHS),
            "qty": qty,
            "payload": payload,
            "createdBy": "AI Copilot",
            "remark": f"AI 建议 {suggestion_type} 的执行工单（幂等键 {idem_key}）",
        }
    )


def _existing_orders(payload: Any) -> list[dict[str, Any]]:
    """兼容 Admin.NET 的 {code,result} 与直接数组两种响应。"""
    if isinstance(payload, list):
        return [dict(item) for item in payload if isinstance(item, Mapping)]
    if not isinstance(payload, Mapping):
        return []
    result = payload.get("result", payload.get("data"))
    if isinstance(result, list):
        return [dict(item) for item in result if isinstance(item, Mapping)]
    if isinstance(result, Mapping):
        for key in ("records", "items", "list", "data"):
            rows = result.get(key)
            if isinstance(rows, list):
                return [dict(item) for item in rows if isinstance(item, Mapping)]
    return []


class BaseExecutor:
    def execute(
        self, suggestion: Mapping[str, Any], override_token: str | None = None
    ) -> ExecutionOutcome:
        """override_token 为兼容参数；当前单账号现场不传，api 写库使用 WMS_API_TOKEN 服务账号。"""
        raise NotImplementedError


class AuditOnlyExecutor(BaseExecutor):

    def __init__(self, config: ExecutionConfig) -> None:
        self.config = config

    def execute(
        self, suggestion: Mapping[str, Any], override_token: str | None = None
    ) -> ExecutionOutcome:
        return ExecutionOutcome(
            status="executed",
            message=self.config.audit_only_message,
            detail={
                "suggestion_id": suggestion.get("id"),
                "business_write": False,
                "mode": "audit_only",
                # 第 61 轮 P1-15：审计状态机记 executed 但绝不写业务库，机器可读防 UI/日志误读。
                "audit_only_no_business_write": True,
            },
        )


def _resolve_template(value: Any, source: Any) -> Any:
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("${") and text.endswith("}") and text.count("}") == 1:
            return _extract(source, text[2:-1])
        return value
    if isinstance(value, dict):
        return {key: _resolve_template(item, source) for key, item in value.items()}
    if isinstance(value, list):
        return [_resolve_template(item, source) for item in value]
    return value


def _body_code(payload: Any) -> Any:
    for path in ("code", "result.code", "Code", "result.Code"):
        value = _extract(payload, path)
        if value is not None:
            return value
    return None


def _body_message(payload: Any) -> Any:
    for path in ("message", "msg", "result.message", "result.msg"):
        value = _extract(payload, path)
        if value is not None:
            return value
    return None





_GUARD_COMPARISONS: dict[type, Any] = {
    ast.Gt: lambda left, right: left > right,
    ast.GtE: lambda left, right: left >= right,
    ast.Lt: lambda left, right: left < right,
    ast.LtE: lambda left, right: left <= right,
    ast.Eq: lambda left, right: left == right,
    ast.NotEq: lambda left, right: left != right,
}
_GUARD_ROOTS = frozenset({"result", "body", "input_params", "content", "suggestion"})


def _validate_guard_node(node: ast.AST) -> None:
    if isinstance(node, ast.Expression):
        _validate_guard_node(node.body)
        return
    if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
        for value in node.values:
            _validate_guard_node(value)
        return
    if isinstance(node, ast.Compare):
        if any(type(op) not in _GUARD_COMPARISONS for op in node.ops):
            raise ValueError("guard 只允许 >= <= > < == != 比较运算")
        _validate_guard_node(node.left)
        for comparator in node.comparators:
            _validate_guard_node(comparator)
        return
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or isinstance(node.value, (int, float, str)):
            return
        raise ValueError("guard 只允许数字/字符串/布尔字面量")
    if isinstance(node, ast.Name):
        if node.id.startswith("__") or node.id not in _GUARD_ROOTS:
            raise ValueError(f"guard 禁止使用名称: {node.id}")
        return
    if isinstance(node, ast.Attribute):
        if node.attr.startswith("__"):
            raise ValueError("guard 禁止 dunder 属性")
        _validate_guard_node(node.value)
        return
    raise ValueError(f"guard 禁止的表达式节点: {type(node).__name__}")


def _parse_guard(guard: str) -> ast.Expression:
    if not isinstance(guard, str) or not guard.strip():
        raise ValueError("precheck 缺少 guard 表达式")
    tree = ast.parse(guard, mode="eval")
    _validate_guard_node(tree)
    return tree


def _guard_value(node: ast.AST, context: Mapping[str, Any]) -> Any:
    if isinstance(node, ast.Expression):
        return _guard_value(node.body, context)
    if isinstance(node, ast.BoolOp):
        values = [_guard_value(value, context) for value in node.values]
        return all(values) if isinstance(node.op, ast.And) else any(values)
    if isinstance(node, ast.Compare):
        left = _guard_value(node.left, context)
        for op, comparator in zip(node.ops, node.comparators):
            right = _guard_value(comparator, context)
            if not _GUARD_COMPARISONS[type(op)](left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return context.get(node.id)
    if isinstance(node, ast.Attribute):
        base = _guard_value(node.value, context)
        return base.get(node.attr) if isinstance(base, Mapping) else None
    raise ValueError(f"guard 禁止的表达式节点: {type(node).__name__}")


def evaluate_guard(guard: str, context: Mapping[str, Any]) -> bool:
    return bool(_guard_value(_parse_guard(guard), context))



def _snapshot_where(where: Mapping[str, Any], suggestion: Mapping[str, Any]) -> dict[str, Any]:
    resolved: dict[str, Any] = {}
    for column, template in where.items():
        name = str(column)
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            raise ValueError(f"非法快照列名: {name}")
        value = _resolve_template(template, suggestion)
        if value is None:
            raise ValueError(f"快照参数 {name} 无法从建议记录解析")
        resolved[name] = value
    return resolved


def _take_snapshots(
    store: Any,
    config: ExecutionConfig,
    suggestion: Mapping[str, Any],
    aliases: list[str],
    where: Mapping[str, Any],
    primary_key_override: str | None = None,
) -> dict[str, Any]:
    if store is None:
        return {"taken": False, "reason": "审计存储未接线"}
    suggestion_id = suggestion.get("id")
    if suggestion_id is None:
        raise ValueError("建议缺少 id，无法建立快照")
    whitelist = (config.raw.get("sql") or {}).get("whitelist") or {}
    bound_where = _snapshot_where(where, suggestion)
    taken: list[dict[str, Any]] = []
    for alias in aliases:
        spec = whitelist.get(str(alias))
        if not isinstance(spec, dict):
            raise ValueError(f"快照目标 {alias} 不在白名单，禁止执行")
        table = str(spec.get("table") or "")
        columns = [str(item) for item in (spec.get("columns") or [])]
        primary_key = str(primary_key_override or spec.get("primary_key") or "")
        if not table or not columns or not primary_key or primary_key not in columns:
            raise ValueError(f"快照目标 {alias} 白名单缺少表/列/主键，禁止执行")
        rows = store.fetch_business_rows(
            config, table, columns, bound_where, primary_key
        )
        store.save_snapshot(
            suggestion_id,
            table,
            {"table": table, "primary_key": primary_key, "rows": rows},
        )
        taken.append({"alias": str(alias), "table": table, "rows": len(rows)})
    return {"taken": True, "tables": taken}


def _run_precheck(
    config: ExecutionConfig,
    suggestion_type: str,
    suggestion: Mapping[str, Any],
    headers: Mapping[str, str],
) -> tuple[bool, dict[str, Any]]:
    precheck = config.api_precheck(suggestion_type)
    if not precheck:
        return True, {"executed": False, "passed": True}
    url_path = str(precheck.get("url") or "")
    guard = str(precheck.get("guard") or "")
    fail_message = str(precheck.get("fail_message") or "业务前置校验失败，拒绝执行")
    detail: dict[str, Any] = {
        "executed": True,
        "url": url_path,
        "guard": guard,
        "passed": False,
        "fail_message": fail_message,
    }
    try:
        
        tree = _parse_guard(guard)
        if not url_path.startswith("/"):
            raise ValueError("precheck.url 必须为以 / 开头的只读路径")
        target = f"{config.api_base_url}/{url_path.lstrip('/')}"
        params = _resolve_template(precheck.get("query_params") or {}, suggestion)
        if not isinstance(params, dict):
            params = {}
        detail["request_url"] = str(httpx.URL(target, params=params))
        response = httpx.request(
            "GET",
            target,
            params=params,
            headers=dict(headers),
            timeout=config.api_timeout,
            trust_env=False,
        )
        response.raise_for_status()
        payload = response.json()
        detail["http_status"] = response.status_code
        context = {
            "result": payload.get("result") if isinstance(payload, Mapping) else None,
            "body": payload,
            "input_params": suggestion.get("input_params"),
            "content": suggestion.get("content"),
            "suggestion": dict(suggestion),
        }
        detail["passed"] = _guard_value(tree, context)
        if not detail["passed"]:
            detail["response_body"] = json.dumps(
                payload, ensure_ascii=False, default=str
            )[:1000]
        return bool(detail["passed"]), detail
    except Exception as exc:
        detail["error"] = f"{type(exc).__name__}: {exc}"
        return False, detail


def _masked_headers(headers: Mapping[str, str]) -> dict[str, str]:
    masked = dict(headers)
    if "Authorization" in masked:
        masked["Authorization"] = "Bearer ***"
    return masked


DRY_RUN_CHECKLIST: tuple[str, ...] = (
    "order_status",            # 订单状态
    "inventory_available",     # 库存可用
    "wave_capacity",           # 波次容量
    "deadline",                # 截止时间
    "urgent_order",            # 紧急单
    "split_constraint",        # 拆单约束
    "target_location_size",    # 目标库位尺寸
    "target_location_load",    # 目标库位载荷
    "target_location_occupied",  # 目标库位占用
    "target_location_compatible",  # 目标库位相容性
    "before_snapshot",         # 执行前快照
    "after_readback",          # 执行后读回
    "failure_rollback",        # 失败回滚/取消
)

# 关键字段缺失必须阻断 preview（blocking_pending）；非关键字段允许人工确认后继续（non_blocking_pending）。
# 波次容量、库位占用、截止时间、订单状态、库存可用、目标库位尺寸/载荷/相容性都属于关键字段。
BLOCKING_PENDING_FIELDS = frozenset({
    "order_status", "inventory_available", "wave_capacity", "deadline",
    "target_location_size", "target_location_load", "target_location_occupied",
    "target_location_compatible",
})


def _check_item(status: str, detail: str) -> dict[str, str]:
    return {"status": status, "detail": detail}


def _pending(key: str, detail: str) -> dict[str, str]:
    return _check_item("blocking_pending" if key in BLOCKING_PENDING_FIELDS else "non_blocking_pending", detail)


def dry_run_checklist(
    suggestion: Mapping[str, Any],
    snapshot_enabled: bool = False,
    postcheck_enabled: bool = False,
) -> dict[str, dict[str, str]]:
    """写操作干跑清单：逐项给出 pass / fail / blocking_pending / non_blocking_pending，不虚报通过。

    关键字段（BLOCKING_PENDING_FIELDS）未提供时标 blocking_pending，preview 门禁判 blocked；
    非关键字段标 non_blocking_pending，允许人工确认后继续，但不得视为校验通过。
    """
    params = suggestion.get("input_params") or {}
    content = suggestion.get("content") or {}
    params = params if isinstance(params, Mapping) else {}
    content = content if isinstance(content, Mapping) else {}
    source = {**content, **params}

    def field(*names: str) -> Any:
        for key in names:
            for bag in (params, content):
                if key in bag and bag[key] not in (None, ""):
                    return bag[key]
        return None

    result: dict[str, dict[str, str]] = {}
    order_status = field("order_status", "status")
    if order_status is None:
        result["order_status"] = _pending("order_status", "关键字段缺失：未提供订单状态，preview 阻断")
    elif str(order_status) in {"9", "CANCELLED", "VOID", "异常"}:
        result["order_status"] = _check_item("fail", f"订单状态 {order_status} 不允许执行")
    else:
        result["order_status"] = _check_item("pass", f"订单状态 {order_status}")

    qty = field("qty", "quantity", "suggested_qty")
    avail = field("available_qty", "availableQty", "stock_qty")
    if avail is None:
        result["inventory_available"] = _pending("inventory_available", "关键字段缺失：未提供可用库存，preview 阻断")
    elif qty is not None and float(avail) < float(qty):
        result["inventory_available"] = _check_item("fail", f"可用 {avail} < 需求 {qty}")
    else:
        result["inventory_available"] = _check_item("pass", f"可用 {avail}")

    wave_count = field("wave_order_count", "order_count")
    wave_cap = field("max_orders_per_wave", "wave_capacity") or 5
    if wave_count is None:
        result["wave_capacity"] = _pending("wave_capacity", "关键字段缺失：未提供波次订单数，preview 阻断")
    elif int(wave_count) > int(wave_cap):
        result["wave_capacity"] = _check_item("fail", f"波次 {wave_count} 单 > 容量 {wave_cap} 单")
    else:
        result["wave_capacity"] = _check_item("pass", f"波次 {wave_count}/{wave_cap} 单")

    deadline = field("plan_time", "deadline", "expect_time")
    result["deadline"] = (
        _check_item("pass", f"截止时间 {deadline}（须人工核对波次时序）")
        if deadline is not None else _pending("deadline", "关键字段缺失：未提供截止时间")
    )
    urgent = field("is_urgent", "priority", "urgent")
    result["urgent_order"] = (
        _check_item("pass", f"紧急标记 {urgent}，须靠前波次")
        if urgent is not None else _pending("urgent_order", "未提供紧急标记，须人工确认")
    )
    split = field("split_allowed", "split_order", "split_penalty")
    result["split_constraint"] = (
        _check_item("pass", f"拆单约束 {split}")
        if split is not None else _pending("split_constraint", "未提供拆单约束，须人工确认")
    )
    for key, names in (
        ("target_location_size", ("target_location_size", "location_size")),
        ("target_location_load", ("target_location_load", "max_weight_kg", "load_capacity")),
        ("target_location_occupied", ("target_location_occupied", "occupied", "location_status")),
        ("target_location_compatible", ("target_location_compatible", "compatible")),
    ):
        value = field(*names)
        result[key] = (
            _check_item("pass", f"{key}={value}")
            if value is not None else _pending(key, f"关键字段缺失：未提供 {key}，preview 阻断")
        )
    result["before_snapshot"] = (
        _check_item("pass", "执行前快照已启用")
        if snapshot_enabled else _pending("before_snapshot", "执行前快照未启用，须配置 sql.whitelist")
    )
    result["after_readback"] = (
        _check_item("pass", "执行后读回验证已启用")
        if postcheck_enabled else _pending("after_readback", "未配置 postcheck 读回端点")
    )
    result["failure_rollback"] = _check_item(
        "pass", "失败不提交/已存执行前快照，可走 /rollback 人工回滚"
        if snapshot_enabled else "失败不提交；无快照时不可自动回滚，须人工兜底"
    )
    # 分级汇总：fail / blocking_pending 均硬阻断；non_blocking_pending 允许人工确认后继续。
    statuses = {k: v["status"] for k, v in result.items()}
    summary_status = (
        "fail" if "fail" in statuses.values()
        else ("blocked" if "blocking_pending" in statuses.values()
              else ("pending_field" if "non_blocking_pending" in statuses.values() else "pass"))
    )
    result["_summary"] = _check_item(  # type: ignore[assignment]
        summary_status,
        "fail=硬阻断；blocking_pending=关键字段缺失，preview 阻断；"
        "non_blocking_pending=非关键字段未接入，允许人工确认后执行，不得视为通过",
    )
    return result


class ApiExecutor(BaseExecutor):

    def __init__(self, config: ExecutionConfig, store: Any = None) -> None:
        self.config = config
        self.store = store
        # P1-5 / P0-C：写去重表（suggestion_id + endpoint + 参数哈希），写前查/写后记。
        # 内存层仅覆盖单实例同进程；P0-C 起同步落审计库 ai_executor_dedup，
        # 使多实例与重启后的重放同样受保护，并加 TTL + MAX_ENTRIES 防内存泄漏。
        self._local_dedup: dict[str, dict[str, Any]] = {}
        self._dedup_lock = threading.Lock()

    @staticmethod
    def _dedup_key(
        suggestion: Mapping[str, Any], url: str, method: str,
        params: Any, body: Any,
    ) -> tuple[str, str]:
        sid = str(suggestion.get("id") or "")
        canonical = json.dumps(
            {"url": url, "method": method, "params": params, "body": body},
            ensure_ascii=False, sort_keys=True, default=str,
        )
        return sid, hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    MAX_LOCAL_DEDUP_ENTRIES = 5000
    LOCAL_DEDUP_TTL_SECONDS = 7 * 24 * 3600

    def _purge_expired(self, now_ts: float) -> None:
        expired = [
            key for key, row in self._local_dedup.items()
            if now_ts - float(row.get("ts") or now_ts) > self.LOCAL_DEDUP_TTL_SECONDS
        ]
        for key in expired:
            self._local_dedup.pop(key, None)
        if len(self._local_dedup) > self.MAX_LOCAL_DEDUP_ENTRIES:
            oldest = sorted(
                self._local_dedup, key=lambda key: float(self._local_dedup[key].get("ts") or 0)
            )[: len(self._local_dedup) - self.MAX_LOCAL_DEDUP_ENTRIES]
            for key in oldest:
                self._local_dedup.pop(key, None)

    def _check_dedup_record(self, record: Mapping[str, Any], digest: str, source: str) -> dict[str, Any]:
        if str(record.get("status") or "") == "failed_business":
            return None  # 后端明确业务拒绝且未写库，允许修正后重试
        if str(record.get("digest") or "") != digest:
            # 同一建议变更参数重放：拒绝，防绕过审计留痕重复下发任务。
            return {
                "reason": "参数漂移", "digest": record.get("digest"),
                "status": record.get("status"), "source": source,
            }
        return {**dict(record), "source": source}

    def _db_dedup_rows(self, sid: str) -> list[dict[str, Any]]:
        if not sid or self.store is None or not hasattr(self.store, "get_executor_dedup"):
            return []
        return list(self.store.get_executor_dedup(int(sid)) or [])

    def _check_local_dedup(self, sid: str, digest: str) -> dict[str, Any] | None:
        with self._dedup_lock:
            self._purge_expired(datetime.now().timestamp())
            record = self._local_dedup.get(sid)
            if record is not None:
                hit = self._check_dedup_record(record, digest, "memory")
                if hit is not None:
                    return hit
            # P0-C：跨实例/重启仍须查审计库；api 模式查库失败即 fail-closed。
            try:
                rows = self._db_dedup_rows(sid)
            except Exception as exc:
                if self.config.mode == "api":
                    raise IdempotencyUnavailable(
                        f"执行去重留痕查询失败（{type(exc).__name__}），api 模式拒绝写库"
                    ) from exc
                return None
            for row in rows:
                hit = self._check_dedup_record(row, digest, "audit_db")
                if hit is not None:
                    self._local_dedup[sid] = {
                        "digest": row.get("digest"), "status": row.get("status"),
                        "ts": datetime.now().timestamp(),
                    }
                    return hit
            return None

    def _record_local_dedup(self, sid: str, digest: str, status: str) -> None:
        if not sid:
            return
        with self._dedup_lock:
            self._local_dedup[sid] = {
                "digest": digest, "status": status, "ts": datetime.now().timestamp(),
            }
            self._purge_expired(datetime.now().timestamp())
        if self.store is not None and hasattr(self.store, "put_executor_dedup"):
            try:
                self.store.put_executor_dedup(int(sid), digest, status)
            except Exception as exc:
                if self.config.mode == "api":
                    raise IdempotencyUnavailable(
                        f"执行去重留痕写入失败（{type(exc).__name__}），api 模式拒绝继续写库"
                    ) from exc

    @staticmethod
    def _assert_allowed_endpoint(endpoint: Mapping[str, Any]) -> None:
        """代码级黑名单：任何解析到覆盖重算/非幂等端点的配置都必须拒绝，不依赖 YAML 正确。"""
        ref = str(endpoint.get("contract_ref") or "").strip()
        path = str(endpoint.get("path") or endpoint.get("endpoint") or "").strip().replace("\\", "/").lower()
        if ref in FORBIDDEN_EXECUTION_CONTRACT_REFS or any(
            marker in path for marker in FORBIDDEN_EXECUTION_PATH_MARKERS
        ):
            raise ForbiddenExecutionTarget(
                f"执行目标命中代码级黑名单：{ref or path}（覆盖重算、非幂等，AI 任何代码路径不得调用）"
            )

    @staticmethod
    def _forbidden_outcome(exc: ForbiddenExecutionTarget, endpoint: Mapping[str, Any], status: str) -> ExecutionOutcome:
        return ExecutionOutcome(
            status=status,
            message=str(exc),
            detail={
                "business_write": False,
                "forbidden_target": True,
                "contract_ref": endpoint.get("contract_ref"),
                "path": endpoint.get("path") or endpoint.get("endpoint"),
            },
        )

    @staticmethod
    def _business_write_result(payload: Any) -> dict[str, Any] | None:
        """从 execution_result / trace 里识别一次真实写库成功的结果。"""
        if not isinstance(payload, Mapping):
            return None
        detail = payload.get("detail") if isinstance(payload.get("detail"), Mapping) else payload
        if detail.get("business_write") is True:
            return dict(payload)
        # mark_execution 记入 approval_log 的 shape: {"from","to","result":{...}}
        result = payload.get("result")
        if isinstance(result, Mapping):
            result_detail = result.get("detail")
            if isinstance(result_detail, Mapping) and result_detail.get("business_write") is True:
                return dict(result)
        return None

    def _already_written(self, suggestion: Mapping[str, Any]) -> dict[str, Any] | None:
        """幂等护栏：查该建议是否已有一次 business_write 成功的执行留痕。

        针对「写库成功但响应超时 → outcome=failed → 人工 retry → 重复写业务库」，
        在真正发起写请求前拦截。判定来源二选一（任一命中即拦截）：
          1. suggestion 自身的 execution_result（mark_execution 写入，retry 不清空）；
          2. 审计日志里该建议的 execution_traces（含 result.detail.business_write）。

        按执行模式分级：
        - api 真实写库模式：fail-closed。store 不可用 / 查询异常 / 建议无 ID 时抛
          IdempotencyUnavailable，由 execute 返回 idempotency_unavailable 并拒绝写库，
          杜绝「写库成功但响应超时 → retry → 重复写」的护栏真空；
        - audit_only / dry_run 离线模式：保留 fail-open，无审计存储时仍可离线演示。
        """
        # 来源 1：suggestion 自带的历史执行结果（不依赖 store，最可靠）。
        hit = self._business_write_result(suggestion.get("execution_result"))
        if hit is not None:
            return hit

        # 来源 2：审计 trace。
        suggestion_id = suggestion.get("id")
        if self.store is None or suggestion_id is None:
            if self.config.mode == "api":
                raise IdempotencyUnavailable(
                    "api 模式幂等护栏不可用：审计存储或建议 ID 缺失，拒绝真实写库"
                )
            return None
        try:
            traces = self.store.execution_traces(int(suggestion_id))
        except Exception as exc:  # noqa: BLE001
            if self.config.mode == "api":
                raise IdempotencyUnavailable(
                    f"api 模式幂等护栏不可用：执行历史查询异常（{type(exc).__name__}: {exc}），拒绝真实写库"
                ) from exc
            return None
        for trace in traces or []:
            if not isinstance(trace, Mapping):
                continue
            hit = self._business_write_result(trace) or self._business_write_result(
                trace.get("detail")
            )
            if hit is not None:
                return hit
        return None

    def preview(self, suggestion: Mapping[str, Any]) -> ExecutionOutcome:
        """写操作 preview/dry-run 门禁：展示目标单据/库位/SKU/数量/干跑清单，绝不写库。"""
        suggestion_type = str(suggestion.get("suggestion_type") or "")
        endpoint = self.config.api_endpoint_config(suggestion_type)
        try:
            self._assert_allowed_endpoint(endpoint)
        except ForbiddenExecutionTarget as exc:
            return self._forbidden_outcome(exc, endpoint, "blocked")
        path = str(endpoint.get("path") or endpoint.get("endpoint") or "").strip()
        base_url = self.config.api_base_url
        url = f"{base_url}/{path.lstrip('/')}" if base_url and path and path != "/" else ""
        method = str(endpoint.get("http_method") or "POST").upper()
        params = _resolve_template(endpoint.get("query_params") or {}, suggestion)
        if not isinstance(params, dict):
            params = {}
        template = endpoint.get("body_template")
        body = _resolve_template(template, suggestion) if template is not None else None
        idem_config = self.config.api_idempotency_config(suggestion_type)
        idem_key = _execution_idem_key(suggestion, suggestion_type) if idem_config else ""
        if body is None and idem_config and endpoint.get("contract_ref") in (
            idem_config.get("apply_contract_refs") or []
        ):
            body = _execution_order_body(suggestion, suggestion_type, idem_key)
        token = os.environ.get("WMS_API_TOKEN") or ""
        headers: dict[str, str] = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if idem_key:
            headers[str(idem_config.get("header") or "Idempotency-Key")] = idem_key
        precheck_ok, precheck_detail = (
            _run_precheck(self.config, suggestion_type, suggestion, headers)
            if url else (False, {"executed": False, "reason": "未配置执行端点"})
        )
        snapshot_cfg = self.config.api_snapshot_config(suggestion_type)
        postcheck_enabled = bool(
            endpoint.get("postcheck") or (self.config.raw.get("api") or {}).get("postcheck")
        )
        checklist = dry_run_checklist(
            suggestion, bool(snapshot_cfg["tables"] and self.config.snapshot_enabled), postcheck_enabled
        )
        summary = checklist.pop("_summary", {"status": "blocked", "detail": ""})
        blocked = (not precheck_ok) or summary["status"] in {"fail", "blocked"} or not url
        try:
            prior_write_block = self._already_written(suggestion) is not None
            idempotency_status = "ok"
        except IdempotencyUnavailable as exc:
            prior_write_block = False
            idempotency_status = f"unavailable: {exc}"
        targets = {
            "order_no": _first_value(suggestion, ("input_params.order_no", "input_params.orderNo", "content.order_no")),
            "sku_code": _first_value(suggestion, _IDEM_BUSINESS_PATHS),
            "target_location": _first_value(suggestion, ("input_params.target_location", "content.suggested_location", "content.target_location")),
            "qty": _first_value(suggestion, ("content.suggested_qty", "content.qty", "input_params.qty", "input_params.quantity")),
        }
        return ExecutionOutcome(
            status="blocked" if blocked else "preview",
            message="干跑校验发现硬阻断，拒绝提交" if blocked else "preview 完成：未提交写请求，请人工核对后审批",
            detail={
                "business_write": False, "preview": True,
                "suggestion_id": suggestion.get("id"), "suggestion_type": suggestion_type,
                "target": targets,
                "request": {
                    "url": url, "http_method": method, "query_params": params,
                    "headers": _masked_headers(headers), "body": body,
                    "idempotency_key": idem_key,
                },
                "precheck": precheck_detail, "dry_run_checklist": checklist,
                "checklist_summary": summary, "snapshot_plan": snapshot_cfg,
                "prior_write_block": prior_write_block,
                "idempotency_status": idempotency_status,
            },
        )

    def execute(
        self, suggestion: Mapping[str, Any], override_token: str | None = None
    ) -> ExecutionOutcome:
        base_url = self.config.api_base_url
        if not base_url:
            return ExecutionOutcome(
                status="failed",
                message="api 模式未配置 base_url",
                detail={"business_write": False, "mode": self.config.mode},
            )
        suggestion_type = str(suggestion.get("suggestion_type") or "")
        endpoint = self.config.api_endpoint_config(suggestion_type)
        try:
            self._assert_allowed_endpoint(endpoint)
        except ForbiddenExecutionTarget as exc:
            return self._forbidden_outcome(exc, endpoint, "failed")
        path = str(endpoint.get("path") or endpoint.get("endpoint") or "").strip()
        if not path or path == "/":
            return ExecutionOutcome(
                status="failed",
                message=f"{suggestion_type or '该类型'}未配置执行端点，请联系管理员",
                detail={
                    "business_write": False,
                    "mode": self.config.mode,
                    "reason": "业务 API 路径为空或为根路径，禁止发起真实写库请求",
                    "suggestion_type": suggestion_type or None,
                },
            )
        api_cfg = self.config.raw.get("api") or {}
        service_token = os.environ.get("WMS_API_TOKEN") or ""
        require_token = bool(api_cfg.get("require_token", False))
        # 现场单账号口径：api 写库用配置的服务账号令牌（WMS_API_TOKEN）。
        # 审批人姓名只写入审计库做操作留痕，不代表独立的用户级权限主体。
        # override_token 仅为兼容保留，当前审批链路不传；未传时一律使用服务账号令牌。
        override = str(override_token or "").strip()
        token = override or service_token
        auth_source = (
            "override_token" if override else ("service_token" if service_token else "none")
        )
        if require_token and not token:
            return ExecutionOutcome(
                status="failed",
                message="未配置 WMS API 令牌，已跳过真实写库，请联系管理员",
                detail={
                    "business_write": False,
                    "mode": self.config.mode,
                    "reason": "api.require_token=true 但 WMS_API_TOKEN 为空",
                    "auth_source": auth_source,
                    "auth_header_present": False,
                },
            )
        url = f"{base_url}/{path.lstrip('/')}"
        method = str(endpoint.get("http_method") or "POST").upper()
        params = _resolve_template(endpoint.get("query_params") or {}, suggestion)
        if not isinstance(params, dict):
            params = {}
        template = endpoint.get("body_template")
        body = _resolve_template(template, suggestion) if template is not None else None

        idem_config = self.config.api_idempotency_config(suggestion_type)
        idem_key = ""
        if idem_config:
            idem_key = _execution_idem_key(suggestion, suggestion_type)
            header_name = str(idem_config.get("header") or "Idempotency-Key")
            # 执行工单端点未写 body_template 时由执行器按契约 DTO 兜底构造。
            if body is None and endpoint.get("contract_ref") in (
                idem_config.get("apply_contract_refs") or []
            ):
                body = _execution_order_body(suggestion, suggestion_type, idem_key)

        headers: dict[str, str] = {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if idem_key:
            headers[str(idem_config.get("header") or "Idempotency-Key")] = idem_key
        request_url = str(httpx.URL(url, params=params))
        common = {
            "business_write": False,
            "mode": self.config.mode,
            "url": request_url,
            "http_method": method,
            "query_params": params,
            "auth_header_present": bool(token),
            # 令牌来源必须可审计：override_token=兼容入参；service_token=当前单账号口径；none=未配置。
            "auth_source": auth_source,
        }

        # P0-C：api 模式下若启用 execution_requires_backend_idempotency，
        # 目标端点未登记后端 Idempotency-Key 时直接 fail-closed，不靠本地去重冒充多实例保护。
        backend_idem_required = bool(
            (self.config.raw.get("api") or {}).get("execution_requires_backend_idempotency")
        )
        if self.config.mode == "api" and backend_idem_required:
            idem_refs = set(
                ((self.config.raw.get("api") or {}).get("idempotency") or {}).get(
                    "apply_contract_refs"
                ) or []
            )
            ref = str(endpoint.get("contract_ref") or "")
            if ref not in idem_refs:
                return ExecutionOutcome(
                    status="failed",
                    message=(
                        f"执行目标 {ref or common['url']} 未配置后端 Idempotency-Key，"
                        "execution_requires_backend_idempotency=true 时拒绝写库"
                    ),
                    detail={
                        **common,
                        "business_write": False,
                        "backend_idempotency_required": True,
                        "contract_ref": ref,
                        "supported_backend_idempotency_refs": sorted(idem_refs),
                        "precheck": {"executed": False, "passed": False, "skipped_reason": "后端幂等门禁拒绝"},
                    },
                )

        # 幂等拦截优先于任何 WMS 请求（含只读 precheck）：已知成功写库的建议直接拒绝重试。
        # api 模式护栏不可用时 fail-closed，不得带着失效的幂等能力发起真实写库。
        try:
            prior_write = self._already_written(suggestion)
        except IdempotencyUnavailable as exc:
            return ExecutionOutcome(
                status="failed",
                message=str(exc),
                detail={
                    **common,
                    "business_write": False,
                    "idempotency_unavailable": True,
                    "precheck": {"executed": False, "passed": False, "skipped_reason": "幂等护栏不可用"},
                },
            )
        if prior_write is not None:
            return ExecutionOutcome(
                status="failed",
                message="该建议已成功执行过真实写库，拒绝重复执行；请核实业务结果，勿直接重试",
                detail={
                    **common,
                    "business_write": False,
                    "idempotent_block": True,
                    "prior_execution": {
                        "status": prior_write.get("status"),
                        "http_status": prior_write.get("http_status"),
                        "body_code": prior_write.get("body_code"),
                    },
                    "precheck": {"executed": False, "passed": True, "skipped_reason": "幂等拦截优先"},
                },
            )

        # P1-5 / P0-C：参数哈希去重（内存 + 审计库，覆盖 addWave/issue/createTask 业务级去重缺口）。
        sid, digest = self._dedup_key(suggestion, url, method, params, body)
        dedup_hit = self._check_local_dedup(sid, digest)
        if dedup_hit is not None:
            return ExecutionOutcome(
                status="failed",
                message="该建议的写请求已发起过，本地去重护栏拒绝重复下发（fail-closed）",
                detail={
                    **common,
                    "business_write": False,
                    "idempotent_block": True,
                    "local_dedup_hit": dedup_hit,
                    "precheck": {"executed": False, "passed": False, "skipped_reason": "本地去重拦截优先"},
                },
            )

        precheck_ok, precheck_detail = _run_precheck(
            self.config, suggestion_type, suggestion, headers
        )
        if not precheck_ok:
            reason = precheck_detail.get("error") or precheck_detail.get("fail_message")
            return ExecutionOutcome(
                status="failed",
                message=f"业务前置校验拒绝执行: {reason}",
                detail={**common, "precheck": precheck_detail},
            )

        if self.config.mode == "dry_run":
            printable_request = {
                "url": request_url,
                "http_method": method,
                "query_params": params,
                "headers": _masked_headers(headers),
                "body": body,
                "precheck": precheck_detail,
            }
            print("[dry_run] " + json.dumps(printable_request, ensure_ascii=False, default=str))
            return ExecutionOutcome(
                status="executed",
                message="dry-run：已打印请求与 precheck 结果，未提交写请求",
                detail={
                    **common,
                    "dry_run": True,
                    "precheck": precheck_detail,
                    "request": printable_request,
                },
            )

        # 后端读回：按 suggestion_id 查执行工单。命中说明上次写库已成功，本次只回放，不再写。
        if idem_config:
            lookup = idem_config.get("lookup")
            if not isinstance(lookup, Mapping):
                return ExecutionOutcome(
                    status="failed",
                    message="幂等配置缺少 lookup 读回端点，拒绝写业务库",
                    detail={**common, "business_write": False, "precheck": precheck_detail},
                )
            lookup_path = str(lookup.get("path") or lookup.get("url") or "").strip()
            if not lookup_path:
                return ExecutionOutcome(
                    status="failed",
                    message="幂等读回端点路径为空，拒绝写业务库",
                    detail={**common, "business_write": False, "precheck": precheck_detail},
                )
            lookup_url = f"{base_url}/{lookup_path.lstrip('/')}"
            lookup_params = _resolve_template(lookup.get("query_params") or {}, suggestion)
            if not isinstance(lookup_params, dict):
                lookup_params = {}
            try:
                lookup_response = httpx.request(
                    str(lookup.get("http_method") or "GET").upper(),
                    lookup_url,
                    params=lookup_params,
                    headers=headers,
                    timeout=self.config.api_timeout,
                    trust_env=False,
                )
                lookup_response.raise_for_status()
                existing = _existing_orders(lookup_response.json())
            except Exception as exc:
                return ExecutionOutcome(
                    status="failed",
                    message=f"幂等读回失败，已拒绝写业务库: {exc}",
                    detail={
                        **common,
                        "business_write": False,
                        "idempotency_key": idem_key,
                        "lookup_url": str(httpx.URL(lookup_url, params=lookup_params)),
                        "error": str(exc),
                        "precheck": precheck_detail,
                    },
                )
            # P3-9：本地留痕与后端读回不一致时 fail-closed + 人工核查。
            # 本地记成功写库但后端读不到工单：可能是后端回滚/不同库/读回端点失真，
            # 继续写会造成双写或错写，必须拒绝执行。
            if prior_write is not None and not existing:
                return ExecutionOutcome(
                    status="failed",
                    message="本地执行留痕显示已写库，但后端读回未查到工单；已拒绝重复写库，请人工核查",
                    detail={
                        **common,
                        "business_write": False,
                        "idempotency_inconsistent": True,
                        "prior_execution": {
                            "status": prior_write.get("status"),
                            "http_status": prior_write.get("http_status"),
                            "body_code": prior_write.get("body_code"),
                        },
                        "lookup_url": str(httpx.URL(lookup_url, params=lookup_params)),
                        "precheck": precheck_detail,
                    },
                )
            if existing:
                order = existing[0]
                return ExecutionOutcome(
                    status="executed",
                    message="该建议已有执行工单，已回放原工单，未重复写业务库",
                    detail={
                        **common,
                        "business_write": False,
                        "idempotent_replay": True,
                        "idempotency_key": idem_key,
                        "lookup_url": str(httpx.URL(lookup_url, params=lookup_params)),
                        "existing_order": {
                            "id": order.get("id"),
                            "order_no": order.get("orderNo") or order.get("order_no"),
                            "status": order.get("status"),
                            "suggestion_id": order.get("suggestionId") or order.get("suggestion_id"),
                        },
                        "precheck": precheck_detail,
                    },
                )

        snapshot_detail: dict[str, Any] = {"taken": False, "reason": "not_configured"}
        snapshot_config = self.config.api_snapshot_config(suggestion_type)
        if snapshot_config["tables"] and self.config.snapshot_enabled:
            try:
                snapshot_detail = _take_snapshots(
                    self.store,
                    self.config,
                    suggestion,
                    snapshot_config["tables"],
                    snapshot_config["where"],
                )
            except Exception as exc:
                return ExecutionOutcome(
                    status="failed",
                    message=f"执行前快照失败，拒绝写业务库: {exc}",
                    detail={
                        **common,
                        "precheck": precheck_detail,
                        "snapshot": {"taken": False, "error": str(exc)},
                    },
                )

        # 第 49 轮 fail-closed：写请求发出前检查 postcheck 读回端点。
        # 未配置 postcheck 时不允许写库（否则「写请求 200」会被当成已验证成功）。
        api_raw = self.config.raw.get("api") or {}
        postcheck_cfg = endpoint.get("postcheck") or api_raw.get("postcheck")
        if self.config.mode == "api" and bool(api_raw.get("execution_requires_postcheck", True)) and not (
            isinstance(postcheck_cfg, Mapping) and postcheck_cfg.get("path")
        ):
            return ExecutionOutcome(
                status="failed",
                message="postcheck 读回端点未配置，拒绝写业务库（fail-closed）",
                detail={
                    **common,
                    "postcheck_fail_closed": True,
                    "precheck": precheck_detail,
                    "snapshot": snapshot_detail,
                },
            )

        # 写请求发出前登记 uncertain：若超时/网络异常，业务结果未知，拒绝重试防重复任务。
        self._record_local_dedup(sid, digest, "uncertain")
        try:
            kwargs: dict[str, Any] = {
                "params": params,
                "headers": headers,
                "timeout": self.config.api_timeout,
                "trust_env": False,
            }
            if body is not None:
                kwargs["json"] = body
            response = httpx.request(method, url, **kwargs)
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            return ExecutionOutcome(
                status="failed",
                message=f"业务后端调用失败: {exc}",
                detail={
                    **common,
                    "error": str(exc),
                    "precheck": precheck_detail,
                    "snapshot": snapshot_detail,
                },
            )

        code = _body_code(payload)
        message = _body_message(payload)
        if str(code) != "200":
            self._record_local_dedup(sid, digest, "failed_business")
            return ExecutionOutcome(
                status="failed",
                message=f"业务 API 返回失败: code={code}, message={message}",
                detail={
                    **common,
                    "http_status": response.status_code,
                    "body_code": code,
                    "body_message": message,
                    "response_body": json.dumps(payload, ensure_ascii=False, default=str)[:2000],
                    "precheck": precheck_detail,
                    "snapshot": snapshot_detail,
                },
            )
        # 执行后读回验证：api 模式写前已强制要求 postcheck（缺失即 fail-closed 拒绝写库）；
        # 读回失败或未命中时不宣称已验证，不把「写请求返回 200」宣传成业务结果已读回验证。
        postcheck_cfg = endpoint.get("postcheck") or (self.config.raw.get("api") or {}).get("postcheck")
        postcheck: dict[str, Any] = {"verified": False, "reason": "未配置 postcheck 读回端点"}
        if isinstance(postcheck_cfg, Mapping) and postcheck_cfg.get("path"):
            pc_url = f"{base_url}/{str(postcheck_cfg['path']).lstrip('/')}"
            pc_params = _resolve_template(postcheck_cfg.get("query_params") or {}, suggestion)
            if not isinstance(pc_params, dict):
                pc_params = {}
            try:
                pc_resp = httpx.request(
                    "GET", pc_url, params=pc_params, headers=headers,
                    timeout=self.config.api_timeout, trust_env=False,
                )
                pc_resp.raise_for_status()
                rows = _existing_orders(pc_resp.json())
                expect_status = postcheck_cfg.get("expect_status")
                verified = bool(rows) and (
                    expect_status is None or any(
                        str(row.get("status")) == str(expect_status) for row in rows
                    )
                )
                postcheck = {
                    "verified": verified,
                    "url": str(httpx.URL(pc_url, params=pc_params)),
                    "rows": len(rows),
                    "expect_status": expect_status,
                    "reason": "" if verified else "读回未命中或状态不符",
                }
            except Exception as exc:
                postcheck = {
                    "verified": False,
                    "error": f"{type(exc).__name__}: {exc}",
                    "reason": "读回请求失败，不宣称已验证",
                }
        self._record_local_dedup(sid, digest, "written")
        return ExecutionOutcome(
            status="executed",
            message="业务 API 回写成功",
            detail={
                **common,
                "business_write": True,
                "http_status": response.status_code,
                "body_code": code,
                "body_message": message,
                "response_result": _extract(payload, "result"),
                "precheck": precheck_detail,
                "snapshot": snapshot_detail,
                "postcheck": postcheck,
            },
        )


class SqlExecutor(BaseExecutor):

    def __init__(self, config: ExecutionConfig, store: Any = None) -> None:
        self.config = config
        self.store = store

    def _write_kwargs(self) -> dict[str, Any]:
        env_map = (self.config.raw.get("sql") or {}).get("connection_env") or {}
        kwargs: dict[str, Any] = {}
        for key, env_name in env_map.items():
            value = os.environ.get(str(env_name))
            if value is None or value == "":
                raise ValueError(f"sql 模式缺少写库环境变量 {env_name}")
            kwargs[key] = int(value) if key == "port" else value
        return kwargs

    def execute(
        self, suggestion: Mapping[str, Any], override_token: str | None = None
    ) -> ExecutionOutcome:
        sql_config = self.config.raw.get("sql") or {}
        # P1-11 硬原则 1：AI 不直接写业务表。sql 执行器默认禁用（enabled=false），
        # 只有显式开启且目标表通过白名单校验才允许；业务库写入一律走 api 执行器。
        # 现场单账号口径下该模式保持关闭，配置开启须业务签字并留痕。
        if not bool(sql_config.get("enabled", False)):
            return ExecutionOutcome(
                status="failed",
                message="sql 执行器默认禁用（硬原则1：AI 不直接写业务表，禁止写业务库）；业务库写入须走 api 执行器",
                detail={"business_write": False, "mode": "sql", "enabled": False},
            )
        suggestion_type = str(suggestion.get("suggestion_type") or "")
        mapping = (sql_config.get("mappings") or {}).get(suggestion_type)
        if not mapping:
            return ExecutionOutcome(
                status="failed",
                message=f"sql 模式未配置 {suggestion_type} 的回写映射，禁止写业务库",
                detail={"business_write": False, "mode": "sql"},
            )
        alias = str(mapping.get("target") or "")
        whitelist = (sql_config.get("whitelist") or {}).get(alias)
        if not whitelist:
            return ExecutionOutcome(
                status="failed",
                message=f"sql 模式目标 {alias} 不在白名单，禁止写业务库",
                detail={"business_write": False, "mode": "sql"},
            )
        table = str(whitelist.get("table") or "")
        allowed = {str(item) for item in (whitelist.get("columns") or [])}
        key_column = str(mapping.get("key_column") or "")
        if not table or key_column not in allowed:
            return ExecutionOutcome(
                status="failed",
                message="sql 模式白名单缺少表或主键列，禁止写业务库",
                detail={"business_write": False, "mode": "sql"},
            )
        key_value = _extract(suggestion.get("content"), str(mapping.get("key_path") or ""))
        if key_value is None:
            return ExecutionOutcome(
                status="failed",
                message="sql 模式缺少主键值，禁止写业务库",
                detail={"business_write": False, "mode": "sql"},
            )
        assignments: list[str] = []
        values: list[Any] = []
        for field in mapping.get("fields") or []:
            column = str(field.get("column") or "")
            if column not in allowed:
                return ExecutionOutcome(
                    status="failed",
                    message=f"sql 模式列 {column} 不在白名单，禁止写业务库",
                    detail={"business_write": False, "mode": "sql"},
                )
            value = _extract(suggestion.get("content"), str(field.get("path") or ""))
            if value is None:
                continue
            assignments.append(f"{_ident(column)} = %s")
            values.append(value)
        if not assignments:
            return ExecutionOutcome(
                status="failed",
                message="sql 模式没有可写字段，禁止写业务库",
                detail={"business_write": False, "mode": "sql"},
            )

        snapshot_detail: dict[str, Any] = {"taken": False, "reason": "not_configured"}
        if self.config.snapshot_enabled and self.store is not None:
            try:
                snapshot_detail = _take_snapshots(
                    self.store,
                    self.config,
                    suggestion,
                    [alias],
                    {key_column: key_value},
                    primary_key_override=str(whitelist.get("primary_key") or key_column),
                )
            except Exception as exc:
                return ExecutionOutcome(
                    status="failed",
                    message=f"执行前快照失败，拒绝写业务库: {exc}",
                    detail={
                        "business_write": False,
                        "mode": "sql",
                        "snapshot": {"taken": False, "error": str(exc)},
                    },
                )

        sql = (
            f"UPDATE {_ident(table)} SET {', '.join(assignments)} "
            f"WHERE {_ident(key_column)} = %s"
        )
        try:
            connection = pymysql.connect(**self._write_kwargs())
            try:
                with connection.cursor() as cursor:
                    affected = cursor.execute(sql, [*values, key_value])
                connection.commit()
            finally:
                connection.close()
        except Exception as exc:
            return ExecutionOutcome(
                status="failed",
                message=f"sql 回写失败: {exc}",
                detail={
                    "business_write": False,
                    "mode": "sql",
                    "error": str(exc),
                    "snapshot": snapshot_detail,
                },
            )
        return ExecutionOutcome(
            status="executed",
            message="白名单 SQL 回写成功",
            detail={
                "business_write": True,
                "mode": "sql",
                "affected_rows": int(affected),
                "snapshot": snapshot_detail,
            },
        )


def build_executor(config: ExecutionConfig, store: Any = None) -> BaseExecutor:
    if config.mode == "audit_only":
        return AuditOnlyExecutor(config)
    if config.mode in {"api", "dry_run"}:
        return ApiExecutor(config, store)
    if config.mode == "sql":
        return SqlExecutor(config, store)
    raise ValueError(f"未知执行模式: {config.mode}")
