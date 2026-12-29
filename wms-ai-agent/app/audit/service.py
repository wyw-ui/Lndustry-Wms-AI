from __future__ import annotations

import asyncio
from typing import Any, Mapping

from .executor import BaseExecutor, ExecutionOutcome
from .state import assert_known_status
from .store import AuditStore


class ApprovalService:
    def __init__(
        self,
        store: AuditStore,
        executor: BaseExecutor,
        execution_mode: str,
        adapter: str,
        agent_mode: str,
        statuses: tuple[str, ...],
    ) -> None:
        self.store = store
        self.executor = executor
        self.execution_mode = execution_mode
        self.adapter = adapter
        self.agent_mode = agent_mode
        self.statuses = statuses

    async def create(
        self,
        suggestion_type: str,
        input_params: Mapping[str, Any],
        content: Mapping[str, Any],
        adapter: str | None = None,
        agent_mode: str | None = None,
    ) -> dict[str, Any]:
        return await asyncio.to_thread(
            self.store.create,
            suggestion_type,
            adapter or self.adapter,
            agent_mode or self.agent_mode,
            self.execution_mode,
            input_params,
            content,
        )

    async def list(self, status: str | None, limit: int) -> list[dict[str, Any]]:
        if status:
            assert_known_status(status, self.statuses)
        return await asyncio.to_thread(self.store.list, status, limit)

    async def get(self, suggestion_id: int) -> dict[str, Any] | None:
        return await asyncio.to_thread(self.store.get, suggestion_id)

    async def log(self, suggestion_id: int) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self.store.approval_log, suggestion_id)

    async def approve(
        self, suggestion_id: int, approver: str, note: str,
        approver_verified: str | None = None,
        *,
        session_fingerprint: dict[str, Any] | None = None,
        duplicate_dispatch_risk: bool = False,
        risk_acknowledgement: str | None = None,
    ) -> dict[str, Any]:
        extra: dict[str, Any] = {}
        if session_fingerprint:
            extra["session_fingerprint"] = session_fingerprint
        if duplicate_dispatch_risk:
            extra["duplicate_dispatch_risk"] = True
            extra["risk_acknowledgement"] = risk_acknowledgement
        approved = await asyncio.to_thread(
            self.store.approve, suggestion_id, approver, note, approver_verified, **extra
        )
        outcome: ExecutionOutcome = await asyncio.to_thread(
            self.executor.execute, approved
        )
        final = await asyncio.to_thread(
            self.store.mark_execution,
            suggestion_id,
            outcome.status,
            outcome.as_dict(),
        )
        return {"suggestion": final, "execution": outcome.as_dict()}

    async def reject(
        self, suggestion_id: int, approver: str, reason: str,
        approver_verified: str | None = None,
        *,
        session_fingerprint: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        extra = {"session_fingerprint": session_fingerprint} if session_fingerprint else {}
        rejected = await asyncio.to_thread(
            self.store.reject, suggestion_id, approver, reason, approver_verified, **extra
        )
        return {"suggestion": rejected, "execution": None}
