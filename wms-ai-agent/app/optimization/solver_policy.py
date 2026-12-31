"""可选求解器白名单、版本固定、显式降级与回放归因真源。

- core_paths_stdlib_only=true：执行、审计、门禁路径不引入可选依赖。
- 版本不匹配 / 未安装 / 导入失败一律显式降级到纯标准库，绝不静默换口径。
- 输出 replay_attribution 供回放报告把求解器版本与参数纳入哈希链，
  但不改变 decision_usable=false、人工审批与 G-1~G-5 签字门禁。
"""
from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
from pathlib import Path
from typing import Any, Mapping

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None  # type: ignore[assignment]

POLICY_PATH = Path(__file__).resolve().parent.parent.parent / "config" / "algorithm_solver_policy.yaml"
_FALLBACK_POLICY: dict[str, Any] = {
    "version": 1,
    "core_paths_stdlib_only": True,
    "core_stdlib_paths": [],
    "optional_dependencies": {},
    "policy": {
        "seed": 42,
        "default_time_limit_seconds": 2.0,
        "max_time_limit_seconds": 10.0,
        "max_provable_orders": 40,
        "fallback_policy": "explicit_degrade_no_optimality_claim",
    },
}


def load_solver_policy(path: Path | None = None) -> dict[str, Any]:
    target = path or POLICY_PATH
    if yaml is None or not target.exists():
        return dict(_FALLBACK_POLICY)
    try:
        data = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001 - 配置损坏 fail-closed
        return dict(_FALLBACK_POLICY)
    if not isinstance(data, dict) or not isinstance(data.get("optional_dependencies"), dict):
        return dict(_FALLBACK_POLICY)
    return data


def policy_digest(path: Path | None = None) -> str:
    target = path or POLICY_PATH
    if not target.exists():
        return "MISSING_POLICY"
    return hashlib.sha256(target.read_bytes()).hexdigest()


def probe_optional_dependency(
    package: str, pin: str, import_name: str | None = None
) -> dict[str, Any]:
    """只认白名单固定版本；未安装/版本不符/导入失败均显式披露。"""
    try:
        installed = importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return {"package": package, "status": "not_installed", "pinned_version": pin, "installed_version": None}
    except Exception as exc:  # noqa: BLE001
        return {
            "package": package,
            "status": "metadata_unavailable",
            "pinned_version": pin,
            "installed_version": None,
            "error": f"{type(exc).__name__}: {exc}",
        }
    if installed != pin:
        return {
            "package": package,
            "status": "version_mismatch",
            "pinned_version": pin,
            "installed_version": installed,
        }
    try:
        importlib.import_module(import_name or package)
    except Exception as exc:  # noqa: BLE001
        return {
            "package": package,
            "status": "import_failed",
            "pinned_version": pin,
            "installed_version": installed,
            "error": f"{type(exc).__name__}: {exc}",
        }
    return {
        "package": package,
        "status": "available_pinned",
        "pinned_version": pin,
        "installed_version": installed,
    }


def probe_solver_backend(
    *,
    policy: Mapping[str, Any] | None = None,
    preferred: str | None = None,
    path: Path | None = None,
) -> dict[str, Any]:
    """返回当前允许使用的求解后端与完整降级披露。"""
    cfg = dict(policy or load_solver_policy(path))
    policy_cfg = dict(cfg.get("policy") or {})
    deps = dict(cfg.get("optional_dependencies") or {})
    probes: dict[str, dict[str, Any]] = {}
    for package, spec in sorted(deps.items()):
        if not isinstance(spec, Mapping):
            continue
        probes[package] = probe_optional_dependency(
            package, str(spec.get("pinned_version") or ""), str(spec.get("import_module") or package)
        )
    order = [preferred] if preferred else ["ortools_cp_sat", "scipy_milp_highs", "pulp_milp"]
    chosen = "stdlib_branch_and_bound"
    for backend in ([] if preferred == "stdlib_branch_and_bound" else order):
        match = next(
            (pkg for pkg, spec in deps.items() if isinstance(spec, Mapping) and spec.get("backend") == backend),
            None,
        )
        if match and probes.get(match, {}).get("status") == "available_pinned":
            chosen = backend
            break
    try:
        seed = int(policy_cfg.get("seed", 42))
        default_limit = float(policy_cfg.get("default_time_limit_seconds", 2.0))
        max_limit = float(policy_cfg.get("max_time_limit_seconds", 10.0))
    except (TypeError, ValueError):
        seed, default_limit, max_limit = 42, 2.0, 10.0
    return {
        "backend": chosen,
        "optional_backend_available": chosen != "stdlib_branch_and_bound",
        "dependency_probes": probes,
        "seed": seed,
        "default_time_limit_seconds": default_limit,
        "max_time_limit_seconds": max(0.1, max_limit),
        "core_paths_stdlib_only": bool(cfg.get("core_paths_stdlib_only", True)),
        "offline_wheel_dir": str(cfg.get("offline_wheel_dir") or ""),
        "wheel_sha256_verification_required_on_site": bool(
            cfg.get("wheel_sha256_verification_required_on_site", True)
        ),
        "fallback_policy": str(policy_cfg.get("fallback_policy") or "explicit_degrade_no_optimality_claim"),
        "replay_attribution": {
            "solver_policy_sha256": policy_digest(path),
            "solver_backend": chosen,
            "solver_seed": seed,
            "solver_pinned_versions": {
                pkg: str(spec.get("pinned_version") or "")
                for pkg, spec in sorted(deps.items())
                if isinstance(spec, Mapping)
            },
        },
        "disclosure": (
            "核心执行/审计/门禁路径纯标准库；算法求解层仅允许白名单固定版本依赖，"
            "缺失或版本不匹配显式降级到纯标准库分支定界，禁止静默改变口径或伪装最优；"
            "本归因不改变 decision_usable=false 与人工审批门禁。"
        ),
    }
