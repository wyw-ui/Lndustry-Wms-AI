"""第 82 轮：SOP G3/G4 静态门禁与路径一/二语义开关真值表。

底线锁定：图仍是 planning_reference_only 只读验证层，不驱动自主执行；
TwinValidator 的 UNAVAILABLE 显著披露、禁止自动放行；
release_allowed=false 与 G-1~G-5 现场签字门禁不变。
"""
from __future__ import annotations

import copy
import time
from pathlib import Path

from app.agent.sop_graph import load_sop_graphs, plan_sop, validate_all_sop_graphs, validate_sop_graph
from app.twin.validator import _max_snapshot_age_seconds, validate_suggestion_pre_approval

ROOT = Path(__file__).resolve().parents[1]
REAL_TOOLS = {
    "query_inventory", "stock_movements", "forecast_demand", "suggest_replenishment",
    "opcua_device_status", "suggest_waves", "run_simulation", "plan_mapf",
}


def _graph(sop_id: str) -> dict:
    _, graphs = load_sop_graphs()
    return copy.deepcopy(next(g for g in graphs if g["id"] == sop_id))


class _ReadOnlyAdapter:
    def __getattr__(self, name):
        raise AssertionError(f"TwinValidator 不得访问写方法: {name}")

    def pending_outbound_orders(self, **_kwargs):
        return ["order-1"]

    def list_locations(self, **_kwargs):
        return ["loc-1"]

    def device_records(self):
        return ["device-1"]


def _sim_result(makespan: float) -> dict:
    return {
        "data_source": {"orders": "real_snapshot", "locations": "real_snapshot", "devices": "real_snapshot"},
        "metrics": {"makespan_minutes": makespan, "skipped_orders": 0, "task_count": 3, "device_capacity": 2},
        "warnings": [],
    }


def test_sop_g3_g4_static_gates_and_enforcement_switch():
    result = validate_all_sop_graphs(REAL_TOOLS)
    assert result["valid"] is True and result["errors"] == []
    assert result["enforcement_mode"] == "planning_reference_only"
    assert result["runtime_enforced"] is False
    assert result["static_gates"] == [
        "G1_dependency_acyclic", "G2_tool_exists", "G3_data_flow_closed", "G4_pass_criteria_decidable",
    ]
    assert all(s["data_flow_closed"] and s["pass_criteria_decidable"] for s in result["sops"])

    # G3：引用未由任何前置节点 outputs 提供的输入 → fail-closed
    dangling_input = _graph("SHORTAGE_TO_REPLENISHMENT")
    dangling_input["nodes"][2]["inputs"] = ["ghost_output"]
    assert "G3 数据流未闭合" in "".join(validate_sop_graph(dangling_input, REAL_TOOLS)["errors"])

    # G3：非入口节点 inputs 为空 → fail-closed
    empty_input = _graph("WAVE_TO_TWIN_CHECK")
    empty_input["nodes"][2]["inputs"] = []
    assert "G3 数据流未闭合" in "".join(validate_sop_graph(empty_input, REAL_TOOLS)["errors"])

    # G3：同一 SOP 内同名产出 → 歧义 fail-closed
    duplicate_output = _graph("WAVE_TO_TWIN_CHECK")
    duplicate_output["nodes"][1]["outputs"] = ["inventory_snapshot"]
    assert "G3 数据流歧义" in "".join(validate_sop_graph(duplicate_output, REAL_TOOLS)["errors"])

    # G4：完成判据不是白名单机器谓词 → fail-closed
    for bad in ("", "人工看着办", "non_empty"):
        bad_predicate = _graph("SHORTAGE_TO_REPLENISHMENT")
        bad_predicate["nodes"][0]["pass_criteria_predicate"] = bad
        errs = "".join(validate_sop_graph(bad_predicate, REAL_TOOLS)["errors"])
        assert "G4 完成判据不可判定" in errs

    # 只读规划显式披露：非运行时强制契约
    plan = plan_sop(_graph("WAVE_TO_TWIN_CHECK"), ["inventory_snapshot"])
    assert plan["enforcement_mode"] == "planning_reference_only"
    assert plan["runtime_enforced"] is False
    assert plan["graph_contract_scope"] == "static_validation_and_read_only_planning"


