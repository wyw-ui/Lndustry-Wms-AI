#!/usr/bin/env python3
"""第 51 轮 P0-1 / 第 52 轮 §3.1-§3.2 / 第 53 轮 §3.1-§3.3,§3.6：现场手工补录闭环回写数据的契约校验与导入工具。

用法：
  python scripts/import_closure_feedback.py --ddl                       # 打印审计库建表 DDL
  python scripts/import_closure_feedback.py --readiness [--out <jsonl>]  # 读取已落盘数据并输出覆盖度/calibration_ready
  python scripts/import_closure_feedback.py --input feedback.csv --check # 只校验不落盘
  python scripts/import_closure_feedback.py --input feedback.jsonl --out data/closure_feedback.jsonl --report data/closure_feedback_report.json

默认严格（fail-closed）：存在任何非法记录即 exit 1；重复 (source_system, record_id, feedback_type)
按 feedback_key 幂等去重并计入 deduped，不视为错误。只有显式 --allow-partial 才落盘有效子集。
第 52 轮 §3.2：correction_of 修正旧记录并剔除被修正样本；同 record_id 不同 feedback_key /
近似 record_id 仅告警（--strict-duplicates 可升级为阻断）。
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.analytics.closure_feedback import (  # noqa: E402
    coverage_stats, ddl, feedback_key, load_closure_schema, normalize_records,
    readiness_report, to_jsonl,
)


def _coerce_csv_fields(raw: dict[str, str], schema: dict[str, Any]) -> dict[str, Any]:
    """CSV 所有单元格均为字符串，按契约类型转为数值/数组，保留空值。"""
    ftype = str(raw.get("feedback_type") or "")
    fields = list(schema.get("common_fields") or []) + list(
        (schema.get("feedback_fields") or {}).get(ftype) or []
    )
    out: dict[str, Any] = {}
    for key, value in raw.items():
        if value is None or not str(value).strip():
            continue
        spec = next((f for f in fields if f.get("name") == key), None)
        kind = str((spec or {}).get("type") or "")
        text = str(value).strip()
        if kind == "string_list":
            out[key] = [p.strip() for p in text.replace("|", ",").split(",") if p.strip()]
        elif kind in {"number", "number_or_null"}:
            try:
                out[key] = float(text)
            except ValueError:
                out[key] = text  # 交给校验器给出清晰错误
        elif kind in {"int", "int_or_null"}:
            try:
                out[key] = int(text)
            except ValueError:
                out[key] = text
        else:
            out[key] = text
    return out


def load_records(path: Path, schema: dict[str, Any], fmt: str | None = None) -> list[dict[str, Any]]:
    ext = (fmt or path.suffix.lstrip(".")).lower()
    if ext == "jsonl":
        rows: list[dict[str, Any]] = []
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"JSONL 第 {line_no} 行解析失败: {exc}") from exc
            if not isinstance(obj, dict):
                raise ValueError(f"JSONL 第 {line_no} 行必须为对象")
            rows.append(obj)
        return rows
    if ext == "csv":
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            return [_coerce_csv_fields(row, schema) for row in csv.DictReader(fh)]
    raise ValueError(f"不支持的输入格式 {ext!r}（仅支持 jsonl / csv）")


def _strip_derived_key(rows: list[dict[str, Any]], schema: dict[str, Any]) -> list[dict[str, Any]]:
    """复检已规范化 JSONL 时剔除派生 feedback_key，并校验其与当前契约一致（防幂等键漂移）。"""
    key_name = str((schema.get("storage") or {}).get("idempotency_key") or "feedback_key")
    out: list[dict[str, Any]] = []
    for row in rows:
        cleaned = dict(row)
        stored = cleaned.pop(key_name, None)
        if stored is not None and stored != feedback_key(cleaned, schema):
            raise ValueError(
                f"{key_name}: 记录 {cleaned.get('record_id')!r} 的落盘键 {stored} 与当前契约计算值 "
                f"{feedback_key(cleaned, schema)} 不一致（须重新导入）"
            )
        out.append(cleaned)
    return out


def _existing_state(path: Path | None, schema: dict[str, Any]) -> tuple[set[str], set[str]]:
    """读取历史落盘的 (全部 feedback_key, 已被 superseded 的 feedback_key)（第 53 轮 §3.3）。"""
    if path is None or not path.is_file() or path.suffix.lower() != ".jsonl":
        return set(), set()
    try:
        rows = load_records(path, schema, "jsonl")
        norm = normalize_records(rows, schema)
        keys = {str(row.get("feedback_key")) for row in rows
                if isinstance(row, dict) and row.get("feedback_key")}
        superseded = {str(r["feedback_key"]) for r in norm["superseded"]}
        return keys, superseded
    except (OSError, ValueError):
        return set(), set()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, help="现场补录文件（.csv / .jsonl）")
    ap.add_argument("--format", choices=["csv", "jsonl"], help="显式指定输入格式")
    ap.add_argument("--out", type=Path, help="规范化 JSONL 输出路径；若已存在则读取其 feedback_key 供修正引用")
    ap.add_argument("--report", type=Path, help="校验与覆盖度报告 JSON 路径")
    ap.add_argument("--check", action="store_true", help="只校验不落盘")
    ap.add_argument("--allow-partial", action="store_true", help="允许跳过非法记录，仅落盘有效子集")
    ap.add_argument("--ddl", action="store_true", help="打印审计库建表 DDL 并退出")
    ap.add_argument("--readiness", action="store_true", help="消费读取已落盘 JSONL，输出覆盖度与 calibration_ready")
    ap.add_argument("--strict-duplicates", action="store_true", help="将疑似重复告警升级为阻断")
    args = ap.parse_args()

    schema = load_closure_schema()
    if args.ddl:
        print(ddl(schema))
        return 0
    if args.readiness:
        result = readiness_report(args.out, schema)
        if args.report:
            target = Path(args.report)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
            result["written_report"] = str(target)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return 0 if result["ok"] else 1
    if args.input is None:
        ap.error("除 --ddl / --readiness 外必须提供 --input")
    try:
        records = _strip_derived_key(load_records(args.input, schema, args.format), schema)
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    existing_keys, existing_superseded = _existing_state(args.out, schema)
    result = normalize_records(records, schema, existing_keys=existing_keys,
                               existing_superseded=existing_superseded)
    coverage = coverage_stats(result["valid"], schema, already_normalized=True)
    result["coverage"] = coverage
    ok = result["summary"]["rejected"] == 0 and not (args.strict_duplicates and result["suspected_duplicates"]["count"])
    if not args.check and (ok or args.allow_partial):
        if args.out:
            # 导入采用「全量规范化落盘」：修正旧记录时先读既有键，再合并去重后写回，
            # 避免把被修正的旧记录留在 JSONL 中造成双计。
            existing = load_records(args.out, schema, "jsonl") if args.out.is_file() else []
            merged = normalize_records(existing + result["valid"], schema)
            count = to_jsonl(merged["valid"], args.out)
            result["written_jsonl"] = str(args.out)
            result["written_rows"] = count
        if args.report:
            target = Path(args.report)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
            result["written_report"] = str(target)
    result["ok"] = ok
    if result["suspected_duplicates"]["count"]:
        result["warnings"] = [
            "疑似重复/record_id 笔误告警（不阻断；确认笔误请用 correction_of 提交修正记录）",
            result["suspected_duplicates"],
        ]
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
