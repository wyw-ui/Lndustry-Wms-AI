"""第 51 轮 P0-1 / 第 52 轮 §3.1-§3.2 / 第 53 轮 §3.1-§3.3,§3.6：闭环回写字段契约的机器校验、
规范化、向后兼容、线性修正链与消费读取路径。

真源：config/closure_feedback_schema.yaml。

诚实边界：WMS 后端自动回写管道尚未建设（schema.auto_pipeline_built=false）；
本模块提供「字段契约 + 校验 + 幂等键 + 线性修正语义 + 兼容读取 + 覆盖度统计 +
消费读取路径 + MySQL DDL」，使现场可用手工补录 CSV/JSONL 先固定 schema 并累积真实标签，
绝不以建议值/仿真值反填 actual_* 字段。

防漂移：字段类型集、幂等键字段、质量规则、兼容策略、笔误判定规则、下游消费门槛
均从 YAML 读取，不在消费代码中硬编码；scripts/check_closure_feedback_contract.py
逐字段实测「YAML 字段集 = 消费代码期望字段集」并接入 CI。
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

import yaml

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "config" / "closure_feedback_schema.yaml"


def load_closure_schema(path: Any = None) -> dict[str, Any]:
    """加载闭环回写字段契约真源，并校验类型/兼容/规则声明自洽。"""
    target = SCHEMA_PATH if path is None else path
    schema = yaml.safe_load(Path(target).read_text(encoding="utf-8"))
    if not isinstance(schema, dict) or not schema.get("feedback_fields"):
        raise ValueError("闭环回写契约缺失或格式错误")
    supported = supported_field_types(schema)
    for spec in _all_field_specs(schema):
        ftype = str(spec.get("type") or "")
        if ftype not in supported:
            raise ValueError(f"契约字段类型 {ftype!r} 未在 supported_types 中声明")
    key_fields = idempotency_key_fields(schema)
    if not key_fields or any(not str(f).strip() for f in key_fields):
        raise ValueError("storage.idempotency_key_fields 缺失或非法")
    compat = compatibility_policy(schema)
    if compat["current_version"] not in compat["supported_versions"]:
        raise ValueError("compatibility.current_schema_version 必须包含在 supported_schema_versions 中")
    if set(compat["supported_versions"]) & set(compat["legacy_versions"]):
        raise ValueError("compatibility.supported_schema_versions 与 legacy_schema_versions 不得重叠")
    if str(schema.get("schema_version")) != compat["current_version"]:
        raise ValueError("schema_version 与 compatibility.current_schema_version 不一致")
    dup = duplicate_detection_rules(schema)
    if int(dup.get("edit_distance_max", -1)) != 0:
        raise ValueError("duplicate_detection.edit_distance_max 必须为 0（禁止模糊编辑距离误判真实不同对象）")
    return schema


def supported_field_types(schema: Mapping[str, Any]) -> tuple[str, ...]:
    """从契约读取消费代码支持的字段类型集（§3.1，禁止硬编码）。"""
    types = schema.get("supported_types")
    if not isinstance(types, list) or not types:
        raise ValueError("契约缺少 supported_types 声明")
    return tuple(str(t) for t in types)


def idempotency_key_fields(schema: Mapping[str, Any]) -> tuple[str, ...]:
    """从契约读取幂等键组成字段（§3.1，禁止硬编码）。"""
    fields = (schema.get("storage") or {}).get("idempotency_key_fields")
    if not isinstance(fields, list) or not fields:
        raise ValueError("契约缺少 storage.idempotency_key_fields 声明")
    return tuple(str(f) for f in fields)


def compatibility_policy(schema: Mapping[str, Any]) -> dict[str, Any]:
    """第 53 轮 §3.1：从契约读取向后兼容策略真源。"""
    compat = schema.get("compatibility")
    if not isinstance(compat, dict):
        raise ValueError("契约缺少 compatibility 声明")
    return {
        "current_version": str(compat.get("current_schema_version") or ""),
        "supported_versions": [str(v) for v in (compat.get("supported_schema_versions") or [])],
        "legacy_versions": [str(v) for v in (compat.get("legacy_schema_versions") or [])],
        "policy": str(compat.get("policy") or ""),
        "fail_on_unknown_version": bool(compat.get("fail_on_unknown_version", True)),
        "deprecated_schema_flag": str(compat.get("deprecated_schema_flag") or "deprecated_schema"),
        "legacy_counts_toward_calibration": bool(compat.get("legacy_counts_toward_calibration", True)),
        "legacy_quality_rules_same_as_current": bool(compat.get("legacy_quality_rules_same_as_current", True)),
        "legacy_calibration_note": str(compat.get("legacy_calibration_note") or ""),
    }


def duplicate_detection_rules(schema: Mapping[str, Any]) -> dict[str, Any]:
    """第 53 轮 §3.6：从契约读取疑似重复/近似笔误判定规则真源。"""
    rules = schema.get("duplicate_detection")
    if not isinstance(rules, dict):
        raise ValueError("契约缺少 duplicate_detection 声明")
    return dict(rules)


def readiness_policy(schema: Mapping[str, Any]) -> dict[str, Any]:
    """第 54 轮 §3.3：从契约读取 next_action 5 态枚举与组合优先级真源。"""
    policy = schema.get("readiness_policy")
    if not isinstance(policy, dict) or not isinstance(policy.get("states"), list):
        raise ValueError("契约缺少 readiness_policy.states 声明")
    states = sorted(policy["states"], key=lambda s: int(s["priority"]))
    actions = [str(s["action"]) for s in states]
    if len(actions) != len(set(actions)) or len(actions) != 5:
        raise ValueError("readiness_policy.states 必须声明 5 个互不重复的 next_action 态")
    priorities = [int(s["priority"]) for s in states]
    if priorities != list(range(1, 6)):
        raise ValueError("readiness_policy.states 的 priority 必须为 1..5 连续唯一值")
    return {
        "next_action_single_value": bool(policy.get("next_action_single_value", True)),
        "priority_rule": str(policy.get("priority_rule") or ""),
        "automatic_calibration_trigger": bool(policy.get("automatic_calibration_trigger", False)),
        "manual_gate": str(policy.get("manual_gate") or "checklist_14_38_manual_calibration_gate"),
        "states": states,
    }


def _all_field_specs(schema: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    specs = list(schema.get("common_fields") or [])
    for items in (schema.get("feedback_fields") or {}).values():
        specs.extend(list(items or []))
    return specs


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _parse_datetime(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.isoformat()


def _check_field(
    name: str,
    spec: Mapping[str, Any],
    value: Any,
    supported: tuple[str, ...],
) -> tuple[Any, list[str]]:
    """按字段类型声明校验并规范化单字段，返回 (规范化值, 错误列表)。"""
    errors: list[str] = []
    ftype = str(spec.get("type") or "")
    if ftype not in supported:
        return value, [f"{name}: 契约定义了未知类型 {ftype}"]
    required = bool(spec.get("required"))
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            return None, [f"{name}: 必填字段缺失"]
        return None, []
    if ftype == "enum":
        allowed = [str(v) for v in (spec.get("values") or [])]
        if str(value) not in allowed:
            return value, [f"{name}: 必须在 {allowed} 中，实际为 {value!r}"]
        return str(value), []
    if ftype == "string":
        if not isinstance(value, str):
            return value, [f"{name}: 必须为字符串"]
        return value.strip(), []
    if ftype in {"datetime", "datetime_or_null"}:
        parsed = _parse_datetime(value)
        if parsed is None:
            return value, [f"{name}: 必须为 ISO-8601 时间"]
        return parsed, []
    if ftype in {"number", "number_or_null"}:
        if not _is_number(value):
            return value, [f"{name}: 必须为数值（不得为布尔或字符串）"]
        num = float(value)
        if spec.get("min") is not None and num < float(spec["min"]):
            return value, [f"{name}: 不得小于 {spec['min']}"]
        return num, []
    if ftype in {"int", "int_or_null"}:
        if not _is_int(value):
            return value, [f"{name}: 必须为整数"]
        num = int(value)
        if spec.get("min") is not None and num < int(spec["min"]):
            return value, [f"{name}: 不得小于 {spec['min']}"]
        return num, []
    if ftype == "string_list":
        if not isinstance(value, (list, tuple)) or not all(isinstance(v, str) and v.strip() for v in value):
            return value, [f"{name}: 必须为非空字符串数组"]
        items = [str(v).strip() for v in value]
        min_items = int(spec.get("min_items") or 0)
        if len(items) < min_items:
            return value, [f"{name}: 至少需要 {min_items} 个元素"]
        return items, []
    if ftype == "string_or_null":
        if not isinstance(value, str):
            return value, [f"{name}: 必须为字符串"]
        return value.strip(), []
    return value, []


def feedback_key(record: Mapping[str, Any], schema: Mapping[str, Any] | None = None) -> str:
    """幂等键：按契约 storage.idempotency_key_fields 顺序哈希，防手工补录与自动回写双计。"""
    cfg = schema or load_closure_schema()
    fields = idempotency_key_fields(cfg)
    raw = "|".join(str(record.get(k) or "") for k in fields)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def validate_record(raw: Mapping[str, Any], schema: Mapping[str, Any] | None = None) -> tuple[dict[str, Any] | None, list[str]]:
    """严格校验单条闭环回写记录；返回 (规范化记录, 错误列表)。

    未知字段一律拒收（fail-closed），避免拼写错误静默丢失真实标签；
    质量规则全部从契约 quality_rules 读取并执行，杜绝「声明不执行」漂移。
    """
    cfg = schema or load_closure_schema()
    if not isinstance(raw, Mapping):
        return None, ["记录必须为对象/字典"]
    errors: list[str] = []
    supported = supported_field_types(cfg)
    compat = compatibility_policy(cfg)
    common = list(cfg.get("common_fields") or [])
    allowed_types = sorted((cfg.get("feedback_fields") or {}).keys())
    ftype = raw.get("feedback_type")
    if ftype not in allowed_types:
        return None, [f"feedback_type: 必须为 {allowed_types}，实际为 {ftype!r}"]
    fields = common + list((cfg.get("feedback_fields") or {}).get(ftype) or [])
    allowed = {str(f["name"]) for f in fields}
    unknown = sorted(set(raw.keys()) - allowed)
    if unknown:
        errors.append(f"未知字段（拒收以防拼写漂移）: {unknown}")
    normalized: dict[str, Any] = {}
    for spec in fields:
        name = str(spec["name"])
        value, errs = _check_field(name, spec, raw.get(name), supported)
        errors.extend(errs)
        if value is not None:
            normalized[name] = value
    row_version = normalized.get("record_schema_version")
    if row_version and compat["fail_on_unknown_version"]:
        known_versions = set(compat["supported_versions"]) | set(compat["legacy_versions"])
        if row_version not in known_versions:
            errors.append(f"record_schema_version: 未知契约版本 {row_version!r}（支持 {sorted(known_versions)}）")
    rules = cfg.get("quality_rules") or {}
    if rules.get("manual_requires_verified_by") and normalized.get("source") in {"manual_entry", "csv_import"}:
        if not normalized.get("verified_by"):
            errors.append("verified_by: 手工补录/csv_import 必须填写人工复核责任人")
    if ftype == "actual_completion_time":
        start = normalized.get("actual_start_time")
        end = normalized.get("actual_end_time")
        if rules.get("require_real_actual_end_time") and not end:
            errors.append("actual_end_time: 必须回写真实完工时间（不得用计划值替代）")
        if start and end and start > end:
            errors.append("actual_start_time 不得晚于 actual_end_time")
        if (rules.get("forbid_simulated_values_as_actual")
                and normalized.get("source") == "wms_event"
                and normalized.get("verified_by") and "simulation" in str(normalized["verified_by"]).lower()):
            errors.append("禁止以仿真/建议值冒充实际回写")
    # 第 52 轮 §3.2：修正语义（correction_of / supersedes）
    correction_of = normalized.get("correction_of")
    if correction_of:
        if not re.fullmatch(r"[0-9a-f]{32}", str(correction_of)):
            errors.append("correction_of: 必须为 32 位十六进制 feedback_key")
        if rules.get("correction_requires_reason") and not normalized.get("correction_reason"):
            errors.append("correction_reason: 填写 correction_of 时必须说明修正原因")
    elif normalized.get("correction_reason"):
        errors.append("correction_reason: 仅在填写 correction_of 时允许")
    normalized["feedback_key"] = feedback_key(normalized, cfg)
    return (None, errors) if errors else (normalized, [])


def _normalize_record_id(record_id: str) -> str:
    """第 53 轮 §3.6：按契约 duplicate_detection 规则归一化（大小写/标点不敏感 + 数字块去前导零）。

    outbound-001 ≈ outbound-1 ≈ outbound-01；SKU-A1 ≠ SKU-A2（不做编辑距离模糊匹配）。
    """
    text = re.sub(r"[^a-z0-9]", "", str(record_id).lower())
    return re.sub(r"[0-9]+", lambda m: str(int(m.group(0))), text) or "0"


def _suspected_duplicates(
    valid: list[dict[str, Any]],
    schema: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """§3.2 / 第 53 轮 §3.6：同 record_id 不同 key / 归一化近似 record_id 的疑似重复告警。"""
    cfg = schema or load_closure_schema()
    rules = duplicate_detection_rules(cfg)
    by_record: dict[str, list[dict[str, Any]]] = {}
    by_norm: dict[str, set[str]] = {}
    for row in valid:
        rid = str(row.get("record_id") or "")
        by_record.setdefault(rid, []).append(row)
        by_norm.setdefault(_normalize_record_id(rid), set()).add(rid)
    variants = []
    for rid, rows in sorted(by_record.items()):
        keys = {r["feedback_key"] for r in rows}
        if len(keys) > 1:
            variants.append({
                "record_id": rid,
                "reason": "same_record_id_key_variants",
                "feedback_keys": sorted(keys),
                "feedback_types": sorted({r["feedback_type"] for r in rows}),
                "source_systems": sorted({str(r.get("source_system") or "") for r in rows}),
                "diagnosis": "同一 record_id 出现多个 feedback_key（可能属不同反馈类型，也可能 source_system 拼写不一致）",
            })
    near = [
        {"normalized_key": k, "record_ids": sorted(v), "reason": "numeric_prefix_normalized"}
        for k, v in sorted(by_norm.items()) if len(v) > 1
    ]
    return {
        "same_record_id_key_variants": variants,
        "near_duplicate_record_ids": near,
        "count": len(variants) + len(near),
        "rules": {
            "near_duplicate_rule": rules.get("near_duplicate_rule"),
            "normalization_steps": rules.get("normalization_steps"),
            "edit_distance_max": rules.get("edit_distance_max"),
            "numeric_leading_zero_normalized": rules.get("numeric_leading_zero_normalized"),
            "normalization_collision_warning": rules.get("normalization_collision_warning"),
            "reason_codes": rules.get("reason_codes"),
            "examples_flagged": rules.get("examples_flagged"),
            "examples_not_flagged": rules.get("examples_not_flagged"),
        },
        "note": rules.get("note") or "仅告警不阻断；确认属 record_id 笔误时须提交 correction_of 指向旧 feedback_key，勿直接新增孤儿记录",
    }


def _legacy_versions(rows: list[Mapping[str, Any]], compat: Mapping[str, Any]) -> dict[str, Any]:
    """统计显式旧版 schema 记录（read_normalized_jsonl 已为无版本历史落盘行注入 1.0.0）。"""
    legacy = compat["legacy_versions"]
    counts: dict[str, int] = {}
    keys: list[str] = []
    for row in rows:
        ver = str(row.get("record_schema_version") or "")
        if ver in legacy:
            counts[ver] = counts.get(ver, 0) + 1
            keys.append(str(row.get("feedback_key") or ""))
    return {"count": len(keys), "by_version": counts, "feedback_keys": keys}


def normalize_records(
    records: list[Mapping[str, Any]],
    schema: Mapping[str, Any] | None = None,
    existing_keys: Any = None,
    existing_superseded: Any = None,
) -> dict[str, Any]:
    """批量校验 + 幂等去重 + 线性修正语义 + 疑似重复诊断。

    existing_keys: 历史已落盘 feedback_key 集合，用于校验对既有记录的 correction_of 修正引用。
    existing_superseded: 历史已落盘中被 superseded 的 feedback_key 集合，用于拒绝指向旧版本的分叉修正。
    """
    cfg = schema or load_closure_schema()
    rules = cfg.get("quality_rules") or {}
    compat = compatibility_policy(cfg)
    valid: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    seen: set[str] = set()
    deduped = 0
    for idx, raw in enumerate(records):
        cleaned, errors = validate_record(raw, cfg)
        if errors:
            rejected.append({"index": idx, "record_id": raw.get("record_id") if isinstance(raw, Mapping) else None,
                             "errors": errors, "raw": raw})
            continue
        if cleaned is None:
            raise ValueError("validate_record 无错误却未返回规范化记录，拒绝继续归一化")
        # 第 54 轮 §3.5：无 record_schema_version 的旧版落盘/手工补录行统一推断为已知最早 legacy 版本，
        # 保证 normalize_records 与 read_normalized_jsonl 的 legacy 计数、双口径有效样本完全一致
        if not cleaned.get("record_schema_version") and compat["legacy_versions"]:
            cleaned["record_schema_version"] = compat["legacy_versions"][0]
        if rules.get("reject_duplicate_feedback_key", True) and cleaned["feedback_key"] in seen:
            deduped += 1
            continue
        seen.add(cleaned["feedback_key"])
        valid.append(cleaned)

    # 修正语义：correction_of 必须指向同批或历史已存在的 feedback_key；
    # 第 53 轮 §3.3：只允许线性指向「当前未被 superseded 的最新版本」，分叉/成环一律 fail-closed。
    known_keys = set(seen) | {str(k) for k in (existing_keys or ())}
    known_superseded = {str(k) for k in (existing_superseded or ())}
    superseded: list[dict[str, Any]] = []
    active: list[dict[str, Any]] = []
    if rules.get("correction_requires_existing_key", True):
        for row in valid:
            target = row.get("correction_of")
            if not target:
                active.append(row)
                continue
            if target not in known_keys or target == row["feedback_key"]:
                rejected.append({
                    "index": -1, "record_id": row.get("record_id"),
                    "errors": [f"correction_of: 指向不存在的 feedback_key {target}（悬空修正引用）"],
                    "raw": row,
                })
                continue
            if rules.get("correction_requires_active_target", True) and target in known_superseded:
                rejected.append({
                    "index": -1, "record_id": row.get("record_id"),
                    "errors": [f"correction_chain_forked: correction_of 指向已被 superseded 的历史旧版本 "
                               f"{target}（必须指向当前未被 superseded 的最新版本；修正链仅允许线性）"],
                    "raw": row,
                })
                continue
            active.append(row)
    else:
        active = list(valid)

    # 同一 target 被多条修正记录指向 = 分叉，仅保留首条，其余拒收
    if rules.get("correction_chain_policy") == "linear_latest_only":
        by_target: dict[str, list[dict[str, Any]]] = {}
        for row in active:
            target = row.get("correction_of")
            if target:
                by_target.setdefault(target, []).append(row)
        for target, corrections in sorted(by_target.items()):
            for extra in corrections[1:]:
                rejected.append({
                    "index": -1, "record_id": extra.get("record_id"),
                    "errors": [f"correction_chain_forked: feedback_key {target} 已被 "
                               f"{corrections[0]['feedback_key']} 修正，禁止第二条修正指向同一旧版本"],
                    "raw": extra,
                })
        fork_ids = {id(x) for cs in by_target.values() for x in cs[1:]}
        active = [r for r in active if id(r) not in fork_ids]
        # 环检测：沿 correction_of 追溯，若回到自身则拒收
        correction_target = {r["feedback_key"]: r.get("correction_of") for r in active if r.get("correction_of")}
        for row in list(active):
            cur = row["feedback_key"]
            visited: set[str] = set()
            while cur in correction_target:
                if cur in visited:
                    rejected.append({
                        "index": -1, "record_id": row.get("record_id"),
                        "errors": ["correction_chain_cycle: 修正链成环（必须线性指向未被 superseded 的最新版本）"],
                        "raw": row,
                    })
                    active.remove(row)
                    break
                visited.add(cur)
                cur = correction_target[cur]

    superseded_by_key = {r["correction_of"]: r["feedback_key"] for r in active if r.get("correction_of")}
    kept: list[dict[str, Any]] = []
    for row in active:
        key = row["feedback_key"]
        if key in superseded_by_key:
            superseded.append({"feedback_key": key, "record_id": row.get("record_id"),
                               "superseded_by": superseded_by_key[key]})
            continue
        kept.append(row)
    valid = kept
    legacy = _legacy_versions(valid, compat)

    by_type: dict[str, int] = {}
    for row in valid:
        by_type[row["feedback_type"]] = by_type.get(row["feedback_type"], 0) + 1
    suspected = _suspected_duplicates(valid, cfg) if rules.get("warn_suspected_duplicate_record_id") else {
        "same_record_id_key_variants": [], "near_duplicate_record_ids": [], "count": 0,
        "rules": duplicate_detection_rules(cfg), "note": "诊断未启用",
    }
    return {
        "schema_version": cfg.get("schema_version"),
        "auto_pipeline_built": bool(cfg.get("auto_pipeline_built")),
        "valid": valid,
        "rejected": rejected,
        "deduped": deduped,
        "superseded": superseded,
        "suspected_duplicates": suspected,
        "legacy_schema": {
            "count": legacy["count"],
            "by_version": legacy["by_version"],
            "deprecated_schema_flag": compat["deprecated_schema_flag"],
            "policy": compat["policy"],
            "note": compat.get("note") or "",
        },
        "summary": {
            "input": len(records),
            "valid": len(valid),
            "rejected": len(rejected),
            "deduped": deduped,
            "superseded": len(superseded),
            "legacy_schema_count": legacy["count"],
            "suspected_duplicate_warnings": suspected["count"],
            "by_type": by_type,
        },
    }


def coverage_stats(
    records: list[Mapping[str, Any]],
    schema: Mapping[str, Any] | None = None,
    already_normalized: bool = False,
) -> dict[str, Any]:
    """下游消费门槛统计：样本不足时 calibration_ready=false，不得宣称已标定。"""
    cfg = schema or load_closure_schema()
    if already_normalized:
        valid = [dict(row) for row in records]
        by_type: dict[str, int] = {}
        for row in valid:
            by_type[row["feedback_type"]] = by_type.get(row["feedback_type"], 0) + 1
        legacy = _legacy_versions(valid, compatibility_policy(cfg))
        total_summary = {"input": len(valid), "valid": len(valid), "rejected": 0, "deduped": 0,
                         "superseded": 0, "legacy_schema_count": legacy["count"],
                         "suspected_duplicate_warnings": 0, "by_type": by_type}
    else:
        normalized = normalize_records(records, cfg)
        valid = normalized["valid"]
        by_type = normalized["summary"]["by_type"]
        total_summary = normalized["summary"]
    manual = sum(1 for row in valid if row.get("source") in {"manual_entry", "csv_import"})
    consumers = []
    for item in cfg.get("downstream_consumers") or []:
        uses = list(item.get("uses") or [])
        available = min(by_type.get(name, 0) for name in uses) if uses else 0
        minimum = int(item.get("min_samples") or 20)
        consumers.append({
            "name": item["name"],
            "uses": uses,
            "available_matched_samples": available,
            "min_samples": minimum,
            "remaining_samples": max(0, minimum - available),
            "calibration_ready": available >= minimum,
            "trigger": item.get("trigger") or "manual_checklist_14_38_after_readiness_ready",
        })
    compat = compatibility_policy(cfg)
    legacy_count = legacy["count"]
    legacy_counts = compat["legacy_counts_toward_calibration"]
    return {
        "schema_version": cfg.get("schema_version"),
        "auto_pipeline_built": bool(cfg.get("auto_pipeline_built")),
        "summary": total_summary,
        "effective_valid_samples": len(valid),
        # 第 54 轮 §3.5：显式双口径，读者不必猜 legacy 是否计入有效样本
        "effective_valid_samples_including_legacy": len(valid),
        "effective_valid_samples_excluding_legacy": len(valid) - legacy_count,
        "legacy_schema_count": legacy_count,
        "legacy_counts_toward_calibration": legacy_counts,
        "legacy_quality_rules_same_as_current": compat["legacy_quality_rules_same_as_current"],
        "legacy_calibration_note": compat["legacy_calibration_note"],
        "manual_entry_count": manual,
        "consumers": consumers,
        "all_calibration_ready": all(c["calibration_ready"] for c in consumers),
        "note": (
            f"真实闭环样本不足时权重标定/AUTO 最优性/区间精度一律不得宣称已验收；"
            f"superseded 记录已剔除，不计入有效样本；legacy(1.0.0/1.1.0) 按当前 1.2.0 规则二次校验通过后"
            f"{'计入' if legacy_counts else '不计入'} effective_valid_samples，"
            f"且进入 checklist 14.38 评审前仍须按 next_action 处理旧版迁移"
        ),
    }


def ddl(schema: Mapping[str, Any] | None = None, table: str | None = None) -> str:
    """审计库建表 DDL（字段名以契约为准，未自动执行）。"""
    cfg = schema or load_closure_schema()
    target = table or (cfg.get("storage") or {}).get("audit_db_table") or "ai_closure_feedback"
    return str(cfg["ddl"]).format(table=target)


def to_jsonl(records: list[Mapping[str, Any]], path: Any, schema: Mapping[str, Any] | None = None) -> int:
    """将规范化记录写入 JSONL（一行一条，UTF-8），写入当前 record_schema_version。"""
    cfg = schema or load_closure_schema()
    version = str(cfg.get("schema_version") or "")
    target = Path(path)
    if not target.is_absolute():
        target = ROOT / target
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        for row in records:
            out = dict(row)
            if version:
                out["record_schema_version"] = version
            fh.write(json.dumps(out, ensure_ascii=False, default=str) + "\n")
    return len(records)


def read_normalized_jsonl(path: Any, schema: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """第 52 轮 §3.1 / 第 53 轮 §3.1 消费读取路径：从落盘 JSONL 读取并按当前契约二次校验。

    契约升级后旧版（1.0.0/1.1.0）落盘数据仍可读，逐行标 deprecated_schema=true 并统计；
    未知版本号或幂等键算法漂移一律 fail-closed 拒收，避免静默漂移或丢失真实标签。
    """
    cfg = schema or load_closure_schema()
    compat = compatibility_policy(cfg)
    target = Path(path)
    if not target.is_absolute():
        target = ROOT / target
    key_name = str((cfg.get("storage") or {}).get("idempotency_key") or "feedback_key")
    rows: list[dict[str, Any]] = []
    legacy_rows: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    key_drift: list[dict[str, Any]] = []
    if target.is_file():
        for line_no, line in enumerate(target.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"已落盘 JSONL 第 {line_no} 行解析失败: {exc}") from exc
            if not isinstance(obj, dict):
                raise ValueError(f"已落盘 JSONL 第 {line_no} 行必须为对象")
            raw_obj = dict(obj)
            stored_key = raw_obj.pop(key_name, None)
            row_version = raw_obj.get("record_schema_version")
            if row_version is None:
                inferred_version = (compat["legacy_versions"] or [compat["current_version"]])[0]
                raw_obj["record_schema_version"] = inferred_version
                row_version = inferred_version
            if compat["fail_on_unknown_version"] and str(row_version) not in (
                set(compat["supported_versions"]) | set(compat["legacy_versions"])
            ):
                rejected.append({
                    "index": line_no, "record_id": obj.get("record_id"),
                    "errors": [f"record_schema_version: 未知契约版本 {row_version!r}（禁止读取）"],
                    "raw": obj,
                })
                continue
            cleaned, errors = validate_record(raw_obj, cfg)
            if errors:
                rejected.append({"index": line_no, "record_id": obj.get("record_id"),
                                 "errors": errors, "raw": obj})
                continue
            if cleaned is None:
                raise ValueError("validate_record 无错误却未返回规范化记录，拒绝读取该行")
            if stored_key is not None and stored_key != cleaned["feedback_key"]:
                key_drift.append({"line": line_no, "record_id": obj.get("record_id"),
                                  "stored": stored_key, "expected": cleaned["feedback_key"]})
                rejected.append({
                    "index": line_no, "record_id": obj.get("record_id"),
                    "errors": [f"{key_name}: 契约幂等键算法已变更，旧值 {stored_key} 与现值 "
                               f"{cleaned['feedback_key']} 不一致（须重新导入）"],
                    "raw": obj,
                })
                continue
            if str(row_version) in compat["legacy_versions"]:
                legacy_rows.append({
                    "line": line_no, "record_id": obj.get("record_id"),
                    "record_schema_version": row_version,
                    compat["deprecated_schema_flag"]: True,
                })
            rows.append(raw_obj)
    result = normalize_records(rows, cfg)
    result["rejected"] = rejected + result["rejected"]
    result["key_drift"] = key_drift
    result["legacy_rows"] = legacy_rows
    result["summary"]["input"] += len(rejected)
    result["summary"]["rejected"] = len(result["rejected"])
    return result


def _next_action(report: dict[str, Any], schema: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """第 53 轮 §3.2 / 第 54 轮 §3.3：5 态 next_action 枚举 + 组合优先级真源执行。

    单值输出；按 readiness_policy.states.priority 升序取首个命中态，
    其他同时命中的低优先级态在 suppressed_actions 中披露，避免组合情况黑盒。
    """
    cfg = schema or load_closure_schema()
    policy = readiness_policy(cfg)
    summary = report["normalization_summary"]
    coverage = report["coverage"]
    matched = {
        "fix_rejected_records_before_calibration": bool(summary["rejected"] or report.get("key_drift")),
        "review_suspected_duplicates_before_calibration": bool(summary["suspected_duplicate_warnings"]),
        "migrate_legacy_schema_records": bool(summary["legacy_schema_count"]),
        "need_more_real_samples": not coverage["all_calibration_ready"],
        "ready_for_manual_calibration_review": bool(coverage["all_calibration_ready"]),
    }
    ordered = sorted(policy["states"], key=lambda s: int(s["priority"]))
    chosen: Mapping[str, Any] | None = None
    suppressed: list[dict[str, Any]] = []
    for state in ordered:
        action = str(state["action"])
        if not matched.get(action):
            continue
        if chosen is None or int(state["priority"]) < int(chosen["priority"]):
            if chosen is not None:
                suppressed.append({"action": str(chosen["action"]), "priority": int(chosen["priority"])})
            chosen = state
        else:
            suppressed.append({"action": action, "priority": int(state["priority"])})
    if chosen is None:
        raise ValueError("readiness_policy.states 未覆盖任何 next_action 状态，拒绝给出放行结论")
    return {
        "action": str(chosen["action"]),
        "reason": str(chosen["reason"]),
        "priority": int(chosen["priority"]),
        "blocking": bool(chosen["blocking"]),
        "suppressed_actions": suppressed,
        "state_catalog": [
            {"action": str(s["action"]), "priority": int(s["priority"]), "blocking": bool(s["blocking"])}
            for s in ordered
        ],
        "priority_rule": policy["priority_rule"],
        "consumer": policy["manual_gate"],
        "automatic_calibration_trigger": policy["automatic_calibration_trigger"],
        "auto_pipeline_built": bool(report.get("auto_pipeline_built")),
        "effective_samples": coverage["effective_valid_samples"],
        "effective_samples_including_legacy": coverage["effective_valid_samples_including_legacy"],
        "effective_samples_excluding_legacy": coverage["effective_valid_samples_excluding_legacy"],
        "legacy_counts_toward_calibration": coverage["legacy_counts_toward_calibration"],
        "superseded_excluded": summary["superseded"],
        "threshold": max((c["min_samples"] for c in coverage["consumers"]), default=20),
    }


def readiness_report(path: Any = None, schema: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """闭环回写读取路径验收：schema → 落盘读取 → 去重/修正 → 覆盖度 → calibration_ready → next_action。

    ok 表示「读取与校验链路正常」，不代表 calibration_ready=true（真实样本不足时仍为 false）。
    """
    cfg = schema or load_closure_schema()
    target = path or (cfg.get("storage") or {}).get("staging_jsonl") or "data/closure_feedback.jsonl"
    normalized = read_normalized_jsonl(target, cfg)
    coverage = coverage_stats(normalized["valid"], cfg, already_normalized=True)
    report = {
        "ok": normalized["summary"]["rejected"] == 0,
        "schema_version": cfg.get("schema_version"),
        "status": cfg.get("status"),
        "auto_pipeline_built": bool(cfg.get("auto_pipeline_built")),
        "source": str(target),
        "normalization_summary": normalized["summary"],
        "legacy_schema": normalized["legacy_schema"],
        "legacy_rows": normalized["legacy_rows"],
        "superseded": normalized["superseded"],
        "suspected_duplicates": normalized["suspected_duplicates"],
        "coverage": coverage,
        "note": "本链路仅消费手工补录/已落盘真实结果；自动事件回写管道未建，样本不足时 calibration_ready=false",
    }
    report["next_action"] = _next_action(report, cfg)
    return report


def contract_fingerprint(schema: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """消费代码期望的契约指纹（供 CI 锁定，防 YAML 字段集/规则被悄悄改动）。"""
    cfg = schema or load_closure_schema()
    def _specs(items: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
        return [
            {k: v for k, v in s.items() if k in {"name", "type", "required", "values", "min", "min_items"}}
            for s in items
        ]
    return {
        "schema_version": cfg.get("schema_version"),
        "compatibility": compatibility_policy(cfg),
        "supported_types": list(supported_field_types(cfg)),
        "idempotency_key_fields": list(idempotency_key_fields(cfg)),
        "common_fields": _specs(list(cfg.get("common_fields") or [])),
        "feedback_fields": {
            k: _specs(list(v or [])) for k, v in sorted((cfg.get("feedback_fields") or {}).items())
        },
        "quality_rules": dict(cfg.get("quality_rules") or {}),
        "duplicate_detection": duplicate_detection_rules(cfg),
        "readiness_policy": readiness_policy(cfg),
        "downstream_consumers": list(cfg.get("downstream_consumers") or []),
        "ddl_columns": re.findall(
            r"^\s*([a-z_]+)\s+(?:BIGINT|VARCHAR|DATETIME|LONGTEXT)",
            str(cfg.get("ddl") or ""), re.M,
        ),
    }
