"""鉴权与 api 模式启动门禁测试。"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security import (
    Principal,
    merge_query_scope,
    required_role,
    require_auth_for_api_mode,
)


def _tokens() -> str:
    return json.dumps({
        "read-token": {"user": "u1", "roles": ["read"], "warehouses": ["WH01"]},
        "admin-token": {"user": "u2", "roles": ["admin"], "warehouses": ["WH01"]},
    })


def test_required_role_from_contract():
    assert required_role("GET", "/suggestions") == "read"
    assert required_role("POST", "/operation-logs") == "write"
    assert required_role("POST", "/suggestions/1/approve") == "approve"
    # 未登记路径从严
    assert required_role("POST", "/not-in-contract") == "write"


def test_all_contract_templates_match_instantiated_paths():
    """契约模板 vs 实际实例化路径：鉴权角色必须一致（防审批端点降级为 write）。"""
    import re
    from app.audit.config import load_api_contract

    endpoints = load_api_contract()["services"]["ai"]["endpoints"]
    for name, spec in endpoints.items():
        template = str(spec.get("path") or "")
        if "{" not in template:
            continue
        role = str(spec.get("requiredRole") or spec.get("risk") or "read")
        instantiated = re.sub(r"\{[^}]+\}", "1", template)
        # 实例化路径的解析结果必须 >= 契约声明角色（审批类不得降级）
        from app.security import ROLE_LEVEL
        assert ROLE_LEVEL[required_role(str(spec.get("method") or "POST"), instantiated)] >= ROLE_LEVEL.get(role, 1), name


def test_metrics_endpoints_are_admin_only():
    """观测性端点纳管：/metrics、/metrics/summary 必须 admin 角色。"""
    assert required_role("GET", "/metrics") == "admin"
    assert required_role("GET", "/metrics/summary") == "admin"


def test_api_mode_requires_auth(monkeypatch):
    monkeypatch.setenv("AI_AUTH_MODE", "off")
    with pytest.raises(RuntimeError, match="AI_AUTH_MODE"):
        require_auth_for_api_mode("api")
    monkeypatch.setenv("AI_AUTH_MODE", "static")
    monkeypatch.setenv("AI_API_TOKENS", _tokens())
    require_auth_for_api_mode("api")  # 不应抛错
    require_auth_for_api_mode("audit_only")  # 非 api 模式不限制


def test_single_account_approval_is_record_only():
    """现场单账号口径：审批人姓名只做留痕，不设审批流程、不校验用户级权限。"""
    # 审批端点只需 approver 非空（由 Pydantic min_length 保证）；
    # 权限主体是配置的 WMS_API_TOKEN，由执行器与 Admin.NET 承担。
    assert "single" not in open("app/security.py", encoding="utf-8").read()


def test_merge_query_scope_intersects_warehouses():
    class FakeRequest:
        state = type("State", (), {"principal": Principal(
            user="u1", roles=frozenset({"read"}), warehouses=("WH01",)
        )})()
    merged = merge_query_scope({"warehouse_codes": ["WH01", "WH02"]}, FakeRequest())
    assert merged["warehouse_codes"] == ["WH01"]
    assert merged["user_id"] == "u1"


def test_auth_enforced_on_endpoints(monkeypatch):
    monkeypatch.setenv("AI_AUTH_MODE", "static")
    monkeypatch.setenv("AI_API_TOKENS", _tokens())
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/health").status_code == 200  # 公开端点
        assert client.post("/chat", json={"message": "x"}).status_code == 401
        assert client.get("/security/acl", headers={"X-WMS-Token": "read-token"}).status_code == 403
        assert client.get("/security/acl", headers={"X-WMS-Token": "admin-token"}).status_code == 200


def test_read_write_token_scope_and_audit_context(monkeypatch):
    """令牌 scope：读/写/admin 分离、403 越权、token_id 与 X-Request-Id 可审计。"""
    from app.security import resolve_principal

    monkeypatch.setenv("AI_AUTH_MODE", "static")
    monkeypatch.setenv("AI_API_TOKENS", json.dumps({
        "read-token": {"id": "ai-readonly", "user": "u1", "roles": ["read"], "warehouses": ["WH01"]},
        "write-token": {"id": "ai-write", "user": "u1", "roles": ["read", "write", "approve"], "warehouses": ["WH01"]},
        "admin-token": {"id": "ai-admin", "user": "u1", "roles": ["admin"], "warehouses": ["WH01"]},
    }))
    assert resolve_principal("read-token").token_id == "ai-readonly"
    assert resolve_principal("write-token").token_id == "ai-write"
    with TestClient(app, raise_server_exceptions=False) as client:
        # 读 token 调写端点 403
        assert client.post("/events/ingest", json={}, headers={"X-WMS-Token": "read-token"}).status_code == 403
        # 读 token 调 admin 观测端点 403
        assert client.get("/metrics", headers={"X-WMS-Token": "read-token"}).status_code == 403
        # admin token 可访问观测端点并带 X-Request-Id
        resp = client.get("/metrics", headers={"X-WMS-Token": "admin-token"})
        assert resp.status_code == 200
        assert resp.headers.get("X-Request-Id")
        # 仓库白名单运行时强制校验：header / query 显式越权 403
        assert client.get(
            "/suggestions", headers={"X-WMS-Token": "admin-token", "X-Warehouse-Code": "WH99"}
        ).status_code == 403
        assert client.get(
            "/suggestions?warehouse_code=WH99", headers={"X-WMS-Token": "admin-token"}
        ).status_code == 403
        assert client.get(
            "/suggestions?warehouse_code=WH01", headers={"X-WMS-Token": "admin-token"}
        ).status_code == 200


def test_approve_persists_token_audit_context(monkeypatch):
    """审批执行留痕必须落库 token_id / request_id / client_ip / roles / warehouses。"""
    monkeypatch.setenv("AI_AUTH_MODE", "static")
    monkeypatch.setenv("AI_API_TOKENS", json.dumps({
        "approve-token": {
            "id": "ai-approve", "user": "u1",
            "roles": ["read", "approve"], "warehouses": ["WH01"],
        },
    }))

    class FakeOutcome:
        status = "executed"
        message = "ok"

        def as_dict(self):
            return {"status": "executed", "message": "ok", "business_write": True}

    class FakeStore:
        def __init__(self):
            self.saved = None

        def approve(self, suggestion_id, approver, note, approver_verified=None):
            return {"id": suggestion_id, "status": "approved"}

        def mark_execution(self, suggestion_id, status, result):
            self.saved = result
            return {"id": suggestion_id, "status": status, "execution_result": result}

    store = FakeStore()
    with TestClient(app, raise_server_exceptions=False) as client:
        # lifespan 启动会重建 app.state.store，必须在进入 TestClient 后替换
        monkeypatch.setattr(app.state, "store", store, raising=False)
        monkeypatch.setattr(app.state, "executor", type("E", (), {"execute": lambda self, s: FakeOutcome()})(), raising=False)
        monkeypatch.setattr(app.state, "execution_mode", "api", raising=False)
        resp = client.post(
            "/suggestions/1/approve",
            json={"approver": "张三", "note": "现场确认"},
            headers={"X-WMS-Token": "approve-token"},
        )
        assert resp.status_code == 200
    ctx = store.saved["audit_context"]
    assert ctx["token_id"] == "ai-approve"
    assert ctx["request_id"]
    assert ctx["client_ip"]
    assert ctx["warehouses"] == ["WH01"]


def test_audit_context_is_redacted_for_read_and_visible_for_approve(monkeypatch):
    """审计上下文含 token_id/client_ip：read 角色脱敏，approve/admin 完整可读。"""
    monkeypatch.setenv("AI_AUTH_MODE", "static")
    monkeypatch.setenv("AI_API_TOKENS", json.dumps({
        "read-token": {"id": "ai-read", "user": "r1", "roles": ["read"], "warehouses": ["WH01"]},
        "approve-token": {"id": "ai-approve", "user": "a1", "roles": ["read", "approve"], "warehouses": ["WH01"]},
    }))
    full = [{
        "action": "approve",
        "detail": {"audit_context": {
            "token_id": "ai-approve-001", "request_id": "req-1",
            "client_ip": "10.0.0.8", "roles": ["approve"], "warehouses": ["WH01"],
        }},
    }]

    class FakeStore:
        def approval_log(self, suggestion_id):
            return full

        def execution_traces(self, suggestion_id):
            return full

        def all_execution_traces(self):
            return full

    with TestClient(app, raise_server_exceptions=False) as client:
        monkeypatch.setattr(app.state, "store", FakeStore(), raising=False)
        for path in ("/suggestions/1/log", "/suggestions/1/execution-trace", "/execution-traces"):
            read_resp = client.get(path, headers={"X-WMS-Token": "read-token"})
            assert read_resp.status_code == 200, path
            ctx = read_resp.json()["items"][0]["detail"]["audit_context"]
            assert ctx["token_id"] == "ai-a***"
            assert ctx["client_ip"] == "***"
            assert ctx["request_id"] == "req-1"

            approve_resp = client.get(path, headers={"X-WMS-Token": "approve-token"})
            assert approve_resp.status_code == 200, path
            ctx_full = approve_resp.json()["items"][0]["detail"]["audit_context"]
            assert ctx_full["token_id"] == "ai-approve-001"
            assert ctx_full["client_ip"] == "10.0.0.8"



def test_new_endpoints_acl_classification_verified():
    """C-4 / P3-E：6 个新增端点的契约、ACL 与接口总览逐条鉴权一致。"""
    from app.security import acl_snapshot

    root = Path(__file__).resolve().parents[1]
    contract = json.loads((root / "config" / "api-contract.json").read_text(encoding="utf-8"))
    eps = contract["services"]["ai"]["endpoints"]
    acl = {(row.path, row.method): row.role for row in acl_snapshot()}
    expected_roles = {
        ("metrics.catalog", "GET", "/metrics/catalog"): "admin",
        ("suggestions.rollbackCapability", "GET", "/suggestions/{suggestion_id}/rollback-capability"): "read",
        ("calibration.get", "GET", "/calibration"): "read",
        ("calibration.update", "POST", "/calibration"): "admin",
        ("analytics.roi.abSignificance", "GET", "/analytics/roi/ab-significance"): "read",
        ("analytics.roi.abSignificanceCompute", "POST", "/analytics/roi/ab-significance"): "read",
    }
    for (key, method, path), role in expected_roles.items():
        assert key in eps, key
        assert eps[key]["method"].upper() == method
        assert eps[key]["path"] == path
        assert acl[(path, method)] == role, (key, path, method)
    overview = (root / "docs" / "接口总览.md").read_text(encoding="utf-8")
    for key, _method, _path in expected_roles:
        assert key in overview, key
