"""第 68 轮：现场验收执行包与预检门禁（只读、不代签、不构造现场样本）。"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACCEPTANCE = ROOT / "acceptance"
GATE_CFG = ROOT / "config" / "release_gate.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_acceptance_templates_present_and_no_fabricated_signoff():
    names = (
        "00_现场验收执行SOP.md",
        "G1_signoff_template.md",
        "G2_backend_idempotency_evidence_template.md",
        "G3_replay_template.json",
        "G4_backtest_signoff_template.md",
        "G5_blind_review_template.md",
        "run_preflight.py",
    )
    for name in names:
        assert (ACCEPTANCE / name).is_file(), name
    cfg = json.loads(GATE_CFG.read_text(encoding="utf-8"))
    for gate in cfg["gates"]:
        assert gate["status"] == "BLOCKED"
        assert gate["signed_by"] is None and gate["signed_at"] is None
    replay = json.loads((ACCEPTANCE / "G3_replay_template.json").read_text(encoding="utf-8"))
    assert replay["replay_count"] == 0 and replay["records"][0]["task_id"] == ""
    assert replay["signoff"]["status"] == "UNSIGNED"


def test_preflight_is_read_only_and_reports_no_packaging_blocker(tmp_path: Path):
    before = _sha256(GATE_CFG)
    out = tmp_path / "preflight_report.json"
    proc = subprocess.run(
        [sys.executable, str(ACCEPTANCE / "run_preflight.py"), "--out", str(out)],
        cwd=str(ROOT), capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["preflight_ok"] is True
    assert report["release_state"]["release_allowed"] is False
    assert report["release_state"]["blockers"] == ["G-1", "G-2", "G-3", "G-4", "G-5"]
    assert report["release_state"]["machine_blocker_ids"] == []
    assert report["release_state"]["packaging_freshness_gate_removed"] is True
    assert all(not v["signed"] for v in report["evidence_status"].values())
    assert _sha256(GATE_CFG) == before, "预检不得改写 release_gate.json"


def test_preflight_g5_verify_is_fail_closed_on_partial_args(tmp_path: Path):
    """未提供完整现场证据时不得视为通过，也不得构造样本。"""
    out = tmp_path / "partial.json"
    proc = subprocess.run(
        [sys.executable, str(ACCEPTANCE / "run_preflight.py"),
         "--g5-candidate", str(ACCEPTANCE / "G3_replay_template.json"), "--out", str(out)],
        cwd=str(ROOT), capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["g5_sampling_verify"]["ok"] is False
