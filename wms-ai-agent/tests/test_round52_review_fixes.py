"""第 52 轮：schema 消费防漂移、修正语义、Agent 质量样本量、三项契约标注与统计功效回归。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT.parent / "Web"
sys.path.insert(0, str(ROOT))

from app.analytics.closure_feedback import (  # noqa: E402
    contract_fingerprint, coverage_stats, feedback_key, idempotency_key_fields,
    load_closure_schema, normalize_records, read_normalized_jsonl, readiness_report,
    supported_field_types, validate_record,
)
from app.analytics.objective import AUTO_META_CANDIDATES, compare_wave_strategies  # noqa: E402
from app.domain.models import OutboundOrder  # noqa: E402
from app.tools.algorithm_tools import _missing_layer_quality  # noqa: E402
from scripts.agent_quality_eval import evaluate  # noqa: E402


def _completion(**overrides):
    row = {
        "feedback_type": "actual_completion_time",
        "record_id": "TASK-001",
        "warehouse_code": "WH1",
        "occurred_at": "2026-12-20T12:00:00+08:00",
        "source_system": "Admin.NET",
        "source": "manual_entry",
        "verified_by": "现场工程师A",
        "actual_end_time": "2026-12-20T11:50:00+08:00",
        "actual_duration_minutes": 35.0,
    }
    row.update(overrides)
    return row


def _orders(count: int = 20) -> list[OutboundOrder]:
    from datetime import datetime, timedelta
    from decimal import Decimal
    now = datetime(2026, 12, 20, 10, 0)
    return [
        OutboundOrder(
            id=1000 + i, order_no=f"O-{i:03d}", warehouse_code="WH1", status=2,
            sku_code=f"SKU-{i % 3:02d}", sku_name=f"SKU-{i % 3:02d}",
            quantity=Decimal("2"), plan_time=now + timedelta(hours=i % 8), created_at=now,
        )
        for i in range(count)
    ]


def test_s31_schema_consumer_drift_gate_and_readiness(tmp_path):
    schema = load_closure_schema()
    assert schema["schema_version"] in {"1.1.0", "1.2.0"}  # 第 53 轮 §3.1 向后兼容升级
    assert "enum" in supported_field_types(schema)
    assert idempotency_key_fields(schema) == ("source_system", "record_id", "feedback_type")
    lock = json.loads((ROOT / "config/closure_feedback_contract_lock.json").read_text(encoding="utf-8"))
    assert lock == contract_fingerprint(schema)

    gate = subprocess.run(
        [sys.executable, "scripts/check_closure_feedback_contract.py", "--check"],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert gate.returncode == 0, gate.stdout + gate.stderr
    assert "[closure-feedback-contract] PASS" in gate.stdout

    # 幂等键按契约字段计算（换 source_system 必然换键）
    a, b = _completion(), _completion(source_system="WCS")
    assert feedback_key(a, schema) != feedback_key(b, schema)
    cleaned, errs = validate_record(a, schema)
    assert errs == [] and cleaned is not None
    assert cleaned["feedback_key"] == feedback_key(cleaned, schema)

    # 消费读取路径：schema → 落盘 JSONL → 二次校验 → 覆盖度 → calibration_ready
    p = tmp_path / "feedback.jsonl"
    p.write_text(json.dumps(cleaned, ensure_ascii=False) + "\n", encoding="utf-8")
    norm = read_normalized_jsonl(p, schema)
    assert norm["summary"]["valid"] == 1
    stats = coverage_stats(norm["valid"], schema, already_normalized=True)
    assert stats["all_calibration_ready"] is False
    ready = readiness_report(p, schema)
    assert ready["ok"] is True and ready["auto_pipeline_built"] is False
    assert ready["coverage"]["all_calibration_ready"] is False
    cli = subprocess.run(
        [sys.executable, "scripts/import_closure_feedback.py", "--readiness", "--out", str(p)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert cli.returncode == 0
    assert json.loads(cli.stdout)["coverage"]["all_calibration_ready"] is False


def test_s31_quality_rules_consumed_by_code():
    src = (ROOT / "app/analytics/closure_feedback.py").read_text(encoding="utf-8")
    for rule in (
        "manual_requires_verified_by", "forbid_simulated_values_as_actual",
        "require_real_actual_end_time", "reject_duplicate_feedback_key",
        "correction_requires_reason", "correction_requires_existing_key",
        "warn_suspected_duplicate_record_id",
    ):
        assert rule in src, f"契约规则 {rule} 未在消费代码中执行"
    contract = load_closure_schema()
    assert all(contract["quality_rules"][r] for r in (
        "manual_requires_verified_by", "forbid_simulated_values_as_actual",
        "require_real_actual_end_time", "reject_duplicate_feedback_key",
        "correction_requires_reason", "correction_requires_existing_key",
        "warn_suspected_duplicate_record_id",
    ))


def test_s32_correction_semantics_and_suspected_duplicates():
    schema = load_closure_schema()
    old = _completion()
    old_clean, errs = validate_record(old, schema)
    assert errs == [] and old_clean is not None
    old_key = old_clean["feedback_key"]
    correction = _completion(
        record_id="TASK-001-CORRECTED",
        correction_of=old_key,
        correction_reason="原 record_id 误录为 TASK-001",
    )
    result = normalize_records([old, correction], schema)
    assert result["summary"]["valid"] == 1
    assert result["summary"]["superseded"] == 1
    assert result["valid"][0]["correction_of"] == old_key
    assert result["superseded"][0]["superseded_by"] == result["valid"][0]["feedback_key"]

    # 缺修正理由 / 非法 hex 在单条校验即 fail-closed
    for bad in (_completion(correction_of=old_key), _completion(correction_of="XYZ", correction_reason="误录")):
        _, errs = validate_record(bad, schema)
        assert errs
    # 悬空修正引用在全局规范化时 fail-closed
    dangling = normalize_records([_completion(correction_of="a" * 32, correction_reason="误录")], schema)
    assert dangling["summary"]["rejected"] == 1
    assert "悬空修正引用" in dangling["rejected"][0]["errors"][0]

    # 同 record_id 不同 source_system / 近似 record_id 笔误告警
    dup = normalize_records([_completion(), _completion(source_system="WCS")], schema)
    assert dup["suspected_duplicates"]["same_record_id_key_variants"]
    typo = normalize_records([
        _completion(record_id="outbound-001"),
        _completion(record_id="outbound-1"),
    ], schema)
    assert typo["suspected_duplicates"]["near_duplicate_record_ids"]

    p = ROOT / "tests" / "_tmp_suspected_dup.jsonl"
    try:
        p.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in typo["valid"]) + "\n",
            encoding="utf-8",
        )
        loose = subprocess.run(
            [sys.executable, "scripts/import_closure_feedback.py", "--input", str(p), "--check"],
            cwd=ROOT, capture_output=True, text=True,
        )
        assert loose.returncode == 0
        assert len(json.loads(loose.stdout)["warnings"]) == 2
        strict = subprocess.run(
            [sys.executable, "scripts/import_closure_feedback.py", "--input", str(p), "--check",
             "--strict-duplicates"],
            cwd=ROOT, capture_output=True, text=True,
        )
        assert strict.returncode == 1
    finally:
        p.unlink(missing_ok=True)


def test_s33_agent_quality_eval_sample_size_and_honesty():
    result = evaluate()
    assert result["ok"] is True and result["sample_size_ok"] is True
    assert result["min_samples_per_metric"] == 30
    assert all(n >= 30 for n in result["sample_sizes"].values())
    assert result["thresholds_profile"] == "stub_framework_self_check"
    assert result["honesty"]["pass_meaning"] == "framework_self_check_not_quality_measurement"
    assert result["honesty"]["stub_pass_is_not_quality_measurement"] is True
    assert result["honesty"]["live_llm_required_for_quality_claim"] is True
    report = (ROOT / "docs/当前评测与证据基线.md").read_text(encoding="utf-8")
    assert "框架自检 / 回归基线，不是质量度量" in report
    assert "live_llm_thresholds" in report
    cfg = yaml.safe_load((ROOT / "config/agent_quality_eval.yaml").read_text(encoding="utf-8"))
    assert cfg["settings"]["live_llm_measured"] is False
    assert cfg["live_llm_thresholds"]["min_tool_call_success_rate"] == 0.80


def test_s34_category_exclusion_provisional_disclosed():
    contract = yaml.safe_load((ROOT / "config/algorithm_contract.yaml").read_text(encoding="utf-8"))
    exclusion = contract["wave"]["auto_meta_exclusion"]
    assert exclusion["exclusion_basis"] == "synthetic_stress_test"
    assert exclusion["confidence"] == "low"
    assert exclusion["exclusion_provisional"] is True
    assert "≥8 周真实历史回测" in exclusion["recheck_condition"]
    cmp = compare_wave_strategies(_orders(20))
    assert cmp["comparable"] is True
    assert cmp["candidates_evaluated"] == list(AUTO_META_CANDIDATES)
    assert cmp["excluded_candidates"][0]["exclusion_provisional"] is True
    assert cmp["excluded_candidates"][0]["exclusion_basis"] == "synthetic_stress_test"
    gsrc = (WEB / "src/utils/decisionGuard.ts").read_text(encoding="utf-8")
    assert "exclusion_provisional=true" in gsrc and "≥8 周真实回测复核" in gsrc
    subprocess.run(["node", "scripts/smoke-decision-guard.mjs"], cwd=WEB, check=True,
                   capture_output=True, text=True)


def test_s35_missing_layer_threshold_source_and_calibrated_flag():
    contract = yaml.safe_load((ROOT / "config/algorithm_contract.yaml").read_text(encoding="utf-8"))
    params = yaml.safe_load((ROOT / "config/algorithm_params.yaml").read_text(encoding="utf-8"))
    for key, expected in (("missing_layer_high_severity_pct_source", "expert_guess"),
                          ("missing_layer_high_severity_pct_calibrated", False)):
        assert contract["fail_closed"][key] == expected
        assert params["master_data"][key] == expected

    class _Loc:
        def __init__(self, layer_no):
            self.layer_no = layer_no

    high = _missing_layer_quality([_Loc(1), _Loc(None), _Loc(None), _Loc(None), _Loc(2)],
                                  {"distance_model": "asrs_3d", "asrs_missing_layer_policy": "fail_closed"})
    assert high["severity"] == "high"
    assert high["threshold_source"] == "expert_guess"
    assert high["threshold_calibrated"] is False
    assert "阈值未校准" in high["advice"] and "不要开启 asrs_3d" in high["advice"]
    warn = _missing_layer_quality([_Loc(1), _Loc(None), _Loc(3), _Loc(2), _Loc(2)],
                                  {"distance_model": "asrs_3d", "asrs_missing_layer_policy": "fail_closed"})
    assert warn["severity"] == "warning" and "阈值未校准" in warn["advice"]


def test_s36_interval_comparison_insufficient_power():
    out = subprocess.run(
        [sys.executable, "scripts/compare_interval_modes.py"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    data = json.loads(out.stdout)
    assert data["statistical_significance"] == "insufficient_power"
    assert data["power_status"] == "insufficient_power"
    assert data["statistical_conclusion_allowed"] is False
    assert data["min_holdout_samples"] == 30
    assert "不得宣称 residual 显著优于固定包络" in data["power_note"]
    report = (ROOT / "docs/当前评测与证据基线.md").read_text(encoding="utf-8")
    assert "statistical_significance=insufficient_power" in report


def test_ci_wires_round52_gates():
    ci = (ROOT.parent / ".github/workflows/ai-agent-ci.yml").read_text(encoding="utf-8")
    assert "python scripts/check_closure_feedback_contract.py --check" in ci
    assert "python scripts/agent_quality_eval.py" in ci
    assert "python scripts/check_algorithm_contract.py --check" in ci
