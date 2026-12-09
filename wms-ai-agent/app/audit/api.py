"""人工审批 HTTP 端点：不属于 LLM function calling 工具。"""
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
    approver: str = Field(..., min_length=1, description="审批人，必填")
    note: str = Field(..., min_length=1, description="审批意见，必填")


class RejectRequest(BaseModel):
    approver: str = Field(..., min_length=1, description="审批人，必填")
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
    """显式保存建议草稿；此能力不注册为 function calling 工具。"""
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
            suggestion_id, payload.approver, payload.note
        )
    except Exception as exc:
        raise _http_error(exc) from exc


@router.post("/suggestions/{suggestion_id}/reject")
async def reject_suggestion(
    suggestion_id: int, payload: RejectRequest, request: Request
) -> dict[str, Any]:
    try:
        return await _service(request).reject(
            suggestion_id, payload.approver, payload.reason
        )
    except Exception as exc:
        raise _http_error(exc) from exc
