#!/usr/bin/env python3
"""第 51 轮 §3.5：仓库白名单空=全仓迁移的批量配置 SOP（不提供 allow_all_warehouses 逃生口）。

用法：
  python scripts/migrate_warehouse_allowlist.py --check
  python scripts/migrate_warehouse_allowlist.py --check --input legacy_tokens.json --export-warehouses warehouses.json
  python scripts/migrate_warehouse_allowlist.py --check --adapter --emit-template new_tokens.json

仓码来源：
  1. 现有 AI_API_TOKENS（或 --input JSON）中已声明的 warehouses 字段并集；
  2. 可选 --adapter 从 WMS 仓库主数据 list_warehouses() 读取全量仓码（现场真源）。

注意：--emit-template 输出的是「全仓清单模板」，仅用于批量填入，
现场必须按每个令牌的最小授权范围人工裁剪后回填，禁止把模板当成最小权限结果直接上线。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import load_adapter, load_dotenv  # noqa: E402
from app.security import _warehouses_from  # noqa: E402

SOP = [
    "1. 从现有令牌 warehouses 字段导出仓码并集（--export-warehouses），或加 --adapter 从 WMS 仓库主数据读取全量仓码",
    "2. 运行 --emit-template 生成每个令牌均含全仓清单的 AI_API_TOKENS 模板",
    "3. 按令牌实际授权范围人工裁剪 warehouses（最小权限），记录仓码来源与签字人",
    "4. 将裁剪后的 JSON 回填 AI_API_TOKENS，再执行 --check 与启动校验（空 warehouses 一律 fail-closed）",
    "5. 仓码未核清前保持 EXECUTION_MODE=audit_only；不存在 allow_all_warehouses 放行开关",
]


def read_tokens(args: argparse.Namespace) -> dict[str, Any]:
    if args.input:
        raw = json.loads(Path(args.input).read_text(encoding="utf-8"))
    else:
        raw = os.environ.get("AI_API_TOKENS", "")
        raw = json.loads(raw) if raw else {}
    if not isinstance(raw, dict):
        raise ValueError("AI_API_TOKENS 必须为 {token_name: {roles, warehouses, ...}} 对象")
    return raw


def adapter_warehouses() -> list[str]:
    cfg = load_adapter()
    adapter = cfg.adapter_class(cfg.connection_kwargs()) if hasattr(cfg, "adapter_class") else None
    if adapter is None:
        from app.adapters.sql_adapter import SqlAdapter
        adapter = SqlAdapter(cfg, cfg.connection_kwargs())
    return sorted({str(w.code).strip() for w in adapter.list_warehouses() if getattr(w, "code", None)})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, help="离线令牌 JSON；默认读环境变量 AI_API_TOKENS")
    ap.add_argument("--adapter", action="store_true", help="同时从 WMS 仓库主数据读取全量仓码")
    ap.add_argument("--check", action="store_true", help="校验每个令牌 warehouses 非空（空即 exit 1）")
    ap.add_argument("--export-warehouses", type=Path, help="导出仓码清单 JSON")
    ap.add_argument("--emit-template", type=Path, help="生成带仓码的 AI_API_TOKENS 模板（须人工裁剪）")
    args = ap.parse_args()

    load_dotenv()
    try:
        tokens = read_tokens(args)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc), "migration_sop": SOP}, ensure_ascii=False, indent=2))
        return 1

    per_token = {
        name: list(_warehouses_from(spec.get("warehouses")) if isinstance(spec, dict) else [])
        for name, spec in tokens.items()
    }
    missing = sorted(name for name, codes in per_token.items() if not codes)
    sources: list[str] = ["existing_tokens.warehouses"]
    codes = sorted({code for values in per_token.values() for code in values})
    if args.adapter:
        try:
            master = adapter_warehouses()
            codes = sorted(set(codes) | set(master))
            sources.append("wms_warehouse_master_data")
        except Exception as exc:  # noqa: BLE001 连接失败如实报错，不静默回退
            print(json.dumps({"ok": False, "error": f"--adapter 读取仓库主数据失败: {exc}",
                              "migration_sop": SOP}, ensure_ascii=False, indent=2))
            return 1

    if args.export_warehouses:
        target = Path(args.export_warehouses)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({
            "warehouse_codes": codes, "sources": sources,
            "note": "仓码清单；按令牌最小授权范围裁剪，不得直接全仓授予",
        }, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.emit_template:
        target = Path(args.emit_template)
        target.parent.mkdir(parents=True, exist_ok=True)
        template = {
            name: {
                **({k: v for k, v in spec.items() if k != "warehouses"} if isinstance(spec, dict) else {}),
                "warehouses": list(codes),
            }
            for name, spec in tokens.items()
        }
        target.write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")

    ok = not missing
    report = {
        "ok": ok,
        "token_count": len(tokens),
        "missing_warehouses_tokens": missing,
        "per_token_warehouses": per_token,
        "exported_warehouse_codes": codes,
        "code_sources": sources,
        "allow_all_warehouses_switch_exists": False,
        "template_requires_manual_least_privilege_trim": True,
        "migration_sop": SOP,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
