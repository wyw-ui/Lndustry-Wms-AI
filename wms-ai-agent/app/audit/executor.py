""
from __future__ import annotations

import ast
import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Mapping

import httpx
import pymysql

from .config import ExecutionConfig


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
    def execute(self, suggestion: Mapping[str, Any]) -> ExecutionOutcome:
        raise NotImplementedError


class AuditOnlyExecutor(BaseExecutor):
    ""

    def __init__(self, config: ExecutionConfig) -> None:
        self.config = config

    def execute(self, suggestion: Mapping[str, Any]) -> ExecutionOutcome:
        return ExecutionOutcome(
            status="executed",
            message=self.config.audit_only_message,
            detail={
                "suggestion_id": suggestion.get("id"),
                "business_write": False,
                "mode": "audit_only",
            },
        )


def _resolve_template(value: Any, source: Any) -> Any:
    ""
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
    ""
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
    ""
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
    ""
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


class ApiExecutor(BaseExecutor):
    ""

    def __init__(self, config: ExecutionConfig, store: Any = None) -> None:
        self.config = config
        self.store = store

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

        降级契约：无 store / 查询异常 / 字段缺失时不阻断执行（保持无审计存储的离线用法可用）；
        仅当明确读到成功写库留痕时才拦截，避免误挡首次执行。
        """
        # 来源 1：suggestion 自带的历史执行结果（不依赖 store，最可靠）。
        hit = self._business_write_result(suggestion.get("execution_result"))
        if hit is not None:
            return hit

        # 来源 2：审计 trace。
        if self.store is None:
            return None
        suggestion_id = suggestion.get("id")
        if suggestion_id is None:
            return None
        try:
            traces = self.store.execution_traces(int(suggestion_id))
        except Exception:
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

    def execute(self, suggestion: Mapping[str, Any]) -> ExecutionOutcome:
        base_url = self.config.api_base_url
        if not base_url:
            return ExecutionOutcome(
                status="failed",
                message="api 模式未配置 base_url",
                detail={"business_write": False, "mode": self.config.mode},
            )
        suggestion_type = str(suggestion.get("suggestion_type") or "")
        endpoint = self.config.api_endpoint_config(suggestion_type)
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
        token = os.environ.get("WMS_API_TOKEN") or ""
        require_token = bool((self.config.raw.get("api") or {}).get("require_token", False))
        if require_token and not token:
            return ExecutionOutcome(
                status="failed",
                message="未配置 WMS API 令牌，已跳过真实写库，请联系管理员",
                detail={
                    "business_write": False,
                    "mode": self.config.mode,
                    "reason": "api.require_token=true 但 WMS_API_TOKEN 为空",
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
        }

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

        # 幂等拦截：真实写库前确认该建议没有已成功的执行留痕，防止超时 retry 重复写业务库。
        prior_write = self._already_written(suggestion)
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
                    "precheck": precheck_detail,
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
            },
        )


class SqlExecutor(BaseExecutor):
    ""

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

    def execute(self, suggestion: Mapping[str, Any]) -> ExecutionOutcome:
        sql_config = self.config.raw.get("sql") or {}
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
