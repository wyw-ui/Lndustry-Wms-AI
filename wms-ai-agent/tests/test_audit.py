""
from __future__ import annotations

import os

import httpx
import pymysql
import pytest

from app.audit.config import load_audit_schema, load_execution_config
from app.audit.executor import ApiExecutor, AuditOnlyExecutor, SqlExecutor
from app.audit.state import AuditConflict, transition
from app.audit.store import AuditStore
from app.config import BASE_DIR, load_dotenv


class NoTraceStore:
    """api 模式执行测试必须提供可用审计存储，否则幂等护栏 fail-closed。"""

    def execution_traces(self, suggestion_id):
        return []


@pytest.fixture
def audit_db():
    load_dotenv()
    schema = load_audit_schema()
    store = AuditStore(schema)
    store.initialize()
    created: list[int] = []
    yield store, schema, created
    connection = pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user=os.environ["DB_ROOT_USER"],
        password=os.environ["DB_ROOT_PASSWORD"],
        database=schema.database,
        charset="utf8mb4",
        autocommit=True,
    )
    try:
        with connection.cursor() as cursor:
            for suggestion_id in created:
                cursor.execute(
                    f"DELETE FROM `{schema.table('approval_log')}` "
                    f"WHERE `{schema.column('approval_log', 'suggestion_id')}` = %s",
                    (suggestion_id,))
                cursor.execute(
                    f"DELETE FROM `{schema.table('suggestion')}` "
                    f"WHERE `{schema.column('suggestion', 'id')}` = %s",
                    (suggestion_id,))
    finally:
        connection.close()


def make_suggestion(store: AuditStore, created: list[int]) -> dict:
    row = store.create(
        "unit_test_suggestion",
        "unit-test",
        "native",
        "audit_only",
        {"sku_code": "TEST"},
        {"ok": True, "rows": [{"qty": 1}]},
    )
    created.append(int(row["id"]))
    return row


def test_state_machine_legal_and_illegal_transitions():
    assert transition("pending", "approve") == "approved"
    assert transition("pending", "reject") == "rejected"
    assert transition("approved", "execute") == "executed"
    assert transition("approved", "fail") == "failed"
    for status, action in (
        ("executed", "approve"),
        ("rejected", "approve"),
        ("failed", "approve"),
        ("approved", "reject"),
    ):
        with pytest.raises(AuditConflict):
            transition(status, action)


def test_create_approve_execute_log_full_chain(audit_db):
    store, _schema, created = audit_db
    row = make_suggestion(store, created)
    suggestion_id = int(row["id"])
    assert row["status"] == "pending"

    approved = store.approve(suggestion_id, "tester", "同意")
    assert approved["status"] == "approved"
    assert approved["approved_by"] == "tester"

    config = load_execution_config()
    assert config.mode == "audit_only"
    executor = AuditOnlyExecutor(config)
    outcome = executor.execute(approved, override_token="test-approver-token")
    assert outcome.status == "executed"
    assert outcome.detail["business_write"] is False

    final = store.mark_execution(suggestion_id, outcome.status, outcome.as_dict())
    assert final["status"] == "executed"
    assert final["execution_result"]["status"] == "executed"
    actions = [item["action"] for item in store.approval_log(suggestion_id)]
    assert actions == ["create", "approve", "execute"]


def test_duplicate_approve_raises_conflict(audit_db):
    store, _schema, created = audit_db
    suggestion_id = int(make_suggestion(store, created)["id"])
    store.approve(suggestion_id, "tester", "first")
    with pytest.raises(AuditConflict):
        store.approve(suggestion_id, "tester2", "duplicate")


def test_reject_then_approve_raises_conflict(audit_db):
    store, _schema, created = audit_db
    suggestion_id = int(make_suggestion(store, created)["id"])
    rejected = store.reject(suggestion_id, "tester", "数据不足")
    assert rejected["status"] == "rejected"
    with pytest.raises(AuditConflict):
        store.approve(suggestion_id, "tester", "retry")


def test_mark_execution_requires_approved(audit_db):
    store, _schema, created = audit_db
    suggestion_id = int(make_suggestion(store, created)["id"])
    with pytest.raises(AuditConflict):
        store.mark_execution(
            suggestion_id, "executed", {"status": "executed", "business_write": False}
        )


def test_audit_only_executor_returns_executed_without_business_write():
    outcome = AuditOnlyExecutor(load_execution_config()).execute(
        {"id": 1, "suggestion_type": "suggest_waves"}, override_token="test-approver-token")
    assert outcome.status == "executed"
    assert outcome.detail["business_write"] is False


def test_api_executor_reports_failure_when_unreachable(monkeypatch):
    config = load_execution_config("api")

    def fail(*_args, **_kwargs):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr("app.audit.executor.httpx.request", fail)
    outcome = ApiExecutor(config, NoTraceStore()).execute(
        {"id": 2, "suggestion_type": "suggest_replenishment", "content": {}}, override_token="test-approver-token")
    assert outcome.status == "failed"
    assert "connection refused" in outcome.message
    assert outcome.detail["business_write"] is False


def test_sql_executor_refuses_unmapped_type():
    config = load_execution_config("sql")
    outcome = SqlExecutor(config).execute(
        {"id": 3, "suggestion_type": "unit_test_suggestion", "content": {}}, override_token="test-approver-token")
    assert outcome.status == "failed"
    assert "禁止写业务库" in outcome.message
