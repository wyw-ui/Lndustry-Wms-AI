#!/usr/bin/env python3
"""第 52 轮 §3.1 / 第 53 轮 §3.1-§3.3,§3.6：闭环回写 schema ↔ 消费代码漂移门禁（CI 必过）。

校验真源 config/closure_feedback_schema.yaml 与消费代码 app/analytics/closure_feedback.py：
  1. YAML 字段集 = 消费代码期望字段集：逐字段生成合法/非法探测样本，实测
     validate_record 接受合法值并拒绝非法值（不是注释比对）；
  2. 契约指纹 = config/closure_feedback_contract_lock.json（防 YAML 字段/规则悄悄改动）；
  3. DDL 列覆盖 common_fields 与修正字段，feedback_key 与 uk_feedback_key 存在；
  4. feedback_key() 从契约 idempotency_key_fields 动态读取，未硬编码字段名；
  5. 向后兼容、线性修正链、笔误规则、next_action 均执行可执行探测（第 53 轮）；
  6. CI 工作流包含本门禁。

用法：
  python scripts/check_closure_feedback_contract.py --check
  python scripts/check_closure_feedback_contract.py --update-lock   # 契约经评审升级后更新锁文件
"""
from __future__ import annotations

import argparse
import inspect
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.analytics.closure_feedback import (  # noqa: E402
    _normalize_record_id, compatibility_policy, contract_fingerprint,
    coverage_stats, duplicate_detection_rules, feedback_key, load_closure_schema,
    normalize_records, readiness_policy, readiness_report, read_normalized_jsonl,
    validate_record,
)

SCHEMA_PATH = ROOT / "config" / "closure_feedback_schema.yaml"
LOCK_PATH = ROOT / "config" / "closure_feedback_contract_lock.json"
CI_PATH = ROOT.parent / ".github" / "workflows" / "ai-agent-ci.yml"
SAMPLE_DATETIME = "2026-12-20T12:00:00+08:00"


CORRECTION_KEY = "a" * 32
CORRECTION_REASON = "修正 record_id 笔误"


def _sample_values(spec: dict[str, Any]) -> tuple[Any, Any]:
    """返回 (合法值, 非法值) 探测对。"""
    ftype = str(spec.get("type") or "")
    name = str(spec.get("name") or "")
    minimum = spec.get("min")
    if ftype == "enum":
        values = list(spec.get("values") or [])
        return (values[0] if values else "V1"), "__INVALID_ENUM__"
    if name == "correction_of":
        return CORRECTION_KEY, "not-a-feedback-key"
    if ftype == "string":
        return "V1", 12345
    if ftype in {"datetime", "datetime_or_null"}:
        return SAMPLE_DATETIME, "not-a-datetime"
    if ftype in {"number", "number_or_null"}:
        legal = float(minimum) + 1.0 if minimum is not None else 1.0
        return legal, "not-a-number"
    if ftype in {"int", "int_or_null"}:
        legal = int(minimum) + 1 if minimum is not None else 1
        return legal, "not-an-int"
    if ftype == "string_list":
        legal = ["A"] * max(1, int(spec.get("min_items") or 1))
        return legal, [""]
    if ftype == "string_or_null":
        return "V1", 12345
    raise ValueError(f"未知的探测类型 {ftype!r}")


def _base_record(ftype: str, fields: list[dict[str, Any]]) -> dict[str, Any]:
    row: dict[str, Any] = {}
    for spec in fields:
        if spec.get("required"):
            legal, _ = _sample_values(spec)
            row[str(spec["name"])] = legal
    row["feedback_type"] = ftype  # 覆盖 enum 探测默认值，确保选择当前 feedback_type
    return row


