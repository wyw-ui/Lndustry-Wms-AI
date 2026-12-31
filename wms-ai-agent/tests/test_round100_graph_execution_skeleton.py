"""第100轮：图引导多 Agent 执行骨架只读契约回归真值表（默认关闭、不点亮门禁）。"""
from __future__ import annotations

import json
from pathlib import Path

from app.agent.graph_execution_skeleton import (
    ENV_VAR,
    STRUCTURED_RESULT_FIELDS,
    graph_execution_skeleton,
)

ROOT = Path(__file__).resolve().parents[1]
CFG = {"graph_execution_skeleton": {"enabled": True}}


def _cyclic_graph() -> dict:
    return {
        "id": "CYCLIC_PROBE",
        "required_node_ids": ["a", "b"],
        "nodes": [
            {"id": "a", "kind": "tool", "tool": "query_inventory", "inputs": [], "outputs": ["x"]},
            {"id": "b", "kind": "tool", "tool": "stock_movements", "inputs": ["x"], "outputs": ["y"]},
        ],
        "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "a"}],
    }


def test_default_off_zero_behavior_change():
    assert graph_execution_skeleton([]) is None
    assert graph_execution_skeleton([], env={ENV_VAR: "off"}, config=CFG) is None


def test_invalid_mode_and_config_gate_fail_closed():
    bad = graph_execution_skeleton([], mode="bogus", config=CFG)
    assert bad is not None and bad["channel_status"] == "invalid_mode_fail_closed"
    assert bad["orchestrator_messages_unchanged"] is True
    assert bad["runtime_enforced"] is False
    gated = graph_execution_skeleton([], mode="plan_only")
    assert gated is not None and gated["channel_status"] == "blocked_by_config_gate"
    assert gated["orchestrator_messages_unchanged"] is True


def test_real_sop_topological_parallel_layers():
    out = graph_execution_skeleton([], mode="plan_only", config=CFG)
    assert out["channel_status"] == "skeleton_contract_ready_l1_only"
    assert out["sop_id"] == "SHORTAGE_TO_REPLENISHMENT"
    layers = out["parallel_execution_layers"]
    assert [layer["parallelizable_nodes"] for layer in layers] == [
        ["inventory_snapshot", "movement_evidence"],
        ["demand_forecast"],
        ["replenishment_proposal"],
        ["approval_audit"],
    ]
    for layer in layers:
        assert layer["intra_layer_dependency_count"] == 0
        assert layer["unmet_predecessors"] == {nid: [] for nid in layer["parallelizable_nodes"]}
    first = layers[0]["node_contracts"]
    assert [c["tool"] for c in first] == ["query_inventory", "stock_movements"]
    assert all(c["structured_result_required"] for c in first)
    assert first[0]["subagent_fingerprint_anchor"] == {
        "status": "attribution_unbound",
        "requires_parent_fingerprint_sha256": True,
    }


def test_executed_nodes_incremental_plan_no_fabrication():
    out = graph_execution_skeleton(
        [{"tool": "query_inventory"}, {"tool": "stock_movements"}],
        mode="plan_only",
        config=CFG,
    )
    assert out["executed_nodes"] == ["inventory_snapshot", "movement_evidence"]
    assert [layer["parallelizable_nodes"] for layer in out["parallel_execution_layers"]] == [
        ["demand_forecast"], ["replenishment_proposal"], ["approval_audit"],
    ]
    all_ids = {c["node_id"] for layer in out["parallel_execution_layers"] for c in layer["node_contracts"]}
    assert all_ids <= set(out["reachable_subgraph"]["node_ids"])
    assert "inventory_snapshot" not in all_ids


def test_subagent_fingerprint_parent_validation():
    bad = graph_execution_skeleton(
        [], mode="plan_only", config=CFG, session_id="s1", parent_fingerprint_sha256="BAD"
    )
    anchor_bad = bad["parallel_execution_layers"][0]["node_contracts"][0]["subagent_fingerprint_anchor"]
    assert anchor_bad["subagent_session_fingerprint"] is None
    good = graph_execution_skeleton(
        [], mode="plan_only", config=CFG, session_id="s1", parent_fingerprint_sha256="a" * 64
    )
    anchor = good["parallel_execution_layers"][0]["node_contracts"][0]["subagent_fingerprint_anchor"]
    assert len(anchor["subagent_session_fingerprint"]) == 64
    assert anchor["parent_session_fingerprint_sha256"] == "a" * 64
    assert anchor["attribution_only"] is True
    assert anchor["identity_authorization"] is False
    assert anchor["runtime_enforced"] is False
    good2 = graph_execution_skeleton(
        [], mode="plan_only", config=CFG, session_id="s1", parent_fingerprint_sha256="a" * 64
    )
    assert (
        good2["parallel_execution_layers"][0]["node_contracts"][0]["subagent_fingerprint_anchor"]
        ["subagent_session_fingerprint"] == anchor["subagent_session_fingerprint"]
    )


def test_message_injection_contract_does_not_leak_or_apply():
    secret = "SENSITIVE_FULL_TOOL_RESULT_MARKER"
    out = graph_execution_skeleton(
        [{"tool": "query_inventory"}],
        {str(0): secret},
        mode="message_injection_contract",
        config=CFG,
    )
    inject = out["proposed_message_injection_contract"]
    assert inject["full_tool_results_in_context"] is False
    assert inject["applied_to_live_messages"] is False
    assert secret not in json.dumps(inject, ensure_ascii=False)
    assert out["orchestrator_messages_unchanged"] is True
    assert out["orchestrator_context_consumed"] is False


def test_hard_boundaries_never_lit():
    out = graph_execution_skeleton([], mode="message_injection_contract", config=CFG)
    for key in (
        "ep1_orchestrator_integrated", "runtime_enforced", "auto_approval_allowed",
        "decision_usable", "release_allowed", "upgrade_ready", "evidence_chain_eligible",
    ):
        assert out[key] is False
    assert out["parallel_subagents_dispatched"] == 0
    assert out["tools_executed_by_skeleton"] == 0
    assert tuple(out["structured_result_schema"]) == STRUCTURED_RESULT_FIELDS
    assert len(out["site_unlock_prerequisites"]) >= 4


def test_cyclic_dag_fail_closed():
    out = graph_execution_skeleton([], mode="plan_only", config=CFG, graph=_cyclic_graph())
    assert out["channel_status"] == "dag_layer_integrity_fail_closed"
    assert out["reason"] == "empty_reachable_with_missing_required_nodes"
    assert out["parallel_subagents_dispatched"] == 0


def test_static_gate_locks_default_off_and_orchestrator_hook():
    gate = (ROOT / "scripts" / "check_solver_policy.py").read_text(encoding="utf-8")
    cfg = (ROOT / "config" / "agent_quality_eval.yaml").read_text(encoding="utf-8")
    orch = (ROOT / "app" / "agent" / "orchestrator.py").read_text(encoding="utf-8")
    assert "app.agent.graph_execution_skeleton" in gate
    assert "graph_execution_skeleton(executed)" in gate
    assert "graph_execution_skeleton:\n  enabled: false" in cfg
    assert "graph_execution_skeleton(executed)" in orch
