"""第 81 轮：SOP DAG 静态契约 + 数字孪生在线只读验证关卡真值表。

底线锁定：不改变 release_allowed=false / G-1~G-5 签字门禁，不扩大单账号执行权限，
TwinValidator 只做阻断与披露，证据不足显式 UNAVAILABLE 不伪称通过。
"""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from app.agent.sop_graph import load_sop_graphs, plan_sop, validate_all_sop_graphs, validate_sop_graph
from app.twin.validator import validate_suggestion_pre_approval

ROOT = Path(__file__).resolve().parents[1]
REAL_TOOLS = {
    "query_inventory", "stock_movements", "forecast_demand", "suggest_replenishment",
    "opcua_device_status", "suggest_waves", "run_simulation", "plan_mapf",
}


def _graph(sop_id: str) -> dict:
    _, graphs = load_sop_graphs()
    return copy.deepcopy(next(g for g in graphs if g["id"] == sop_id))


def test_sop_graphs_static_contract_and_plan():
    result = validate_all_sop_graphs(REAL_TOOLS)
    assert result["valid"] is True and result["errors"] == []
    assert len(result["sops"]) == 2
    assert all(sop["valid"] for sop in result["sops"])

    # 真值表：环 / 未注册工具 / 悬空边 / 必需节点不可达 / 并行组内有依赖 → 全部 fail-closed
    cyclic = _graph("SHORTAGE_TO_REPLENISHMENT")
    cyclic["edges"].append({"from": "approval_audit", "to": "inventory_snapshot"})
    assert "环" in "".join(validate_sop_graph(cyclic, REAL_TOOLS)["errors"])

    unknown_tool = _graph("WAVE_TO_TWIN_CHECK")
    unknown_tool["nodes"][0]["tool"] = "not_registered_tool"
    assert "未注册工具" in "".join(validate_sop_graph(unknown_tool, REAL_TOOLS)["errors"])

    dangling = _graph("WAVE_TO_TWIN_CHECK")
    dangling["edges"].append({"from": "wave_candidate", "to": "ghost_node"})
    assert "悬空边" in "".join(validate_sop_graph(dangling, REAL_TOOLS)["errors"])

    unreachable = _graph("WAVE_TO_TWIN_CHECK")
    unreachable["edges"] = [e for e in unreachable["edges"] if e["to"] != "twin_validation"]
    for nid in ("loop_a", "loop_b"):
        unreachable["nodes"].append({
            "id": nid, "kind": "audit_gate", "tool": "",
            "preconditions": "p", "pass_criteria": "c", "failure_branch": "f",
        })
    unreachable["edges"] += [
        {"from": "loop_a", "to": "loop_b"},
        {"from": "loop_b", "to": "loop_a"},
        {"from": "loop_b", "to": "twin_validation"},
    ]
    assert "不可达" in "".join(validate_sop_graph(unreachable, REAL_TOOLS)["errors"])

    bad_parallel = _graph("SHORTAGE_TO_REPLENISHMENT")
    bad_parallel["nodes"][2]["parallel_group"] = "evidence"  # demand_forecast 依赖 movement_evidence
    assert "无法并行" in "".join(validate_sop_graph(bad_parallel, REAL_TOOLS)["errors"])

    # 只读规划：覆盖度、并行就绪组、剩余必需节点
    plan = plan_sop(_graph("WAVE_TO_TWIN_CHECK"), ["inventory_snapshot"])
    assert plan["coverage_complete"] is False
    assert plan["ready_nodes"] == ["device_status", "wave_candidate"]
    assert plan["parallel_ready_groups"]["evidence"] == ["device_status"]
    assert "twin_validation" in plan["unmet_predecessors"]
    full = plan_sop(_graph("WAVE_TO_TWIN_CHECK"), [n["id"] for n in _graph("WAVE_TO_TWIN_CHECK")["nodes"]])
    assert full["coverage_complete"] is True and full["missing_required_nodes"] == []


class _ReadOnlyAdapter:
    """只暴露只读查询方法；任何写入属性访问都会抛错，证明 TwinValidator 纯只读。"""

    def __getattr__(self, name):
        raise AssertionError(f"TwinValidator 不得访问写方法: {name}")

    def pending_outbound_orders(self, **_kwargs):
        return ["order-1"]

    def list_locations(self, **_kwargs):
        return ["loc-1"]

    def device_records(self):
        return ["device-1"]


def _sim_result(makespan: float, *, skipped: int = 0) -> dict:
    return {
        "data_source": {"orders": "real_snapshot", "locations": "real_snapshot", "devices": "real_snapshot"},
        "metrics": {"makespan_minutes": makespan, "skipped_orders": skipped, "task_count": 3, "device_capacity": 2},
        "warnings": [],
    }


