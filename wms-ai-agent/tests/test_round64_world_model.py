"""第 64 轮：仓库世界模型分层边界与 Physical ≠ Digital 差异对账回归门禁。"""
from __future__ import annotations

import yaml
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_world_model_contract_matches_source_and_ci():
    from app.twin.world_model import (
        ACCEPTED_REAL_SOURCES, DIVERGENCE_TYPES, LAYER_BOUNDARY, NON_REAL_SOURCES,
        world_model_status,
    )
    from scripts.check_algorithm_contract import check

    wm = yaml.safe_load((ROOT / "config" / "world_model_contract.yaml").read_text(encoding="utf-8"))
    status = world_model_status()
    assert wm["layer_boundary"] == LAYER_BOUNDARY
    div = wm["physical_digital_divergence"]
    assert div["divergence_types"] == list(DIVERGENCE_TYPES)
    assert div["accepted_real_sources"] == list(ACCEPTED_REAL_SOURCES)
    assert div["non_real_sources"] == list(NON_REAL_SOURCES)
    assert div["source_truth"] == status["divergence_policy"]["source_truth"]
    assert wm["prediction_feedback_loop"]["dock_capacity_truth"] == status["prediction_feedback_loop"]["dock_capacity_truth"]
    assert wm["prediction_feedback_loop"]["simulation_purpose_truth"] == status["prediction_feedback_loop"]["simulation_purpose_truth"]
    assert not (set(ACCEPTED_REAL_SOURCES) & set(NON_REAL_SOURCES))
    assert div["blocking"] is True and div["fail_closed"] is True
    assert div["suggestion_center_whitelisted"] is False
    assert div["auto_approve_allowed"] is False
    assert div["write_to_wms_business_tables"] is False
    assert status["prediction_feedback_loop"]["calibrated"] is False
    assert status["prediction_feedback_loop"]["real_execution_feedback"] == "not_connected"
    assert status["memory_and_prediction"]["historical_state_store"] == "not_built"
    assert status["memory_and_prediction"]["temporal_pattern_mining"] == "not_built"
    assert check() == []


def test_physical_digital_divergence_blocks_location_and_pallet_conflict():
    from app.twin.world_model import evaluate_physical_digital_divergence

    for obs, wms, kind in (
        (
            {"source": "real", "location_code": "A03", "pallet_id": "Pallet-1028"},
            {"location_code": "A04", "pallet_id": "Pallet-1028"},
            "physical_location_conflict",
        ),
        (
            {"source": "real", "location_code": "A03", "pallet_id": "Pallet-1029"},
            {"location_code": "A03", "pallet_id": "Pallet-1028"},
            "physical_pallet_conflict",
        ),
    ):
        res = evaluate_physical_digital_divergence(obs, wms)
        assert res["divergence_detected"] is True
        assert res["divergence_type"] == kind
        assert res["blocking"] is True and res["fail_closed"] is True
        assert res["suggestion_center_whitelisted"] is False
        assert res["auto_approve_allowed"] is False
        assert res["write_to_wms_business_tables"] is False


def test_blocking_event_fixed_fields_cannot_be_overridden():
    from app.twin.world_model import _blocking_event

    ev = _blocking_event(
        "physical_location_conflict", "测试阻断", blocking=False, fail_closed=False,
        auto_approve_allowed=True, suggestion_center_whitelisted=True,
        write_to_wms_business_tables=True,
    )
    assert ev["blocking"] is True and ev["fail_closed"] is True
    assert ev["auto_approve_allowed"] is False
    assert ev["suggestion_center_whitelisted"] is False
    assert ev["write_to_wms_business_tables"] is False


def test_rejection_reason_lists_all_accepted_real_sources():
    from app.twin.world_model import ACCEPTED_REAL_SOURCES, evaluate_physical_digital_divergence

    res = evaluate_physical_digital_divergence(
        {"source": "unknown", "location_code": "A03", "pallet_id": "P1"},
        {"location_code": "A04", "pallet_id": "P1"},
    )
    assert res["divergence_type"] == "source_not_explicitly_declared"
    for src in ACCEPTED_REAL_SOURCES:
        assert src in res["reason"]


def test_declared_real_sources_match_opcua_adapter_truth():
    """适配层 OpcUaSignalAdapter.read_status 显式声明的 4 种 real 来源均须按真实观测对账。"""
    from app.twin.world_model import evaluate_physical_digital_divergence

    for src in ("real", "real_http", "opc_ua_real", "real_opc_ua"):
        res = evaluate_physical_digital_divergence(
            {"source": src, "location_code": "A03", "pallet_id": "Pallet-1028"},
            {"location_code": "A04", "pallet_id": "Pallet-1028"},
        )
        assert res["divergence_type"] == "physical_location_conflict"
        assert res["blocking"] is True


def test_non_real_source_never_becomes_physical_fact():
    from app.twin.world_model import evaluate_physical_digital_divergence

    for src in ("", "unknown", "simulation", "sample", "unconnected"):
        res = evaluate_physical_digital_divergence(
            {"source": src, "location_code": "A03", "pallet_id": "Pallet-1028"},
            {"location_code": "A04", "pallet_id": "Pallet-1028"},
        )
        assert res["divergence_detected"] is True
        assert res["divergence_type"] == "source_not_explicitly_declared"
        assert res["blocking"] is True and res["fail_closed"] is True
        assert res["suggestion_center_whitelisted"] is False
        assert res["declared_source"] == (src or "unknown")


def test_consistent_declared_real_still_audit_only():
    from app.twin.world_model import evaluate_physical_digital_divergence

    res = evaluate_physical_digital_divergence(
        {"source": "real", "location_code": "A03", "pallet_id": "Pallet-1028"},
        {"location_code": "A03", "pallet_id": "Pallet-1028"},
    )
    assert res["divergence_detected"] is False
    assert res["blocking"] is False
    assert res["auto_approve_allowed"] is False
    assert res["write_to_wms_business_tables"] is False
    assert "不构成现场精度认证" in res["reason"]
    from app.twin.world_model import ACCEPTED_REAL_SOURCES
    for src in ACCEPTED_REAL_SOURCES:
        assert src in res["reason"]


def test_world_model_readonly_endpoints():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    r = client.get("/twin/world-model")
    assert r.status_code == 200
    body = r.json()
    assert body["principle"] == "Physical World ≠ Digital Record"
    assert body["layer_boundary"]["self_built_slam"] is False
    assert body["layer_boundary"]["direct_fleet_dispatch"] is False
    assert body["prediction_feedback_loop"]["calibrated"] is False
    assert body["prediction_feedback_loop"]["write_back_to_wms"] is False
    r2 = client.post(
        "/twin/world-model/reconcile",
        json={
            "observation": {"source": "real", "location_code": "A03", "pallet_id": "Pallet-1028"},
            "wms_record": {"location_code": "A04", "pallet_id": "Pallet-1028"},
        },
    )
    assert r2.status_code == 200
    assert r2.json()["divergence_type"] == "physical_location_conflict"
    assert r2.json()["blocking"] is True
