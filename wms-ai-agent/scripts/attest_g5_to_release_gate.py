#!/usr/bin/env python3
"""第 46 轮建立，第 47 轮 C-1 字段级断言锁死：把 G-5 复算报告 ok=true 回填至 release_gate.json。

职责边界：本工具**只**回填「机器可验证」的四项证据字段（evidence_ref / g5_sampling_method /
g5_verify_report / g5_verify_ok），绝不代签 status/signed_by/signed_at——签字必须由客户业务专家完成。
第 47 轮 C-1 用白名单 + 断言锁死：任何对签字字段或其他门禁字段的修改都会直接 crash，
不再依赖「承诺不碰」。签齐前人签字段仍为 null，release_allowed 恒为 false。

用法：
  python scripts/attest_g5_to_release_gate.py --report g5_sampling_verify.json \
      --sampling-log sampling_log.json [--release-gate config/release_gate.json] [--apply]
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GATE = ROOT / "config" / "release_gate.json"
REQUIRED_MARKERS = ("sampling_log.json", "g5_sampling_verify.json")
# 第 47 轮 C-1：字段级白名单 + 签字字段禁区，用断言锁死而非口头承诺
MACHINE_EVIDENCE_FIELDS = frozenset({
    "evidence_ref", "g5_sampling_method", "g5_verify_report", "g5_verify_ok",
})
SIGNATURE_FIELDS = frozenset({"status", "signed_by", "signed_at"})
# 第 48 轮 B-3：独立复核声明属「签字人已复核」的人签语义证据，同样禁止脚本回填
HUMAN_ONLY_FIELDS = SIGNATURE_FIELDS | frozenset({"g5_independent_recheck_by"})


def attest(report_path: Path, log_path: Path, gate_path: Path, apply: bool = False) -> dict:
    errors: list[str] = []
    try:
        report = json.loads(report_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        return {"ok": False, "errors": [f"复算报告不可解析：{exc}"]}
    try:
        log = json.loads(log_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        return {"ok": False, "errors": [f"抽样日志不可解析：{exc}"]}

    if report.get("ok") is not True:
        errors.append("复算报告 ok 非 true，不得回填")
    if report.get("hash_algorithm") != "SHA-256":
        errors.append("复算报告 hash_algorithm 必须为 SHA-256")
    if "不校验抽样意图" not in str(report.get("scope") or ""):
        errors.append("复算报告缺少能力边界声明（只校验可复算、不校验抽样意图）")
    if report.get("short_interval_warning"):
        errors.append(f"[informational·不阻断] {report['short_interval_warning']}；请在签字栏记录独立复核结论")
    if log.get("sampling_method") != "reproducible_hash":
        errors.append("抽样日志 sampling_method 必须为 reproducible_hash（expert_selected 不得用于 G-5）")
    if log.get("gate_id") == "G-5" and report.get("gate_id") == "G-5":
        pass
    else:
        errors.append("抽样日志与复算报告 gate_id 必须为 G-5")

    blocking = [e for e in errors if not e.startswith("[informational")]
    if blocking:
        return {"ok": False, "errors": errors}

    gate = json.loads(gate_path.read_text(encoding="utf-8"))
    g5 = next((g for g in gate.get("gates") or [] if g.get("id") == "G-5"), None)
    if g5 is None:
        return {"ok": False, "errors": ["release_gate.json 缺少 G-5 门禁"]}

    evidence_ref = str(g5.get("evidence_ref") or "").strip()
    if not all(m in evidence_ref for m in REQUIRED_MARKERS):
        evidence_ref = (
            f"controlled://acceptance/G-5/{log_path.name} + "
            f"controlled://acceptance/G-5/{report_path.name}(ok=true)"
        )
    patch = {
        "evidence_ref": evidence_ref,
        "g5_sampling_method": "reproducible_hash",
        "g5_verify_report": str(report_path.resolve()),
        "g5_verify_ok": True,
    }
    # 断言锁死：补丁字段严格等于机器证据白名单，且绝不触碰签字字段
    assert set(patch) == MACHINE_EVIDENCE_FIELDS, "attest 补丁必须严格等于机器证据字段白名单"
    assert not (set(patch) & SIGNATURE_FIELDS), "attest 禁止回填 status/signed_by/signed_at"
    assert not (set(patch) & HUMAN_ONLY_FIELDS), "attest 禁止回填人签语义字段（含 g5_independent_recheck_by）"
    if apply:
        gate_before = copy.deepcopy(gate)
        expected = copy.deepcopy(gate_before)
        next(g for g in expected["gates"] if g.get("id") == "G-5").update(patch)
        g5.update(patch)
        assert gate == expected, (
            "attest 只允许修改 G-5 的机器证据字段；检测到签字字段或其他门禁字段被改动，拒绝写入"
        )
        assert not (set(patch) & SIGNATURE_FIELDS)
        gate_path.write_text(json.dumps(gate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "ok": True,
        "applied": apply,
        "patch": patch,
        "machine_evidence_fields": sorted(MACHINE_EVIDENCE_FIELDS),
        "forbidden_signature_fields": sorted(SIGNATURE_FIELDS),
        "informational": [e for e in errors if e.startswith("[informational")],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="回填 G-5 复算证据至 release_gate.json（不代签）")
    ap.add_argument("--report", type=Path, required=True, help="g5_sampling_verify.json")
    ap.add_argument("--sampling-log", type=Path, required=True, help="sampling_log.json")
    ap.add_argument("--release-gate", type=Path, default=DEFAULT_GATE)
    ap.add_argument("--apply", action="store_true", help="实际写入 release_gate.json（缺省仅预览）")
    args = ap.parse_args()
    assert not (set(vars(args)) & HUMAN_ONLY_FIELDS), "attest CLI 禁止接收签字/人签语义字段参数"
    res = attest(args.report, args.sampling_log, args.release_gate, args.apply)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