def test_twin_validator_truth_table_and_readonly():
    # 1) 已有物理诊断阻断：确定性 BLOCKED，不调用 SimPy
    r = validate_suggestion_pre_approval(
        {"data": [{"wave_index": 1, "physical_diagnostics": {"blocking": True}}]},
        suggestion_type="wave",
    )
    assert r["status"] == "BLOCKED" and r["blocking"] is True
    assert "PHYSICAL_DIAGNOSTICS_BLOCKING" in r["reasons"][0]

    # 2) SimPy 真实快照下界：建议完工早于物理下界 → BLOCKED；否则 PASS
    runner = lambda **_kw: _sim_result(120.0)
    blocked = validate_suggestion_pre_approval(
        {"estimated_wave_minutes": 60}, suggestion_type="wave",
        adapter=_ReadOnlyAdapter(), sim_runner=runner,
    )
    assert blocked["status"] == "BLOCKED" and blocked["engine"] == "simpy"
    assert "TWIN_SIMPY_COMPLETION_BELOW_PHYSICAL_FLOOR" in blocked["reasons"][0]
    passed = validate_suggestion_pre_approval(
        {"estimated_wave_minutes": 150}, suggestion_type="wave",
        adapter=_ReadOnlyAdapter(), sim_runner=runner,
    )
    assert passed["status"] == "PASS" and passed["verified"] is True
    assert passed["evidence"]["makespan_minutes"] == 120.0

    # 3) 快照/模型/跳过订单不可用 → UNAVAILABLE，绝不伪称 PASS
    assert validate_suggestion_pre_approval(
        {"estimated_wave_minutes": 60}, suggestion_type="wave",
        adapter=_ReadOnlyAdapter(), sim_runner=lambda **_kw: _sim_result(120.0, skipped=1),
    )["status"] == "UNAVAILABLE"
    assert validate_suggestion_pre_approval(
        {"estimated_wave_minutes": 60}, suggestion_type="wave",
        adapter=_ReadOnlyAdapter(), sim_runner=lambda **_kw: (_ for _ in ()).throw(RuntimeError("boom")),
    )["status"] == "UNAVAILABLE"
    assert validate_suggestion_pre_approval(
        {"estimated_wave_minutes": 60}, suggestion_type="wave", snapshot={"orders": [], "devices": ["d"], "locations": ["l"]},
    )["status"] == "UNAVAILABLE"

    # 4) 库位跨层 / 补货提前期真值表
    cross_blocked = validate_suggestion_pre_approval(
        {"from_layer_no": 1, "to_layer_no": 3, "lift_available": False}, suggestion_type="location")
    assert cross_blocked["status"] == "BLOCKED"
    assert "TWIN_CROSS_LAYER_LIFT_UNAVAILABLE" in cross_blocked["reasons"][0]
    assert validate_suggestion_pre_approval(
        {"from_layer_no": 1, "to_layer_no": 3, "lift_available": True}, suggestion_type="location"
    )["status"] == "PASS"
    assert validate_suggestion_pre_approval({"from_layer_no": 1}, suggestion_type="location")["status"] == "UNAVAILABLE"

    short = validate_suggestion_pre_approval(
        {"on_hand": 10, "suggested_qty": 5, "projected_demand_during_lead_time": 20},
        suggestion_type="replenishment")
    assert short["status"] == "BLOCKED" and "TWIN_REPLENISHMENT_LEADTIME_SHORTAGE" in short["reasons"][0]
    assert validate_suggestion_pre_approval(
        {"on_hand": 10, "suggested_qty": 15, "projected_demand_during_lead_time": 20},
        suggestion_type="replenishment"
    )["status"] == "PASS"
    assert validate_suggestion_pre_approval({"on_hand": 10}, suggestion_type="replenishment")["status"] == "UNAVAILABLE"
    assert validate_suggestion_pre_approval({"foo": "bar"}, suggestion_type="unknown")["status"] == "UNAVAILABLE"


def test_readonly_endpoints_and_three_bottom_lines():
    from app.main import app as fastapi_app
    from fastapi.testclient import TestClient

    with TestClient(fastapi_app) as client:
        assert client.get("/sop/graphs").json()["valid"] is True
        plan = client.post("/sop/plan", json={
            "sop_id": "SHORTAGE_TO_REPLENISHMENT", "executed_nodes": ["inventory_snapshot"],
        }).json()
        assert plan["coverage_complete"] is False

        # 只读预检端点：UNAVAILABLE 显式披露
        pre = client.post("/twin/validate-suggestion", json={
            "suggestion_type": "replenishment",
            "content": {"on_hand": 1, "suggested_qty": 1, "projected_demand_during_lead_time": 10},
        })
        assert pre.status_code == 200 and pre.json()["status"] == "BLOCKED"

        # 建议中心前置验证：确定性物理不可行 422 阻断
        denied = client.post("/suggestions", json={
            "suggestion_type": "replenishment",
            "content": {"on_hand": 1, "suggested_qty": 1, "projected_demand_during_lead_time": 10},
        })
        assert denied.status_code == 422
        assert denied.json()["detail"]["error"] == "TWIN_VALIDATION_BLOCKED"

        # 无适用物理模型 → 仅披露 UNAVAILABLE，允许按既有人工审批路径登记
        created = client.post("/suggestions", json={
            "suggestion_type": "generic_note", "content": {"note": "人工复核草案"},
        })
        assert created.status_code == 201
        assert created.json()["twin_validation"]["status"] == "UNAVAILABLE"

        # 底线一：release_allowed 与 G-1~G-5 门禁未被路径一/二改动
        gate = client.get("/release-gate").json()
        assert gate["release_allowed"] is False
        assert {"G-1", "G-2", "G-3", "G-4", "G-5"}.issubset(set(gate["blockers"]))
