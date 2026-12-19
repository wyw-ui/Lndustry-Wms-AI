""
from __future__ import annotations

from app.audit.config import ExecutionConfig
from app.audit.executor import ApiExecutor
from app.config import BASE_DIR


class FakeResponse:
    status_code = 200

    def __init__(self, body: dict) -> None:
        self.body = body

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self.body


def test_api_executor_uses_real_endpoint_token_and_body_code(monkeypatch):
    config = ExecutionConfig.from_yaml(
        BASE_DIR / "config" / "execution.api_realtime.yaml"
    )
    monkeypatch.setenv("WMS_API_TOKEN", "fake-token")
    captured: dict = {}

    def fake_request(method: str, url: str, **kwargs) -> FakeResponse:
        captured.update({"method": method, "url": url, "kwargs": kwargs})
        return FakeResponse({"code": 200, "message": "ok", "result": 3})

    monkeypatch.setattr("app.audit.executor.httpx.request", fake_request)
    outcome = ApiExecutor(config).execute(
        {"id": 7, "suggestion_type": "suggest_replenishment", "content": {}}
    )

    assert outcome.status == "executed"
    assert outcome.detail["business_write"] is True
    assert outcome.detail["body_code"] == 200
    assert outcome.detail["http_method"] == "POST"
    assert outcome.detail["url"].endswith("/api/wmsInventory/refreshTotal?warehouseId=0")
    assert outcome.detail["auth_header_present"] is True
    assert captured["method"] == "POST"
    assert captured["kwargs"]["params"] == {"warehouseId": 0}
    assert captured["kwargs"]["headers"]["Authorization"] == "Bearer fake-token"
    assert captured["kwargs"]["trust_env"] is False
    assert "json" not in captured["kwargs"]


def test_api_executor_fails_before_write_when_real_token_missing(monkeypatch):
    config = ExecutionConfig.from_yaml(
        BASE_DIR / "config" / "execution.api_realtime.yaml"
    )
    monkeypatch.delenv("WMS_API_TOKEN", raising=False)
    called = False

    def _unexpected_request(*_args, **_kwargs):
        nonlocal called
        called = True
        return FakeResponse({"code": 200, "message": "ok"})

    monkeypatch.setattr("app.audit.executor.httpx.request", _unexpected_request)

    outcome = ApiExecutor(config).execute(
        {"id": 8, "suggestion_type": "suggest_replenishment", "content": {}}
    )

    assert outcome.status == "failed"
    assert outcome.detail["business_write"] is False
    assert outcome.detail["auth_header_present"] is False
    assert "WMS API 令牌" in outcome.message
    assert called is False
