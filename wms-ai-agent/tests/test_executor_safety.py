""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Callable

import httpx
import pytest
import yaml

from app.audit.config import ExecutionConfig, load_execution_config
from app.audit.executor import ApiExecutor, AuditOnlyExecutor, build_executor
from app.main import app


class NoTraceStore:
    """api 模式执行测试必须提供可用审计存储，否则幂等护栏 fail-closed。"""

    def execution_traces(self, suggestion_id):
        return []


def _write_config(
    tmp_path: Path,
    *,
    mode: str = "api",
    guard: str = "result.total >= 1",
    fail_message: str = "明细为空，拒绝执行",
    snapshot_tables: list[str] | None = None,
    snapshot_where: dict[str, Any] | None = None,
) -> ExecutionConfig:
    endpoint: dict[str, Any] = {
        "path": "/write",
        "http_method": "POST",
        "body_template": {"id": "${id}"},
    }
    if snapshot_tables is not None:
        endpoint["snapshot_tables"] = snapshot_tables
        endpoint["snapshot_where"] = snapshot_where or {"id": "${input_params.id}"}
    if guard is not None:
        endpoint["precheck"] = {
            "url": "/precheck",
            "guard": guard,
            "fail_message": fail_message,
        }
    data = {
        "mode": mode,
        "api": {
            "base_url": "http://mock.local",
            "timeout_seconds": 3,
            "execution_requires_postcheck": True,
            "postcheck": {"path": "/postcheck"},
            "endpoints": {"suggest_replenishment": endpoint},
        },
        "sql": {
            "connection_env": {},
            "whitelist": {
                "inventory": {
                    "table": "mock_inventory",
                    "columns": ["id", "qty"],
                    "primary_key": "id",
                }
            },
            "mappings": {},
        },
    }
    path = tmp_path / "execution.yaml"
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return ExecutionConfig.from_yaml(path)


def _install_mock_transport(
    monkeypatch: pytest.MonkeyPatch,
    handler: Callable[[httpx.Request], httpx.Response],
) -> None:
    transport = httpx.MockTransport(handler)

    def fake_request(method: str, url: str, **kwargs: Any) -> httpx.Response:
        trust_env = bool(kwargs.pop("trust_env", False))
        with httpx.Client(transport=transport, trust_env=trust_env) as client:
            return client.request(method, url, **kwargs)

    monkeypatch.setattr("app.audit.executor.httpx.request", fake_request)


def _suggestion() -> dict[str, Any]:
    return {
        "id": 7,
        "suggestion_type": "suggest_replenishment",
        "input_params": {"id": 7},
        "content": {"qty": 5},
    }


def test_guard_accepts_whitelisted_expression(monkeypatch, tmp_path):
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        if request.method == "GET":
            return httpx.Response(200, json={"code": 200, "result": {"total": 2}})
        return httpx.Response(200, json={"code": 200, "result": {"ok": True}})

    _install_mock_transport(monkeypatch, handler)
    config = _write_config(tmp_path, guard="result.total >= 1 and body.code == 200")
    outcome = ApiExecutor(config, NoTraceStore()).execute(_suggestion(), override_token="test-approver-token")

    assert outcome.status == "executed"
    assert calls == ["GET", "POST", "GET"]  # precheck + 写库 + postcheck 读回
    assert outcome.detail["precheck"]["passed"] is True
    assert outcome.detail["business_write"] is True


@pytest.mark.parametrize(
    "guard",
    [
        "result.total.__class__.__name__ == 'int'",
        "__import__('os').getcwd() == ''",
        "result['total'] >= 1",
        "len(result.total) >= 1",
        "[x for x in result.total]",
    ],
)
def test_illegal_guard_rejects_before_any_request(monkeypatch, tmp_path, guard):
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        return httpx.Response(200, json={"code": 200, "result": {"total": 2}})

    _install_mock_transport(monkeypatch, handler)
    outcome = ApiExecutor(_write_config(tmp_path, guard=guard), NoTraceStore()).execute(_suggestion(), override_token="test-approver-token")

    assert outcome.status == "failed"
    assert outcome.detail["business_write"] is False
    assert calls == []
    assert "guard" in outcome.message or "guard" in str(outcome.detail)


def test_failed_assertion_blocks_write_request(monkeypatch, tmp_path):
    methods: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        return httpx.Response(200, json={"code": 200, "result": {"total": 0}})

    _install_mock_transport(monkeypatch, handler)
    config = _write_config(tmp_path, fail_message="装载明细为空，拒绝覆盖重算库存")
    outcome = ApiExecutor(config, NoTraceStore()).execute(_suggestion(), override_token="test-approver-token")

    assert outcome.status == "failed"
    assert methods == ["GET"]
    assert outcome.detail["business_write"] is False
    assert "装载明细为空，拒绝覆盖重算库存" in outcome.message


def test_precheck_exception_fails_safe(monkeypatch, tmp_path):
    methods: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        raise httpx.ConnectError("precheck backend down")

    _install_mock_transport(monkeypatch, handler)
    outcome = ApiExecutor(_write_config(tmp_path), NoTraceStore()).execute(_suggestion(), override_token="test-approver-token")

    assert outcome.status == "failed"
    assert methods == ["GET"]
    assert outcome.detail["business_write"] is False
    assert "ConnectError" in outcome.message


