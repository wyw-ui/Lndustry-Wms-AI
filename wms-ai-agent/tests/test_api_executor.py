""
from __future__ import annotations

from app.audit.config import ExecutionConfig
from app.audit.executor import ApiExecutor
from app.config import BASE_DIR


class NoTraceStore:
    """api 模式执行测试必须提供可用审计存储，否则幂等护栏 fail-closed。"""

    def execution_traces(self, suggestion_id):
        return []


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
        if method == "POST":
            captured.update({"method": method, "url": url, "kwargs": kwargs})
            return FakeResponse({"code": 200, "message": "ok", "result": 3})
        # 第 49 轮：api 模式执行后必须做 postcheck 读回
        return FakeResponse({"code": 200, "result": []})

    monkeypatch.setattr("app.audit.executor.httpx.request", fake_request)
    outcome = ApiExecutor(config, NoTraceStore()).execute(
        {"id": 7, "suggestion_type": "suggest_replenishment", "content": {}}, override_token="test-approver-token")

    assert outcome.status == "executed"
    assert outcome.detail["business_write"] is True
    assert outcome.detail["body_code"] == 200
    assert outcome.detail["http_method"] == "POST"
    # 契约真源：补货建议走 wmsAiExecution/order 待处理执行单，禁止直调 refreshTotal
    assert outcome.detail["url"].endswith("/api/wmsAiExecution/order")
    assert outcome.detail["auth_header_present"] is True
    assert captured["method"] == "POST"
    assert "Idempotency-Key" in captured["kwargs"]["headers"]
    assert captured["kwargs"]["headers"]["Authorization"] == "Bearer test-approver-token"
    assert captured["kwargs"]["trust_env"] is False
    assert captured["kwargs"]["json"]["idemKey"] == "7:suggest_replenishment:"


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

    outcome = ApiExecutor(config, NoTraceStore()).execute(
        {"id": 8, "suggestion_type": "suggest_replenishment", "content": {}})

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
    outcome = ApiExecutor(config, NoTraceStore()).execute(suggestion, override_token="test-approver-token")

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
        {"id": 10, "suggestion_type": "suggest_replenishment", "content": {}}, override_token="test-approver-token")
    assert outcome.status == "failed"
    assert outcome.detail["idempotent_block"] is True
    assert called is False


def test_api_executor_idempotent_fail_closed_by_mode(monkeypatch):
    """api 模式幂等护栏不可用必须拒绝写库；audit_only 离线用法保留 fail-open。"""
    from app.audit.executor import ExecutionConfig as EC

    config = EC.from_yaml(BASE_DIR / "config" / "execution.api_realtime.yaml")
    monkeypatch.setenv("WMS_API_TOKEN", "fake-token")
    called = []

    def fake_request(*_a, **_k):
        called.append(1)
        return FakeResponse({"code": 200, "message": "ok", "result": 3})

    monkeypatch.setattr("app.audit.executor.httpx.request", fake_request)
    # audit_only 分支走默认配置的 precheck guard，需提供 result.total。
    def fake_request_with_total(*_a, **_k):
        called.append(1)
        return FakeResponse({"code": 200, "message": "ok", "result": {"total": 1}})

    suggestion = {"id": 11, "suggestion_type": "suggest_replenishment", "content": {}}

    # ① store 缺失：api 模式拒绝，audit_only 放行。
    outcome = ApiExecutor(config).execute(suggestion, override_token="test-approver-token")
    assert outcome.status == "failed"
    assert outcome.detail["idempotency_unavailable"] is True
    assert outcome.detail["business_write"] is False
    assert called == []

    audit_config = EC.from_yaml(BASE_DIR / "config" / "execution.yaml", "audit_only")
    monkeypatch.setattr("app.audit.executor.httpx.request", fake_request_with_total)
    audit_outcome = ApiExecutor(audit_config).execute(suggestion, override_token="test-approver-token")
    assert audit_outcome.status == "executed"
    assert audit_outcome.detail["business_write"] is True
    monkeypatch.setattr("app.audit.executor.httpx.request", fake_request)

    # ② store 查询异常：api 模式同样拒绝。
    class BrokenStore:
        def execution_traces(self, suggestion_id):
            raise RuntimeError("审计库不可达")

    broken_outcome = ApiExecutor(config, BrokenStore()).execute(
        suggestion, override_token="test-approver-token"
    )
    assert broken_outcome.status == "failed"
    assert broken_outcome.detail["idempotency_unavailable"] is True
    assert "审计库不可达" in broken_outcome.message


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
    outcome = ApiExecutor(config, NoTraceStore()).execute(
        {
            "id": 21,
            "suggestion_type": "forecast_demand",
            "content": {},
            "input_params": {"warehouse_id": 1},
        }, override_token="test-approver-token")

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
    outcome = ApiExecutor(config, NoTraceStore()).execute(
        {
            "id": 22,
            "suggestion_type": "predict_maintenance",
            "content": {"suggested_qty": 2},
            "input_params": {"warehouse_id": 3, "device_code": "DEV-01"},
        }, override_token="test-approver-token")

    assert outcome.status == "executed"
    assert outcome.detail["business_write"] is True
    assert [item[0] for item in calls] == ["GET", "POST", "GET"]  # 写前查重 + 写库 + 写后 postcheck 读回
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
    outcome = ApiExecutor(config, NoTraceStore()).execute(
        {"id": 23, "suggestion_type": "suggest_transfer", "content": {}}, override_token="test-approver-token")

    assert outcome.status == "failed"
    assert "幂等读回失败" in outcome.message
    assert outcome.detail["business_write"] is False
    assert called_post is False


