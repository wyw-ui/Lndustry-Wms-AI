"""第95轮：复核意见的契约化预备回归真值表。

锁定四件事：
1. 子 Agent 归因指纹与单账号共享审计流 session_fingerprint_sha256 严格同口径；
2. 渐进披露 schema 就绪是 SOP 切 enforce 的前置条件（不得只切 enforce）；
3. 有界列生成仅改进可行上界、绝不抬升下界或虚报最优；
4. 序列共形只读原型显式披露在线保证语义，不点亮 decision_usable。
"""
from __future__ import annotations

import sys
import time
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.agent.subagent_attribution import build_subagent_fingerprint  # noqa: E402
from app.audit.api import fingerprint_hash  # noqa: E402


def test_subagent_fingerprint_matches_audit_stream_hash_convention():
    parent_payload = {
        "session_id": "sess-95",
        "client_ip": "127.0.0.1",
        "user_agent": "test-agent",
    }
    parent_hash = fingerprint_hash(parent_payload)
    out = build_subagent_fingerprint("sess-95", parent_hash, "node-a", "suggest_waves")
    canonical = {
        "schema_version": out["schema_version"],
        "session_id": "sess-95",
        "parent_fingerprint_sha256": parent_hash,
        "node_id": "node-a",
        "tool_name": "suggest_waves",
    }
    assert out["subagent_session_fingerprint"] == fingerprint_hash(canonical)
    assert out["parent_session_fingerprint_sha256"] == parent_hash
    assert out["audit_stream_hash_convention"] == (
        "sha256(json.dumps(sort_keys=True, ensure_ascii=False, separators=(',', ':')))"
    )
    assert out["single_account_shared"] is True
    assert out["identity_authorization"] is False
    assert out["decision_usable"] is False
    assert out["release_allowed"] is False

    for forged in ("parent-hash", parent_hash.upper(), parent_hash[:-1], "g" * 64):
        rejected = build_subagent_fingerprint("sess-95", forged, "node-a", "suggest_waves")
        assert rejected["subagent_session_fingerprint"] is None
        assert rejected["reason"] == "INVALID_PARENT_FINGERPRINT_SHA256"


def test_progressive_disclosure_is_enforce_prerequisite(monkeypatch):
    import app.agent.sop_enforcement as se

    monkeypatch.setattr(se.SHADOW_STATS, "snapshot", lambda: {"matched": 80})
    u5_met = {
        "shadow_days": 30,
        "false_block_rate": 0.01,
        "match_rules_signed_off": True,
        "g4_or_g5_signed": True,
        "human_skip_path_audited": True,
    }
    blocked = se.upgrade_readiness(**u5_met)
    assert {c["id"] for c in blocked["conditions"]} == {"U1", "U2", "U3", "U4", "U5"}
    assert all(c["met"] for c in blocked["conditions"])
    assert {p["id"] for p in blocked["enforce_prerequisites"]} == {"EP1", "EP2"}
    assert blocked["ready"] is False
    assert blocked["enforce_prerequisites"][0]["observed"]["schema_ready_in_code"] is True
    assert blocked["enforce_prerequisites"][0]["observed"]["orchestrator_integrated"] is False

    partial = se.upgrade_readiness(**u5_met, progressive_disclosure_enforced=True)
    assert partial["ready"] is False
    unlocked = se.upgrade_readiness(
        **u5_met,
        progressive_disclosure_enforced=True,
        context_truncation_risk_disclosed=True,
    )
    assert unlocked["ready"] is True


