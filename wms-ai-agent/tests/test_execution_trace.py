"""AI 建议 -> 真实执行结果留痕：端点契约、幂等、不推进状态。

全程使用内存 FakeConnection 替代 pymysql.connect，不连真实审计库/业务库。
"""
from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest

from app.audit.config import load_audit_schema
from app.audit.state import AuditConflict, AuditNotFound
from app.audit.store import AuditStore
from app.main import app


class _FakeDb:
    def __init__(self) -> None:
        self.suggestions: dict[int, dict[str, Any]] = {
            1: {
                "id": 1,
                "suggestion_type": "suggest_waves",
                "status": "approved",
                "execution_result_json": json.dumps(
                    {"status": "executed", "detail": {"business_write": False}}
                ),
                "updated_at": "2026-12-08 00:00:00",
            },
            2: {
                "id": 2,
                "suggestion_type": "suggest_waves",
                "status": "pending",
                "execution_result_json": None,
                "updated_at": "2026-12-08 00:00:00",
            },
            3: {
                "id": 3,
                "suggestion_type": "suggest_waves",
                "status": "executed",
                "execution_result_json": None,
                "updated_at": "2026-12-08 00:00:00",
            },
        }
        self.logs: list[dict[str, Any]] = []
        self.next_log_id = 1


class _FakeCursor:
    def __init__(self, db: _FakeDb) -> None:
        self.db = db
        self.rows: list[dict[str, Any]] = []
        self.lastrowid = 0

    def __enter__(self) -> "_FakeCursor":
        return self

    def __exit__(self, *_args: Any) -> bool:
        return False

    def execute(self, sql: str, params: Any = None) -> "_FakeCursor":
        statement = " ".join(sql.split())
        values = tuple(params or ())
        if statement.startswith("SELECT") and "FOR UPDATE" in statement:
            row = self.db.suggestions.get(int(values[0]))
            self.rows = [dict(row)] if row else []
        elif statement.startswith("INSERT INTO `ai_approval_log`"):
            log = {
                "id": self.db.next_log_id,
                "suggestion_id": values[0],
                "action": values[1],
                "actor": values[2],
                "detail_json": values[3],
                "created_at": values[4],
            }
            self.db.next_log_id += 1
            self.db.logs.append(log)
            self.lastrowid = log["id"]
            self.rows = []
        elif statement.startswith("UPDATE `ai_suggestion`"):
            row = self.db.suggestions.get(int(values[-1]))
            if row is not None and "execution_result_json" in statement:
                row["execution_result_json"] = values[0]
                row["updated_at"] = values[1]
            self.rows = []
        elif statement.startswith("SELECT") and "`ai_approval_log`" in statement:
            self.rows = [
                dict(log)
                for log in self.db.logs
                if log["suggestion_id"] == values[0] and log["action"] == values[1]
            ]
        elif statement.startswith("SELECT") and "`ai_suggestion`" in statement:
            row = self.db.suggestions.get(int(values[0]))
            self.rows = [dict(row)] if row else []
        else:
            raise AssertionError(f"未预期的 SQL: {statement}")
        return self

    def fetchone(self) -> dict[str, Any] | None:
        return self.rows[0] if self.rows else None

    def fetchall(self) -> list[dict[str, Any]]:
        return list(self.rows)


class _FakeConnection:
    def __init__(self, db: _FakeDb) -> None:
        self.db = db

    def cursor(self) -> _FakeCursor:
        return _FakeCursor(self.db)

    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None

    def close(self) -> None:
        return None


@pytest.fixture
def audit_env(monkeypatch: pytest.MonkeyPatch) -> tuple[AuditStore, _FakeDb]:
    for name, value in {
        "DB_HOST": "mock.local",
        "DB_PORT": "3306",
        "DB_ROOT_USER": "mock",
        "DB_ROOT_PASSWORD": "mock",
    }.items():
        monkeypatch.setenv(name, value)
    db = _FakeDb()
    monkeypatch.setattr(
        "app.audit.store.pymysql.connect", lambda **_kwargs: _FakeConnection(db)
    )
    return AuditStore(load_audit_schema()), db


def _detail(log: dict[str, Any]) -> dict[str, Any]:
    return json.loads(log["detail_json"])


