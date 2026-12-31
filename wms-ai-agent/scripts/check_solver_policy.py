#!/usr/bin/env python3
"""第93轮静态门禁：核心路径纯标准库 + 可选求解器白名单版本固定。"""
from __future__ import annotations

import ast
import importlib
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
    if '"lb_refined_by_lp_dual"' not in wave_src:
        errors.append("wave_exact 必须显式归因 LP 对偶下界抬升")

    lp_src = (ROOT / "app" / "optimization" / "lp_dual_pricing.py").read_text(encoding="utf-8")
    for marker in ('"dual_feasible_proven": False', "pricing_exact", "_exact_pricing", '"unavailable_missing_dependency"'):
        if marker not in lp_src:
            errors.append(f"LP 对偶定价缺少严谨性标记: {marker}")

    cqr_src = (ROOT / "app" / "forecast" / "conformal_quantile_regression.py").read_text(encoding="utf-8")
    for marker in ('"cqr_applied": False', '"conditional_coverage_guaranteed": False', '"decision_usable": False'):
        if marker not in cqr_src:
            errors.append(f"CQR 只读原型缺少边界声明: {marker}")

    ctx_src = (ROOT / "app" / "agent" / "context_projection.py").read_text(encoding="utf-8")
    for marker in (
        '"full_tool_results_in_context": False', '"runtime_enforced": False',
        '"ep1_orchestrator_integrated": False', '"node_summary_char_limit"',
        '"key_fields_preserved_policy"', '"compression_ratio"',
    ):
        if marker not in ctx_src:
            errors.append(f"渐进披露上下文投影缺少边界声明: {marker}")

    # 第97轮：毛细血管断言加固与三代差只读预备的静态锁定。
    for rel, markers in (
        ("app/optimization/lp_dual_pricing.py", (
            'DUAL_TOL = 1e-9', 'LB_TOL = 1e-9', '"dual_feasibility_assertion"',
            'scale_factor = max(1.0', 'dual_value_scaled',
        )),
        ("app/optimization/wave_exact.py", (
            '"unscaled_floor(capacity_orders)"', '"conservative_invariant_checked": True',
            '"branch_and_price":',
        )),
        ("app/forecast/sequential_conformal.py", (
            'gamma * (alpha - miss)', '"alpha_bound_guard"', 'ALPHA_BOUND_GUARD_VIOLATION',
        )),
        ("app/agent/subagent_attribution.py", (
            'verify_parent_fingerprint_against_source', 'PARENT_FINGERPRINT_INPUT_FIELDS',
        )),
        ("app/optimization/branch_and_price.py", (
            '"lower_bound_untouched": True', '"optimality_claim": False',
            '"benders_cut_form"', '"branch_rule": "ryan_foster_same_wave_vs_different_wave"',
        )),
        ("app/agent/domain_router.py", (
            '"orchestrator_behavior_unchanged": True', '"runtime_enforced": False',
            '"subagent_execution_enabled": False',
        )),
        ("app/forecast/cqr_aci_replay.py", (
            '"conditional_coverage_guaranteed": False', '"interval_usable": False',
            '"online_asymptotic_only": True',
        )),
    ):
        src = (ROOT / rel).read_text(encoding="utf-8")
        for marker in markers:
            if marker not in src:
                errors.append(f"{rel} 缺少第97轮断言/边界标记: {marker}")

    scipy_pin = str((deps.get("scipy") or {}).get("pinned_version") or "")
    numpy_pin = str((deps.get("numpy") or {}).get("pinned_version") or "")
    if scipy_pin == "1.15.2" and numpy_pin.count(".") >= 2:
        try:
            numpy_minor = int(numpy_pin.split(".")[1])
        except ValueError:
            numpy_minor = -1
        if numpy_minor >= 5:
            errors.append("scipy==1.15.2 要求 numpy<2.5，白名单 numpy 版本不兼容")

    forbidden = set(deps) | {"scipy", "ortools", "pulp"}
    for rel in (
        "app/optimization/column_generation.py",
        "app/optimization/branch_and_price.py",
        "app/forecast/sequential_conformal.py",
        "app/agent/context_projection.py",
        "app/agent/subagent_attribution.py",
        "app/agent/domain_router.py",
        "app/forecast/cqr_aci_backend.py",
        "app/agent/ep1_context_channel.py",
        "app/agent/graph_execution_skeleton.py",
        "app/agent/ep1_message_builder.py",
    ):
        bad = _imported_modules(ROOT / rel) & forbidden
        if bad:
            errors.append(f"只读算法原型 {rel} 违规导入可选依赖: {sorted(bad)}")
    # 白名单延迟导入路径：顶层禁止导入可选依赖，必须经固定版本探测守卫后才可延迟导入。
    for rel in (
        "app/optimization/lp_dual_pricing.py",
        "app/optimization/node_coupled_branch_and_price.py",
        "app/optimization/exact_node_coupled_bnp.py",
        "app/forecast/conformal_quantile_regression.py",
        "app/forecast/cqr_aci_replay.py",
    ):
        path = ROOT / rel
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        top_level = set()
        for node in tree.body:
            if isinstance(node, ast.Import):
                top_level.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                top_level.add(node.module.split(".")[0])
        bad = top_level & forbidden
        if bad:
            errors.append(f"白名单延迟导入模块 {rel} 顶层违规导入可选依赖: {sorted(bad)}")
        src = path.read_text(encoding="utf-8")
        if 'probe_optional_dependency' not in src or '"available_pinned"' not in src:
            errors.append(f"白名单延迟导入模块 {rel} 缺少固定版本探测守卫")
    for rel in policy.get("core_stdlib_paths") or []:
        target = ROOT / rel
        paths = [target] if target.is_file() else sorted(target.rglob("*.py")) if target.is_dir() else []
        if not paths:
            errors.append(f"core_stdlib_paths 指向不存在路径: {rel}")
        for path in paths:
            bad = _imported_modules(path) & forbidden
            if bad:
                errors.append(f"核心路径 {rel} 违规导入可选依赖: {sorted(bad)}")

    # 第98轮：复核意见四项加固的静态锁定 + 只读原型 CI 可导入性冒烟（防路径/命名漂移）。
    for rel, markers in (
        ("app/optimization/branch_and_price.py", (
            '"branch_pair_budget": MAX_BRANCH_PAIRS', '"branch_pair_budget_exhausted"',
            '"ub_quality_degraded_on_budget_exhaustion"', '"attains_global_lower_bound"',
            'out["coverage"] = best',
        )),
        ("app/agent/domain_router.py", (
            '"route_status"', '"unmatched"', '"default_domain_fallback": False',
        )),
        ("app/agent/sop_enforcement.py", (
            'def validate_external_window_summary', '"restart_discontinuity"',
            '"PROCESS_RESTART_DISCONTINUITY_OR_STALE_SUMMARY"',
            '"FALSE_BLOCK_RATE_REQUIRES_HUMAN_REVIEW"',
        )),
        ("app/optimization/node_coupled_branch_and_price.py", (
            '"global_lower_bound_untouched": True', '"ub_adopted_by_solver": False',
            '"optimality_claim": False', '"decision_usable": False',
        )),
        ("scripts/check_solver_policy.py", ('importlib.import_module(',)),
        ("app/optimization/exact_node_coupled_bnp.py", (
            'DEFAULT_ENABLED = False', '"proof_incomplete_budget_exhausted"',
            '"global_lower_bound_untouched": True', '"optimality_claim": False',
            '"ub_adopted_by_solver": False', '"available_pinned"',
        )),
        ("app/forecast/cqr_aci_backend.py", (
            'MIN_REAL_DAYS = 56', '"blocked_by_statistical_power_gate"',
            '"blocked_by_sparsity_guard"', '"interval_usable": False',
        )),
        ("config/algorithm_solver_policy.yaml", (
            'node_coupled_exact_bnp:', 'cqr_aci_interval_backend:', 'enabled: false',
        )),
        ("app/agent/ep1_context_channel.py", (
            '"channel_status": "disabled_by_default"', '"blocked_by_config_gate"',
            '"orchestrator_messages_unchanged": True', '"ep1_orchestrator_integrated": False',
            '"runtime_enforced": False',
        )),
        ("app/agent/orchestrator.py", ('ep1_context_channel(executed)',)),
        ("app/agent/graph_execution_skeleton.py", (
            '"channel_status": "disabled_by_default"', '"blocked_by_config_gate"',
            '"orchestrator_messages_unchanged": True', '"parallel_subagents_dispatched": 0',
            '"ep1_orchestrator_integrated": False', '"runtime_enforced": False',
        )),
        ("config/agent_quality_eval.yaml", (
            'graph_execution_skeleton:', 'enabled: false',
        )),
        ("app/agent/orchestrator.py", ('graph_execution_skeleton(executed)',)),
        ("app/agent/graph_execution_skeleton.py", (
            '"allowed_tools": [tool] if tool else []', '"spawn_subagent_allowed": False',
            '"required_node_skip_blocked": True', '"parallel_degree_cap_exceeded"',
            '"branch_id": _branch_id', '"subgraph_completion_claim_allowed": False',
        )),
        ("app/agent/context_projection.py", (
            "SAFETY_SUMMARY_FIELDS = (", "PROTECTED_SUMMARY_FIELDS =",
        )),
        ("app/agent/ep1_message_builder.py", (
            '"safety_field_missing_fail_closed"', '"full_tool_result_leak_fail_closed"',
            '"applied": False', '"orchestrator_integrated": False',
        )),
        ("config/agent_quality_eval.yaml", ('ep1_message_builder:',)),
    ):
        src = (ROOT / rel).read_text(encoding="utf-8")
        for marker in markers:
            if marker not in src:
                errors.append(f"{rel} 缺少第98轮加固标记: {marker}")

    # 第102轮第一道锁：子 Agent 结构化结论回收契约（默认关闭，不派发、不执行、不点亮）。
    for rel, markers in (
        ("app/agent/graph_execution_skeleton.py", (
            'REQUIRED_RESULT_RECOVERY_FIELDS = (',
            'def validate_subagent_result_recovery(',
            '"required_result_recovery_fields": list(REQUIRED_RESULT_RECOVERY_FIELDS)',
            '"subagent_result_recovery_schema_enforced": False',
            '"result_recovery_rejected"',
            '"unauthorized_branch_rejected"',
            '"parent_fingerprint_mismatch_rejected"',
            '"safety_flag_type_invalid_rejected"',
            '"evidence_hash_invalid_rejected"',
            '"subgraph_completion_claim_allowed": False',
        )),
    ):
        src = (ROOT / rel).read_text(encoding="utf-8")
        for marker in markers:
            if marker not in src:
                errors.append(f"{rel} 缺少第102轮结论回收契约标记: {marker}")

    for module_name in (
        "app.forecast.cqr_aci_replay",
        "app.forecast.conformal_quantile_regression",
        "app.forecast.sequential_conformal",
        "app.agent.domain_router",
        "app.agent.context_projection",
        "app.agent.subagent_attribution",
        "app.optimization.branch_and_price",
        "app.optimization.column_generation",
        "app.optimization.lp_dual_pricing",
        "app.optimization.node_coupled_branch_and_price",
        "app.optimization.exact_node_coupled_bnp",
        "app.forecast.cqr_aci_backend",
        "app.agent.ep1_context_channel",
        "app.agent.graph_execution_skeleton",
        "app.agent.ep1_message_builder",
    ):
        try:
            importlib.import_module(module_name)
        except Exception as exc:  # noqa: BLE001 - 门禁需捕获任意导入/命名漂移
            errors.append(f"只读原型导入冒烟失败 {module_name}: {type(exc).__name__}: {exc}")
    return errors


if __name__ == "__main__":
    errs = check()
    if errs:
        print("[solver-policy] FAIL")
        for item in errs:
            print(" -", item)
        raise SystemExit(1)
    print("[solver-policy] PASS (核心路径纯标准库 / 白名单固定版本 / 离线 wheel 与显式降级)")
