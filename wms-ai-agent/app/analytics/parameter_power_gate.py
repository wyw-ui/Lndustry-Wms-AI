"""参数级独立统计功效门槛（路径三在线校准的只读准入闸门）。

- 回放报告的 sample_size>=30 只适用于回放结论，不得复用于任何拟学习参数；
  每个参数在 config/parameter_power_thresholds.yaml 中独立声明门槛，未声明即 fail-closed。
- 只允许 real_execution 成对样本；simulation / synthetic 演练样本一律拒绝。
- 统计门槛通过 ≠ 生产生效：production_adoption_allowed 恒 False，
  仍需业务专家人工签字与现场变更流程；release_allowed 不受影响，恒 False。
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Mapping, Sequence

try:
    import yaml
except ImportError:  # pragma: no cover - 与项目其他配置加载器一致的降级
    yaml = None  # type: ignore[assignment]

from .significance import paired_ab_test

CONFIG_PATH = Path(__file__).resolve().parent.parent.parent / "config" / "parameter_power_thresholds.yaml"


def load_power_thresholds(path: Path | None = None) -> dict[str, Any]:
    """加载并校验参数级门槛配置；任何损坏/缺失都 fail-closed 返回空parameters。"""
    target = path or CONFIG_PATH
    if yaml is None or not target.exists():
        return {"policy": {"allowed_source": "real_execution", "release_allowed": False}, "parameters": {}}
    try:
        data = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001 - 配置损坏必须 fail-closed
        return {"policy": {"allowed_source": "real_execution", "release_allowed": False}, "parameters": {}}
    if not isinstance(data, dict) or not isinstance(data.get("parameters"), dict):
        return {"policy": {"allowed_source": "real_execution", "release_allowed": False}, "parameters": {}}
    return data


def audit_parameter_gate_catalog(path: Path | None = None) -> dict[str, Any]:
    """披露全部已声明参数及其独立门槛，供现场评审与静态门禁核对。"""
    data = load_power_thresholds(path)
    params = data.get("parameters") or {}
    return {
        "threshold_source": str(path or CONFIG_PATH),
        "policy": dict(data.get("policy") or {}),
        "declared_parameter_count": len(params),
        "declared_parameters": sorted(params),
        "independent_thresholds": {
            key: {
                "min_paired_observations": cfg.get("min_paired_observations"),
                "alpha": cfg.get("alpha"),
                "min_abs_cohen_d": cfg.get("min_abs_cohen_d"),
                "max_ci95_relative_width": cfg.get("max_ci95_relative_width"),
                "risk_tier": cfg.get("risk_tier"),
            }
            for key, cfg in sorted(params.items())
            if isinstance(cfg, Mapping)
        },
    }


def evaluate_parameter_calibration(
    param_key: str,
    baseline: Sequence[float],
    candidate: Sequence[float],
    *,
    source: str = "unknown",
    signoff_present: bool = False,
    thresholds_path: Path | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """对单一参数执行独立统计功效检验；返回是否允许进入人工签字流程。"""
    data = load_power_thresholds(thresholds_path)
    policy = dict(data.get("policy") or {})
    cfg = (data.get("parameters") or {}).get(param_key)
    base_result: dict[str, Any] = {
        "param_key": param_key,
        "source": source,
        "threshold_source": str(thresholds_path or CONFIG_PATH),
        "backtest_sample_size_reused": False,
        "statistical_gate_passed": False,
        "calibration_allowed": False,
        "production_adoption_allowed": False,
        "release_allowed": False,
        "requires_human_signoff": True,
        "auto_approval_allowed": False,
    }
    if not isinstance(cfg, Mapping):
        return {**base_result, "reason": "UNDECLARED_PARAMETER_FAIL_CLOSED"}
    if source != policy.get("allowed_source", "real_execution"):
        return {**base_result, "reason": "DISALLOWED_DATA_SOURCE"}

    try:
        min_obs = max(2, int(cfg["min_paired_observations"]))
        recommended = max(min_obs, int(cfg.get("recommended_paired_observations") or min_obs * 2))
        alpha = float(cfg.get("alpha") or 0.05)
        min_d = float(cfg["min_abs_cohen_d"])
        max_width = float(cfg["max_ci95_relative_width"])
        higher_is_better = bool(cfg.get("higher_is_better", False))
        boot_iters = int(cfg.get("bootstrap_iterations") or 1000)
        if not (0.0 < alpha < 1.0) or min_d < 0 or max_width <= 0:
            return {**base_result, "reason": "INVALID_THRESHOLD_CONFIG"}
    except (KeyError, TypeError, ValueError):
        return {**base_result, "reason": "INVALID_THRESHOLD_CONFIG"}

    valid_pairs: list[tuple[float, float]] = []
    for a, b in zip(baseline, candidate):
        try:
            fa, fb = float(a), float(b)
        except (TypeError, ValueError):
            continue
        if math.isfinite(fa) and math.isfinite(fb):
            valid_pairs.append((fa, fb))
    stat = paired_ab_test(
        [a for a, _ in valid_pairs],
        [b for _, b in valid_pairs],
        alpha=alpha,
        min_samples=min_obs,
        recommended_samples=recommended,
        higher_is_better=higher_is_better,
        bootstrap_iterations=boot_iters,
        seed=seed,
    )
    n = len(valid_pairs)
    baseline_mean = sum(a for a, _ in valid_pairs) / n if n else 0.0
    ci = stat.get("ci95_mean_diff")
    ci_relative_width: float | None = None
    if ci and baseline_mean != 0:
        ci_relative_width = round((ci[1] - ci[0]) / abs(baseline_mean), 6)
    mean_diff = float(stat.get("mean_diff") or 0.0)
    direction_ok = (mean_diff > 0) if higher_is_better else (mean_diff < 0)
    cohen_d_ok = abs(float(stat.get("cohen_d") or 0.0)) >= min_d
    ci_width_ok = ci_relative_width is not None and ci_relative_width <= max_width
    gates = {
        "independent_sample_size": n >= min_obs,
        "statistical_significance": bool(stat.get("significant")),
        "effect_size": cohen_d_ok,
        "ci_precision": ci_width_ok,
        "improvement_direction": direction_ok,
        "human_signoff": bool(signoff_present),
    }
    statistical_gate_passed = all(
        gates[k] for k in ("independent_sample_size", "statistical_significance", "effect_size", "ci_precision", "improvement_direction")
    )
    return {
        **base_result,
        "actual_paired_observations": n,
        "min_paired_observations": min_obs,
        "recommended_paired_observations": recommended,
        "alpha": alpha,
        "min_abs_cohen_d": min_d,
        "max_ci95_relative_width": max_width,
        "ci95_relative_width": ci_relative_width,
        "statistical_result": stat,
        "gates": gates,
        "statistical_gate_passed": statistical_gate_passed,
        # 统计通过仅允许进入人工签字流程；是否部署由现场审批决定，本模块永不自动生效。
        "calibration_allowed": bool(statistical_gate_passed and signoff_present),
        "reason": (
            "ALL_GATES_PASSED"
            if statistical_gate_passed and signoff_present
            else ("STATISTICAL_GATE_PASSED_AWAITING_HUMAN_SIGNOFF" if statistical_gate_passed else "INDEPENDENT_POWER_GATE_FAILED")
        ),
    }