def test_twin_snapshot_freshness_truth_table(monkeypatch):
    runner = lambda **_kw: _sim_result(120.0)
    adapter = _ReadOnlyAdapter()
    now = time.time()

    # 1) 实时读取自动带采集时刻，PASS 附带 snapshot_age_seconds / snapshot_captured_at
    fresh = validate_suggestion_pre_approval(
        {"estimated_wave_minutes": 150}, suggestion_type="wave",
        adapter=adapter, sim_runner=runner,
    )
    assert fresh["status"] == "PASS"
    assert fresh["evidence"]["snapshot_freshness"] == "fresh"
    assert fresh["evidence"]["snapshot_source"] == "live_read"
    assert isinstance(fresh["evidence"]["snapshot_age_seconds"], (int, float))
    assert fresh["evidence"]["snapshot_age_seconds"] <= 300
    assert fresh["evidence"]["snapshot_captured_at"]

    # 2) 超龄快照降级 UNAVAILABLE，绝不据此输出 PASS/BLOCKED
    stale = validate_suggestion_pre_approval(
        {"estimated_wave_minutes": 60}, suggestion_type="wave",
        snapshot={
            "orders": ["order-1"], "locations": ["loc-1"], "devices": ["device-1"],
            "captured_at": now - 600, "snapshot_source": "test_stale",
        },
        sim_runner=runner,
    )
    assert stale["status"] == "UNAVAILABLE" and stale["blocking"] is False
    assert stale["evidence"]["snapshot_freshness"] == "stale"
    assert "TWIN_SNAPSHOT_STALE" in stale["reasons"][0]

    # 3) 无采集时间戳 / 不可解析时间戳 → UNAVAILABLE，禁止伪造新鲜度
    for bad_ts in (None, "not-a-timestamp", True):
        snap = {"orders": ["o"], "locations": ["l"], "devices": ["d"]}
        if bad_ts is not None:
            snap["captured_at"] = bad_ts
        unverified = validate_suggestion_pre_approval(
            {"estimated_wave_minutes": 150}, suggestion_type="wave",
            snapshot=snap, sim_runner=runner,
        )
        assert unverified["status"] == "UNAVAILABLE"
        assert "TWIN_SNAPSHOT_AGE_UNVERIFIED" in unverified["reasons"][0]
        assert unverified["evidence"]["snapshot_age_seconds"] is None

    # 4) 阈值可通过参数收紧；非法/非正环境变量回退默认 300s
    tight = validate_suggestion_pre_approval(
        {"estimated_wave_minutes": 150}, suggestion_type="wave",
        snapshot={
            "orders": ["o"], "locations": ["l"], "devices": ["d"],
            "captured_at": now - 10,
        },
        sim_runner=runner, max_snapshot_age_seconds=5.0,
    )
    assert tight["status"] == "UNAVAILABLE" and "TWIN_SNAPSHOT_STALE" in tight["reasons"][0]
    monkeypatch.setenv("WMS_TWIN_MAX_SNAPSHOT_AGE_SECONDS", "0")
    assert _max_snapshot_age_seconds() == 300.0
    monkeypatch.setenv("WMS_TWIN_MAX_SNAPSHOT_AGE_SECONDS", "bad")
    assert _max_snapshot_age_seconds() == 300.0


def test_unavailable_top_level_disclosure_and_no_auto_execution():
    from app.main import app as fastapi_app
    from fastapi.testclient import TestClient

    with TestClient(fastapi_app) as client:
        graphs = client.get("/sop/graphs").json()
        assert graphs["valid"] is True
        assert graphs["enforcement_mode"] == "planning_reference_only"
        assert graphs["runtime_enforced"] is False
        plan = client.post("/sop/plan", json={
            "sop_id": "SHORTAGE_TO_REPLENISHMENT", "executed_nodes": ["inventory_snapshot"],
        }).json()
        assert plan["runtime_enforced"] is False

        pre = client.post("/twin/validate-suggestion", json={
            "suggestion_type": "replenishment",
            "content": {"on_hand": 1, "suggested_qty": 1, "projected_demand_during_lead_time": 10},
        })
        assert pre.status_code == 200
        assert pre.json()["twin_disclosure"]["severity"] == "CRITICAL_BLOCKED"
        assert pre.json()["twin_disclosure"]["auto_execution_allowed"] is False

        denied = client.post("/suggestions", json={
            "suggestion_type": "replenishment",
            "content": {"on_hand": 1, "suggested_qty": 1, "projected_demand_during_lead_time": 10},
        })
        assert denied.status_code == 422
        assert denied.json()["detail"]["twin_disclosure"]["severity"] == "CRITICAL_BLOCKED"

        created = client.post("/suggestions", json={
            "suggestion_type": "generic_note", "content": {"note": "人工复核草案"},
        })
        assert created.status_code == 201
        body = created.json()
        assert body["twin_validation"]["status"] == "UNAVAILABLE"
        assert body["twin_disclosure"]["severity"] == "WARNING_UNVERIFIED"
        assert body["twin_disclosure"]["auto_execution_allowed"] is False
        assert body["twin_disclosure"]["human_approval_required"] is True
        assert body["twin_disclosure"]["execution_eligibility"] == "pending_human_review"
        assert "未验证通过" in body["twin_disclosure"]["headline"]
        assert body["execution_policy"] == "audit_only_human_approval_required"

        gate = client.get("/release-gate").json()
        assert gate["release_allowed"] is False
        assert {"G-1", "G-2", "G-3", "G-4", "G-5"}.issubset(set(gate["blockers"]))
