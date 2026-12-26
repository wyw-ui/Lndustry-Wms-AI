""
from __future__ import annotations

import asyncio
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping

import httpx
import pytest

from app.audit.config import AuditSchema, ExecutionConfig, load_audit_schema
from app.audit.executor import (
    ApiExecutor,
    AuditOnlyExecutor,
    ExecutionOutcome,
    SqlExecutor,
)
from app.audit.service import ApprovalService
from app.audit.state import AuditConflict, transition
from app.config import BASE_DIR

STATUSES = ("pending", "approved", "rejected", "executed", "failed")


class NoTraceStore:
    """api 模式执行测试必须提供可用审计存储，否则幂等护栏 fail-closed。"""

    def execution_traces(self, suggestion_id):
        return []


class FakeStore:
    def __init__(self) -> None:
        self.items: dict[int, dict[str, Any]] = {}
        self.logs: dict[int, list[dict[str, Any]]] = defaultdict(list)
        self.next_id = 1

    def _get(self, suggestion_id: int) -> dict[str, Any]:
        item = self.items.get(suggestion_id)
        if item is None:
            raise AuditConflict(f"建议不存在: {suggestion_id}")
        return item

    def create(
        self,
        suggestion_type: str,
        adapter: str,
        agent_mode: str,
        execution_mode: str,
        input_params: Mapping[str, Any],
        content: Mapping[str, Any],
    ) -> dict[str, Any]:
        item = {
            "id": self.next_id,
            "suggestion_type": suggestion_type,
            "adapter": adapter,
            "agent_mode": agent_mode,
            "execution_mode": execution_mode,
            "input_params": dict(input_params),
            "content": dict(content),
            "status": "pending",
            "approved_by": None,
        }
        self.items[self.next_id] = item
        self.logs[self.next_id].append({"action": "create", "actor": "ai"})
        self.next_id += 1
        return dict(item)

    def get(self, suggestion_id: int) -> dict[str, Any] | None:
        item = self.items.get(suggestion_id)
        return dict(item) if item else None

    def list(self, status: str | None, limit: int) -> list[dict[str, Any]]:
        items = [dict(item) for item in self.items.values()]
        if status:
            items = [item for item in items if item["status"] == status]
        return items[:limit]

    def approval_log(self, suggestion_id: int) -> list[dict[str, Any]]:
        return list(self.logs.get(suggestion_id, []))

    def approve(
        self, suggestion_id: int, approver: str, note: str,
        approver_verified: str | None = None,
    ) -> dict[str, Any]:
        item = self._get(suggestion_id)
        item["status"] = transition(item["status"], "approve")
        item["approved_by"] = approver
        item["approval_note"] = note
        self.logs[suggestion_id].append({
            "action": "approve", "actor": approver, "note": note,
            "approver_claimed": approver, "approver_verified": approver_verified,
            "approval_identity_status": "verified" if approver_verified else "unverified_claimed_only",
        })
        return dict(item)

    def reject(
        self, suggestion_id: int, approver: str, reason: str,
        approver_verified: str | None = None,
    ) -> dict[str, Any]:
        item = self._get(suggestion_id)
        item["status"] = transition(item["status"], "reject")
        item["approved_by"] = approver
        self.logs[suggestion_id].append({
            "action": "reject", "actor": approver,
            "approver_claimed": approver, "approver_verified": approver_verified,
            "approval_identity_status": "verified" if approver_verified else "unverified_claimed_only",
        })
        return dict(item)

    def mark_execution(
        self, suggestion_id: int, status: str, result: Mapping[str, Any]
    ) -> dict[str, Any]:
        item = self._get(suggestion_id)
        item["status"] = transition("approved", "execute" if status == "executed" else "fail")
        item["execution_result"] = dict(result)
        self.logs[suggestion_id].append({"action": "execute", "actor": "system:executor"})
        return dict(item)


class FakeExecutor:
    def __init__(self, outcome: ExecutionOutcome | None = None) -> None:
        self.outcome = outcome or ExecutionOutcome(
            status="executed", message="fake ok", detail={"business_write": False}
        )
        self.calls = 0

    def execute(self, suggestion: Mapping[str, Any]) -> ExecutionOutcome:
        self.calls += 1
        return self.outcome


