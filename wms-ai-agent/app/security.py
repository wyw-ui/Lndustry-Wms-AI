"""AI 服务统一鉴权与权限分级。

设计原则：
1. 默认 off 只服务本地/测试；api 真实执行模式强制要求 static 或 backend，否则拒绝启动。
2. 端点权限分级从 config/api-contract.json 的 risk 字段推导，避免代码与契约两套口径。
3. 仓库范围从令牌声明注入 query_scope_var，用户级行级隔离由 sql_adapter 兜底。
4. 现场只有一个账号、一个权限主体：不存在"不同用户不同权限"的前提。
   因此 api 写库使用配置的服务账号令牌（WMS_API_TOKEN），审批人填名字仅作
   操作留痕、历史可查，不做用户级权限校验。此口径须在交付文档中向客户明示。
5. 令牌 scope 是运行时强制执行的服务账号能力边界（不是用户级 RBAC）：
   - 角色分级：bearer 角色不足直接 403（读 token 调写端点 403）；
   - 仓库白名单：header `X-Warehouse-Code` / query 显式越权直接 403；
     JSON body 中的仓库范围经 merge_query_scope 取交集并在 SQL 层强制过滤；
   - token_id / request_id / client_ip / roles / warehouses 注入审计上下文，
     并入执行结果留痕；多账号现场须重新启用用户级权限校验。

令牌模式：
- static：AI_API_TOKENS='{"token":{"roles":["read","write","approve","admin"],"warehouses":["WH1"],"user":"u1"}}'
- backend：把 X-WMS-Token 交给 Admin.NET 的鉴权端点校验，声明从响应 result 中读取。
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Mapping

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from .audit.config import load_api_contract
from .adapters.sql_adapter import query_scope_var

logger = logging.getLogger(__name__)

ROLE_LEVEL = {"read": 1, "write": 2, "approve": 3, "admin": 4}
RISK_ROLE = {
    "read": "read",
    "write-preview": "write",
    "write": "write",
    "approve": "approve",
    "admin": "admin",
}
# 契约未显式声明 risk 时按 HTTP 方法兜底；写操作一律不低于 write。
METHOD_ROLE = {"GET": "read", "HEAD": "read", "OPTIONS": "read"}
PUBLIC_PATHS = frozenset({"/health", "/docs", "/redoc", "/openapi.json"})


@dataclass(frozen=True)
class Principal:
    user: str
    roles: frozenset[str]
    warehouses: tuple[str, ...] = ()
    source: str = "static"
    token_id: str = ""  # 审计用的令牌标识，不是用户身份凭据

    @property
    def level(self) -> int:
        return max((ROLE_LEVEL.get(role, 0) for role in self.roles), default=0)

    def has(self, role: str) -> bool:
        return role in self.roles or self.level > ROLE_LEVEL.get(role, 99)

    def allows_warehouse(self, code: str) -> bool:
        # 第 49 轮 fail-closed：空白名单不再代表全仓，必须显式授权仓码
        return bool(self.warehouses) and str(code).strip() in self.warehouses


def auth_mode() -> str:
    return os.environ.get("AI_AUTH_MODE", "off").strip().lower()


def require_auth_for_api_mode(execution_mode: str) -> None:
    """api 真实写库必须开启鉴权；这是上线硬门槛，不能被降级分支吞掉。"""
    if execution_mode != "api":
        return
    mode = auth_mode()
    if mode not in {"static", "backend"}:
        raise RuntimeError(
            "启动校验失败：EXECUTION_MODE=api 要求 AI_AUTH_MODE 为 static 或 backend，"
            "当前为 %r。请先配置鉴权后再开放真实执行模式。" % mode
        )
    if mode == "static" and not _static_tokens():
        raise RuntimeError("启动校验失败：AI_AUTH_MODE=static 但 AI_API_TOKENS 为空")
    # 第 49 轮 fail-closed：空仓库白名单不再等价「服务级全仓」，
    # 任一令牌未声明 warehouses 即拒绝 api 模式启动，现场忘配不会放开全仓写权限。
    if mode == "static":
        missing = [name for name, spec in _static_tokens().items()
                   if not isinstance(spec, Mapping) or not _warehouses_from(spec.get("warehouses"))]
        if missing:
            raise RuntimeError(
                "启动校验失败：AI_API_TOKENS 中令牌未声明非空 warehouses："
                f"{sorted(missing)}；空=全仓已禁止（fail-closed）。"
                "迁移指引：从旧版「空=全仓」升级时，须为每个令牌显式填写授权仓码数组"
                "（如 \"warehouses\":[\"WH01\",\"WH02\"]），不存在 allow_all_warehouses 放行开关；"
                "批量配置 SOP：先运行 python scripts/migrate_warehouse_allowlist.py --check 导出"
                "现有令牌仓码清单与缺项，再用 --emit-template 生成带仓码的 AI_API_TOKENS 模板，"
                "按令牌最小授权范围人工裁剪后回填环境变量；仓码来源为现有令牌 warehouses 并集或"
                " --adapter 读取的 WMS 仓库主数据；"
                "如暂未确定仓码，请保持 EXECUTION_MODE=audit_only 并先完成仓库主数据核对。"
            )
    if mode == "backend" and not os.environ.get("AI_AUTH_BACKEND_URL", "").strip():
        raise RuntimeError("启动校验失败：AI_AUTH_MODE=backend 但 AI_AUTH_BACKEND_URL 为空")


_STATIC_TOKENS_CACHE: dict[str, Any] = {"raw": None, "data": {}}


def _static_tokens() -> dict[str, Any]:
    raw = os.environ.get("AI_API_TOKENS", "").strip()
    if not raw:
        return {}
    # 令牌 JSON 每个请求都重解析会放大延迟；按原始串缓存，环境变量变化时自动失效。
    if _STATIC_TOKENS_CACHE["raw"] == raw:
        return _STATIC_TOKENS_CACHE["data"]
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"AI_API_TOKENS 不是合法 JSON: {exc}") from exc
    parsed = data if isinstance(data, dict) else {}
    _STATIC_TOKENS_CACHE["raw"] = raw
    _STATIC_TOKENS_CACHE["data"] = parsed
    return parsed


def _roles_from(raw: Any) -> frozenset[str]:
    if isinstance(raw, str):
        return frozenset(part.strip().lower() for part in raw.split(",") if part.strip())
    if isinstance(raw, (list, tuple, set)):
        return frozenset(str(part).strip().lower() for part in raw if str(part).strip())
    return frozenset()


def _warehouses_from(raw: Any) -> tuple[str, ...]:
    if isinstance(raw, str):
        return tuple(part.strip() for part in raw.split(",") if part.strip())
    if isinstance(raw, (list, tuple, set)):
        return tuple(str(part).strip() for part in raw if str(part).strip())
    return ()


def _resolve_static(token: str) -> Principal | None:
    spec = _static_tokens().get(token)
    if not isinstance(spec, Mapping):
        return None
    return Principal(
        user=str(spec.get("user") or "api-user"),
        roles=_roles_from(spec.get("roles")),
        warehouses=_warehouses_from(spec.get("warehouses")),
        source="static",
        token_id=str(spec.get("id") or spec.get("token_id") or f"static:{spec.get('user') or 'api-user'}"),
    )


_BACKEND_PRINCIPAL_CACHE: dict[tuple[str, str, str], tuple[float, "Principal | None"]] = {}
_BACKEND_CACHE_TTL_S = 60.0
_BACKEND_NEGATIVE_TTL_S = 5.0


def _resolve_backend(token: str) -> Principal | None:
    base = os.environ.get("AI_AUTH_BACKEND_URL", "").strip().rstrip("/")
    path = os.environ.get("AI_AUTH_BACKEND_PATH", "/api/user/getInfo").strip()
    if not base:
        return None
    key = (base, path, token)
    now = time.monotonic()
    cached = _BACKEND_PRINCIPAL_CACHE.get(key)
    if cached is not None and cached[0] > now:
        return cached[1]
    if len(_BACKEND_PRINCIPAL_CACHE) > 1024:
        _BACKEND_PRINCIPAL_CACHE.clear()
    try:
        response = httpx.get(
            f"{base}{path}",
            headers={"Authorization": f"Bearer {token}"},
            timeout=float(os.environ.get("AI_AUTH_TIMEOUT", "5")),
            trust_env=False,
        )
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:  # noqa: BLE001
        logger.warning("后端鉴权调用失败: %s", exc)
        _BACKEND_PRINCIPAL_CACHE[key] = (now + _BACKEND_NEGATIVE_TTL_S, None)
        return None
    result = payload.get("result") if isinstance(payload, Mapping) else None
    if not isinstance(result, Mapping) or str(payload.get("code")) != "200":
        _BACKEND_PRINCIPAL_CACHE[key] = (now + _BACKEND_NEGATIVE_TTL_S, None)
        return None
    principal = Principal(
        user=str(result.get("userName") or result.get("userId") or "backend-user"),
        roles=_roles_from(result.get("roles") or result.get("roleCodes") or "read"),
        warehouses=_warehouses_from(result.get("warehouseCodes")),
        source="backend",
    )
    _BACKEND_PRINCIPAL_CACHE[key] = (now + _BACKEND_CACHE_TTL_S, principal)
    return principal


def resolve_principal(token: str, mode: str | None = None) -> Principal | None:
    if not token:
        return None
    mode = (mode or auth_mode()).strip().lower()
    if mode == "static":
        return _resolve_static(token)
    if mode == "backend":
        return _resolve_backend(token)
    return None


def _path_matches(template: str, actual: str) -> bool:
    """契约路径支持 {param} 模板；必须按段匹配，不能让审批端点降级为 write。"""
    t_segments = str(template).strip("/").split("/")
    a_segments = str(actual).strip("/").split("/")
    if len(t_segments) != len(a_segments):
        return False
    return all(
        (t.startswith("{") and t.endswith("}")) or t == a
        for t, a in zip(t_segments, a_segments)
    )


def required_role(method: str, path: str) -> str:
    """从接口契约推导端点所需最低角色，未收录路径按写操作从严。"""
    contract = load_api_contract()
    endpoints = ((contract.get("services") or {}).get("ai") or {}).get("endpoints") or {}
    best: str | None = None
    for spec in endpoints.values():
        if not isinstance(spec, Mapping):
            continue
        if not _path_matches(str(spec.get("path") or ""), path):
            continue
        method_match = str(spec.get("method") or "POST").upper()
        if method_match != str(method).upper():
            continue
        role = RISK_ROLE.get(str(spec.get("risk") or "read").lower(), "write")
        # 同一路径可能有多条契约（如 GET/POST 分开登记），取最高要求。
        if best is None or ROLE_LEVEL.get(role, 0) > ROLE_LEVEL.get(best, 0):
            best = role
    if best is not None:
        return best
    # 未登记路径：非 GET 一律按 write，避免新增端点默认裸奔。
    return METHOD_ROLE.get(str(method).upper(), "write")


def _token_from_request(request: Request) -> str:
    raw = request.headers.get("X-WMS-Token", "").strip()
    if raw:
        return raw
    auth = request.headers.get("Authorization", "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


WAREHOUSE_QUERY_KEYS = frozenset({"warehouse_code", "warehouseCode", "warehouse_codes", "warehouseCodes", "warehouseId"})


def _requested_warehouses(request: Request) -> list[str]:
    """显式声明在 header 或查询串中的仓库范围；JSON body 由 merge_query_scope 取交集过滤。"""
    found: list[str] = []
    header_code = request.headers.get("X-Warehouse-Code", "").strip()
    if header_code:
        found.append(header_code)
    for header_name in ("X-WMS-Warehouse-Codes", "X-Warehouse-Codes"):
        for part in request.headers.get(header_name, "").split(","):
            code = part.strip()
            if code:
                found.append(code)
    for key, values in request.query_params.multi_items():
        if key in WAREHOUSE_QUERY_KEYS:
            for part in str(values).split(","):
                code = part.strip()
                if code:
                    found.append(code)
    return found


async def auth_middleware(request: Request, call_next: Any) -> Any:
    mode = auth_mode()
    path = request.url.path
    if mode == "off" or path in PUBLIC_PATHS:
        return await call_next(request)
    token = _token_from_request(request)
    if mode == "backend":
        # 后端鉴权是同步 HTTP 调用，放到线程池里避免阻塞事件循环。
        principal = await asyncio.to_thread(resolve_principal, token, mode)
    else:
        principal = resolve_principal(token, mode)
    # 中间件内不能抛 HTTPException：BaseHTTPMiddleware 不会经过 FastAPI 异常处理器，
    # 会变成 500/未处理异常。必须直接返回 JSONResponse 才是真正的 401/403。
    if principal is None:
        return JSONResponse(status_code=401, content={"detail": "缺少或无效的 AI 访问令牌"})
    role = required_role(request.method, path)
    if not principal.has(role):
        return JSONResponse(
            status_code=403,
            content={"detail": f"权限不足：{path} 需要 {role} 角色，当前令牌不具备"},
        )
    # 第 49 轮 fail-closed：令牌未声明任何仓库白名单时直接 403，
    # 不再默认「服务级全仓」（现场忘配 whitelist 即全仓可写是 fail-open）。
    if not principal.warehouses:
        return JSONResponse(
            status_code=403,
            content={"detail": "仓库越权：令牌未声明 warehouses 白名单（空=全仓已禁止，fail-closed），请补全授权仓码"},
        )
    # 运行时仓库白名单强制校验：header/query 显式越权直接 403；
    # JSON body 中的仓库范围由 merge_query_scope + sql_adapter.query_scope_var 取交集过滤。
    denied = [code for code in _requested_warehouses(request) if not principal.allows_warehouse(code)]
    if denied:
        return JSONResponse(
            status_code=403,
            content={"detail": f"仓库越权：令牌 whitelist={list(principal.warehouses)}，拒绝 {denied}"},
        )
    request.state.principal = principal
    # 审计上下文：令牌 id / 请求 id / 源 IP / 角色与仓库范围，供审计留痕与交叉核对。
    # 注意 token_id 是服务账号能力边界标识，不是自然人身份凭据（单账号口径不变）。
    request_id = uuid.uuid4().hex[:16]
    data_scope = {
        "warehouse_codes": list(principal.warehouses),
        "user_id": principal.user,
        "roles": sorted(principal.roles),
    }
    request.state.audit_context = {
        "token_id": principal.token_id,
        "request_id": request_id,
        "client_ip": request.client.host if request.client else "",
        "roles": sorted(principal.roles),
        "warehouses": list(principal.warehouses),
        "scope": dict(data_scope),
    }
    # 数据范围注入：无仓库声明时保持服务级全仓（与既有行为一致）；
    # 有声明时由 sql_adapter 在 SQL 层强制过滤，禁止跨仓越权。
    if principal.warehouses:
        current = dict(query_scope_var.get() or {})
        current.setdefault("warehouse_codes", list(principal.warehouses))
        current.setdefault("user_id", principal.user)
        current.setdefault("roles", sorted(principal.roles))
        query_scope_var.set(current)
        request.state.audit_context["scope"] = dict(current)
    response = await call_next(request)
    response.headers.setdefault("X-Request-Id", request_id)
    return response


def merge_query_scope(request_scoped: dict[str, Any], http_request: Request) -> dict[str, Any]:
    """合并请求体范围与令牌声明范围，取交集；防止请求体自行扩大权限。"""
    principal: Principal | None = getattr(getattr(http_request, "state", None), "principal", None)
    merged = dict(request_scoped or {})
    if principal is not None and principal.warehouses:
        allowed = set(principal.warehouses)
        requested = [str(code).strip() for code in (merged.get("warehouse_codes") or []) if str(code).strip()]
        if requested:
            intersection = [code for code in requested if code in allowed]
            if not intersection:
                # 交集为空不能落成空列表（空列表在 SQL 层会被当成"未限定"导致越权全仓）。
                raise HTTPException(
                    status_code=403,
                    detail=f"仓库越权：请求范围 {requested} 与令牌白名单 {list(principal.warehouses)} 无交集",
                )
            merged["warehouse_codes"] = intersection
        else:
            merged["warehouse_codes"] = list(principal.warehouses)
        # 身份只能来自令牌，不能由请求体或 prompt 自述覆盖（防审计身份伪造）。
        merged["user_id"] = principal.user
        merged["roles"] = sorted(principal.roles)
    else:
        # 第 49 轮 fail-closed：鉴权开启时令牌缺白名单已在 auth_middleware 403；
        # 此处再兜底一次，避免绕过中间件直接调用 merge_query_scope 放大权限。
        if principal is not None:
            raise HTTPException(
                status_code=403,
                detail="仓库越权：令牌未声明 warehouses 白名单（空=全仓已禁止，fail-closed）",
            )
        # 鉴权关闭（auth_mode=off）：仅按请求体显式范围过滤，未传范围保留服务级口径。
        requested = [str(code).strip() for code in (merged.get("warehouse_codes") or []) if str(code).strip()]
        if requested:
            merged["warehouse_codes"] = requested
        else:
            merged.pop("warehouse_codes", None)
    return merged


# 审批只做操作留痕（谁审批的、什么时间、对哪条建议），不做用户级权限校验。
# 现场只有一个账号、一个权限主体；业务权限由 WMS 后端服务账号统一持有。
# 该口径是经客户确认的业务规则变更，已在《WMS-AI全能力总览.md》与《现场验收checklist.md》明示。


@dataclass
class EndpointAcl:
    path: str
    method: str
    role: str
    record_only: bool = False  # 写端点仅做审批人留痕，无审批流程


def acl_snapshot() -> list[EndpointAcl]:
    """供运维核对的端点权限清单。"""
    contract = load_api_contract()
    endpoints = ((contract.get("services") or {}).get("ai") or {}).get("endpoints") or {}
    rows: list[EndpointAcl] = []
    for spec in endpoints.values():
        if not isinstance(spec, Mapping):
            continue
        path = str(spec.get("path") or "")
        method = str(spec.get("method") or "POST").upper()
        rows.append(
            EndpointAcl(
                path=path,
                method=method,
                role=required_role(method, path),
                record_only=bool(re.search(r"/approve$|/rollback$", path)),
            )
        )
    return sorted(rows, key=lambda row: (row.path, row.method))
