"""在线策略健康守卫（1.3）：生产策略推荐出口挂钩，基于真实批次观测做连续劣化降级。

- 阈值真源：config/algorithm_contract.yaml::wave.savings_demotion
- 观测来源：现场/审计 pipeline 写入的真实批次 score 记录（JSONL），本模块不生成合成观测；
  无足够真实观测时标注 INSUFFICIENT_REAL_OBSERVATIONS，并对已证伪的 diagnostic_only
  策略保持强制降级，绝不把离线合成判定伪装成在线实测。
"""
from __future__ import annotations

import hashlib
import inspect
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import yaml

_ROOT = Path(__file__).resolve().parents[2]
_CONTRACT = _ROOT / "config" / "algorithm_contract.yaml"
_LOG_ENV = "WMS_STRATEGY_HEALTH_LOG"
_DEFAULT_LOG = _ROOT / "config" / "strategy_health.jsonl"
_REVIEW_CONFIG = _ROOT / "config" / "savings_demotion_review.yaml"
# 代码级入口约束（非账号权限、非自报字符串）：历史基线回放仅允许由真源回测脚本发起，
# 防止调试脚本通过伪造 caller 字符串绕过在线基线强制覆盖。
HISTORICAL_BASELINE_ALLOWED_ENTRY = "scripts/algorithm_backtest.py"

__all__ = [
    "contract_baseline_hash",
    "health_log_path",
    "load_observations",
    "demotion_thresholds",
    "evaluate_consecutive_demotion",
    "restored_savings_review",
    "record_observation",
    "strategy_health_guard",
    "HISTORICAL_BASELINE_ALLOWED_ENTRY",
]


def health_log_path() -> Path:
    raw = os.environ.get(_LOG_ENV, "").strip()
    if raw:
        path = Path(raw).expanduser()
        return path if path.is_absolute() else _ROOT / path
    return _DEFAULT_LOG


