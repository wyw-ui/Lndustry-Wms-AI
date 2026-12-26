"""第 53 轮：schema 向后兼容、calibration_ready 消费者、线性修正链、阈值溯源、指标分子分母与笔误规则回归。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.analytics.closure_feedback import (  # noqa: E402
    compatibility_policy, coverage_stats, ddl, duplicate_detection_rules,
    load_closure_schema, normalize_records, readiness_report, read_normalized_jsonl,
    to_jsonl, validate_record,
)
from scripts.agent_quality_eval import evaluate  # noqa: E402


def _row(**overrides):
    base = {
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
    base.update(overrides)
    return base


def _stockout(**overrides):
    base = {
        "feedback_type": "actual_stockout",
        "record_id": "SO-001",
        "warehouse_code": "WH1",
        "occurred_at": "2026-12-20T12:00:00+08:00",
        "source_system": "Admin.NET",
        "source": "manual_entry",
        "verified_by": "现场工程师A",
        "sku_code": "SKU-00",
        "stockout_qty": 2.0,
        "stockout_at": "2026-12-20T12:00:00+08:00",
    }
    base.update(overrides)
    return base


def test_s31_schema_backward_compatibility_and_legacy_disclosure(tmp_path):
    schema = load_closure_schema()
    assert schema["schema_version"] == "1.2.0"
    compat = compatibility_policy(schema)
    assert compat["supported_versions"] == ["1.2.0"]
    assert compat["legacy_versions"] == ["1.0.0", "1.1.0"]
    assert compat["policy"] == "read_with_deprecation_marker"
    assert "record_schema_version" in ddl(schema)

    # 1.0.0 旧版落盘行（无 record_schema_version、无 correction_* 字段）可读并标 deprecated_schema
    legacy = _row()
    legacy_clean, errs = validate_record(legacy, schema)
    assert errs == [] and legacy_clean is not None
    p = tmp_path / "legacy.jsonl"
    p.write_text(json.dumps(legacy_clean, ensure_ascii=False) + "\n", encoding="utf-8")
    read = read_normalized_jsonl(p, schema)
    assert read["summary"]["valid"] == 1
    assert read["summary"]["legacy_schema_count"] == 1
    assert read["legacy_schema"]["by_version"] == {"1.0.0": 1}
    assert read["legacy_rows"][0]["deprecated_schema"] is True
    rdy = readiness_report(p, schema)
    assert rdy["ok"] is True
    assert rdy["next_action"]["action"] == "migrate_legacy_schema_records"
    assert rdy["next_action"]["automatic_calibration_trigger"] is False
    cli = subprocess.run(
        [sys.executable, "scripts/import_closure_feedback.py", "--readiness", "--out", str(p)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert cli.returncode == 0
    out = json.loads(cli.stdout)
    assert out["legacy_schema"]["count"] == 1
    assert out["next_action"]["action"] == "migrate_legacy_schema_records"

    # 未知版本 fail-closed
    unknown_file = tmp_path / "unknown.jsonl"
    unknown_file.write_text(
        json.dumps(dict(legacy_clean, record_schema_version="9.9.9"), ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    assert read_normalized_jsonl(unknown_file, schema)["summary"]["rejected"] == 1

    # 新落盘自动写当前 record_schema_version
    out_file = tmp_path / "current.jsonl"
    assert to_jsonl(read["valid"], out_file, schema) == 1
    assert json.loads(out_file.read_text(encoding="utf-8").strip())["record_schema_version"] == "1.2.0"
    assert readiness_report(out_file, schema)["legacy_schema"]["count"] == 0


def test_s32_calibration_ready_consumer_and_next_action(tmp_path):
    schema = load_closure_schema()
    for item in schema["downstream_consumers"]:
        assert item["trigger"] == "manual_checklist_14_38_after_readiness_ready"

    # 20 条 completion + 20 条 path 达标 weight_calibration，但 stockout 仅 5 条 → 仍不可标定
    rows = []
    for i in range(20):
        rows.append(_row(record_id=f"TASK-{i:03d}"))
        rows.append({
            "feedback_type": "actual_pick_path", "record_id": f"PATH-{i:03d}",
            "warehouse_code": "WH1", "occurred_at": "2026-12-20T12:00:00+08:00",
            "source_system": "Admin.NET", "source": "manual_entry", "verified_by": "现场工程师A",
            "actual_location_sequence": ["A-01-01", "A-02-01"], "actual_stop_count": 2,
        })
    for i in range(5):
        rows.append(_stockout(record_id=f"SO-{i:03d}"))
    norm = normalize_records(rows, schema)
    stats = coverage_stats(norm["valid"], schema, already_normalized=True)
    assert stats["all_calibration_ready"] is False
    by_name = {c["name"]: c for c in stats["consumers"]}
    assert by_name["weight_calibration"]["calibration_ready"] is True
    assert by_name["interval_recalibration"]["remaining_samples"] == 15
    assert all(c["trigger"] for c in stats["consumers"])
    p = tmp_path / "partial.jsonl"
    to_jsonl(norm["valid"], p, schema)
    rdy = readiness_report(p, schema)
    assert rdy["next_action"]["action"] == "need_more_real_samples"
    assert rdy["next_action"]["consumer"] == "checklist_14_38_manual_calibration_gate"
    assert rdy["next_action"]["automatic_calibration_trigger"] is False
    assert rdy["next_action"]["effective_samples"] == 45

    # 补齐 stockout 后全部达标 → 人工标定评审
    for i in range(5, 20):
        rows.append(_stockout(record_id=f"SO-{i:03d}"))
    norm2 = normalize_records(rows, schema)
    p2 = tmp_path / "ready.jsonl"
    to_jsonl(norm2["valid"], p2, schema)
    rdy2 = readiness_report(p2, schema)
    assert rdy2["coverage"]["all_calibration_ready"] is True
    assert rdy2["next_action"]["action"] == "ready_for_manual_calibration_review"
    assert rdy2["next_action"]["automatic_calibration_trigger"] is False


def test_s33_linear_correction_chain_and_fork_rejection():
    schema = load_closure_schema()
    assert schema["quality_rules"]["correction_chain_policy"] == "linear_latest_only"
    assert schema["quality_rules"]["correction_requires_active_target"] is True

    a = _row()
    a_key = validate_record(a, schema)[0]["feedback_key"]
    b = _row(record_id="TASK-B", correction_of=a_key, correction_reason="修正 A")
    b_key = validate_record(b, schema)[0]["feedback_key"]
    c = _row(record_id="TASK-C", correction_of=b_key, correction_reason="修正 B")
    c_key = validate_record(c, schema)[0]["feedback_key"]

    linear = normalize_records([a, b, c], schema)
    assert linear["summary"]["valid"] == 1
    assert linear["summary"]["superseded"] == 2
    assert linear["valid"][0]["feedback_key"] == c_key

    fork = normalize_records([a, b, _row(record_id="TASK-D", correction_of=a_key, correction_reason="再次修正 A")], schema)
    assert fork["summary"]["valid"] == 1
    assert fork["summary"]["rejected"] == 1
    assert "correction_chain_forked" in fork["rejected"][0]["errors"][0]

    stale = normalize_records([_row(record_id="TASK-E", correction_of=a_key, correction_reason="指向旧版本")],
                              schema, existing_keys={a_key}, existing_superseded={a_key})
    assert stale["summary"]["rejected"] == 1
    assert "correction_chain_forked" in stale["rejected"][0]["errors"][0]

    # 成环拒收：X2 修正 Y2、Y2 修正 X2（feedback_key 不依赖 correction_of，可先求键）
    x2_key = validate_record(_row(record_id="X2"), schema)[0]["feedback_key"]
    y2_key = validate_record(_row(record_id="Y2"), schema)[0]["feedback_key"]
    cycle = normalize_records([
        _row(record_id="X2", correction_of=y2_key, correction_reason="修正 Y2"),
        _row(record_id="Y2", correction_of=x2_key, correction_reason="修正 X2"),
    ], schema)
    assert cycle["summary"]["rejected"] >= 1
    assert any("correction_chain_cycle" in e for r in cycle["rejected"] for e in r["errors"])


def test_s34_threshold_provenance_consistent():
    contract = yaml.safe_load((ROOT / "config/algorithm_contract.yaml").read_text(encoding="utf-8"))
    stats = contract["statistical_thresholds"]
    assert stats["min_samples_per_metric"] == 30
    assert stats["min_holdout_samples"] == 30
    assert stats["source"] == "statistical_rule_of_thumb"
    assert stats["calibrated"] is False
    assert stats["live_llm_threshold_source"] == "expert_guess"
    assert stats["live_llm_thresholds_calibrated"] is False

    aq = yaml.safe_load((ROOT / "config/agent_quality_eval.yaml").read_text(encoding="utf-8"))
    assert aq["settings"]["min_samples_per_metric"] == stats["min_samples_per_metric"]
    assert aq["threshold_provenance"]["min_samples_per_metric"]["source"] == stats["source"]
    assert aq["threshold_provenance"]["live_llm_thresholds"]["source"] == stats["live_llm_threshold_source"]

    out = subprocess.run([sys.executable, "scripts/compare_interval_modes.py"],
                         cwd=ROOT, capture_output=True, text=True, check=True)
    data = json.loads(out.stdout)
    assert data["min_holdout_samples"] == stats["min_holdout_samples"]
    assert data["min_holdout_samples_source"] == stats["source"]
    assert data["min_holdout_samples_calibrated"] is False
    gate = subprocess.run([sys.executable, "scripts/check_algorithm_contract.py", "--check"],
                          cwd=ROOT, capture_output=True, text=True)
    assert gate.returncode == 0, gate.stdout + gate.stderr


def test_s35_agent_quality_metric_counts_and_report():
    result = evaluate()
    assert result["ok"] is True and result["sample_size_ok"] is True
    counts = result["metric_counts"]
    assert counts["tool_call_success_rate"] == {"passed": 33, "total": 33,
                                                "meaning": counts["tool_call_success_rate"]["meaning"]}
    assert counts["negative_reject_rate"]["passed"] == 32 and counts["negative_reject_rate"]["total"] == 32
    assert "已排除 6 条软 clamp 伪负例" in counts["negative_reject_rate"]["meaning"]
    for key, size in result["sample_sizes"].items():
        assert counts[key]["total"] == size
        assert counts[key]["passed"] <= size
    report = (ROOT / "docs/Agent质量评估报告.md").read_text(encoding="utf-8")
    assert "| 负向调用拒绝率 | 1.0 | 32/32 |" in report
    assert "不再是旧的 3 条样本" in report
    assert "## 阈值来源" in report
    assert "statistical_rule_of_thumb" in report and "expert_guess" in report


def test_s36_duplicate_detection_rules_and_reason(tmp_path):
    schema = load_closure_schema()
    rules = duplicate_detection_rules(schema)
    assert rules["edit_distance_max"] == 0
    assert rules["numeric_leading_zero_normalized"] is True
    assert "same_record_id_key_variants" in rules["reason_codes"]
    assert "numeric_prefix_normalized" in rules["reason_codes"]

    dup = normalize_records([_row(record_id="outbound-001"), _row(record_id="outbound-01")], schema)
    near = dup["suspected_duplicates"]["near_duplicate_record_ids"]
    assert near and near[0]["reason"] == "numeric_prefix_normalized"
    assert dup["suspected_duplicates"]["rules"]["edit_distance_max"] == 0
    same = normalize_records([_row(), _row(source_system="WCS")], schema)
    assert same["suspected_duplicates"]["same_record_id_key_variants"][0]["reason"] == "same_record_id_key_variants"
    non_typo = normalize_records([_row(record_id="SKU-A1"), _row(record_id="SKU-A2")], schema)
    assert non_typo["suspected_duplicates"]["count"] == 0


def test_ci_wires_round53_contract_gates():
    ci = (ROOT.parent / ".github/workflows/ai-agent-ci.yml").read_text(encoding="utf-8")
    assert "python scripts/check_closure_feedback_contract.py --check" in ci
    assert "python scripts/check_algorithm_contract.py --check" in ci
    gate = subprocess.run([sys.executable, "scripts/check_closure_feedback_contract.py", "--check"],
                          cwd=ROOT, capture_output=True, text=True)
    assert gate.returncode == 0, gate.stdout + gate.stderr