def test_api_executor_preview_never_writes_and_checks_dry_run_checklist(monkeypatch):
    """preview 门禁：只做只读 precheck + 干跑清单，绝不提交写请求。"""
    from app.audit.executor import DRY_RUN_CHECKLIST, dry_run_checklist

    config = ExecutionConfig.from_yaml(
        BASE_DIR / "config" / "execution.api_realtime.yaml"
    )
    monkeypatch.setenv("WMS_API_TOKEN", "fake-token")
    calls: list[str] = []

    def fake_request(method: str, url: str, **kwargs) -> FakeResponse:
        calls.append(method)
        return FakeResponse({"code": 200, "result": {}})

    monkeypatch.setattr("app.audit.executor.httpx.request", fake_request)
    executor = ApiExecutor(config, NoTraceStore())
    suggestion = {
        "id": 901, "suggestion_type": "suggest_replenishment",
        "input_params": {"order_status": "9", "qty": 10, "available_qty": 2},
        "content": {"order_no": "RK-1", "sku_code": "SKU-1"},
    }
    outcome = executor.preview(suggestion)
    assert outcome.status == "blocked"
    assert outcome.detail["business_write"] is False
    assert set(calls) <= {"GET"}  # precheck 只调只读 GET，写端点 0 次
    assert outcome.detail["dry_run_checklist"]["order_status"]["status"] == "fail"
    assert outcome.detail["dry_run_checklist"]["inventory_available"]["status"] == "fail"
    assert outcome.detail["target"]["order_no"] == "RK-1"
    assert outcome.detail["target"]["sku_code"] == "SKU-1"
    assert len(DRY_RUN_CHECKLIST) >= 10
    # 关键字段缺失标 blocking_pending，preview 阻断；非关键字段标 non_blocking_pending。
    checklist = dry_run_checklist({"id": 902, "suggestion_type": "suggest_replenishment"})
    assert checklist["target_location_load"]["status"] == "blocking_pending"
    assert checklist["urgent_order"]["status"] == "non_blocking_pending"
    assert checklist["_summary"]["status"] == "blocked"


def test_api_executor_postcheck_reports_readback_verification(monkeypatch):
    """写后读回验证：未配置标 unverified，配置后如实报告 verified。"""
    config = ExecutionConfig.from_yaml(
        BASE_DIR / "config" / "execution.api_realtime.yaml"
    )
    monkeypatch.setenv("WMS_API_TOKEN", "fake-token")
    config.raw.setdefault("api", {})["postcheck"] = {
        "path": "/api/wmsAiExecution/list", "expect_status": 1
    }

    def fake_request(method: str, url: str, **kwargs) -> FakeResponse:
        if method == "GET":
            if "bySuggestion" in url:
                return FakeResponse({"code": 200, "result": None})  # 无既有执行工单
            return FakeResponse({"code": 200, "result": {"records": [{"id": 1, "status": 1}]}})
        return FakeResponse({"code": 200, "result": 3})

    monkeypatch.setattr("app.audit.executor.httpx.request", fake_request)
    outcome = ApiExecutor(config, NoTraceStore()).execute(
        {"id": 903, "suggestion_type": "suggest_replenishment", "content": {}},
        override_token="test-approver-token",
    )
    assert outcome.status == "executed"
    assert outcome.detail["postcheck"]["verified"] is True


