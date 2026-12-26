from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .service import ApprovalService
from .state import AuditConflict, AuditNotFound

router = APIRouter()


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
        return await _service(request).approve(
            suggestion_id, payload.approver, payload.note, payload.approver_verified
        )
    except Exception as exc:
        raise _http_error(exc) from exc


@router.post("/suggestions/{suggestion_id}/reject")
async def reject_suggestion(
    suggestion_id: int, payload: RejectRequest, request: Request
) -> dict[str, Any]:
    try:
        return await _service(request).reject(
            suggestion_id, payload.approver, payload.reason, payload.approver_verified
        )
    except Exception as exc:
        raise _http_error(exc) from exc
