from __future__ import annotations

import hashlib
import json
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .service import ApprovalService
from .state import AuditConflict, AuditNotFound

router = APIRouter()
_ROOT = Path(__file__).resolve().parents[2]
_EXECUTION_CONFIG = _ROOT / "config" / "execution.yaml"
# 3.1 逐次知情短语：签字是范围性知情，不是逐次知情；G-2 未就绪时高风险写须逐次确认。
DUPLICATE_DISPATCH_RISK_PHRASE = "我已知晓本次下发可能重复"
HIGH_RISK_WRITE_REFS = frozenset({"wmsWave.addWave", "wmsWave.issue", "wmsRack3D.createTask"})


def high_risk_write_types(config_path: Path | None = None) -> set[str]:
    """从 execution.yaml 动态提取未登记后端唯一键的高风险写建议类型。"""
    try:
        cfg = yaml.safe_load((config_path or _EXECUTION_CONFIG).read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return set()
    api_cfg = cfg.get("api") or {}
    if bool(api_cfg.get("execution_requires_backend_idempotency")):
        return set()
    endpoints = api_cfg.get("endpoints") or {}
    return {
        str(name)
        for name, spec in endpoints.items()
        if isinstance(spec, dict) and str(spec.get("contract_ref") or "") in HIGH_RISK_WRITE_REFS
    }


def requires_per_approval_risk_ack(suggestion: dict[str, Any]) -> bool:
    """判断本次审批是否处于「后端唯一键未就绪 + 高风险写端点」范围。"""
    stype = str(suggestion.get("suggestion_type") or "")
    content = suggestion.get("content")
    content_text = json.dumps(content, ensure_ascii=False) if content is not None else ""
    if stype in high_risk_write_types() or any(ref in content_text for ref in HIGH_RISK_WRITE_REFS):
        return True
    return False


def session_fingerprint(request: Request, suggestion_id: int) -> dict[str, Any]:
    """3.2 零后端依赖弱审计增强：确认请求的会话上下文指纹（不验证身份，仅供争议交叉比对）。"""
    headers = request.headers
    raw_ip = request.client.host if request.client else ""
    return {
        "request_id": str(headers.get("x-request-id") or "").strip() or None,
        "client_ip": str(raw_ip or "").strip() or None,
        "user_agent": str(headers.get("user-agent") or "").strip()[:256] or None,
        "confirmed_at": datetime.now(timezone.utc).isoformat(),
        "suggestion_id": suggestion_id,
    }


# 共享会话上下文指纹（与 approval_log.detail_json.session_fingerprint 同口径），
# 由 HTTP 中间件注入，供工具超时等共享审计流场景做归因披露。
session_context_var: ContextVar[dict[str, Any] | None] = ContextVar(
    "wms_session_context", default=None
)


def fingerprint_hash(fingerprint: dict[str, Any]) -> str:
    payload = json.dumps(fingerprint, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class CreateSuggestionRequest(BaseModel):
    suggestion_type: str = Field(..., min_length=1, description="建议类型/来源工具名")
    content: dict[str, Any] = Field(..., description="AI 建议内容 JSON，只读草稿")
    input_params: dict[str, Any] = Field(default_factory=dict, description="生成建议时的输入参数")
    adapter: str | None = Field(default=None, description="来源适配器名")
    agent_mode: str | None = Field(default=None, description="来源 agent 模式")


class ApproveRequest(BaseModel):
    # P0-4：approver 为操作人自述（仅作现场知情记录，不是身份认证结果）；
    # approver_verified 预留独立审批凭证/认证主体，合规审计场景须由 WMS 侧校验后传入。
    approver: str = Field(..., min_length=1, description="操作人自述姓名，仅作知情记录，非认证审批人")
    approver_verified: str | None = Field(
        default=None, description="独立认证审批人（二次 token/OTP/WMS 用户会话解析），当前单账号口径可为空"
    )
    note: str = Field(..., min_length=1, description="审批意见，必填")
    risk_acknowledgement: str | None = Field(
        default=None, description="高风险写逐次知情短语；execution_requires_backend_idempotency=false 时必填"
    )


class RejectRequest(BaseModel):
    approver: str = Field(..., min_length=1, description="操作人自述姓名，仅作知情记录，非认证审批人")
    approver_verified: str | None = Field(
        default=None, description="独立认证审批人，当前单账号口径可为空"
    )
    reason: str = Field(..., min_length=1, description="拒绝原因，必填")


def _service(request: Request) -> ApprovalService:
    return request.app.state.approval_service


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, AuditNotFound):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, AuditConflict):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail=str(exc))


