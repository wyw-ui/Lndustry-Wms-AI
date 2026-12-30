#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""合成数据证据边界静态门禁（CI 可直跑）。

锁死红线：合成演练数据不得冒充现场验收证据、不得点亮决策/放行/升级开关、
不得污染 U1~U5 影子统计、不得出现在 G-1~G-5 的 evidence_ref 中。

用法：cd wms-ai-agent && python scripts/check_synthetic_boundary.py
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "ai-fulltest" / "SYNTHETIC_REHEARSAL_ONLY_half_year.json"
REHEARSAL = ROOT / "scripts" / "synthetic_half_year_rehearsal.py"
ENFORCEMENT = ROOT / "app" / "agent" / "sop_enforcement.py"
RELEASE_GATE = ROOT / "config" / "release_gate.json"

ERRORS: list[str] = []


def _fail(msg: str) -> None:
    ERRORS.append(msg)


def check_release_gate() -> None:
    if not RELEASE_GATE.exists():
        _fail(f"缺少发布门禁真源：{RELEASE_GATE}")
        return
    data: dict[str, Any] = json.loads(RELEASE_GATE.read_text(encoding="utf-8"))
    gates = data.get("gates") or []
    if isinstance(gates, dict):
        gates = list(gates.values())
    for gate in gates:
        if not isinstance(gate, dict):
            continue
        gid = gate.get("id") or gate.get("gate") or "unknown"
        evidence = json.dumps(gate.get("evidence_ref") or "", ensure_ascii=False).lower()
        if "synthetic" in evidence or "合成" in evidence:
            _fail(f"G-{gid} evidence_ref 含合成数据来源，禁止作为现场验收证据")
        if str(gate.get("status") or "").upper() == "SIGNED" and "synthetic" in json.dumps(
            gate, ensure_ascii=False
        ).lower():
            _fail(f"G-{gid} 已签门禁引用合成数据")


def check_rehearsal_report() -> None:
    if not REPORT.exists():
        return  # 演练产物可选；存在时必须满足全部隔离约束
    data = json.loads(REPORT.read_text(encoding="utf-8"))
    for key, expected in (
        ("data_source", "synthetic"),
        ("synthetic", True),
        ("synthetic_rehearsal_only", True),
        ("decision_usable", False),
        ("release_allowed", False),
        ("upgrade_ready", False),
        ("evidence_chain_eligible", False),
    ):
        if data.get(key) != expected:
            _fail(f"演练报告 {key}={data.get(key)!r}，应为 {expected!r}")
    if not (data.get("isolation_check") or {}).get("ok"):
        _fail("演练报告 isolation_check.ok 非真")
    sop = data.get("sop_shadow_rehearsal") or {}
    if sop.get("all_not_recorded_to_shadow_stats") is not True:
        _fail("演练 SOP 探测污染了 SHADOW_STATS")
    if sop.get("upgrade_ready") is not False or sop.get("matched_samples") != 0:
        _fail("演练报告伪装了 U1 影子样本")
    if (data.get("wave_simulation_twin") or {}).get("approve_queue_note") is None:
        _fail("演练报告未披露 auto_approve_allowed 仅表示进入人工审批队列")


def check_record_false_wiring() -> None:
    if not REHEARSAL.exists() or not ENFORCEMENT.exists():
        _fail("缺少演练脚本或 SOP 影子门禁源码")
        return
    tree = ast.parse(ENFORCEMENT.read_text(encoding="utf-8"))
    func = next(
        (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
         and n.name == "probe_sop_enforcement"),
        None,
    )
    if func is None or not any(a.arg == "record" for a in func.args.kwonlyargs):
        _fail("probe_sop_enforcement 缺少 record 关键字参数")
    src = REHEARSAL.read_text(encoding="utf-8")
    if "record=False" not in src:
        _fail("合成演练未显式传 record=False")
    if "and record:" not in ENFORCEMENT.read_text(encoding="utf-8"):
        _fail("SHADOW_STATS.record 未受 record 开关约束")


def main() -> int:
    check_release_gate()
    check_rehearsal_report()
    check_record_false_wiring()
    if ERRORS:
        print("[synthetic-boundary] FAIL")
        for err in ERRORS:
            print("  -", err)
        return 1
    print("[synthetic-boundary] PASS (合成证据隔离 / 影子统计防污染 / 门禁零引用)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
