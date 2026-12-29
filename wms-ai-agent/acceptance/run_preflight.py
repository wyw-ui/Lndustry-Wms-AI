#!/usr/bin/env python3
"""G-1~G-5 现场验收预检（只读，不代签、不写 release_gate.json）。

用法：
  python acceptance/run_preflight.py
  python acceptance/run_preflight.py --g5-candidate <真实候选池.json> --g5-log <真实抽样日志.json> \
      --g5-report <g5_sampling_verify.json> --out <报告路径.json>

可选 G-5 复算调用仓库既有 scripts/verify_g5_sampling.py；未提供现场证据时仅做环境与门禁状态预检。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ACCEPTANCE = ROOT / "acceptance"
sys.path.insert(0, str(ROOT))

from app.release_gate import load_release_gate  # noqa: E402

TEMPLATES = (
    "00_现场验收执行SOP.md",
    "G1_signoff_template.md",
    "G2_backend_idempotency_evidence_template.md",
    "G3_replay_template.json",
    "G4_backtest_signoff_template.md",
    "G5_blind_review_template.md",
)
GATES = ("G-1", "G-2", "G-3", "G-4", "G-5")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--g5-candidate", type=Path, help="客户真实候选池 JSON/JSONL（禁用 AI 自编样本）")
    ap.add_argument("--g5-log", type=Path, help="客户抽样日志 JSON（模板 config/g5_sampling_log.template.json）")
    ap.add_argument("--g5-report", type=Path, help="输出 G-5 复算报告路径")
    ap.add_argument("--out", type=Path, default=ACCEPTANCE / "preflight_report.json")
    args = ap.parse_args()

    state = load_release_gate()
    report: dict[str, Any] = {
        "scope": "G-1~G-5 现场验收预检（只读；不代签、不构造现场数据）",
        "truth_source": "config/release_gate.json + GET /release-gate",
        "release_state": {
            "release_allowed": state["release_allowed"],
            "blockers": state["blockers"],
            "machine_blocker_ids": state["machine_blocker_ids"],
            "auth_mode": state["auth_scope"]["auth_mode"],
            "approval_identity_trust": state["auth_scope"]["approval_identity_trust"],
            "packaging_freshness_gate_removed": "M-2" not in state["machine_blocker_ids"]
            and not (ROOT / "scripts" / "check_deployment_freshness.py").exists(),
        },
        "template_check": {
            name: (ACCEPTANCE / name).is_file() for name in TEMPLATES
        },
        "g5_tooling": {
            "verify_g5_sampling": (ROOT / "scripts" / "verify_g5_sampling.py").is_file(),
            "attest_g5_to_release_gate": (ROOT / "scripts" / "attest_g5_to_release_gate.py").is_file(),
            "sampling_log_template": (ROOT / "config" / "g5_sampling_log.template.json").is_file(),
        },
        "evidence_dir": str(ACCEPTANCE / "evidence"),
        "evidence_status": {
            gid: {"status": g["status"], "signed": g["status"] == "SIGNED", "evidence_ref": g["evidence_ref"]}
            for g in state["gates"] for gid in [g["id"]]
        },
        "g5_sampling_verify": None,
        "prohibitions": [
            "AI 侧不得自编候选池 / 回放样本 / 盲评表充当现场验收",
            "不得代填 status / signed_by / signed_at / g5_independent_recheck_by",
            "不得先抽样后补 salt",
            "打包新鲜度门禁已移除，不再作为发布阻断",
        ],
    }
    report["preflight_ok"] = (
        all(report["template_check"].values())
        and all(report["g5_tooling"].values())
        and report["release_state"]["packaging_freshness_gate_removed"]
        and list(report["evidence_status"].keys()) == list(GATES)
    )

    if args.g5_candidate or args.g5_log or args.g5_report:
        missing = [str(p) for p in (args.g5_candidate, args.g5_log, args.g5_report) if p is None]
        if missing:
            report["g5_sampling_verify"] = {"ok": False, "error": "G-5 复算需同时提供 --g5-candidate/--g5-log/--g5-report"}
        else:
            cmd = [
                sys.executable, str(ROOT / "scripts" / "verify_g5_sampling.py"),
                "--candidate", str(args.g5_candidate),
                "--log", str(args.g5_log),
                "--report", str(args.g5_report),
            ]
            proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, check=False)
            verify = {"ok": proc.returncode == 0, "returncode": proc.returncode, "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()}
            if args.g5_candidate.is_file():
                verify["candidate_sha256"] = _sha256(args.g5_candidate)
            report["g5_sampling_verify"] = verify

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["preflight_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
