#!/usr/bin/env python3
"""第93轮静态门禁：核心路径纯标准库 + 可选求解器白名单版本固定。"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.optimization.solver_policy import load_solver_policy  # noqa: E402


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    result: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                result.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            result.add(node.module.split(".")[0])
    return result


def check() -> list[str]:
    errors: list[str] = []
    policy = load_solver_policy()
    deps = policy.get("optional_dependencies") or {}
    if not policy.get("core_paths_stdlib_only"):
        errors.append("core_paths_stdlib_only 必须为 true")
    if not deps:
        errors.append("optional_dependencies 不得为空")
    for package, spec in deps.items():
        if not isinstance(spec, dict) or not spec.get("pinned_version"):
            errors.append(f"{package} 缺少 pinned_version")
        if not spec.get("import_module"):
            errors.append(f"{package} 缺少 import_module")
        if not spec.get("offline_wheel"):
            errors.append(f"{package} 缺少 offline_wheel")
    if not policy.get("offline_wheel_dir"):
        errors.append("缺少 offline_wheel_dir")
    policy_cfg = policy.get("policy") or {}
    if policy_cfg.get("fallback_policy") != "explicit_degrade_no_optimality_claim":
        errors.append("fallback_policy 必须为 explicit_degrade_no_optimality_claim")
    if "silent_fallback" not in (policy_cfg.get("forbidden") or []):
        errors.append("forbidden 必须包含 silent_fallback")
    if int(policy_cfg.get("max_provable_orders") or 0) <= 0:
        errors.append("max_provable_orders 必须为正整数")
    if int(policy_cfg.get("stdlib_bnb_max_orders") or 0) <= 0:
        errors.append("stdlib_bnb_max_orders 必须为正整数")
    if policy_cfg.get("objective_order") != "lexicographic_wave_count_first_then_affinity":
        errors.append("objective_order 必须为严格字典序（波次数绝对优先）")
    wave_src = (ROOT / "app" / "optimization" / "wave_exact.py").read_text(encoding="utf-8")
    if "M = max_secondary + 1" not in wave_src:
        errors.append("CP-SAT 主目标权重必须严格大于次级目标上界")
    if "_integer_coefficients" not in wave_src or "_large_item_count_lb" not in wave_src:
        errors.append("缺少精确整数系数或大件计数下界")
    if "if cg_cover and len(cg_cover) < ub:" not in wave_src:
        errors.append("列生成仅在严格改进可行上界时才可采纳")

    cg_src = (ROOT / "app" / "optimization" / "column_generation.py").read_text(encoding="utf-8")
    if '"lower_bound_untouched": True' not in cg_src or '"optimality_claim": False' not in cg_src:
        errors.append("列生成必须声明不触碰下界且不宣称最优")
    sc_src = (ROOT / "app" / "forecast" / "sequential_conformal.py").read_text(encoding="utf-8")
    if '"cqr_applied": False' not in sc_src or '"decision_usable": False' not in sc_src:
        errors.append("序列共形原型必须声明未实现 CQR 且 decision_usable=false")

    forbidden = set(deps) | {"scipy", "ortools", "pulp"}
    for rel in ("app/optimization/column_generation.py", "app/forecast/sequential_conformal.py"):
        bad = _imported_modules(ROOT / rel) & forbidden
        if bad:
            errors.append(f"只读算法原型 {rel} 违规导入可选依赖: {sorted(bad)}")
    for rel in policy.get("core_stdlib_paths") or []:
        target = ROOT / rel
        paths = [target] if target.is_file() else sorted(target.rglob("*.py")) if target.is_dir() else []
        if not paths:
            errors.append(f"core_stdlib_paths 指向不存在路径: {rel}")
        for path in paths:
            bad = _imported_modules(path) & forbidden
            if bad:
                errors.append(f"核心路径 {rel} 违规导入可选依赖: {sorted(bad)}")
    return errors


if __name__ == "__main__":
    errs = check()
    if errs:
        print("[solver-policy] FAIL")
        for item in errs:
            print(" -", item)
        raise SystemExit(1)
    print("[solver-policy] PASS (核心路径纯标准库 / 白名单固定版本 / 离线 wheel 与显式降级)")
