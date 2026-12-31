"""第101轮：执行通路启用期安全契约、EP1 可验证构造器与 L1 压测降级真值表。"""
from __future__ import annotations

import json
import re
from pathlib import Path

from app.agent import context_projection, ep1_message_builder, graph_execution_skeleton as ges
from app.agent.ep1_message_builder import build_ep1_verified_messages
from app.agent.graph_execution_skeleton import graph_execution_skeleton
from scripts.stress_l1_optional_backends import assert_synthetic_isolation

ROOT = Path(__file__).resolve().parents[1]
CFG = {
    "graph_execution_skeleton": {"enabled": True},
    "ep1_message_builder": {"enabled": True},
}
PARENT = "a" * 64
SAFETY = {
    "blocking": False,
    "fail_closed": False,
    "data_source": "real_mysql",
    "evidence_hash": "e" * 64,
    "requires_confirmation": True,
}


def _wide_graph() -> dict:
    tools = ["query_inventory", "stock_movements", "inventory_summary", "suggest_waves", "suggest_locations"]
    return {
        "id": "WIDE_PROBE",
        "required_node_ids": [f"n{i}" for i in range(5)],
        "nodes": [
            {"id": f"n{i}", "kind": "tool", "tool": t, "inputs": [], "outputs": [f"o{i}"]}
            for i, t in enumerate(tools)
        ],
        "edges": [],
    }


def test_subagent_tool_whitelist_and_recursion_forbidden():
    out = graph_execution_skeleton([], mode="plan_only", config=CFG)
    assert out["out_of_graph_tool_call_forbidden"] is True
    assert out["subagent_recursion_forbidden"] is True
    assert out["tool_execution_guard_required"] is True
    assert out["sql_readonly_whitelist_required"] is True
    assert out["audit_write_idempotent_outbox_required"] is True
    assert out["single_account_shared"] is True
    for layer in out["parallel_execution_layers"]:
        for c in layer["node_contracts"]:
            # tool 节点仅允许分配到的单个工具；gate 节点白名单为空（零工具，fail-closed）。
            assert c["allowed_tools"] == ([c["tool"]] if c["tool"] else [])
            assert c["out_of_graph_tool_call_forbidden"] is True
            assert c["spawn_subagent_allowed"] is False
            assert c["recursive_generation_forbidden"] is True
            assert c["tool_execution_guard_required"] is True
            assert c["sql_readonly_whitelist_required"] is True
            assert tuple(c["safety_summary_fields"]) == ges.SAFETY_SUMMARY_FIELDS


def test_parallel_degree_cap_and_clamp():
    clamped = graph_execution_skeleton(
        [], mode="plan_only",
        config={"graph_execution_skeleton": {"enabled": True, "max_parallel_agents": 99}},
    )
    assert clamped["parallel_degree_cap"] == ges.MAX_PARALLEL_AGENTS
    assert clamped["parallel_degree_cap_clamped"] is True
    exceed = graph_execution_skeleton([], mode="plan_only", config=CFG, graph=_wide_graph())
    assert exceed["channel_status"] == "parallel_degree_cap_exceeded"
    assert exceed["reason"] == "LAYER_WIDE_EXCEEDS_PARALLEL_DEGREE_CAP"
    assert exceed["parallel_subagents_dispatched"] == 0


def test_branch_fingerprint_binding_and_invalid_rejected():
    bad = graph_execution_skeleton([], mode="plan_only", config=CFG, parent_fingerprint_sha256="BAD")
    assert bad["channel_status"] == "branch_fingerprint_invalid_fail_closed"
    a = graph_execution_skeleton(
        [], mode="plan_only", config=CFG, session_id="s1", parent_fingerprint_sha256=PARENT
    )
    b = graph_execution_skeleton(
        [], mode="plan_only", config=CFG, session_id="s1", parent_fingerprint_sha256=PARENT
    )
    ca = a["parallel_execution_layers"][0]["node_contracts"][0]
    cb = b["parallel_execution_layers"][0]["node_contracts"][0]
    assert re.fullmatch(r"[0-9a-f]{16}", ca["branch_id"])
    assert ca["branch_id"] == cb["branch_id"]
    assert ca["parent_session_fingerprint_sha256"] == PARENT
    assert ca["subagent_fingerprint_anchor"]["attribution_only"] is True


def test_safety_summary_fields_preserved_under_truncation():
    payload = {
        "id": "n1", "kind": "tool", "tool": "query_inventory", "parallel_group": "",
        "inputs": [], "outputs": [],
        "blocking": True, "fail_closed": False, "data_source": "real_mysql",
        "evidence_hash": "a" * 64, "preconditions_excerpt": "X" * 300,
    }
    projected, truncated, _ = context_projection._project_node_summary(payload, 200)
    assert truncated is True
    for key in ("blocking", "fail_closed", "data_source", "evidence_hash"):
        assert key in projected
    assert "preconditions_excerpt" not in projected


