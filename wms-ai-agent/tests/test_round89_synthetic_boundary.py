# -*- coding: utf-8 -*-
"""第 89 轮：合成数据证据边界与影子统计防污染真值表。

不依赖 pytest fixture，可直接 `python tests/test_round89_synthetic_boundary.py`
或由 pytest 收集执行。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from app.agent.sop_enforcement import SHADOW_STATS, probe_sop_enforcement  # noqa: E402
from check_synthetic_boundary import main as boundary_main  # noqa: E402
from synthetic_half_year_rehearsal import (  # noqa: E402
    _BOUNDARY,
    _sop_shadow_rehearsal,
    assert_synthetic_isolation,
)


def test_synthetic_isolation_asserts_and_rejects_true_flags() -> None:
    assert assert_synthetic_isolation(dict(_BOUNDARY))["ok"] is True
    for flag in ("decision_usable", "release_allowed", "upgrade_ready", "evidence_chain_eligible"):
        bad = dict(_BOUNDARY)
        bad[flag] = True
        try:
            assert_synthetic_isolation(bad)
        except AssertionError:
            continue
        raise AssertionError(f"合成隔离断言漏检 {flag}=true")


def test_probe_sop_enforcement_record_false_does_not_pollute_shadow_stats() -> None:
    before = SHADOW_STATS.snapshot()
    probe = probe_sop_enforcement(
        "预测缺货并建议补货",
        ["query_inventory", "stock_movements", "forecast_demand", "suggest_replenishment"],
        intent_tool="suggest_replenishment",
        record=False,
    )
    assert probe is not None
    assert probe["auto_approval_allowed"] is False
    assert probe["human_approval_required"] is True
    assert probe["recorded_to_shadow_stats"] is False
    assert SHADOW_STATS.snapshot() == before


def test_synthetic_rehearsal_sop_cases_never_record() -> None:
    before = SHADOW_STATS.snapshot()
    block = _sop_shadow_rehearsal()
    assert block["all_auto_approval_false"] is True
    assert block["all_not_recorded_to_shadow_stats"] is True
    assert block["upgrade_ready"] is False
    assert block["shadow_days"] == 0 and block["matched_samples"] == 0
    assert SHADOW_STATS.snapshot() == before


def test_release_gate_has_no_synthetic_evidence() -> None:
    data = json.loads((ROOT / "config" / "release_gate.json").read_text(encoding="utf-8"))
    gates = data.get("gates") or []
    if isinstance(gates, dict):
        gates = list(gates.values())
    for gate in gates:
        text = json.dumps(gate, ensure_ascii=False).lower()
        assert "synthetic" not in text and "合成" not in text


def test_synthetic_boundary_gate_passes() -> None:
    assert boundary_main() == 0
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_synthetic_boundary.py")],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "[synthetic-boundary] PASS" in proc.stdout


def test_approve_queue_semantics_never_implies_auto_approval() -> None:
    src = (ROOT / "app" / "tools" / "algorithm_tools.py").read_text(encoding="utf-8")
    assert "requires_confirmation=true 恒定" in src
    behavior = (ROOT / "app" / "agent" / "behavior_risk.py").read_text(encoding="utf-8")
    assert '"auto_approval_allowed": False' in behavior
    assert '"human_approval_required": True' in behavior


if __name__ == "__main__":
    fns = [v for k, v in list(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("PASS", fn.__name__)
    print(f"ALL PASS ({len(fns)})")
