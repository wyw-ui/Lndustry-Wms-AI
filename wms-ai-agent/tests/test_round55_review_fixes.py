"""第 55 轮：逐条核对「不能认可的最正确宣称」P0-1~P0-8 与专项建议的可执行回归。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
import yaml

AGENT_ROOT = Path(__file__).resolve().parents[1]
ROOT = AGENT_ROOT.parent
sys_path_inserted = False


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


STATE = _load("_r55_audit_state", AGENT_ROOT / "app" / "audit" / "state.py")
CONTRACT_GEN = _load("_r55_contract_gen", AGENT_ROOT / "scripts" / "generate_contract_clients.py")
WRITE_CHECK = _load("_r55_write_check", AGENT_ROOT / "scripts" / "check_write_tool_contract.py")


def test_p01_state_machine_single_source_of_truth_and_all_illegal_transitions():
    """P0-1：app/audit/state.py 是唯一真源；契约/前端常量/接口总览/文档全部派生且断言非法迁移。"""
    contract = json.loads((AGENT_ROOT / "config" / "api-contract.json").read_text(encoding="utf-8"))
    expected = CONTRACT_GEN.build_audit_state_machine_contract()
    assert contract["auditStateMachine"] == expected
    assert expected["sourceOfTruth"] == "app/audit/state.py"
    assert expected["failedRetryTarget"] == STATE.PENDING
    assert expected["failedRetryRequiresManualReapproval"] is True
    assert CONTRACT_GEN.assert_illegal_transitions(expected) == []
    assert CONTRACT_GEN.check_state_machine_doc_drift() == []
    assert CONTRACT_GEN.check_drift(contract) == 0

    ts = (ROOT / "Web" / "src" / "api" / "wms" / "contract.generated.ts").read_text(encoding="utf-8")
    assert "export const AUDIT_STATE_MACHINE" in ts
    assert "export function isAllowedAuditTransition" in ts
    assert '"failedRetryTarget": "pending"' in ts
    doc = (AGENT_ROOT / "docs" / "接口总览.md").read_text(encoding="utf-8")
    assert "| `failed` | `retry` | `pending` |" in doc
    assert "禁止 `failed → retry → approved`" in doc
    # 文档生成器不得再硬编码旧口径
    builder = (AGENT_ROOT / "scripts" / "docgen" / "build_doc.py").read_text(encoding="utf-8")
    assert "_audit_state_flow_line()" in builder
    assert "failed → retry → approved（重新审批）" not in builder
    # 非法迁移逐条断言
    with pytest.raises(STATE.AuditConflict):
        STATE.transition(STATE.FAILED, "approve")
    with pytest.raises(STATE.AuditConflict):
        STATE.transition(STATE.EXECUTED, "retry")
    with pytest.raises(STATE.AuditConflict):
        STATE.transition(STATE.CANCELLED, "retry")
    for terminal in (STATE.REJECTED, STATE.ROLLED_BACK, STATE.CANCELLED):
        assert STATE.ALLOWED_TRANSITIONS[terminal] == {}


def test_p02_write_tool_side_effect_contract_and_refresh_total_policy():
    """P0-2：每个写端点声明副作用级别/幂等/审批/补偿/范围/重试策略；refreshTotal 禁自动重试。"""
    assert WRITE_CHECK.check() == []
    spec = yaml.safe_load((AGENT_ROOT / "config" / "write_tool_contract.yaml").read_text(encoding="utf-8"))
    endpoints = spec["endpoints"]
    assert len(endpoints) == 16
    refresh = endpoints["wmsInventory.refreshTotal"]
    assert refresh["side_effect_level"] == "non_idempotent_overwrite"
    assert refresh["idempotent"] is False
    assert refresh["retry_policy"] == "never_auto_retry"
    assert refresh["forbidden_for_ai"] is True
    assert "备份 wms_inventory" in refresh["compensation"]
    assert endpoints["wmsAiExecution.create"]["idempotent"] is True
    assert endpoints["wmsAiExecution.create"]["approval_required"] is True
    for name, row in endpoints.items():
        assert row["timezone"] == "WMS_DECISION_TIMEZONE", name
        assert set(row["scope_required"]) == {"warehouse_codes", "user_id", "roles"}, name
        assert row["compensation"], name
    cross = spec["cross_system_consistency"]
    assert "uncertain" in cross["timeout_policy"]
    assert "postcheck" in cross["write_after_check"]


def test_p03_scope_audit_context_and_warehouse_isolation():
    """P0-3：审计上下文记录 user/role/warehouse/scope，且无仓库维度查询与越权交集均 fail-closed。"""
    from app.security import merge_query_scope

    security_src = (AGENT_ROOT / "app" / "security.py").read_text(encoding="utf-8")
    main_src = (AGENT_ROOT / "app" / "main.py").read_text(encoding="utf-8")
    assert '"scope": dict(data_scope)' in security_src
    assert 'audit_ctx["query_scope"] = dict(effective_scope)' in main_src

    class _Principal:
        token_id = "tok"
        user = "operator"
        roles = {"read"}
        warehouses = ["ck1", "ck2"]

        def allows_warehouse(self, code):
            return code in self.warehouses

    class _Req:
        state = type("State", (), {"principal": _Principal()})()

    merged = merge_query_scope({"warehouse_codes": ["ck2"], "user_id": "spoofed"}, _Req())  # type: ignore[arg-type]
    assert merged["warehouse_codes"] == ["ck2"]
    assert merged["user_id"] == "operator"
    assert merged["roles"] == ["read"]
    with pytest.raises(Exception) as exc:
        merge_query_scope({"warehouse_codes": ["ck9"]}, _Req())  # type: ignore[arg-type]
    assert "越权" in str(exc.value)

    sql_src = (AGENT_ROOT / "app" / "adapters" / "sql_adapter.py").read_text(encoding="utf-8")
    assert "未配置仓库维度，无法应用数据权限过滤，已拒绝执行" in sql_src
    assert "仓库数据范围为空白名单，已拒绝执行" in sql_src


def test_p06_order_vs_task_abnormal_statuses_keeps_9_as_normal_terminal():
    """P0-6：出库单正常终态 9 不被判为异常，任务异常状态仍独立覆盖 9。"""
    params = yaml.safe_load((AGENT_ROOT / "config" / "algorithm_params.yaml").read_text(encoding="utf-8"))
    fulfillment = params["fulfillment"]
    assert 9 not in fulfillment["order_abnormal_statuses"]
    assert 9 in fulfillment["task_abnormal_statuses"]
    assert "abnormal_statuses" in fulfillment and 9 not in fulfillment["abnormal_statuses"]
    src = (AGENT_ROOT / "app" / "algorithms" / "intelligence.py").read_text(encoding="utf-8")
    assert "order_abnormal_statuses.discard(9)" in src


def test_p05_p07_p08_honest_boundaries_and_release_gate_default_false():
    """P0-5/P0-7/P0-8：无「最正确」宣称；本地样例精度、source 语义、覆盖边界与发布门禁口径诚实。"""
    alg = yaml.safe_load((AGENT_ROOT / "config" / "algorithm_contract.yaml").read_text(encoding="utf-8"))
    assert alg["forecast"]["mape_degrade_threshold"] == 50.0
    assert alg["forecast"]["decision_usable_when_degraded"] is False
    assert alg["forecast"]["interval_display_policy"] == "hide_when_decision_unusable"
    assert alg["forecast"]["local_sample_mape_pct"] == 21.5
    assert alg["forecast"]["local_sample_wmape_pct"] == 18.7
    assert alg["forecast"]["global_decision_usable"] is False
    assert alg["wave"]["auto_is_optimal"] is False
    assert alg["wave"]["weight_calibrated"] is False
    assert alg["simulation"]["multi_layer_mapf"] is False
    assert alg["release_gate"]["default_release_allowed"] is False

    gate = json.loads((AGENT_ROOT / "config" / "release_gate.json").read_text(encoding="utf-8"))
    assert all(g["status"] == "BLOCKED" and g["signed_by"] is None for g in gate["gates"])

    exclusions = json.loads((ROOT / "Web" / "scripts" / "options_api_sfc_exclusions.json").read_text(encoding="utf-8"))
    assert len(exclusions["files"]) == 7
    zero_gate = (ROOT / "Web" / "scripts" / "check_frontend_debt_zero.mjs").read_text(encoding="utf-8")
    frontend_gate = (ROOT / "Web" / "scripts" / "frontend-gate.mjs").read_text(encoding="utf-8")
    assert "coverage_boundary=options_api_${excludedCount}_excluded_from_tsc;ts7_not_rerun;human_signoff_pending;lint_and_tsc_only" in zero_gate
    assert "[coverage-boundary]" in frontend_gate