def test_required_node_skip_blocked_and_no_subgraph_completion_claim():
    out = graph_execution_skeleton([], mode="plan_only", config=CFG)
    assert out["required_nodes_incomplete"] is True
    assert out["subgraph_completion_claim_allowed"] is False
    for marker in (
        {"tool": "query_inventory", "skipped": True},
        {"tool": "stock_movements", "status": "UNAVAILABLE"},
    ):
        blocked = graph_execution_skeleton([marker], mode="plan_only", config=CFG)
        assert blocked["channel_status"] == "required_node_skip_blocked"
        assert blocked["required_node_skip_blocked"] is True
        assert blocked["skipped_required_nodes"]


def test_ep1_message_builder_default_off_and_gates():
    msgs = [{"role": "user", "content": "查询库存"}]
    off = build_ep1_verified_messages(msgs)
    assert off["verification_status"] == "disabled_by_default"
    assert off["applied"] is False
    assert off["messages"] == msgs
    assert off["orchestrator_messages_unchanged"] is True
    bad = build_ep1_verified_messages(msgs, mode="bogus", config=CFG)
    assert bad["verification_status"] == "invalid_mode_fail_closed"
    gated = build_ep1_verified_messages(msgs, mode="verified_construct")
    assert gated["verification_status"] == "blocked_by_config_gate"


def test_ep1_message_builder_preserves_safety_without_full_results():
    calls = [{"id": "c1", "tool": "query_inventory"}, {"id": "c2", "tool": "stock_movements"}]
    results = {
        "c1": {**SAFETY, "blocking": True, "full_raw_rows": "SECRET_FULL_RESULT_MARKER_123456"},
        "c2": {**SAFETY, "full_raw_rows": "SECRET_OTHER_RESULT_MARKER_654321"},
    }
    out = build_ep1_verified_messages(
        [{"role": "user", "content": "查询库存"}], calls, results,
        mode="verified_construct", config=CFG,
    )
    assert out["verification_status"] == "verified_contract_ready_l1_only"
    assert out["applied"] is True
    assert out["full_tool_results_in_context"] is False
    payload = out["messages"][-1]["content"]
    assert "SECRET_FULL_RESULT_MARKER_123456" not in payload
    assert "SECRET_OTHER_RESULT_MARKER_654321" not in payload
    assert '"blocking":true' in payload
    assert '"fail_closed":false' in payload
    assert '"data_source":"real_mysql"' in payload
    assert '"auto_approval_allowed":false' in payload
    assert out["orchestrator_integrated"] is False
    assert out["runtime_enforced"] is False
    assert out["auto_approval_allowed"] is False


def test_ep1_message_builder_safety_missing_fail_closed():
    calls = [{"id": "c1", "tool": "query_inventory"}, {"id": "c2", "tool": "stock_movements"}]
    results = {"c1": {"blocking": True, "full_raw_rows": "SECRET"}, "c2": SAFETY}
    msgs = [{"role": "user", "content": "查询库存"}]
    out = build_ep1_verified_messages(msgs, calls, results, mode="verified_construct", config=CFG)
    assert out["verification_status"] == "safety_field_missing_fail_closed"
    assert "fail_closed" in out["missing_safety_fields"]
    assert out["applied"] is False
    assert out["messages"] == msgs


def test_l1_stress_report_degradation_and_isolation():
    report = json.loads((ROOT / "docs" / "ai-fulltest" / "L1_STRESS_OPTIONAL_BACKENDS.json").read_text(encoding="utf-8"))
    assert_synthetic_isolation(report)
    assert report["dataset_origin_disclosure"] == "SYNTHETIC_STRESS_L1_ONLY_NOT_SITE_EVIDENCE"
    cases = report["bnp_stress"]["cases"]
    assert [c["orders"] for c in cases] == [120, 200, 300, 500]
    for c in cases:
        assert c["proof_status"].startswith("proof_incomplete_")
        assert c["global_lower_bound_untouched"] is True
        assert c["optimality_claim"] is False
        assert c["ub_adopted_by_solver"] is False
    assert report["bnp_degradation"]["disabled_by_policy"]["proof_status"] == "disabled_by_policy"
    assert report["bnp_degradation"]["budget_exhausted"]["proof_status"].startswith("proof_incomplete_")
    cqr = report["cqr_aci_stress"]["cases"]
    assert cqr["sparse_95pct_zero"]["backend_status"] == "blocked_by_sparsity_guard"
    assert cqr["short_30d"]["backend_status"] == "blocked_by_statistical_power_gate"
    assert cqr["synthetic_origin_rejected"]["reason"] == "NON_REAL_DATASET_ORIGIN_REJECTED"
    assert all(v["interval_usable"] is False for k, v in cqr.items() if "interval_usable" in v)


def test_static_gate_locks_activation_contracts():
    gate = (ROOT / "scripts" / "check_solver_policy.py").read_text(encoding="utf-8")
    cfg = (ROOT / "config" / "agent_quality_eval.yaml").read_text(encoding="utf-8")
    assert "app.agent.ep1_message_builder" in gate
    assert '"required_node_skip_blocked": True' in gate
    assert '"safety_field_missing_fail_closed"' in gate
    assert "ep1_message_builder:\n  enabled: false" in cfg
