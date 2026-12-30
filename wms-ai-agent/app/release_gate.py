"""第 42 轮 P3-C：上市前 5 条硬门禁（G-1~G-5）机器可查状态。

真源：config/release_gate.json（不信任顶层 release_allowed 字段，按每条门禁的
status/signed_by/signed_at/evidence_ref 实时计算），经 GET /release-gate 只读公开。
未全部签字时 release_allowed 恒为 false，并列出 blockers，杜绝「道义约束不可验证」。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any
import threading

import yaml

_ROOT = Path(__file__).resolve().parents[1]
_CONFIG = _ROOT / "config" / "release_gate.json"
_LOCK = threading.Lock()
_CACHE: dict[str, Any] = {}
G5_EVIDENCE_MARKERS = ("sampling_log.json", "g5_sampling_verify.json")


def _g5_local_report(gate: dict[str, Any], config_path: Path | None) -> tuple[bool, dict[str, Any] | None]:
    """第 47 轮 C-3：读取本地可读的 G-5 复算报告，返回 (校验是否通过, 报告内容)。

    - 报告路径为受控归档 URI 或本机不存在文件 → (True, None)：以结构化回填字段为准，不误判放行失败；
    - 报告存在 → 必须可解析且 ok=True、hash_algorithm=SHA-256，否则 (False, None)。
    报告中的 informational 警示字段（recheck_advised / short_interval_warning）仅供签字人参考，
    不参与 ok 判定，也不阻断 release_allowed。
    """
    report = gate.get("g5_verify_report")
    if not isinstance(report, str) or not report.strip() or report.strip().startswith("controlled://"):
        return True, None
    path = Path(report.strip())
    if not path.is_absolute() and config_path is not None:
        path = (config_path.parent / path).resolve()
    if not path.is_file():
        return True, None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False, None
    if not isinstance(payload, dict):
        return False, None
    if payload.get("ok") is not True or payload.get("hash_algorithm") != "SHA-256":
        return False, None
    return True, payload


def _g5_evidence_ok(gate: dict[str, Any], config_path: Path | None) -> bool:
    """第 46 轮：G-5 签字证据机器校验，杜绝「指向任意备忘录」或专家人工挑选样本放行。

    受控归档路径若不在本机可读，以回填的结构化字段（g5_verify_ok / g5_sampling_method）为准；
    本地可读的复算报告则逐条复核 ok=True 与 hash_algorithm=SHA-256。
    """
    ref = str(gate.get("evidence_ref") or "").strip()
    if not all(marker in ref for marker in G5_EVIDENCE_MARKERS):
        return False
    if gate.get("g5_sampling_method") != "reproducible_hash":
        return False
    if gate.get("g5_verify_ok") is not True:
        return False
    ok, _ = _g5_local_report(gate, config_path)
    return ok


def _expand_evidence_item(item: str, config_path: Path | None) -> list[Path]:
    """将单一声明项展开为本地文件路径：目录递归与 glob 模式；展开为空时保守触发不可读阻断。"""
    import glob as _glob
    path = Path(item)
    if not path.is_absolute() and config_path is not None:
        path = (config_path.parent / path).resolve()
    if any(ch in item for ch in ("*", "?", "[")):
        matched = sorted(
            Path(p).resolve() for p in _glob.glob(str(path), recursive=True)
            if Path(p).is_file()
        )
        return matched or [path]
    if path.is_dir():
        matched = sorted(p for p in path.rglob("*") if p.is_file())
        return matched or [path / "__EMPTY_EVIDENCE_DIR__"]
    return [path]


def _declared_evidence_paths(gate: dict[str, Any], config_path: Path | None) -> tuple[list[Path], bool]:
    """解析 evidence_ref / g5_verify_report 声明的全部本地路径（含目录/glob 展开）及是否引用受控 URI。"""
    refs = [str(gate.get("evidence_ref") or "")]
    if gate.get("g5_verify_report"):
        refs.append(str(gate.get("g5_verify_report")))
    out: list[Path] = []
    has_controlled = False
    for raw in refs:
        for part in re.split(r"\s+\+\s+|;", raw):
            item = part.strip()
            if not item:
                continue
            if item.startswith("controlled://"):
                has_controlled = True
                continue
            for path in _expand_evidence_item(item, config_path):
                if path not in out:
                    out.append(path)
    return out, has_controlled


def _expected_hash_for_path(
    path: Path,
    expected_map: dict[str, str],
    expected: str,
    paths: list[Path],
    config_path: Path | None,
) -> str:
    """按文件名 / 相对配置目录路径 / 绝对路径匹配签字哈希，保证每个展开文件都有归属。"""
    if expected_map:
        candidates = [path.name, str(path)]
        if config_path is not None:
            try:
                candidates.append(path.relative_to(config_path.parent).as_posix())
            except ValueError:
                pass
        for key in candidates:
            if key in expected_map:
                return expected_map[key]
        return ""
    return expected if len(paths) == 1 else ""


def _local_evidence_paths(gate: dict[str, Any], config_path: Path | None) -> list[Path]:
    """解析 evidence_ref / g5_verify_report 中本机可读的证据文件路径。"""
    declared, _ = _declared_evidence_paths(gate, config_path)
    return [path for path in declared if path.is_file()]


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _evidence_hash_status(gate: dict[str, Any], config_path: Path | None) -> dict[str, Any]:
    """P0：签字证据哈希运行时校验；任何证据不可读或篡改即阻断对应门禁。"""
    declared, has_controlled = _declared_evidence_paths(gate, config_path)
    paths = [path for path in declared if path.is_file()]
    unreadable = [path.name for path in declared if not path.is_file()]
    # 硬断言「本地证据不可读 → BLOCKED」：无论是否绑定哈希，声明的本地证据缺失都不得静默跳过
    if unreadable:
        return {
            "evidence_hash_verified": False,
            "evidence_hash_status": "EVIDENCE_UNREADABLE",
            "unreadable_files": unreadable,
        }
    expected = str(gate.get("evidence_sha256") or "").strip().lower()
    if not expected:
        # 未绑定哈希：不重算哈希，维持受控归档回填披露口径，不伪称已验证、也不误判阻断
        return {
            "evidence_hash_verified": False,
            "evidence_hash_status": (
                "CONTROLLED_ARCHIVE_UNVERIFIED" if has_controlled else "MISSING_EVIDENCE_SHA256"
            ),
        }
    if not paths and has_controlled:
        # 已绑定哈希的受控 URI 本机不可读：无法重算哈希，不得因回填字段放行
        return {
            "evidence_hash_verified": False,
            "evidence_hash_status": "CONTROLLED_ARCHIVE_UNREADABLE",
        }
    if not paths:
        return {
            "evidence_hash_verified": False,
            "evidence_hash_status": "EVIDENCE_HASH_SCOPE_INCOMPLETE",
        }
    expected_map: dict[str, str] = {}
    if expected.startswith("{"):
        try:
            loaded = json.loads(expected)
            if isinstance(loaded, dict):
                expected_map = {str(k): str(v).lower() for k, v in loaded.items()}
            else:
                return {
                    "evidence_hash_verified": False,
                    "evidence_hash_status": "EVIDENCE_SHA256_MALFORMED",
                }
        except ValueError:
            return {
                "evidence_hash_verified": False,
                "evidence_hash_status": "EVIDENCE_SHA256_MALFORMED",
            }
    mismatches: list[str] = []
    uncovered: list[str] = []
    for path in paths:
        want = _expected_hash_for_path(path, expected_map, expected, paths, config_path)
        if not want:
            uncovered.append(path.name)
            continue
        try:
            actual = _sha256_file(path)
        except OSError:
            uncovered.append(path.name)
            continue
        if actual != want:
            mismatches.append(path.name)
    if mismatches:
        return {
            "evidence_hash_verified": False,
            "evidence_hash_status": "EVIDENCE_TAMPERED",
            "tampered_files": mismatches,
            "uncovered_files": uncovered,
        }
    if uncovered:
        # 多证据文件但签字哈希只覆盖部分文件时 fail-closed，禁止替换未覆盖文件
        return {
            "evidence_hash_verified": False,
            "evidence_hash_status": "EVIDENCE_HASH_SCOPE_INCOMPLETE",
            "uncovered_files": uncovered,
        }
    return {
        "evidence_hash_verified": True,
        "evidence_hash_status": "VERIFIED",
    }


def _evidence_stamp(data: dict[str, Any], config_path: Path | None) -> tuple[Any, ...]:
    """证据文件内容变化必须刷新 /release-gate 缓存，避免静态状态掩盖篡改。"""
    stamp: list[Any] = []
    for gate in data.get("gates") or []:
        if not isinstance(gate, dict):
            continue
        for path in _local_evidence_paths(gate, config_path):
            try:
                stat = path.stat()
                stamp.append((str(path), stat.st_mtime_ns, stat.st_size, _sha256_file(path)))
            except OSError:
                continue
    return tuple(stamp)


def _auth_scope() -> dict[str, Any]:
    """第 58 轮 P0-A：读取权限范围真源；环境变量可将其切到 multi_account（触发 M-1 硬阻断）。"""
    path = _ROOT / "config" / "auth_scope.yaml"
    try:
        cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        cfg = {}
    if not isinstance(cfg, dict):
        cfg = {}
    env_mode = os.environ.get("WMS_AUTH_MODE", "").strip().lower()
    mode = str(cfg.get("auth_mode") or "single_service_account").strip().lower()
    if env_mode and env_mode != mode:
        mode = "multi_account"  # 任一来源声明多账号即按多账号保守阻断
    return {
        "auth_mode": mode,
        "service_account_token_env": cfg.get("service_account_token_env"),
        "operator_identity": cfg.get("operator_identity"),
        "approval_identity_trust": cfg.get("approval_identity_trust"),
        "user_level_row_isolation": (
            "not_applicable_single_account" if mode == "single_service_account"
            else "required_rbac_abac_row_scope"
        ),
        "multi_account_switch_requires": cfg.get("multi_account_switch_requires"),
        "customer_informed_signoff_gate": cfg.get("customer_informed_signoff_gate"),
        "audit_fields": cfg.get("audit_fields") or [],
        "scope_boundary_note": cfg.get("scope_boundary_note"),
    }


def _machine_blockers(data: dict[str, Any]) -> list[dict[str, Any]]:
    """多账号权限范围机器阻断（签字不可替代）；不引入部署包新鲜度门禁。"""
    out: list[dict[str, Any]] = []
    auth = _auth_scope()
    for item in data.get("machine_release_blockers") or []:
        if not isinstance(item, dict):
            continue
        entry = dict(item)
        bid = str(entry.get("id"))
        if bid == "M-1":
            if auth["auth_mode"] == "single_service_account":
                entry["status"] = "NOT_APPLICABLE_SINGLE_ACCOUNT"
                entry["single_account_scope"] = auth
            else:
                entry["status"] = "BLOCKED"
                entry["block_reason"] = (
                    "auth_mode=multi_account：必须实现 RBAC/ABAC 行级策略与越权测试，签字不可替代"
                )
        if str(entry.get("status") or "").upper() not in {"PASSED", "NOT_APPLICABLE_SINGLE_ACCOUNT"}:
            out.append(entry)
    return out


def load_release_gate(path: Path | None = None) -> dict[str, Any]:
    target = path or _CONFIG
    try:
        stat = target.stat()
        data = json.loads(target.read_text(encoding="utf-8"))
        stamp = (stat.st_mtime_ns, stat.st_size, _evidence_stamp(data, target))
    except (OSError, ValueError):
        return {"version": "none", "gates": [], "release_allowed": False, "blockers": [],
                "machine_blockers": [], "machine_blocker_ids": []}
    key = str(target)
    with _LOCK:
        cached = _CACHE.get(key)
        if cached is not None and cached[0] == stamp:
            return cached[1]
    result = release_gate_status(data, target)
    with _LOCK:
        _CACHE[key] = (stamp, result)
    return result


def release_gate_status(data: dict[str, Any], config_path: Path | None = None) -> dict[str, Any]:
    """按门禁逐条证据计算放行状态；任何门禁未签齐即阻断。"""
    gates = list(data.get("gates") or [])
    blockers: list[str] = []
    gate_blocking_reasons: dict[str, list[str]] = {}
    evidence_hash_checks: dict[str, dict[str, Any]] = {}
    g5_recheck_advised: bool | None = None
    g5_short_interval_warning: str | None = None
    g5_independent_recheck_by: str | None = None
    for gate in gates:
        if not isinstance(gate, dict):
            continue
        gid = str(gate.get("id") or "UNKNOWN")
        incomplete = (
            str(gate.get("status") or "").upper() != "SIGNED"
            or not str(gate.get("signed_by") or "").strip()
            or not str(gate.get("signed_at") or "").strip()
            or not str(gate.get("evidence_ref") or "").strip()
        )
        hash_status = _evidence_hash_status(gate, config_path)
        evidence_hash_checks[gid] = hash_status
        # 单一收口：所有阻断原因进入 gate_blocking_reasons / blocking_reasons；
        # _g5_local_report 的 (True, None) 仅表示「无本地报告可解析」，不独立放行。
        reasons: list[str] = []
        if incomplete:
            reasons.append("INCOMPLETE_SIGNOFF")
        hash_blocking = hash_status["evidence_hash_status"] in {
            "EVIDENCE_TAMPERED", "EVIDENCE_HASH_SCOPE_INCOMPLETE", "EVIDENCE_SHA256_MALFORMED",
            "EVIDENCE_UNREADABLE", "CONTROLLED_ARCHIVE_UNREADABLE",
        }
        if hash_blocking:
            reasons.append(f"EVIDENCE_HASH:{hash_status['evidence_hash_status']}")
        if gid == "G-5":
            g5_report_ok, report = _g5_local_report(gate, config_path)
            if not g5_report_ok:
                reasons.append("G5_LOCAL_REPORT_FAILED")
            if report is not None:
                g5_recheck_advised = report.get("recheck_advised") is True
                g5_short_interval_warning = report.get("short_interval_warning")
            recheck_by = str(gate.get("g5_independent_recheck_by") or "").strip()
            g5_independent_recheck_by = recheck_by or None
            if not _g5_evidence_ok(gate, config_path):
                reasons.append("G5_EVIDENCE_FAILED")
        if reasons:
            gate_blocking_reasons[gid] = reasons
            blockers.append(gid)
    blocking_reasons = [
        f"{gid}:{reason}"
        for gid, reasons in gate_blocking_reasons.items()
        for reason in reasons
    ]
    # 第 48 轮 B-3：<60s informational 不改变 release_allowed，但「已复核」须有机器可查凭据，
    # 未填写时持续警告，避免「看到建议」与「完成复核」混为一谈。
    recheck_acknowledged = (
        g5_recheck_advised is True and bool(g5_independent_recheck_by)
        if g5_recheck_advised is not None else None
    )
    recheck_warning = (
        "抽样耗时 <60s，verify 建议独立复核；签字人须确认已独立复核并填写 "
        "g5_independent_recheck_by（本字段为 informational，不阻断 release_allowed）"
        if g5_recheck_advised is True and not g5_independent_recheck_by else None
    )
    machine_blockers = _machine_blockers(data)
    auth = _auth_scope()
    return {
        "version": data.get("version"),
        "updatedAt": data.get("updatedAt"),
        "machine_source_of_truth": data.get("machine_source_of_truth"),
        "query_endpoint": data.get("query_endpoint"),
        "archive_policy": data.get("archive_policy"),
        "gates": gates,
        "gate_count": len(gates),
        "signed_count": len(gates) - len(blockers),
        "blockers": blockers,
        "blocking_reasons": blocking_reasons,
        "gate_blocking_reasons": gate_blocking_reasons,
        "evidence_hash_checks": evidence_hash_checks,
        "evidence_hash_unverified_gates": [
            gid for gid, st in evidence_hash_checks.items() if not st.get("evidence_hash_verified")
        ],
        "machine_blockers": machine_blockers,
        "machine_blocker_ids": [str(b.get("id")) for b in machine_blockers],
        "auth_scope": auth,
        "release_allowed": bool(gates) and not blocking_reasons and not machine_blockers,
        # 第 47 轮 C-3：<60s informational 警示带出至 /release-gate，签字人可见但不阻断
        # None 表示本地无可读复算报告（受控归档路径），签字人须查阅受控报告
        "g5_recheck_advised": g5_recheck_advised,
        "g5_short_interval_warning": g5_short_interval_warning,
        "g5_independent_recheck_by": g5_independent_recheck_by,
        "g5_recheck_acknowledged": recheck_acknowledged,
        "g5_recheck_warning": recheck_warning,
        "notice": "代码侧闭环 ≠ 可上市；缺任一门禁签字不得宣称生产可用",
    }
