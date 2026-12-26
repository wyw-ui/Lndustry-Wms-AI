"""第 54 轮：§3.1 指标列名拆表、§3.2 负向样本演进、§3.3 next_action 5 态优先级、
§3.4 归一化规则与反例、§3.5 legacy 双口径、§3.6 部署新鲜度与 14.38 可执行 SOP。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.analytics.closure_feedback import (  # noqa: E402
    _normalize_record_id, compatibility_policy, coverage_stats,
    duplicate_detection_rules, load_closure_schema, normalize_records,
    readiness_policy, readiness_report, to_jsonl, validate_record,
)
from scripts.agent_quality_eval import evaluate  # noqa: E402
from scripts.check_deployment_freshness import check as deployment_freshness  # noqa: E402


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


def test_s31_split_metric_tables_and_reading_note():
    result = evaluate()
    assert result["ok"] is True
    display = result["metric_display"]
    ratios = [k for k, v in display.items() if v["direction"] == "ratio_higher_better"]
    anomalies = [k for k, v in display.items() if v["direction"] == "anomaly_lower_better"]
    assert len(ratios) == 3 and len(anomalies) == 4
    assert all(display[k]["count_column"] == "达标数/样本量" for k in ratios)
    assert all(display[k]["count_column"] == "异常数/样本量" for k in anomalies)
    report = (ROOT / "docs/Agent质量评估报告.md").read_text(encoding="utf-8")
    assert "### 比率型指标（越高越好；「达标数/样本量」为通过数）" in report
    assert "### 异常计数型指标（越低越好；「异常数/样本量」为漏检/误报/误拒次数）" in report
    assert "| 指标 | 实测 | 达标数/样本量 |" in report
    assert "| 指标 | 实测 | 异常数/样本量 |" in report
    assert "是全部达标，不是全失败" in report
    assert "不得以同一「通过数/样本量」混读" in report
    # 后 4 项 0/N 只出现在异常计数表，不出现在比率表
    ratio_table, rest = report.split("### 异常计数型指标", 1)
    for k in anomalies:
        assert f"| {display[k]['label']} |" not in ratio_table
        assert f"| {display[k]['label']} |" in rest


def test_s32_negative_reject_evolution_3_to_32():
    result = evaluate()
    evo = result["negative_reject_evolution"]
    assert evo["round51_negative_cases"] == 3
    assert evo["round54_negative_cases"] == 32
    assert evo["category_total"] == 32
    assert evo["soft_clamp_excluded"] is True
    assert "不是 3+6=9" in evo["round52_action"]
    assert set(evo["categories"]) == {
        "未注册工具", "非法/废弃波次策略", "非法库位策略", "参数无法强转/非法数值", "必填字段缺失"
    }
    assert sum(evo["categories"].values()) == result["metric_counts"]["negative_reject_rate"]["total"]
    report = (ROOT / "docs/Agent质量评估报告.md").read_text(encoding="utf-8")
    assert "### 负向拒绝率样本量演进（第 54 轮 §3.2：3 → 32 条）" in report
    assert "| **合计** | **32** |" in report


def test_s33_next_action_five_states_and_priority(tmp_path):
    schema = load_closure_schema()
    policy = readiness_policy(schema)
    assert policy["next_action_single_value"] is True
    assert policy["automatic_calibration_trigger"] is False
    actions = [s["action"] for s in policy["states"]]
    assert actions == [
        "fix_rejected_records_before_calibration",
        "review_suspected_duplicates_before_calibration",
        "migrate_legacy_schema_records",
        "need_more_real_samples",
        "ready_for_manual_calibration_review",
    ]
    assert [s["priority"] for s in policy["states"]] == [1, 2, 3, 4, 5]
    assert "priority_rule" in schema["readiness_policy"]

    # 组合情况：legacy + 样本不足 -> priority 3 胜出，need_more_real_samples 被压制
    legacy = _row()
    clean, errs = validate_record(legacy, schema)
    assert errs == [] and clean is not None
    p = tmp_path / "legacy_combo.jsonl"
    p.write_text(json.dumps(clean, ensure_ascii=False) + "\n", encoding="utf-8")
    rdy = readiness_report(p, schema)
    assert rdy["next_action"]["action"] == "migrate_legacy_schema_records"
    assert rdy["next_action"]["priority"] == 3
    assert rdy["next_action"]["blocking"] is True
    assert [s["action"] for s in rdy["next_action"]["state_catalog"]] == actions
    assert "need_more_real_samples" in {s["action"] for s in rdy["next_action"]["suppressed_actions"]}

    # 更高优先级组合：拒收 + legacy + 样本不足 -> priority 1 胜出
    bad = dict(clean, record_schema_version="9.9.9")
    p2 = tmp_path / "rejected_combo.jsonl"
    p2.write_text(
        json.dumps(clean, ensure_ascii=False) + "\n" + json.dumps(bad, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    rdy2 = readiness_report(p2, schema)
    assert rdy2["next_action"]["action"] == "fix_rejected_records_before_calibration"
    assert rdy2["next_action"]["priority"] == 1
    assert {"migrate_legacy_schema_records", "need_more_real_samples"}.issubset(
        {s["action"] for s in rdy2["next_action"]["suppressed_actions"]}
    )

    # 全部达标 -> priority 5 且无压制态
    rows = []
    for i in range(20):
        rows.append(_row(record_id=f"TASK-{i:03d}"))
        rows.append({
            "feedback_type": "actual_pick_path", "record_id": f"PATH-{i:03d}",
            "warehouse_code": "WH1", "occurred_at": "2026-12-20T12:00:00+08:00",
            "source_system": "Admin.NET", "source": "manual_entry", "verified_by": "现场工程师A",
            "actual_location_sequence": ["A-01-01", "A-02-01"], "actual_stop_count": 2,
        })
        rows.append(_stockout(record_id=f"SO-{i:03d}"))
    p3 = tmp_path / "ready.jsonl"
    to_jsonl(normalize_records(rows, schema)["valid"], p3, schema)
    rdy3 = readiness_report(p3, schema)
    assert rdy3["next_action"]["action"] == "ready_for_manual_calibration_review"
    assert rdy3["next_action"]["priority"] == 5
    assert rdy3["next_action"]["blocking"] is False
    assert rdy3["next_action"]["suppressed_actions"] == []


def test_s34_normalization_rules_and_counterexamples():
    schema = load_closure_schema()
    rules = duplicate_detection_rules(schema)
    assert rules["edit_distance_max"] == 0
    assert len(rules["normalization_steps"]) == 3
    assert "001 -> 1" in rules["normalization_steps"][1]
    assert "normalization_collision_warning" in rules
    assert "批次" in rules["normalization_collision_warning"]

    assert _normalize_record_id("outbound-001") == _normalize_record_id("outbound-01")
    assert _normalize_record_id("outbound-001") == _normalize_record_id("outbound-1")
    assert _normalize_record_id("SKU-A1") != _normalize_record_id("SKU-A2")
    assert _normalize_record_id("BATCH-001") != _normalize_record_id("BATCH-002")

    for example in rules["examples_flagged"]:
        left, right = [x.strip() for x in example.split("（")[0].split("≈")]
        assert _normalize_record_id(left) == _normalize_record_id(right), example
    for example in rules["examples_not_flagged"]:
        left, right = [x.strip() for x in example.split("（")[0].split("vs")]
        assert _normalize_record_id(left) != _normalize_record_id(right), example

    dup = normalize_records([_row(record_id="outbound-001"), _row(record_id="outbound-1")], schema)
    near = dup["suspected_duplicates"]["near_duplicate_record_ids"]
    assert near and near[0]["reason"] == "numeric_prefix_normalized"
    assert dup["suspected_duplicates"]["rules"]["normalization_steps"] == rules["normalization_steps"]
    assert "SKU-A1 vs SKU-A2" in dup["suspected_duplicates"]["rules"]["examples_not_flagged"][0]
    assert normalize_records([_row(record_id="SKU-A1"), _row(record_id="SKU-A2")], schema)["suspected_duplicates"]["count"] == 0


def test_s35_legacy_counts_toward_effective_valid_samples(tmp_path):
    schema = load_closure_schema()
    compat = compatibility_policy(schema)
    assert compat["legacy_counts_toward_calibration"] is True
    assert compat["legacy_quality_rules_same_as_current"] is True
    assert "migrate_legacy_schema_records" in compat["legacy_calibration_note"]

    legacy = _row()
    current = _row(record_id="TASK-002", record_schema_version="1.2.0")
    norm = normalize_records([legacy, current], schema)
    assert norm["summary"]["legacy_schema_count"] == 1
    stats = coverage_stats(norm["valid"], schema, already_normalized=True)
    assert stats["effective_valid_samples_including_legacy"] == 2
    assert stats["effective_valid_samples_excluding_legacy"] == 1
    assert stats["legacy_counts_toward_calibration"] is True
    assert stats["legacy_quality_rules_same_as_current"] is True
    assert stats["legacy_calibration_note"] == compat["legacy_calibration_note"]

    p = tmp_path / "mixed_versions.jsonl"
    # 模拟未迁移的旧版落盘文件：逐行保留各自 record_schema_version（to_jsonl 会统一升级为当前版本）
    p.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in norm["valid"]) + "\n",
        encoding="utf-8",
    )
    rdy = readiness_report(p, schema)
    assert rdy["next_action"]["effective_samples_including_legacy"] == 2
    assert rdy["next_action"]["effective_samples_excluding_legacy"] == 1
    assert rdy["next_action"]["action"] == "migrate_legacy_schema_records"


def test_s36_deployment_freshness_detects_stale_package():
    result = deployment_freshness()
    assert result["package_exists"] is True
    assert result["checked_files"] >= 20
    assert result["matching_files"] + len(result["missing_in_package"]) + len(result["stale_files"]) == result["checked_files"]
    assert result["ok"] == result["package_contains_current_code"]
    # 第 60/63 轮：当前最新包已重打包并全量关键文件 PASS；本测试改为验证「陈旧包可检出」而非硬编码「永远过期」
    if result["ok"]:
        assert result["matching_files"] == result["checked_files"]
        assert result["next_action"] == "deploy_package_is_current"
    else:
        assert result["missing_in_package"] or result["stale_files"]
        assert result["next_action"] in (
            "rebuild_release_package_before_deployment_or_sync_files_after_deploy",
            "rebuild_zip_with_utf8_filenames_via_make_zip_py",
        )
    # 显式传入第 51–54 轮的旧包：必须检出缺失/过期并给出重建指引，且能识别 UTF-8 文件名乱码
    old_zip = ROOT / "release" / "WMS-AI-AllInOne-20261225.zip"
    if old_zip.is_file():
        stale = deployment_freshness(old_zip)
        assert stale["ok"] is False
        assert stale["missing_in_package"] or stale["stale_files"]
        assert any("closure_feedback" in item["path"] for item in stale["missing_in_package"])
        assert stale["next_action"] == "rebuild_release_package_before_deployment_or_sync_files_after_deploy"
        if stale.get("corrupted_utf8_filename_count"):
            assert stale["corrupted_utf8_filename_count"] > 0
    # 传入不存在的包路径应 fail-closed
    assert deployment_freshness(ROOT / "release" / "__no_such__.zip")["ok"] is False


def test_s37_checklist_1438_executable_sop_and_contract_gates():
    checklist = (ROOT / "docs/现场验收checklist.md").read_text(encoding="utf-8")
    assert "### 14.4.2 标定前人工评审 SOP（14.38 可执行步骤" in checklist
    for token in (
        "--report data/closure_feedback_readiness.json",
        "ready_for_manual_calibration_review",
        "effective_valid_samples_including_legacy",
        "suspected_duplicates.count=0",
        "signed_by",
        "不得由脚本自动改 `weight_calibrated=true`",
        "14.40",
    ):
        assert token in checklist
    gate = subprocess.run(
        [sys.executable, "scripts/check_closure_feedback_contract.py", "--check"],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert gate.returncode == 0, gate.stdout + gate.stderr
    cli = subprocess.run(
        [sys.executable, "scripts/import_closure_feedback.py", "--readiness",
         "--out", str(ROOT / "data" / "__nonexistent__.jsonl"),
         "--report", str(ROOT / "tests" / "_tmp_readiness_probe.json")],
        cwd=ROOT, capture_output=True, text=True,
    )
    probe = ROOT / "tests" / "_tmp_readiness_probe.json"
    try:
        assert cli.returncode == 0, cli.stdout + cli.stderr
        out = json.loads(cli.stdout)
        assert out["written_report"] == str(probe)
        assert out["next_action"]["action"] == "need_more_real_samples"
        assert len(out["next_action"]["state_catalog"]) == 5
        assert "effective_valid_samples_excluding_legacy" in out["coverage"]
    finally:
        probe.unlink(missing_ok=True)