def test_dry_run_prints_masked_request_and_sends_no_write(monkeypatch, tmp_path, capsys):
    methods: list[str] = []
    monkeypatch.setenv("WMS_API_TOKEN", "secret-token")

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        return httpx.Response(200, json={"code": 200, "result": {"total": 3}})

    _install_mock_transport(monkeypatch, handler)
    config = _write_config(tmp_path, mode="dry_run")
    outcome = ApiExecutor(config, NoTraceStore()).execute(_suggestion(), override_token="test-approver-token")
    printed = capsys.readouterr().out

    assert methods == ["GET"]
    assert outcome.detail["dry_run"] is True
    assert outcome.detail["business_write"] is False
    assert outcome.detail["precheck"]["passed"] is True
    assert "Bearer ***" in printed and '"http_method": "POST"' in printed
    assert "secret-token" not in printed


def test_audit_only_keeps_behavior_and_never_snapshots(monkeypatch):
    class NoSnapshotStore:
        def __getattr__(self, name: str) -> Any:
            if name.startswith(("save_", "fetch_", "list_")):
                raise AssertionError(f"audit_only 不应调用 {name}")
            raise AttributeError(name)

    def fail_request(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("audit_only 不应发业务请求")

    monkeypatch.setattr("app.audit.executor.httpx.request", fail_request)
    config = load_execution_config()
    executor = build_executor(config, NoSnapshotStore())
    outcome = executor.execute({"id": 1, "suggestion_type": "suggest_replenishment"}, override_token="test-approver-token")

    assert config.mode == "audit_only"
    assert isinstance(executor, AuditOnlyExecutor)
    assert outcome.status == "executed"
    assert outcome.detail["business_write"] is False


class FakeSnapshotStore:
    def __init__(self, fail_save: bool = False) -> None:
        self.fail_save = fail_save
        self.saved: list[tuple[int, str, dict[str, Any]]] = []
        self.fetch_calls = 0

    def fetch_business_rows(self, config, table, columns, where, primary_key):
        self.fetch_calls += 1
        return [{"key": 7, "existed": True, "data": {"id": 7, "qty": 10}}]

    def save_snapshot(self, suggestion_id, table_name, payload):
        if self.fail_save:
            raise RuntimeError("audit db down")
        self.saved.append((suggestion_id, table_name, dict(payload)))

    def execution_traces(self, suggestion_id):
        return []


def test_snapshot_is_taken_before_write(monkeypatch, tmp_path):
    methods: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        return httpx.Response(200, json={"code": 200, "result": {"total": 1}})

    _install_mock_transport(monkeypatch, handler)
    store = FakeSnapshotStore()
    config = _write_config(
        tmp_path, snapshot_tables=["inventory"], snapshot_where={"id": "${input_params.id}"}
    )
    outcome = ApiExecutor(config, store).execute(_suggestion(), override_token="test-approver-token")

    assert outcome.status == "executed"
    assert methods == ["GET", "POST", "GET"]  # 快照/校验读 + 写库 + postcheck 读回
    assert store.fetch_calls == 1
    assert store.saved[0][0] == 7
    assert store.saved[0][2]["primary_key"] == "id"
    assert outcome.detail["snapshot"]["taken"] is True


def test_snapshot_failure_blocks_write(monkeypatch, tmp_path):
    methods: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        methods.append(request.method)
        return httpx.Response(200, json={"code": 200, "result": {"total": 1}})

    _install_mock_transport(monkeypatch, handler)
    config = _write_config(tmp_path, snapshot_tables=["inventory"])
    outcome = ApiExecutor(config, FakeSnapshotStore(fail_save=True)).execute(_suggestion(), override_token="test-approver-token")

    assert outcome.status == "failed"
    assert methods == ["GET"]
    assert outcome.detail["business_write"] is False
    assert "快照失败" in outcome.message


class FakeRollbackStore:
    def __init__(self) -> None:
        self.row: dict[str, Any] = {"id": 7, "status": "executed"}
        self.logs: list[dict[str, Any]] = []

    def rollback(
        self,
        suggestion_id: int,
        actor: str,
        config: ExecutionConfig,
        note: str = "",
    ) -> dict:
        if suggestion_id != self.row["id"]:
            raise ValueError("建议不存在")
        if self.row["status"] != "executed":
            from app.audit.state import AuditConflict

            raise AuditConflict("已回滚，禁止重复")
        self.row["status"] = "rolled_back"
        self.logs.append({"action": "rollback", "actor": actor})
        return dict(self.row)


def test_rollback_endpoint_contract_and_duplicate_conflict(tmp_path):
    store = FakeRollbackStore()
    app.state.store = store
    app.state.execution_config = _write_config(tmp_path)

    async def call_rollback() -> tuple[httpx.Response, httpx.Response]:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            first = await client.post(
                "/suggestions/7/rollback", json={"actor": "审计员"}
            )
            second = await client.post(
                "/suggestions/7/rollback", json={"actor": "审计员"}
            )
            return first, second

    first, second = asyncio.run(call_rollback())

    assert first.status_code == 200
    assert first.json()["suggestion"]["status"] == "rolled_back"
    assert first.json()["rollback"]["actor"] == "审计员"
    assert second.status_code == 409
    assert store.logs == [{"action": "rollback", "actor": "审计员"}]