def build_service(executor: FakeExecutor | None = None) -> tuple[ApprovalService, FakeStore]:
    store = FakeStore()
    service = ApprovalService(
        store=store,
        executor=executor or FakeExecutor(),
        execution_mode="audit_only",
        adapter="unit-test",
        agent_mode="native",
        statuses=STATUSES,
    )
    return service, store


def create_one(service: ApprovalService) -> int:
    item = asyncio.run(
        service.create("suggest_replenishment", {"sku_code": "X"}, {"rows": [{"qty": 1}]})
    )
    return int(item["id"])


def test_state_machine_allows_only_declared_transitions():
    assert transition("pending", "approve") == "approved"
    assert transition("pending", "reject") == "rejected"
    assert transition("approved", "execute") == "executed"
    assert transition("approved", "fail") == "failed"
    with pytest.raises(AuditConflict):
        transition("executed", "approve")
    with pytest.raises(AuditConflict):
        transition("rejected", "approve")


def test_approve_executes_once_and_leaves_audit_log():
    service, store = build_service()
    suggestion_id = create_one(service)
    assert asyncio.run(service.get(suggestion_id))["status"] == "pending"

    result = asyncio.run(service.approve(suggestion_id, "张审批", "同意试运行"))
    assert result["suggestion"]["status"] == "executed"
    assert result["suggestion"]["approved_by"] == "张审批"
    assert result["execution"]["status"] == "executed"
    actions = [row["action"] for row in store.approval_log(suggestion_id)]
    assert actions == ["create", "approve", "execute"]

    with pytest.raises(AuditConflict):
        asyncio.run(service.approve(suggestion_id, "李审批", "重复审批"))
    assert len(store.approval_log(suggestion_id)) == 3


def test_reject_path_is_terminal():
    service, store = build_service()
    suggestion_id = create_one(service)
    result = asyncio.run(service.reject(suggestion_id, "王审批", "数据不足"))
    assert result["suggestion"]["status"] == "rejected"
    with pytest.raises(AuditConflict):
        asyncio.run(service.approve(suggestion_id, "王审批", "改主意"))
    assert [row["action"] for row in store.approval_log(suggestion_id)] == ["create", "reject"]


def test_execution_failure_marks_failed_not_success():
    executor = FakeExecutor(
        ExecutionOutcome(status="failed", message="backend down", detail={"error": "000"})
    )
    service, store = build_service(executor)
    suggestion_id = create_one(service)
    result = asyncio.run(service.approve(suggestion_id, "赵审批", "允许重试后端"))
    assert result["suggestion"]["status"] == "failed"
    assert result["execution"]["message"] == "backend down"
    assert store.approval_log(suggestion_id)[-1]["action"] == "execute"


def test_audit_only_executor_never_writes_business_data():
    config = ExecutionConfig.from_yaml(BASE_DIR / "config" / "execution.yaml")
    assert config.mode == "audit_only"
    outcome = AuditOnlyExecutor(config).execute({"id": 1, "suggestion_type": "suggest_waves"}, override_token="test-approver-token")
    assert outcome.status == "executed"
    assert outcome.detail["business_write"] is False


def test_api_executor_reports_unreachable_backend(monkeypatch):
    config = ExecutionConfig.from_yaml(BASE_DIR / "config" / "execution.yaml", "api")

    def fail(*_args, **_kwargs):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr("app.audit.executor.httpx.request", fail)
    outcome = ApiExecutor(config, NoTraceStore()).execute(
        {"id": 9, "suggestion_type": "suggest_replenishment", "content": {}}, override_token="test-approver-token")
    assert outcome.status == "failed"
    assert "connection refused" in outcome.message
    assert outcome.detail["business_write"] is False


def test_sql_executor_refuses_unmapped_type():
    config = ExecutionConfig.from_yaml(BASE_DIR / "config" / "execution.yaml", "sql")
    outcome = SqlExecutor(config).execute(
        {"id": 9, "suggestion_type": "suggest_replenishment", "content": {}}, override_token="test-approver-token")
    assert outcome.status == "failed"
    assert "禁止写业务库" in outcome.message


def test_audit_schema_exposes_only_logical_names():
    schema = load_audit_schema()
    assert isinstance(schema, AuditSchema)
    assert schema.column("suggestion", "status")
    assert schema.column("approval_log", "actor")
    assert set(STATUSES).issubset(set(schema.statuses))