def test_preview_http_endpoint_is_readonly_and_no_audit_pollution(monkeypatch):
    """GET /suggestions/{id}?preview=1：写端点 0 次、审批/操作日志 0 次、仅访问日志可追溯。"""
    from fastapi.testclient import TestClient
    from app.main import app

    class SpyStore:
        def __init__(self):
            self.calls: list[str] = []

        def get(self, suggestion_id):
            self.calls.append("get")
            return {
                "id": suggestion_id, "suggestion_type": "suggest_waves",
                "status": "pending", "content": {}, "input_params": {},
            }

        def approve(self, *args, **kwargs):
            self.calls.append("approve")
            return {}

        def record_operation_log(self, *args, **kwargs):
            self.calls.append("record_operation_log")
            return {"recorded": True}

    class SpyExecutor:
        def __init__(self):
            self.calls: list[str] = []

        def preview(self, suggestion):
            self.calls.append("preview")
            return {"status": "preview", "business_write": False, "wms_http_methods": ["GET"]}

        def execute(self, suggestion):
            self.calls.append("execute")
            raise AssertionError("preview 路径不得调用 execute")

    import json
    monkeypatch.setenv("AI_AUTH_MODE", "static")
    monkeypatch.setenv("AI_API_TOKENS", json.dumps({"read-token": {"roles": ["read"], "warehouses": ["WH01"]}}))
    store, executor = SpyStore(), SpyExecutor()
    with TestClient(app, raise_server_exceptions=False) as client:
        monkeypatch.setattr(app.state, "store", store, raising=False)
        monkeypatch.setattr(app.state, "executor", executor, raising=False)
        resp = client.get("/suggestions/42?preview=1", headers={"X-WMS-Token": "read-token"})
        assert resp.status_code == 200
        assert resp.headers.get("X-Request-Id")  # 网关访问可追溯
        assert resp.json()["preview"]["business_write"] is False
    assert store.calls == ["get"]  # 不写审批留痕、不污染已审批/已查看统计
    assert executor.calls == ["preview"]


def test_realtime_config_covers_all_12_mappings_without_refresh_total():
    """12 个写映射全部由契约真源解析路径并配置只读 precheck；AI 永不直接调 refreshTotal。"""
    from app.audit.config import load_api_contract

    config = ExecutionConfig.from_yaml(BASE_DIR / "config" / "execution.api_realtime.yaml")
    contract = load_api_contract()
    eps = (contract.get("services") or {}).get("wms", {}).get("endpoints") or {}
    mappings = contract["executionMappings"]
    assert len(mappings) == 12
    for suggestion_type, mapping in mappings.items():
        ec = config.api_endpoint_config(suggestion_type)
        expected = str(eps[mapping["wmsEndpoint"]]["path"])
        assert ec["path"] == expected, suggestion_type
        assert "refreshTotal" not in ec["path"], suggestion_type
        precheck = config.api_precheck(suggestion_type)
        assert precheck, f"{suggestion_type} 缺少只读 precheck"
        assert str(precheck["url"]).startswith("/api/")
        assert precheck["guard"]


def test_refresh_total_is_blocked_by_code_blacklist(monkeypatch):
    """即使配置被误改回 refreshTotal，执行器也必须在发请求前拒绝。"""
    monkeypatch.setenv("WMS_API_TOKEN", "fake-token")
    called = []

    def fake_request(*_a, **_k):
        called.append(1)
        return FakeResponse({"code": 200, "message": "ok"})

    monkeypatch.setattr("app.audit.executor.httpx.request", fake_request)
    config = ExecutionConfig(mode="api", raw={
        "api": {
            "base_url": "http://mock.local",
            "endpoints": {
                "suggest_replenishment": {
                    "path": "/api/wmsInventory/refreshTotal",
                    "contract_ref": "wmsInventory.refreshTotal",
                }
            },
        }
    })
    suggestion = {"id": 77, "suggestion_type": "suggest_replenishment", "content": {}}
    executor = ApiExecutor(config, NoTraceStore())

    outcome = executor.execute(suggestion, override_token="test-approver-token")
    assert outcome.status == "failed"
    assert outcome.detail["forbidden_target"] is True
    assert outcome.detail["business_write"] is False
    assert "refreshTotal" in outcome.message
    preview = executor.preview(suggestion)
    assert preview.status == "blocked"
    assert preview.detail["forbidden_target"] is True
    assert called == []


def test_dry_run_pending_fields_are_graded_blocking_vs_non_blocking():
    """关键字段缺失阻断 preview；非关键字段仅标 non_blocking_pending。"""
    from app.audit.executor import BLOCKING_PENDING_FIELDS, dry_run_checklist

    checklist = dry_run_checklist({"id": 902, "suggestion_type": "suggest_replenishment"})
    assert checklist["wave_capacity"]["status"] == "blocking_pending"
    assert checklist["target_location_load"]["status"] == "blocking_pending"
    assert checklist["_summary"]["status"] == "blocked"
    assert checklist["urgent_order"]["status"] == "non_blocking_pending"
    assert "deadline" in BLOCKING_PENDING_FIELDS
    assert "urgent_order" not in BLOCKING_PENDING_FIELDS