def test_column_generation_improves_upper_bound_without_touching_lower_bound():
    import random
    from app.optimization.column_generation import enhance_upper_bound_by_column_generation
    from app.optimization.wave_exact import (
        _affinity_matrix,
        _audit_constraints,
        _lower_bounds,
        _normalize_items,
        solve_wave_assignment,
    )

    cap = {"orders": Decimal(10), "quantity": Decimal(10),
           "volume_cm3": Decimal(10000), "weight_kg": Decimal(10000)}
    rows = [
        {"order_no": f"O{i}", "quantity": 4, "volume_cm3": 1, "weight_kg": 1, "skus": []}
        for i in range(5)
    ]
    clean, _ = _normalize_items(rows, cap)
    bounds = _lower_bounds(clean, cap)
    aff = _affinity_matrix(clean)
    out = enhance_upper_bound_by_column_generation(
        clean, cap, aff, lb=bounds["lower_bound"], ub=5, seed=42, deadline=time.monotonic() + 2.0
    )
    assert out["status"] == "improved_upper_bound"
    assert len(out["coverage"]) == 3
    assert _audit_constraints(out["coverage"], clean, cap) == []
    assert out["lower_bound_untouched"] is True
    assert out["optimality_claim"] is False
    assert out["decision_usable"] is False

    rng = random.Random(95)
    for _ in range(20):
        sample = [
            {"order_no": f"O{i}", "quantity": rng.randint(2, 9),
             "volume_cm3": rng.randint(100, 1000), "weight_kg": rng.randint(2, 20), "skus": []}
            for i in range(24)
        ]
        items, _ = _normalize_items(sample, cap)
        b = _lower_bounds(items, cap)
        a = _affinity_matrix(items)
        res = enhance_upper_bound_by_column_generation(
            items, cap, a, lb=b["lower_bound"], ub=24, seed=42, deadline=time.monotonic() + 1.0
        )
        if res["coverage"] is not None:
            assert len(res["coverage"]) < 24
            assert _audit_constraints(res["coverage"], items, cap) == []
            assert res["lower_bound_untouched"] is True

    capacity = {"max_orders": 10, "max_quantity": 10, "max_volume_cm3": 10000, "max_weight_kg": 10000}
    big = [
        {"order_no": f"O{i}", "quantity": rng.randint(1, 9),
         "volume_cm3": rng.randint(100, 1000), "weight_kg": rng.randint(2, 20), "skus": []}
        for i in range(120)
    ]
    solved = solve_wave_assignment(big, capacity)
    assert solved["constraint_violations"] == []
    assert solved["column_generation"] is not None
    assert solved["column_generation"]["lower_bound_untouched"] is True
    assert solved["decision_usable"] is False


def test_sequential_conformal_probe_discloses_online_guarantee_and_never_authorizes():
    import random
    from app.forecast.interval_calibration import calibrate_conformal_interval
    from app.forecast.sequential_conformal import adaptive_conformal_probe

    rng = random.Random(95)
    stable = [10.0 + rng.uniform(-0.5, 0.5) for _ in range(160)]
    out = adaptive_conformal_probe(stable, gamma=0.02, point_predictor="rolling_mean")
    assert out["eval_samples"] >= 10
    assert out["exchangeability_required"] is False
    assert out["theoretical_guarantee_scope"] == "online_adaptive_asymptotic_not_finite_sample_exact"
    assert out["conditional_coverage_guaranteed"] is False
    assert out["cqr_applied"] is False
    assert out["quantile_regressor_applied"] is False
    assert out["aci_online_adaptation_applied"] is True
    assert out["split_conformal_module_unchanged"] is True
    assert out["interval_usable"] is False
    assert out["decision_usable"] is False
    assert out["release_allowed"] is False
    assert out["upgrade_ready"] is False
    assert out["evidence_chain_eligible"] is False
    assert out["requires_confirmation"] is True

    # 阶跃漂移：在线自适应应抬高名义 α_t（放宽区间）以响应未覆盖激增。
    step = [10.0 + rng.uniform(-0.5, 0.5) for _ in range(120)] + [
        20.0 + rng.uniform(-0.5, 0.5) for _ in range(40)
    ]
    drifted = adaptive_conformal_probe(step, gamma=0.05, point_predictor="rolling_mean")
    assert drifted["alpha_max"] > drifted["alpha_min"]
    assert drifted["miss_count"] > 0
    assert drifted["decision_usable"] is False

    # 现有 split conformal 契约保持不变，不得误报已实现序列共形。
    split = calibrate_conformal_interval(stable)
    assert split["sequential_conformal_applied"] is False
