#!/usr/bin/env python3
"""第 54 轮 §3.6：部署产物新鲜度机器校验（代码/配置/文档 vs 一键包）。

背景：按用户要求第 51–54 轮未重新打包，现有一键包生成于 2026-12-25 11:47，
而源码/契约/门禁在其后持续升级。若部署时直接用旧包，新增契约与门禁不会生效。
本脚本用 zip 中央目录的 CRC32 + file_size 逐文件比对（不解压、不读包体），
输出「缺失 / 过期 / 一致」清单与 next_action，作为部署前机器门禁。

用法：
  python scripts/check_deployment_freshness.py                       # 默认校验 release/ 下最新 zip
  python scripts/check_deployment_freshness.py --package <path.zip>  # 指定包
  python scripts/check_deployment_freshness.py --json                # 仅输出 JSON
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
import zlib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
RELEASE_DIR = REPO / "release"
ZIP_PREFIX = "WMS-AI-AllInOne/"

# 部署后影响运行/契约/门禁的关键文件（相对仓库根；均为 ASCII 路径，规避旧包中文名编码差异）
# OCR 审查修复：原 25 项漏掉 FastAPI 入口 app/main.py、执行器、状态机、算法/仿真核心与
# 单账号/执行配置，导致一键包核心入口过期仍会返回 M-2=PASSED；现纳入全部核心运行时文件。
CRITICAL_RELATIVE_PATHS = [
    "wms-ai-agent/app/main.py",
    "wms-ai-agent/app/audit/executor.py",
    "wms-ai-agent/app/audit/state.py",
    "wms-ai-agent/app/algorithms/intelligence.py",
    "wms-ai-agent/app/algorithms/params.py",
    "wms-ai-agent/app/algorithms/wave.py",
    "wms-ai-agent/app/simulation/engine.py",
    "wms-ai-agent/app/simulation/mapf.py",
    "wms-ai-agent/app/twin/adapters.py",
    "wms-ai-agent/app/twin/world_model.py",
    "wms-ai-agent/app/forecast/ml_forecast.py",
    "wms-ai-agent/app/analytics/closure_feedback.py",
    "wms-ai-agent/app/analytics/objective.py",
    "wms-ai-agent/app/analytics/significance.py",
    "wms-ai-agent/app/tools/algorithm_tools.py",
    "wms-ai-agent/app/security.py",
    "wms-ai-agent/app/release_gate.py",
    "wms-ai-agent/config/auth_scope.yaml",
    "wms-ai-agent/config/execution.yaml",
    "wms-ai-agent/config/world_model_contract.yaml",
    "wms-ai-agent/config/closure_feedback_schema.yaml",
    "wms-ai-agent/config/closure_feedback_contract_lock.json",
    "wms-ai-agent/config/agent_quality_eval.yaml",
    "wms-ai-agent/config/algorithm_contract.yaml",
    "wms-ai-agent/config/release_gate.json",
    "wms-ai-agent/scripts/import_closure_feedback.py",
    "wms-ai-agent/scripts/check_closure_feedback_contract.py",
    "wms-ai-agent/scripts/agent_quality_eval.py",
    "wms-ai-agent/scripts/check_algorithm_contract.py",
    "wms-ai-agent/scripts/check_startup_configs.py",
    "wms-ai-agent/scripts/check_deployment_freshness.py",
    "wms-ai-agent/scripts/check_executor_endpoints.py",
    "wms-ai-agent/docs/Agent质量评估报告.md",
    "wms-ai-agent/docs/现场验收checklist.md",
    "wms-ai-agent/docs/前端技术债清单.md",
    "wms-ai-agent/docs/WMS-AI全能力总览.md",
    "wms-ai-agent/docs/审查意见逐条核对结论.md",
    "Web/src/utils/decisionGuard.ts",
    "Web/scripts/frontend-gate-lib.mjs",
    "Web/scripts/frontend-gate.mjs",
    "Web/scripts/frontend-gate-selfcheck.mjs",
    "Web/scripts/check_frontend_debt_zero.mjs",
    "Web/scripts/smoke-decision-guard.mjs",
    "Web/scripts/smoke-blocking-excluded.mjs",
]


def _crc32(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    return zlib.crc32(data) & 0xFFFFFFFF, len(data)


def latest_package() -> Path | None:
    if not RELEASE_DIR.is_dir():
        return None
    zips = sorted(RELEASE_DIR.glob("WMS-AI-AllInOne-*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    return zips[0] if zips else None


def check(package: Path | None = None, critical_paths: list[str] | None = None) -> dict[str, Any]:
    target = package or latest_package()
    paths = critical_paths or CRITICAL_RELATIVE_PATHS
    result: dict[str, Any] = {
        "package": str(target) if target else None,
        "package_exists": bool(target and target.is_file()),
        "checked_files": len(paths),
        "matching_files": 0,
        "missing_in_package": [],
        "stale_files": [],
        "package_contains_current_code": False,
        "next_action": "",
        "ok": False,
        "note": "比对 zip 中央目录 CRC32 + file_size（不解压）；仅覆盖部署关键文件，非整包逐字节校验",
    }
    if not result["package_exists"]:
        result["next_action"] = "build_release_package_before_deployment"
        return result
    with zipfile.ZipFile(target) as zf:
        entries = {info.filename: info for info in zf.infolist() if not info.is_dir()}
        # 第 60 轮：区分「包内确实缺失」与「bsdtar OEM 中文名乱码」两种根因
        corrupted_names = [
            info.filename for info in entries.values()
            if not (info.flag_bits & 0x800) and any(ord(c) > 127 for c in info.filename)
        ]
        if corrupted_names:
            result["corrupted_utf8_filename_count"] = len(corrupted_names)
            result["next_action"] = "rebuild_zip_with_utf8_filenames_via_make_zip_py"
        for rel in paths:
            local = REPO / rel
            zip_name = ZIP_PREFIX + rel
            if not local.is_file():
                result["missing_in_package"].append({"path": rel, "reason": "source_missing"})
                continue
            local_crc, local_size = _crc32(local)
            info = entries.get(zip_name)
            if info is None:
                result["missing_in_package"].append({
                    "path": rel, "reason": "absent_in_package",
                    "local_crc32": local_crc, "local_size": local_size,
                })
                continue
            if info.CRC != local_crc or info.file_size != local_size:
                result["stale_files"].append({
                    "path": rel, "local_crc32": local_crc, "package_crc32": info.CRC,
                    "local_size": local_size, "package_size": info.file_size,
                })
                continue
            result["matching_files"] += 1
    result["package_contains_current_code"] = not (
        result["missing_in_package"] or result["stale_files"]
    )
    result["ok"] = result["package_contains_current_code"]
    result["next_action"] = (
        "deploy_package_is_current"
        if result["ok"]
        else (
            "rebuild_zip_with_utf8_filenames_via_make_zip_py"
            if result.get("corrupted_utf8_filename_count")
            else "rebuild_release_package_before_deployment_or_sync_files_after_deploy"
        )
    )
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", type=Path, help="显式指定一键包路径")
    ap.add_argument("--json", action="store_true", help="仅输出 JSON")
    args = ap.parse_args()
    result = check(args.package)
    if not args.json:
        if result["ok"]:
            print(f"[deployment-freshness] PASS: {result['matching_files']}/{result['checked_files']} 关键文件一致")
        else:
            print(f"[deployment-freshness] FAIL: 包={result['package']}")
            print(f"  一致 {result['matching_files']}/{result['checked_files']}，"
                  f"包内缺失 {len(result['missing_in_package'])}，过期 {len(result['stale_files'])}")
            if result.get("corrupted_utf8_filename_count"):
                print(f"  - UTF8_FILENAME_CORRUPTION: {result['corrupted_utf8_filename_count']} 个 zip 条目未置 UTF-8 标志（bsdtar OEM 乱码），"
                      "请运行 package-all.ps1 使用 make_zip.py 重打包")
            for item in result["missing_in_package"][:10]:
                print(f"  - MISSING: {item['path']} ({item['reason']})")
            for item in result["stale_files"][:10]:
                print(f"  - STALE:   {item['path']}")
            print(f"  next_action={result['next_action']}")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
