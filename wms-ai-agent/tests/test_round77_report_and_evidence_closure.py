"""第 77 轮：回放报告生成端、观测基线强制填充、证据目录/glob 展开回归锁。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

from app.audit.strategy_health import (
    contract_baseline_hash,
    evaluate_consecutive_demotion,
    load_observations,
    record_observation,
)
from app.release_gate import release_gate_status
from scripts import algorithm_backtest as backtest
from scripts import check_algorithm_contract as contract_gate

ROOT = Path(__file__).resolve().parents[1]


def test_backtest_emits_replay_report_schema_with_hashes(monkeypatch, tmp_path):
    monkeypatch.setenv("WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT", "1")
    monkeypatch.setattr(backtest, "OUT_DIR", tmp_path)
    monkeypatch.setattr(backtest, "JSON_OUT", tmp_path / "replay.json")
    monkeypatch.setattr(backtest, "MD_OUT", tmp_path / "replay.md")

    assert backtest.main() == 0
    report = json.loads(backtest.JSON_OUT.read_text(encoding="utf-8"))
    cfg = yaml.safe_load((ROOT / "config" / "algorithm_contract.yaml").read_text(encoding="utf-8"))
    schema = cfg["forecast"]["decision_usable_attestation"]["replay_report_schema"]
    for field in schema["required_fields"]:
        assert report.get(field) is not None
    assert report["algorithm_params_hash"] == cfg["algorithm_params_hash"]
    assert report["algorithm_code_hash"] == contract_gate._algorithm_code_hash()
    assert report["sample_size"] == 11
    assert len(report["skus_covered"]) >= schema["min_skus_covered"]
    assert len(report["holdout_labels"]) >= schema["min_holdout_labels"]

    errors = contract_gate.validate_replay_report_schema(
        report, schema, 30,
        expected_params_hash=cfg["algorithm_params_hash"],
        expected_code_hash=contract_gate._algorithm_code_hash(),
    )
    # 代码/参数归因一致；本地样例统计功效不足（11 < 30）仍诚实拒绝 decision_usable=true
    assert not any("hash" in msg for msg in errors)
    assert any("min_samples_per_metric=30" in msg for msg in errors)


def test_record_observation_forces_nonempty_current_baseline(tmp_path):
    obs = tmp_path / "strategy_health.jsonl"
    current = contract_baseline_hash()
    for bad_hash in (None, "0" * 64, "hand-written"):
        row = record_observation(
            {"strategy": "SAVINGS", "degradation_pct": 12.0, "baseline_hash": bad_hash},
            path=obs,
        )
        assert row["baseline_hash"] == current
        assert row["baseline_version"] == f"contract:{current[:12]}"
    rows = load_observations(obs)
    verdict = evaluate_consecutive_demotion(rows, "SAVINGS", threshold_pct=10.0, min_consecutive=2)
    assert verdict["unassigned_baseline_batches"] == 0
    assert verdict["warnings"] == []
    assert verdict["demoted"] is True

    # 绕过 record_observation 直接写入的无基线观测仍须显式披露而非静默过滤
    with obs.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"strategy": "SAVINGS", "degradation_pct": 99.0}) + "\n")
    verdict2 = evaluate_consecutive_demotion(load_observations(obs), "SAVINGS", threshold_pct=10.0, min_consecutive=2)
    assert verdict2["unassigned_baseline_batches"] == 1
    assert len(verdict2["unattributed_observations"]) == 1
    assert any("OBSERVATION_WITHOUT_BASELINE" in w for w in verdict2["warnings"])


def _gate_data(ref: str, sha: str) -> dict:
    return {
        "version": "test",
        "gates": [{
            "id": "G-1",
            "status": "SIGNED",
            "signed_by": "site-owner",
            "signed_at": "2026-12-30T00:00:00Z",
            "evidence_ref": ref,
            "evidence_sha256": sha,
        }],
    }


def test_evidence_directory_and_glob_expansion(tmp_path):
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    files = {name: evidence / name for name in ("sampling_log.json", "g5_sampling_verify.json", "notes.md")}
    for path in files.values():
        path.write_text(json.dumps({"file": path.name}), encoding="utf-8")
    hashes = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in files.items()}
    config_path = tmp_path / "release_gate.json"

    # 目录递归展开：全部文件纳入哈希比对（支持文件名或相对路径键）
    ok = release_gate_status(_gate_data("evidence", json.dumps(hashes)), config_path)
    assert ok["evidence_hash_checks"]["G-1"]["evidence_hash_status"] == "VERIFIED"
    assert ok["release_allowed"] is True

    # 目录内少一个哈希 → EVIDENCE_HASH_SCOPE_INCOMPLETE 阻断
    incomplete = release_gate_status(
        _gate_data("evidence", json.dumps({k: v for k, v in hashes.items() if k != "notes.md"})),
        config_path,
    )
    assert incomplete["evidence_hash_checks"]["G-1"]["evidence_hash_status"] == "EVIDENCE_HASH_SCOPE_INCOMPLETE"
    assert "G-1:EVIDENCE_HASH:EVIDENCE_HASH_SCOPE_INCOMPLETE" in incomplete["blocking_reasons"]

    # 目录内任一文件篡改 → EVIDENCE_TAMPERED 阻断
    files["notes.md"].write_text("tampered", encoding="utf-8")
    tampered = release_gate_status(_gate_data("evidence", json.dumps(hashes)), config_path)
    assert tampered["evidence_hash_checks"]["G-1"]["evidence_hash_status"] == "EVIDENCE_TAMPERED"
    assert tampered["release_allowed"] is False
    files["notes.md"].write_text(json.dumps({"file": "notes.md"}), encoding="utf-8")

    # glob 展开：仅匹配 *.json，两个文件均须覆盖；单哈希字符串无法覆盖多文件 → 阻断
    json_hashes = {k: v for k, v in hashes.items() if k.endswith(".json")}
    glob_ok = release_gate_status(_gate_data("evidence/*.json", json.dumps(json_hashes)), config_path)
    assert glob_ok["evidence_hash_checks"]["G-1"]["evidence_hash_status"] == "VERIFIED"
    glob_single = release_gate_status(
        _gate_data("evidence/*.json", json_hashes["sampling_log.json"]), config_path
    )
    assert glob_single["evidence_hash_checks"]["G-1"]["evidence_hash_status"] == "EVIDENCE_HASH_SCOPE_INCOMPLETE"

    # 空目录保守 fail-closed → EVIDENCE_UNREADABLE
    empty = tmp_path / "empty_evidence"
    empty.mkdir()
    empty_status = release_gate_status(_gate_data("empty_evidence", json.dumps({})), config_path)
    assert empty_status["evidence_hash_checks"]["G-1"]["evidence_hash_status"] == "EVIDENCE_UNREADABLE"