@router.post("/suggestions", status_code=201)
async def create_suggestion(
    payload: CreateSuggestionRequest, request: Request
) -> dict[str, Any]:
    try:
        suggestion = await _service(request).create(
            payload.suggestion_type,
            payload.input_params,
            payload.content,
            payload.adapter,
            payload.agent_mode,
        )
    except Exception as exc:
        raise _http_error(exc) from exc
    return {"suggestion": suggestion}


@router.get("/suggestions")
async def list_suggestions(
    request: Request, status: str | None = None, limit: int = 50
) -> dict[str, Any]:
    try:
        items = await _service(request).list(status, limit)
    except Exception as exc:
        raise _http_error(exc) from exc
    return {"items": items, "count": len(items)}


@router.get("/suggestions/{suggestion_id}")
async def get_suggestion(suggestion_id: int, request: Request) -> dict[str, Any]:
    try:
        suggestion = await _service(request).get(suggestion_id)
    except Exception as exc:
        raise _http_error(exc) from exc
    if suggestion is None:
        raise HTTPException(status_code=404, detail=f"建议不存在: {suggestion_id}")
    return {"suggestion": suggestion}


@router.get("/suggestions/{suggestion_id}/log")
async def get_approval_log(suggestion_id: int, request: Request) -> dict[str, Any]:
    try:
        items = await _service(request).log(suggestion_id)
    except Exception as exc:
        raise _http_error(exc) from exc
    return {"suggestion_id": suggestion_id, "items": items, "count": len(items)}


@router.post("/suggestions/{suggestion_id}/approve")
async def approve_suggestion(
    suggestion_id: int, payload: ApproveRequest, request: Request
) -> dict[str, Any]:
    try:
        service = _service(request)
        fingerprint = session_fingerprint(request, suggestion_id)
        suggestion = service.store.get(suggestion_id) or {}
        risk_required = requires_per_approval_risk_ack(suggestion)
        if risk_required and str(payload.risk_acknowledgement or "").strip() != DUPLICATE_DISPATCH_RISK_PHRASE:
            raise HTTPException(
                status_code=400,
                detail=(
                    "后端唯一键未就绪（api.execution_requires_backend_idempotency=false），"
                    "本次涉及 addWave/issue/createTask 重复下发风险，须逐次确认："
                    f"risk_acknowledgement 必须填写「{DUPLICATE_DISPATCH_RISK_PHRASE}」"
                ),
            )
        result = await service.approve(
            suggestion_id,
            payload.approver,
            payload.note,
            payload.approver_verified,
            session_fingerprint=fingerprint,
            duplicate_dispatch_risk=risk_required,
            risk_acknowledgement=payload.risk_acknowledgement if risk_required else None,
        )
        if risk_required:
            result["duplicate_dispatch_risk"] = True
            result["risk_acknowledgement"] = payload.risk_acknowledgement
        return result
    except HTTPException:
        raise
    except Exception as exc:
        raise _http_error(exc) from exc


@router.post("/suggestions/{suggestion_id}/reject")
async def reject_suggestion(
    suggestion_id: int, payload: RejectRequest, request: Request
) -> dict[str, Any]:
    try:
        return await _service(request).reject(
            suggestion_id,
            payload.approver,
            payload.reason,
            payload.approver_verified,
            session_fingerprint=session_fingerprint(request, suggestion_id),
        )
    except Exception as exc:
        raise _http_error(exc) from exc