def check() -> list[str]:
    errors: list[str] = []
    schema = load_closure_schema()
    fingerprint = contract_fingerprint(schema)

    # 1) 锁文件对账
    if not LOCK_PATH.is_file():
        errors.append(f"缺少契约锁文件 {LOCK_PATH.name}（运行 --update-lock 生成并经评审）")
    else:
        locked = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
        if locked != fingerprint:
            errors.append("closure_feedback_schema.yaml 与消费代码期望契约指纹漂移（需同步 --update-lock 并复核消费代码）")

    # 2) 逐字段可执行探测：YAML 字段集 = 消费代码期望字段集
    common = list(schema.get("common_fields") or [])
    probed = 0
    for ftype, type_fields in (schema.get("feedback_fields") or {}).items():
        fields = common + list(type_fields or [])
        base = _base_record(ftype, fields)
        cleaned, errs = validate_record(base, schema)
        if errs or cleaned is None:
            errors.append(f"契约最小合法样本未能通过消费代码校验（{ftype}）: {errs}")
            continue
        for spec in fields:
            name = str(spec["name"])
            legal, illegal = _sample_values(spec)
            if name == "feedback_type":
                legal = ftype  # 保留当前探测类型，避免 enum 首值把样本切到别的反馈类型
            ok_row = dict(base)
            if name == "correction_of":
                ok_row["correction_reason"] = CORRECTION_REASON
            elif name == "correction_reason":
                ok_row["correction_of"] = CORRECTION_KEY
            ok_row[name] = legal
            _, ok_errs = validate_record(ok_row, schema)
            if ok_errs:
                errors.append(f"字段 {ftype}.{name} 合法值 {legal!r} 被消费代码误拒: {ok_errs}")
            bad_row = dict(base)
            if name == "correction_of":
                bad_row["correction_reason"] = CORRECTION_REASON
            elif name == "correction_reason":
                bad_row["correction_of"] = CORRECTION_KEY
            bad_row[name] = illegal
            _, bad_errs = validate_record(bad_row, schema)
            if not bad_errs:
                errors.append(f"字段 {ftype}.{name} 非法值 {illegal!r} 未被消费代码拒绝（契约未生效）")
            probed += 1
    stockout_fields = common + list(schema["feedback_fields"]["actual_stockout"])
    _, unknown_errs = validate_record(
        {**_base_record("actual_stockout", stockout_fields), "__unknown_field__": "x"}, schema
    )
    if not unknown_errs:
        errors.append("未知字段未被消费代码拒收（fail-closed 漂移）")
    if probed == 0:
        errors.append("未探测到任何契约字段")

    # 3) DDL 对账
    ddl_text = str(schema.get("ddl") or "")
    ddl_cols = set(fingerprint["ddl_columns"])
    common_names = {str(f["name"]) for f in common}
    for col in sorted(common_names | {"correction_of", "correction_reason"}):
        if col not in ddl_cols:
            errors.append(f"DDL 缺少契约列 {col}")
    if "uk_feedback_key" not in ddl_text or "idx_correction_of" not in ddl_text:
        errors.append("DDL 缺少 uk_feedback_key 或 idx_correction_of 索引")

    # 4) 幂等键必须从契约动态读取
    fkey_src = inspect.getsource(feedback_key)
    if "idempotency_key_fields(cfg)" not in fkey_src or '"source_system"' in fkey_src:
        errors.append("feedback_key() 未从契约 idempotency_key_fields 动态读取字段（存在硬编码漂移风险）")
    if "supported_field_types(cfg)" not in inspect.getsource(validate_record):
        errors.append("validate_record() 未从契约 supported_types 读取类型集")

    # 5) 第 53 轮 §3.1/§3.2/§3.3/§3.6 可执行行为探测
    compat = compatibility_policy(schema)
    dup_rules = duplicate_detection_rules(schema)
    tmp_dir = Path(__file__).resolve().parents[1] / "tests"
    legacy_row = _base_record("actual_completion_time", common + list(schema["feedback_fields"]["actual_completion_time"]))
    legacy_row["source"] = "manual_entry"
    legacy_row["verified_by"] = "现场工程师A"
    legacy_row["feedback_key"] = feedback_key(legacy_row, schema)
    legacy_file = tmp_dir / "_tmp_contract_legacy_probe.jsonl"
    try:
        legacy_file.write_text(json.dumps(legacy_row, ensure_ascii=False) + "\n", encoding="utf-8")
        legacy_read = read_normalized_jsonl(legacy_file, schema)
        if legacy_read["summary"]["valid"] != 1 or legacy_read["summary"]["legacy_schema_count"] != 1:
            errors.append("旧版（无 record_schema_version）落盘数据未被兼容读取并计入 legacy_schema_count")
        if not legacy_read["legacy_rows"] or not legacy_read["legacy_rows"][0].get(compat["deprecated_schema_flag"]):
            errors.append("旧版落盘数据未逐行标 deprecated_schema=true（§3.1）")
        rdy = readiness_report(legacy_file, schema)
        if rdy["next_action"]["action"] != "migrate_legacy_schema_records":
            errors.append("readiness_report.next_action 未指向 migrate_legacy_schema_records（§3.2）")
        if rdy["next_action"]["automatic_calibration_trigger"] is not False:
            errors.append("readiness_report 不得宣称存在自动标定触发（§3.2）")
        unknown = dict(legacy_row, record_schema_version="9.9.9")
        assert unknown["feedback_key"] == feedback_key(legacy_row, schema)
        unknown_file = tmp_dir / "_tmp_contract_unknown_version_probe.jsonl"
        try:
            unknown_file.write_text(json.dumps(unknown, ensure_ascii=False) + "\n", encoding="utf-8")
            if read_normalized_jsonl(unknown_file, schema)["summary"]["rejected"] != 1:
                errors.append("未知 record_schema_version 未被 fail-closed 拒收（§3.1）")
        finally:
            unknown_file.unlink(missing_ok=True)
    finally:
        legacy_file.unlink(missing_ok=True)

    # 线性修正链：A←B←C 合法；A←B 与 A←C 分叉拒收；指向历史已 superseded 目标拒收
    a = _base_record("actual_completion_time", common + list(schema["feedback_fields"]["actual_completion_time"]))
    a["source"] = "manual_entry"
    a["verified_by"] = "现场工程师A"
    a_clean, _ = validate_record(a, schema)
    assert a_clean is not None
    a_key = a_clean["feedback_key"]
    b = dict(a, record_id="TASK-B", correction_of=a_key, correction_reason="修正 A")
    b_clean, _ = validate_record(b, schema)
    assert b_clean is not None
    b_key = b_clean["feedback_key"]
    c = dict(a, record_id="TASK-C", correction_of=b_key, correction_reason="修正 B")
    c_clean, _ = validate_record(c, schema)
    assert c_clean is not None
    linear = normalize_records([a, b, c], schema)
    if linear["summary"]["valid"] != 1 or linear["valid"][0]["feedback_key"] != c_clean["feedback_key"]:
        errors.append("线性修正链 A←B←C 未正确收敛到最新版本 C（§3.3）")
    fork = normalize_records([a, b, dict(a, record_id="TASK-D", correction_of=a_key, correction_reason="再次修正 A")], schema)
    if fork["summary"]["valid"] != 1 or fork["summary"]["rejected"] != 1:
        errors.append("修正链分叉（同一 target 多条修正）未被 fail-closed 拒收（§3.3）")
    stale = normalize_records([dict(a, record_id="TASK-E", correction_of=a_key, correction_reason="指向旧版本")],
                              schema, existing_superseded={a_key})
    if stale["summary"]["rejected"] != 1:
        errors.append("指向历史已 superseded 目标的修正未被 fail-closed 拒收（§3.3）")

    # 近似笔误规则：reason 与 rules 输出，且 SKU-A1 vs SKU-A2 不误报
    dup_probe = normalize_records([dict(a, record_id="outbound-001"), dict(a, record_id="outbound-01")], schema)
    near = dup_probe["suspected_duplicates"]["near_duplicate_record_ids"]
    if not near or near[0].get("reason") != "numeric_prefix_normalized":
        errors.append("近似笔误告警缺少 reason=numeric_prefix_normalized（§3.6）")
    if dup_probe["suspected_duplicates"]["rules"].get("edit_distance_max") != dup_rules.get("edit_distance_max"):
        errors.append("suspected_duplicates.rules 未从契约 duplicate_detection 读取（§3.6）")
    non_typo = normalize_records([dict(a, record_id="SKU-A1"), dict(a, record_id="SKU-A2")], schema)
    if non_typo["suspected_duplicates"]["count"]:
        errors.append("SKU-A1 vs SKU-A2 被误判为近似笔误（§3.6）")

    # 第 54 轮 §3.4：从 YAML 正反例动态实测归一化规则，杜绝「规则披露与代码不一致」
    steps = dup_rules.get("normalization_steps")
    if not isinstance(steps, list) or len(steps) != 3 or not dup_rules.get("normalization_collision_warning"):
        errors.append("duplicate_detection 缺少 normalization_steps 三步披露或 normalization_collision_warning（§3.4）")
    if "normalization_steps" not in dup_probe["suspected_duplicates"]["rules"]:
        errors.append("suspected_duplicates.rules 未输出 normalization_steps（§3.4）")
    for example in dup_rules.get("examples_flagged") or []:
        pair = example.split("（")[0].split("≈")
        if len(pair) != 2:
            errors.append(f"examples_flagged 格式非法: {example}")
            continue
        left, right = pair[0].strip(), pair[1].strip()
        if _normalize_record_id(left) != _normalize_record_id(right):
            errors.append(f"examples_flagged 正反例与归一化代码不一致: {left} vs {right}")
    for example in dup_rules.get("examples_not_flagged") or []:
        pair = example.split("（")[0].split("vs")
        if len(pair) != 2:
            errors.append(f"examples_not_flagged 格式非法: {example}")
            continue
        left, right = pair[0].strip(), pair[1].strip()
        if _normalize_record_id(left) == _normalize_record_id(right):
            errors.append(f"examples_not_flagged 被归一化误合并: {left} vs {right}")
    collision = normalize_records([dict(a, record_id="outbound-001"), dict(a, record_id="outbound-1")], schema)
    if not collision["suspected_duplicates"]["near_duplicate_record_ids"]:
        errors.append("outbound-001 vs outbound-1 未按前导零归一化告警（§3.4）")

    # 第 54 轮 §3.3：5 态枚举 + 组合优先级可执行探测
    policy = readiness_policy(schema)
    catalog = [s["action"] for s in policy["states"]]
    if len(catalog) != 5 or len(set(catalog)) != 5:
        errors.append("readiness_policy.states 未声明 5 个唯一 next_action 态（§3.3）")
    legacy_file.write_text(json.dumps(legacy_row, ensure_ascii=False) + "\n", encoding="utf-8")
    legacy_rdy = readiness_report(legacy_file, schema)
    if [s["action"] for s in legacy_rdy["next_action"]["state_catalog"]] != catalog:
        errors.append("next_action.state_catalog 与契约 5 态枚举不一致（§3.3）")
    if legacy_rdy["next_action"]["action"] != "migrate_legacy_schema_records":
        errors.append("legacy + 样本不足组合未按优先级取 migrate_legacy_schema_records（§3.3）")
    if "need_more_real_samples" not in {
        s["action"] for s in legacy_rdy["next_action"]["suppressed_actions"]
    }:
        errors.append("组合情况未披露被压制低优先级态 need_more_real_samples（§3.3）")
    # 第 54 轮 §3.5：legacy 与 effective_valid_samples 双口径
    cov = legacy_rdy["coverage"]
    if (cov["effective_valid_samples_including_legacy"] != 1
            or cov["effective_valid_samples_excluding_legacy"] != 0
            or cov["legacy_counts_toward_calibration"] is not True):
        errors.append("coverage 未同时披露含/不含 legacy 的有效样本数与计入口径（§3.5）")
    if legacy_rdy["next_action"]["effective_samples_including_legacy"] != 1:
        errors.append("next_action 未披露含 legacy 的有效样本数（§3.5）")
    # 更高优先级态胜出：拒收 + legacy + 样本不足 -> fix_rejected_records_before_calibration
    mixed = dict(legacy_row, record_schema_version="9.9.9")
    mixed_file = tmp_dir / "_tmp_contract_mixed_priority_probe.jsonl"
    try:
        mixed_file.write_text(
            json.dumps(legacy_row, ensure_ascii=False) + "\n" + json.dumps(mixed, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        mixed_rdy = readiness_report(mixed_file, schema)
        if mixed_rdy["next_action"]["action"] != "fix_rejected_records_before_calibration":
            errors.append("拒收 + legacy 组合未按优先级 1 取 fix_rejected_records_before_calibration（§3.3）")
        suppressed = {s["action"] for s in mixed_rdy["next_action"]["suppressed_actions"]}
        if not {"migrate_legacy_schema_records", "need_more_real_samples"}.issubset(suppressed):
            errors.append("组合情况未完整披露被压制的低优先级态（§3.3）")
    finally:
        mixed_file.unlink(missing_ok=True)
        legacy_file.unlink(missing_ok=True)

    for item in schema.get("downstream_consumers") or []:
        if not item.get("trigger"):
            errors.append(f"downstream_consumers.{item.get('name')} 缺少 trigger 消费者声明（§3.2）")

    # 6) CI 门禁接线
    if CI_PATH.is_file() and "check_closure_feedback_contract.py --check" not in CI_PATH.read_text(encoding="utf-8"):
        errors.append("CI 工作流未接入 check_closure_feedback_contract.py --check")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="仅校验（默认）")
    ap.add_argument("--update-lock", action="store_true", help="按当前契约更新锁文件")
    args = ap.parse_args()
    if args.update_lock:
        LOCK_PATH.write_text(
            json.dumps(contract_fingerprint(load_closure_schema()), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"[closure-feedback-contract] LOCK UPDATED: {LOCK_PATH.name}")
        return 0
    errors = check()
    if errors:
        print("[closure-feedback-contract] FAIL:")
        for err in errors:
            print(f"  - {err}")
        return 1
    print("[closure-feedback-contract] PASS: YAML 字段集 = 消费代码期望字段集（逐字段探测 + 指纹锁定 + DDL 对账）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