def demotion_thresholds() -> dict[str, Any]:
    try:
        contract = yaml.safe_load(_CONTRACT.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        contract = {}
    savings = ((contract.get("wave") or {}).get("savings_demotion") or {})
    diagnostic = set((contract.get("wave") or {}).get("diagnostic_strategies") or [])
    return {
        "threshold_pct": float(savings.get("threshold_pct", 10.0)),
        "min_consecutive_batches": int(savings.get("min_consecutive_batches", 2)),
        "diagnostic_strategies": diagnostic,
        "status": str(savings.get("status") or "diagnostic_only"),
    }


def load_observations(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or health_log_path()
    if not target.is_file():
        return []
    out: list[dict[str, Any]] = []
    for line in target.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            out.append(item)
    return out


def contract_baseline_hash() -> str:
    """从算法参数契约哈希与策略配置规范化生成基线哈希，禁止可随意手填的字符串。"""
    try:
        contract = yaml.safe_load(_CONTRACT.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        contract = {}
    wave = (contract.get("wave") or {}) if isinstance(contract, dict) else {}
    payload = {
        "algorithm_params_hash": contract.get("algorithm_params_hash") if isinstance(contract, dict) else None,
        "production_strategies": wave.get("production_strategies"),
        "diagnostic_strategies": wave.get("diagnostic_strategies"),
        "savings_demotion": wave.get("savings_demotion"),
    }
    serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def _verified_historical_replay_entry() -> str:
    """校验当前进程入口或调用栈确实来自真源回测脚本，不接受调用方自报字符串。"""
    expected = (_ROOT / "scripts" / "algorithm_backtest.py").resolve()
    try:
        if Path(sys.argv[0]).resolve() == expected:
            return HISTORICAL_BASELINE_ALLOWED_ENTRY
    except (OSError, ValueError):
        pass
    for frame in inspect.stack():
        try:
            if Path(frame.filename).resolve() == expected:
                return HISTORICAL_BASELINE_ALLOWED_ENTRY
        except (OSError, ValueError):
            continue
    return ""


def record_observation(
    observation: Mapping[str, Any],
    path: Path | None = None,
) -> dict[str, Any]:
    """写入在线真实批次观测：永远强制当前契约基线，不接受历史基线覆盖开关。

    历史批次回放请通过独立入口 record_historical_observation（由真源回测脚本入口校验），
    避免任何调试脚本通过自报参数绕过在线基线归属。
    """
    if observation.get("basis") == "synthetic_stress_test":
        raise ValueError("禁止把合成压测结果写入在线策略健康观测")
    row = dict(observation)
    current_hash = contract_baseline_hash()
    now = datetime.now(timezone.utc).isoformat()
    row.setdefault("baseline_version", f"contract:{current_hash[:12]}")
    # 强制覆盖 baseline_hash：禁止调用方传入 None/旧值/手填哈希绕过基线归属，
    # 保证所有在线写入路径都带非空当前基线哈希。
    row["baseline_hash"] = current_hash
    row.setdefault("recorded_at", now)
    target = path or health_log_path()
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def record_historical_observation(
    observation: Mapping[str, Any],
    path: Path | None = None,
    *,
    reason: str,
) -> dict[str, Any]:
    """历史批次回放专用入口（不在 __all__ 中导出）：仅真源 scripts/algorithm_backtest.py 可调用。

    入口/调用栈必须命中真源回测脚本，不依赖调用方自报 caller 字符串；
    保留历史基线哈希并写入 baseline_override 审计块，供人工复核与基线归因。
    """
    entry = _verified_historical_replay_entry()
    if not entry:
        raise ValueError(
            f"历史基线回放仅允许由 {HISTORICAL_BASELINE_ALLOWED_ENTRY} 入口调用，"
            "禁止调试脚本通过自报 caller 绕过在线基线强制覆盖"
        )
    if observation.get("basis") == "synthetic_stress_test":
        raise ValueError("禁止把合成压测结果写入在线策略健康观测")
    note = str(reason or "").strip()
    if not note:
        raise ValueError("历史基线回放必须提供非空 reason（审计留痕）")
    row = dict(observation)
    hist_hash = str(row.get("baseline_hash") or "").strip()
    if not hist_hash:
        raise ValueError("历史基线回放必须提供非空 baseline_hash（与当时实际基线一致）")
    current_hash = contract_baseline_hash()
    now = datetime.now(timezone.utc).isoformat()
    row.setdefault("baseline_version", f"historical:{hist_hash[:12]}")
    row["baseline_override"] = {
        "allowed": True,
        "mode": "historical_replay",
        "verified_entry": entry,
        "reason": note,
        "current_baseline_hash_at_write": current_hash,
        "recorded_at": now,
    }
    row.setdefault("recorded_at", now)
    target = path or health_log_path()
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def _baseline_key(row: Mapping[str, Any]) -> str | None:
    """观测的基线版本/哈希；两者都缺失时返回 None（无法归属当前基线，不参与连续计数）。"""
    version = row.get("baseline_version")
    digest = row.get("baseline_hash")
    if version is None and digest is None:
        return None
    if digest is None:
        return str(version)
    return f"{version or ''}@{digest}"


def restored_savings_review() -> dict[str, Any] | None:
    """读取 SAVINGS 人工复核/恢复真源；业务签字+真实回测+审计留痕齐全才算已恢复。"""
    try:
        cfg = yaml.safe_load(_REVIEW_CONFIG.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return None
    if not isinstance(cfg, dict) or str(cfg.get("status")) != "restored_for_real_backtest":
        return None
    last = cfg.get("last_review")
    if not isinstance(last, dict) or str(last.get("action")) != "restore":
        return None
    required = ("reviewer", "business_signoff_ref", "real_backtest_report", "reviewed_at")
    if not all(str(last.get(key) or "").strip() for key in required):
        return None
    return dict(last)


def evaluate_consecutive_demotion(
    observations: list[dict[str, Any]],
    strategy: str,
    *,
    threshold_pct: float = 10.0,
    min_consecutive: int = 2,
    baseline_version: str | None = None,
) -> dict[str, Any]:
    """判定某策略最近连续 ≥min_consecutive 批是否各自动态劣化 >threshold_pct。

    基线切换后旧观测与新观测的 degradation_pct 不可比：只统计与最新基线
    （或显式指定 baseline_version）一致的记录，连续计数从新基线重置。
    """
    rows = [
        row for row in observations
        if str(row.get("strategy") or "").upper() == str(strategy or "").upper()
        and row.get("degradation_pct") is not None
    ]
    labeled = [row for row in rows if _baseline_key(row) is not None]
    active_baseline = baseline_version or (_baseline_key(labeled[-1]) if labeled else None)
    comparable = [
        row for row in rows
        if _baseline_key(row) is not None and _baseline_key(row) == active_baseline
    ]
    ignored = len(rows) - len(comparable)
    unattributed = [
        {
            "index": index,
            "strategy": str(row.get("strategy") or ""),
            "degradation_pct": row.get("degradation_pct"),
            "baseline_version": row.get("baseline_version"),
            "baseline_hash": row.get("baseline_hash"),
        }
        for index, row in enumerate(rows)
        if _baseline_key(row) is None
    ]
    unassigned = len(unattributed)
    warnings = (
        [f"OBSERVATION_WITHOUT_BASELINE: {unassigned} 条观测缺少基线哈希，"
         "无法归属当前契约基线，已列入 unattributed_observations 供人工复核，不参与连续劣化计数"]
        if unassigned else []
    )
    recent = comparable[-min_consecutive:] if len(comparable) >= min_consecutive else []
    consecutive_over = 0
    for row in reversed(comparable):
        try:
            value = float(row.get("degradation_pct"))
        except (TypeError, ValueError):
            break
        if value > threshold_pct:
            consecutive_over += 1
        else:
            break
    demoted = consecutive_over >= min_consecutive
    return {
        "strategy": str(strategy or "").upper(),
        "observed_batches": len(comparable),
        "total_observed_batches": len(rows),
        "recent_batches": len(recent),
        "baseline_version": active_baseline or "unspecified",
        "unassigned_baseline_batches": unassigned,
        "unattributed_observations": unattributed,
        "warnings": warnings,
        "ignored_other_baseline_batches": ignored,
        "baseline_switched": ignored > 0,
        "consecutive_batches_over_threshold": consecutive_over,
        "threshold_pct": threshold_pct,
        "min_consecutive_batches": min_consecutive,
        "demoted": demoted,
    }


DEMODION_PRECEDENCE = (
    "real_online_consecutive_degradation > manual_restore > synthetic_demotion"
)


def _resolve_demotion(
    *,
    real_online_degradation: bool,
    manual_restored: bool,
    synthetic_demoted: bool,
    observed_batches: int,
    min_consecutive: int,
    strategy: str,
    threshold_pct: float,
    consecutive_batches: int,
) -> dict[str, Any]:
    """显式三层优先级：真实在线连续劣化 > 人工恢复态 > 合成压测降级。

    返回 (status, force_demote, reason, effective_basis)，供 strategy_health_guard 与
    8 种布尔组合回归测试共用，防止重构时静默改变覆盖顺序。
    """
    insufficient = observed_batches < min_consecutive
    status = (
        "DEMOTED_CONSECUTIVE_DEGRADATION" if real_online_degradation
        else ("INSUFFICIENT_REAL_OBSERVATIONS" if insufficient
              else "HEALTHY_NO_CONSECUTIVE_DEGRADATION")
    )
    if real_online_degradation:
        force_demote = True
        effective_basis = "real_online_consecutive_degradation"
        reason = (
            f"在线观测显示 {strategy} 最近连续 {consecutive_batches} 批"
            f"各劣化 >{threshold_pct:g}%，强制降级为仅诊断并回退 AUTO"
        )
    elif manual_restored:
        force_demote = False
        effective_basis = "manual_restore"
        reason = (
            "无足够真实在线批次观测，在线劣化不可判定；"
            if insufficient else "真实在线观测未触发连续劣化阈值；"
        ) + "已凭业务签字与真实回测经人工复核恢复评估，仅作建议输出、禁止自动审批"
    elif synthetic_demoted:
        force_demote = True
        effective_basis = "synthetic_demotion"
        reason = (
            "无足够真实在线批次观测，在线劣化不可判定；"
            if insufficient else "真实在线观测未触发连续劣化阈值"
        ) + ("；但该策略仍属 diagnostic_only" if not insufficient
             else "已证伪策略保持 diagnostic_only 并禁止自动审批")
    else:
        force_demote = False
        effective_basis = "none"
        reason = (
            "无足够真实在线批次观测，在线劣化不可判定；仅保留既有离线口径，不得宣称在线监控已验证"
            if insufficient else "真实在线观测未触发连续劣化阈值"
        )
    return {
        "status": status,
        "force_demote": force_demote,
        "reason": reason,
        "effective_basis": effective_basis,
        "precedence": DEMODION_PRECEDENCE,
    }


def strategy_health_guard(
    strategy: str,
    *,
    observations: list[dict[str, Any]] | None = None,
    path: Path | None = None,
) -> dict[str, Any]:
    """生产推荐出口守卫：返回是否强制降级及原因，不伪造在线实测。"""
    cfg = demotion_thresholds()
    rows = observations if observations is not None else load_observations(path)
    verdict = evaluate_consecutive_demotion(
        rows, strategy,
        threshold_pct=cfg["threshold_pct"],
        min_consecutive=cfg["min_consecutive_batches"],
    )
    restored = restored_savings_review() if str(strategy or "").upper() == "SAVINGS" else None
    resolved = _resolve_demotion(
        real_online_degradation=verdict["demoted"],
        manual_restored=bool(restored),
        synthetic_demoted=str(strategy or "").upper() in cfg["diagnostic_strategies"],
        observed_batches=verdict["observed_batches"],
        min_consecutive=cfg["min_consecutive_batches"],
        strategy=strategy,
        threshold_pct=cfg["threshold_pct"],
        consecutive_batches=verdict["consecutive_batches_over_threshold"],
    )
    return {
        **verdict,
        **resolved,
        "restored_by_manual_review": bool(restored),
        "online_observations_real": observations is None or bool(rows),
        "basis": "real_batch_observations_only",
    }
