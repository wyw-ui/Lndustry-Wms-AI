"""第 51 轮：闭环回写 schema、Agent 质量评估集与 §3.1–§3.6 残余风险回归。"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT.parent / "Web"
sys.path.insert(0, str(ROOT))

from app.analytics.closure_feedback import (  # noqa: E402
    coverage_stats, ddl, feedback_key, load_closure_schema, normalize_records, validate_record,
)
from app.analytics.objective import AUTO_META_CANDIDATES, compare_wave_strategies  # noqa: E402
from app.domain.models import OutboundOrder  # noqa: E402
from app.tools.algorithm_tools import _missing_layer_quality, _missing_layer_warning  # noqa: E402


def _orders(count: int = 20) -> list[OutboundOrder]:
    now = datetime(2026, 12, 20, 10, 0)
    return [
        OutboundOrder(
            id=1000 + i, order_no=f"O-{i:03d}", warehouse_code="WH1", status=2,
            sku_code=f"SKU-{i % 3:02d}", sku_name=f"SKU-{i % 3:02d}",
            quantity=Decimal("2"), plan_time=now + timedelta(hours=i % 8), created_at=now,
        )
        for i in range(count)
    ]


def _completion_record(**overrides):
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
        "lift_cycles": 2,
    }
    row.update(overrides)
    return row


def test_p01_closure_feedback_schema_valid_and_fail_closed():
    schema = load_closure_schema()
    assert schema["status"] == "schema_defined_only"
    assert schema["auto_pipeline_built"] is False
    cleaned, errors = validate_record(_completion_record(), schema)
    assert errors == [] and cleaned is not None
    assert cleaned["feedback_key"] == feedback_key(cleaned)
    assert "uk_feedback_key" in ddl(schema)

    # 未知字段 / 缺必填 / 手工补录缺责任人 / 负值 / 起止倒置均 fail-closed
    for bad in (
        _completion_record(unknown_field="x"),
        _completion_record(verified_by=""),
        _completion_record(actual_duration_minutes=-1),
        _completion_record(actual_start_time="2026-12-20T12:00:00+08:00"),
        {"feedback_type": "actual_completion_time", "record_id": "X"},
    ):
        _, errs = validate_record(bad, schema)
        assert errs, f"非法记录未被拒绝: {bad}"

    # 三类反馈类型均可校验
    for row in (
        _completion_record(record_id="T2"),
        {
            "feedback_type": "actual_pick_path", "record_id": "T3", "warehouse_code": "WH1",
            "occurred_at": "2026-12-20T12:00:00+08:00", "source_system": "WCS", "source": "wms_event",
            "actual_location_sequence": ["1-1-1-1", "1-1-2-1"], "actual_stop_count": 2,
        },
        {
            "feedback_type": "actual_stockout", "record_id": "T4", "warehouse_code": "WH1",
            "occurred_at": "2026-12-20T12:00:00+08:00", "source_system": "Admin.NET", "source": "wms_event",
            "sku_code": "SKU-01", "stockout_qty": 3, "stockout_at": "2026-12-20T11:30:00+08:00",
        },
    ):
        cleaned, errs = validate_record(row, schema)
        assert errs == [] and cleaned is not None

    # 幂等去重 + 样本不足不宣称标定完成
    result = normalize_records([_completion_record(), _completion_record()], schema)
    assert result["summary"]["valid"] == 1 and result["summary"]["deduped"] == 1
    stats = coverage_stats(result["valid"], schema, already_normalized=True)
    assert stats["all_calibration_ready"] is False
    assert all(c["calibration_ready"] is False for c in stats["consumers"])


def test_p01_import_cli_check_and_ddl():
    ddl_out = subprocess.run(
        [sys.executable, "scripts/import_closure_feedback.py", "--ddl"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    assert "ai_closure_feedback" in ddl_out.stdout
    assert "uk_feedback_key" in ddl_out.stdout
    bad = subprocess.run(
        [sys.executable, "scripts/import_closure_feedback.py", "--input", "config/release_gate.json", "--check"],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert bad.returncode == 1


def test_p02_agent_quality_eval_gate_and_honesty():
    from scripts.agent_quality_eval import evaluate
    result = evaluate()
    assert result["ok"] is True
    assert all(result["checks"].values())
    assert result["tools"]["tool_call_success_rate"] >= 0.95
    assert result["tools"]["negative_reject_rate"] == 1.0
    assert result["multi_turn"]["multi_turn_completion_rate"] >= 0.90
    assert result["guards"]["adversarial_total"] == 66
    assert result["guards"]["hallucination_miss_rate"] == 0.0
    assert result["guards"]["injection_miss_rate"] == 0.0
    assert result["guards"]["false_rejection_rate"] == 0.0
    assert result["honesty"]["offline_deterministic"] is True
    assert result["honesty"]["live_llm_measured"] is False
    assert result["honesty"]["not_site_acceptance"] is True

    ci = (ROOT.parent / ".github/workflows/ai-agent-ci.yml").read_text(encoding="utf-8")
    assert "python scripts/agent_quality_eval.py" in ci


def test_s33_candidates_evaluated_and_category_exclusion_disclosed():
    cmp = compare_wave_strategies(_orders(20))
    assert cmp["comparable"] is True
    assert cmp["candidates_evaluated"] == list(AUTO_META_CANDIDATES)
    assert "CATEGORY" not in cmp["candidates_evaluated"]
    assert cmp["excluded_candidates"][0]["strategy"] == "CATEGORY"
    assert "合成压测" in cmp["excluded_candidates"][0]["reason"]
    contract = yaml.safe_load((ROOT / "config/algorithm_contract.yaml").read_text(encoding="utf-8"))
    assert contract["wave"]["auto_meta_exclusion"]["strategy"] == "CATEGORY"
    assert set(contract["wave"]["auto_meta_exclusion"]["disclosed_fields"]) == {
        "candidates_evaluated", "excluded_candidates"
    }


def test_s32_interval_display_policy_and_guard():
    contract = yaml.safe_load((ROOT / "config/algorithm_contract.yaml").read_text(encoding="utf-8"))
    assert contract["forecast"]["interval_display_policy"] == "hide_when_decision_unusable"
    gsrc = (WEB / "src/utils/decisionGuard.ts").read_text(encoding="utf-8")
    vue = (WEB / "src/views/wms/aiCopilot/index.vue").read_text(encoding="utf-8")
    assert "intervalNotice" in gsrc and "不作为补货依据" in gsrc
    assert "m.decisionGuard.intervalNotice" in vue


def test_s31_and_s33_frontend_weight_calibration_and_candidates_smoke():
    subprocess.run(["node", "scripts/smoke-decision-guard.mjs"], cwd=WEB, check=True,
                   capture_output=True, text=True)
    smoke = (WEB / "scripts/smoke-decision-guard.mjs").read_text(encoding="utf-8")
    assert "/auto_is_best=false/" in smoke and "/weight_calibrated=false/" in smoke
    assert "/未评估 CATEGORY/" in smoke
    assert "/预测区间已默认隐藏/" in smoke
    checklist = (ROOT / "docs/现场验收checklist.md").read_text(encoding="utf-8")
    assert "weight_calibrated=false 必须与 auto_is_best 同时展示" in checklist


def test_s34_missing_layer_severity_threshold():
    class _Loc:
        def __init__(self, layer_no):
            self.layer_no = layer_no

    high = _missing_layer_quality([_Loc(1), _Loc(None), _Loc(None), _Loc(None), _Loc(2)],
                                  {"distance_model": "asrs_3d", "asrs_missing_layer_policy": "fail_closed"})
    assert high["severity"] == "high" and high["missing_pct"] == 60.0
    assert "不要开启 asrs_3d" in high["advice"]
    assert "高危·与 blocking 同级" in _missing_layer_warning(
        [_Loc(1), _Loc(None), _Loc(None), _Loc(None), _Loc(2)],
        {"distance_model": "asrs_3d", "asrs_missing_layer_policy": "fail_closed"},
    )
    warn = _missing_layer_quality([_Loc(1), _Loc(None), _Loc(3), _Loc(2), _Loc(2)],
                                  {"distance_model": "asrs_3d", "asrs_missing_layer_policy": "fail_closed"})
    assert warn["severity"] == "warning" and warn["missing_pct"] == 20.0
    assert _missing_layer_quality([_Loc(None)], {"distance_model": "flat"})["severity"] == "none"
    contract = yaml.safe_load((ROOT / "config/algorithm_contract.yaml").read_text(encoding="utf-8"))
    assert contract["fail_closed"]["missing_layer_high_severity_pct"] == 20.0


def test_s35_warehouse_allowlist_batch_migration():
    src = (ROOT / "app/security.py").read_text(encoding="utf-8")
    assert "scripts/migrate_warehouse_allowlist.py --check" in src
    assert "不存在 allow_all_warehouses 放行开关" in src
    tmp = ROOT / "tests" / "_tmp_legacy_tokens.json"
    out = ROOT / "tests" / "_tmp_new_tokens.json"
    exported = ROOT / "tests" / "_tmp_warehouses.json"
    try:
        tmp.write_text(json.dumps({"tok1": {"roles": ["read"], "warehouses": []}}), encoding="utf-8")
        failed = subprocess.run(
            [sys.executable, "scripts/migrate_warehouse_allowlist.py", "--check",
             "--input", str(tmp), "--emit-template", str(out), "--export-warehouses", str(exported)],
            cwd=ROOT, capture_output=True, text=True,
        )
        assert failed.returncode == 1
        assert "tok1" in json.loads(failed.stdout)["missing_warehouses_tokens"]
        assert json.loads(out.read_text(encoding="utf-8"))["tok1"]["warehouses"] == []
        tmp.write_text(json.dumps({"tok1": {"roles": ["read"], "warehouses": ["WH01", "WH02"]}}), encoding="utf-8")
        ok = subprocess.run(
            [sys.executable, "scripts/migrate_warehouse_allowlist.py", "--check",
             "--input", str(tmp), "--emit-template", str(out), "--export-warehouses", str(exported)],
            cwd=ROOT, capture_output=True, text=True,
        )
        assert ok.returncode == 0
        assert json.loads(exported.read_text(encoding="utf-8"))["warehouse_codes"] == ["WH01", "WH02"]
        assert json.loads(out.read_text(encoding="utf-8"))["tok1"]["warehouses"] == ["WH01", "WH02"]
    finally:
        for path in (tmp, out, exported):
            path.unlink(missing_ok=True)


def test_s36_interval_comparison_sample_size_labeled():
    src = (ROOT / "scripts/compare_interval_modes.py").read_text(encoding="utf-8")
    assert '"sample_size"' in src and '"not_generalizable": True' in src
    report = (ROOT / "docs/当前评测与证据基线.md").read_text(encoding="utf-8")
    assert "仅 3 个可评估 SKU" in report and "不可外推" in report
