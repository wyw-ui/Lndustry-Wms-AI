"""第102轮第一道锁：子 Agent 结构化结论回收契约真值表（默认关闭、不派发、不点亮）。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from app.agent.graph_execution_skeleton import (
    REQUIRED_RESULT_RECOVERY_FIELDS,
    graph_execution_skeleton,
    validate_subagent_result_recovery,
)

ROOT = Path(__file__).resolve().parents[1]
CFG = {"graph_execution_skeleton": {"enabled": True}}
SOURCE_FINGERPRINT = {
    "request_id": "req-1",
    "client_ip": "127.0.0.1",
    "user_agent": "probe",
    "confirmed_at": "2026-12-31T00:00:00+00:00",
    "suggestion_id": "sug-1",
}
PARENT = hashlib.sha256(
    json.dumps(SOURCE_FINGERPRINT, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
).hexdigest()


def _contract():
    return graph_execution_skeleton(
        [], mode="plan_only", config=CFG, session_id="s1", parent_fingerprint_sha256=PARENT
    )


def _conclusions() -> list[dict]:
    out = []
    for layer in _contract()["parallel_execution_layers"]:
        for contract in layer["node_contracts"]:
            out.append({
                "branch_id": contract["branch_id"],
                "parent_session_fingerprint_sha256": PARENT,
                "blocking": False,
                "fail_closed": False,
                "evidence_hash": "e" * 64,
                "node_id": contract["node_id"],
                "subagent_session_fingerprint": contract["subagent_fingerprint_anchor"][
                    "subagent_session_fingerprint"
                ],
            })
    return out


def test_skeleton_declares_recovery_contract_without_dispatching():
    contract = _contract()
    assert contract["channel_status"] == "skeleton_contract_ready_l1_only"
    assert tuple(contract["required_result_recovery_fields"]) == REQUIRED_RESULT_RECOVERY_FIELDS
    assert contract["subagent_result_recovery_schema_enforced"] is False
    assert contract["parallel_subagents_dispatched"] == 0
    assert contract["tools_executed_by_skeleton"] == 0


def test_all_valid_conclusions_accepted_l1_only():
    contract = _contract()
    conclusions = _conclusions()
    out = validate_subagent_result_recovery(conclusions, contract)
    assert len(conclusions) == out["contract_branch_count"] == 5
    assert out["recovery_status"] == "all_accepted_l1_only"
    assert out["accepted_branch_count"] == 5
    assert out["rejected_branch_count"] == 0
    assert out["blocking_accepted_count"] == 0
    assert out["fail_closed_accepted_count"] == 0
    assert out["orchestrator_messages_unchanged"] is True
    for key in (
        "orchestrator_context_consumed",
        "subagent_result_recovery_schema_enforced", "subgraph_completion_claim_allowed",
        "runtime_enforced", "auto_approval_allowed", "decision_usable", "release_allowed",
        "upgrade_ready", "evidence_chain_eligible",
    ):
        assert out[key] is False
    assert out["human_approval_required"] is True
    assert out["requires_confirmation"] is True
    assert out["parallel_subagents_dispatched"] == 0
    assert out["tools_executed_by_skeleton"] == 0


@pytest.mark.parametrize("field", list(REQUIRED_RESULT_RECOVERY_FIELDS))
def test_missing_any_required_field_rejects(field):
    conclusions = _conclusions()
    del conclusions[0][field]
    out = validate_subagent_result_recovery(conclusions, _contract())
    assert out["recovery_status"] == "partial_or_full_rejected_fail_closed"
    assert out["accepted_branch_count"] == 4
    assert out["rejected_branch_count"] == 1
    assert out["rejected"][0]["reason"] == "result_recovery_rejected"
    assert out["rejected"][0]["missing_required_fields"] == [field]


def test_unauthorized_and_duplicate_branch_rejected():
    contract = _contract()
    forged = _conclusions()
    forged[0]["branch_id"] = "f" * 16
    forged[1] = dict(forged[2])
    out = validate_subagent_result_recovery(forged, contract)
    reasons = [r["reason"] for r in out["rejected"]]
    assert reasons == ["unauthorized_branch_rejected", "duplicate_branch_rejected"]
    assert out["accepted_branch_count"] == 3


def test_parent_fingerprint_mismatch_and_origin_rejected():
    contract = _contract()
    mismatched = _conclusions()
    mismatched[0]["parent_session_fingerprint_sha256"] = "b" * 64
    out = validate_subagent_result_recovery(mismatched, contract)
    assert out["rejected"][0]["reason"] == "parent_fingerprint_mismatch_rejected"
    good = validate_subagent_result_recovery(
        _conclusions(), contract, parent_fingerprint_source=SOURCE_FINGERPRINT
    )
    assert good["parent_fingerprint_origin_verified"] is True
    assert good["recovery_status"] == "all_accepted_l1_only"
    bad = validate_subagent_result_recovery(
        _conclusions(), contract, parent_fingerprint_source={**SOURCE_FINGERPRINT, "suggestion_id": "other"}
    )
    assert bad["recovery_status"] == "parent_fingerprint_origin_rejected"
    assert bad["parent_fingerprint_origin_verified"] is False
    assert bad["accepted_conclusions"] == []


def test_safety_flag_type_and_evidence_hash_rejected():
    contract = _contract()
    cases = _conclusions()
    cases[0]["blocking"] = "false"
    cases[1]["fail_closed"] = 0
    cases[2]["evidence_hash"] = "E" * 64
    out = validate_subagent_result_recovery(cases, contract)
    assert [r["reason"] for r in out["rejected"]] == [
        "safety_flag_type_invalid_rejected",
        "safety_flag_type_invalid_rejected",
        "evidence_hash_invalid_rejected",
    ]
    assert out["accepted_branch_count"] == 2


def test_node_id_and_subagent_fingerprint_mismatch_rejected():
    contract = _contract()
    cases = _conclusions()
    cases[0]["node_id"] = "fabricated_node"
    cases[1]["subagent_session_fingerprint"] = "f" * 64
    out = validate_subagent_result_recovery(cases, contract)
    assert [r["reason"] for r in out["rejected"]] == [
        "node_id_mismatch_rejected",
        "subagent_fingerprint_mismatch_rejected",
    ]


def test_invalid_contract_and_empty_conclusions_fail_closed():
    contract = _contract()
    assert validate_subagent_result_recovery([], contract)["recovery_status"] == "no_conclusions_fail_closed"
    assert validate_subagent_result_recovery(_conclusions(), None)["recovery_status"] == "no_contract_fail_closed"
    assert validate_subagent_result_recovery(_conclusions(), {"channel_status": "off"})[
        "recovery_status"
    ] == "invalid_contract_fail_closed"
    assert validate_subagent_result_recovery({"branch_id": "a" * 16}, contract)[
        "recovery_status"
    ] == "invalid_conclusions_fail_closed"


def test_static_gate_locks_recovery_contract():
    gate = (ROOT / "scripts" / "check_solver_policy.py").read_text(encoding="utf-8")
    assert "REQUIRED_RESULT_RECOVERY_FIELDS" in gate
    assert "validate_subagent_result_recovery" in gate
    assert '"required_result_recovery_fields"' in gate
