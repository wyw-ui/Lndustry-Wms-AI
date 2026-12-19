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


def test_api_executor_idempotent_block_on_prior_successful_write(monkeypatch):
    """写库成功但超时后 retry：suggestion 携带 business_write=true 的历史结果时拒绝重复写。"""
    config = ExecutionConfig.from_yaml(
        BASE_DIR / "config" / "execution.api_realtime.yaml"
    )
    monkeypatch.setenv("WMS_API_TOKEN", "fake-token")
    called = False

    def _unexpected_request(*_args, **_kwargs):
        nonlocal called
        called = True
        return FakeResponse({"code": 200, "message": "ok", "result": 3})

    monkeypatch.setattr("app.audit.executor.httpx.request", _unexpected_request)
    suggestion = {
        "id": 9,
        "suggestion_type": "suggest_replenishment",
        "content": {},
        "execution_result": {
            "status": "failed",
            "detail": {"business_write": True, "body_code": 200},
        },
    }
    outcome = ApiExecutor(config).execute(suggestion)

    assert outcome.status == "failed"
    assert outcome.detail["idempotent_block"] is True
    assert outcome.detail["business_write"] is False
    assert "已成功执行过真实写库" in outcome.message
    assert called is False


def test_api_executor_idempotent_block_via_store_trace(monkeypatch):
    """无 execution_result 字段但 store trace 里有成功写库留痕时同样拦截。"""
    config = ExecutionConfig.from_yaml(
        BASE_DIR / "config" / "execution.api_realtime.yaml"
    )
    monkeypatch.setenv("WMS_API_TOKEN", "fake-token")
    called = False

    def _unexpected_request(*_args, **_kwargs):
        nonlocal called
        called = True
        return FakeResponse({"code": 200, "message": "ok", "result": 3})

    monkeypatch.setattr("app.audit.executor.httpx.request", _unexpected_request)

    class FakeStore:
        def execution_traces(self, suggestion_id):
            return [
                {
                    "detail": {
                        "from": "approved",
                        "to": "failed",
                        "result": {
                            "status": "failed",
                            "detail": {"business_write": True},
                        },
                    }
                }
            ]

    outcome = ApiExecutor(config, FakeStore()).execute(
        {"id": 10, "suggestion_type": "suggest_replenishment", "content": {}}
    )
    assert outcome.status == "failed"
    assert outcome.detail["idempotent_block"] is True
    assert called is False


def test_api_executor_idempotent_degrades_without_store(monkeypatch):
    """无 store、无 execution_result 时不阻断首次执行（离线用法兼容）。"""
    config = ExecutionConfig.from_yaml(
        BASE_DIR / "config" / "execution.api_realtime.yaml"
    )
    monkeypatch.setenv("WMS_API_TOKEN", "fake-token")
    monkeypatch.setattr(
        "app.audit.executor.httpx.request",
        lambda *_a, **_k: FakeResponse({"code": 200, "message": "ok", "result": 3}),
    )
    outcome = ApiExecutor(config).execute(
        {"id": 11, "suggestion_type": "suggest_replenishment", "content": {}}
    )
    assert outcome.status == "executed"
    assert outcome.detail["business_write"] is True


def _work_order_config() -> ExecutionConfig:
    return ExecutionConfig.from_yaml(BASE_DIR / "config" / "execution.yaml", "api")


def test_api_executor_replays_existing_order_without_second_write(monkeypatch):
    """契约 1.0.6：写前按建议读回命中时只回放原工单，绝不发起第二次写。"""
    config = _work_order_config()
    calls: list[tuple[str, str, dict]] = []

    def fake_request(method: str, url: str, **kwargs) -> FakeResponse:
        calls.append((method, url, kwargs))
        if method == "GET":
            return FakeResponse(
                {
                    "code": 200,
                    "result": [
                        {
                            "id": 9001,
                            "orderNo": "AIE-EXISTING",
                            "status": "待处理",
                            "suggestionId": 21,
                        }
                    ],
                }
            )
        raise AssertionError("已有执行单时不得发起 POST 写库")

    monkeypatch.setattr("app.audit.executor.httpx.request", fake_request)
    outcome = ApiExecutor(config).execute(
        {
            "id": 21,
            "suggestion_type": "forecast_demand",
            "content": {},
            "input_params": {"warehouse_id": 1},
        }
    )

    assert outcome.status == "executed"
    assert outcome.detail["idempotent_replay"] is True
    assert outcome.detail["business_write"] is False
    assert outcome.detail["existing_order"]["order_no"] == "AIE-EXISTING"
    assert len(calls) == 1
    assert calls[0][0] == "GET"
    assert calls[0][1].endswith("/api/wmsAiExecution/bySuggestion")
    assert calls[0][2]["params"] == {"suggestionId": 21}
    assert calls[0][2]["headers"]["Idempotency-Key"] == "21:forecast_demand:"


def test_api_executor_sends_idempotency_key_and_order_body(monkeypatch):
    """无历史工单时正常写库，但必须带 header 与完整 DTO body。"""
    config = _work_order_config()
    calls: list[tuple[str, str, dict]] = []

    def fake_request(method: str, url: str, **kwargs) -> FakeResponse:
        calls.append((method, url, kwargs))
        if method == "GET":
            return FakeResponse({"code": 200, "result": []})
        return FakeResponse({"code": 200, "message": "ok", "result": {"id": 9002}})

    monkeypatch.setattr("app.audit.executor.httpx.request", fake_request)
    outcome = ApiExecutor(config).execute(
        {
            "id": 22,
            "suggestion_type": "predict_maintenance",
            "content": {"suggested_qty": 2},
            "input_params": {"warehouse_id": 3, "device_code": "DEV-01"},
        }
    )

    assert outcome.status == "executed"
    assert outcome.detail["business_write"] is True
    assert [item[0] for item in calls] == ["GET", "POST"]
    post_kwargs = calls[1][2]
    assert post_kwargs["headers"]["Idempotency-Key"] == "22:predict_maintenance:DEV-01"
    assert post_kwargs["json"]["idemKey"] == "22:predict_maintenance:DEV-01"
    assert post_kwargs["json"]["suggestionId"] == 22
    assert post_kwargs["json"]["executionType"] == "predict_maintenance"
    assert post_kwargs["json"]["skuCode"] == "DEV-01"


def test_api_executor_blocks_write_when_idempotency_readback_fails(monkeypatch):
    """读回端点异常时 fail-closed：宁可不写，也不冒重复写风险。"""
    config = _work_order_config()
    called_post = False

    def fake_request(method: str, url: str, **kwargs) -> FakeResponse:
        nonlocal called_post
        if method == "GET":
            raise RuntimeError("readback unavailable")
        called_post = True
        return FakeResponse({"code": 200, "result": {}})

    monkeypatch.setattr("app.audit.executor.httpx.request", fake_request)
    outcome = ApiExecutor(config).execute(
        {"id": 23, "suggestion_type": "suggest_transfer", "content": {}}
    )

    assert outcome.status == "failed"
    assert "幂等读回失败" in outcome.message
    assert outcome.detail["business_write"] is False
    assert called_post is False