def test_record_execution_trace_writes_log_and_appends_result(audit_env):
    store, db = audit_env
    response = store.record_execution_trace(
        1, "张确认", "wave_created", 9001, "W20261208-001", {"wave_type": "OUT"}
    )
    assert response["recorded"] is True
    assert response["suggestion"]["status"] == "approved"
    assert [log["action"] for log in db.logs] == ["execution_trace"]
    assert _detail(db.logs[0])["external_no"] == "W20261208-001"
    assert _detail(db.logs[0])["actor"] == "张确认"
    result = response["suggestion"]["execution_result"]
    assert result["status"] == "executed"  # 旧执行结果保留
    assert result["detail"]["business_write"] is False
    assert result["execution_traces"][0]["external_id"] == "9001"
    assert result["execution_traces"][0]["log_id"] == db.logs[0]["id"]


def test_record_execution_trace_is_idempotent(audit_env):
    store, db = audit_env
    first = store.record_execution_trace(1, "甲", "wave_created", 9001, "W001", {})
    second = store.record_execution_trace(1, "乙", "wave_created", 9001, "W002", {"x": 1})
    assert first["recorded"] is True and second["recorded"] is False
    assert "已留痕" in second["message"]
    assert len(db.logs) == 1
    assert len(store.execution_traces(1)) == 1
    assert len(store.get(1)["execution_result"]["execution_traces"]) == 1
    assert store.get(1)["status"] == "approved"

    # 不同 execution_type / external_id 是另一条真实执行，应追加。
    third = store.record_execution_trace(1, "丙", "wave_issued", 9002, "W003", {})
    assert third["recorded"] is True
    assert [item["execution_type"] for item in store.execution_traces(1)] == [
        "wave_created",
        "wave_issued",
    ]


def test_record_execution_trace_rejects_missing_and_wrong_status(audit_env):
    store, db = audit_env
    with pytest.raises(AuditNotFound):
        store.record_execution_trace(999, "甲", "wave_created", 1, "W1", {})
    with pytest.raises(AuditConflict):
        store.record_execution_trace(2, "甲", "wave_created", 1, "W1", {})
    assert db.logs == []


@pytest.fixture
def api_client(monkeypatch: pytest.MonkeyPatch, audit_env):
    store, _db = audit_env
    monkeypatch.setattr(app.state, "store", store, raising=False)
    monkeypatch.setattr(app.state, "audit_error", None, raising=False)
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    )


def test_execution_trace_endpoints(api_client):
    async def call() -> tuple[httpx.Response, ...]:
        async with api_client as client:
            created = await client.post(
                "/suggestions/1/execution-trace",
                json={
                    "actor": "前端用户",
                    "execution_type": "wave_created",
                    "external_id": 9001,
                    "external_no": "W20261208-001",
                    "detail": {"source": "addWave"},
                },
            )
            duplicated = await client.post(
                "/suggestions/1/execution-trace",
                json={
                    "actor": "前端用户",
                    "execution_type": "wave_created",
                    "external_id": "9001",
                    "external_no": "W20261208-001",
                    "detail": {"source": "retry"},
                },
            )
            listed = await client.get("/suggestions/1/execution-trace")
            missing = await client.get("/suggestions/999/execution-trace")
            pending = await client.post(
                "/suggestions/2/execution-trace",
                json={
                    "actor": "前端用户",
                    "execution_type": "wave_created",
                    "external_id": 9003,
                    "external_no": "W3",
                },
            )
            suggestion = await client.get("/suggestions/1")
            return created, duplicated, listed, missing, pending, suggestion

    created, duplicated, listed, missing, pending, suggestion = asyncio.run(call())
    assert created.status_code == 200
    assert created.json()["recorded"] is True
    assert duplicated.status_code == 200
    assert duplicated.json()["recorded"] is False
    assert listed.status_code == 200
    assert listed.json()["count"] == 1
    assert listed.json()["items"][0]["external_no"] == "W20261208-001"
    assert listed.json()["items"][0]["detail"]["source"] == "addWave"
    assert missing.status_code == 404
    assert pending.status_code == 409
    assert suggestion.json()["suggestion"]["status"] == "approved"


def test_execution_trace_accepts_executed_suggestion(api_client):
    async def call() -> httpx.Response:
        async with api_client as client:
            return await client.post(
                "/suggestions/3/execution-trace",
                json={
                    "actor": "前端用户",
                    "execution_type": "putaway_issued",
                    "external_id": 7001,
                    "external_no": "PUT-001",
                },
            )

    response = asyncio.run(call())
    assert response.status_code == 200
    assert response.json()["recorded"] is True
    assert response.json()["suggestion"]["status"] == "executed"
