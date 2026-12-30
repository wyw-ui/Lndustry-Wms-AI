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
# 证据哈希任一阻断态都必须进入 blocking_reasons，并在 release_gate_status 终态硬断言中复核，
# 不依赖 _g5_local_report / _evidence_hash_status 的调用顺序。
# 证据相对路径哈希键的显式基准：release_gate.json 所在目录（config_dir），绝不使用进程 cwd，
# 保证从不同工作目录启动服务时同一份证据的相对路径键与哈希判定完全一致。
EVIDENCE_RELATIVE_BASE = "config_dir"
EVIDENCE_HASH_BLOCKING_STATUSES: frozenset[str] = frozenset({
    "EVIDENCE_TAMPERED", "EVIDENCE_HASH_SCOPE_INCOMPLETE", "EVIDENCE_SHA256_MALFORMED",
    "EVIDENCE_UNREADABLE", "CONTROLLED_ARCHIVE_UNREADABLE", "EVIDENCE_HASH_KEY_AMBIGUOUS",
})
# 目录递归/glob 展开时排除常见临时与备份文件，避免无关文件触发 EVIDENCE_TAMPERED 误阻断。
_EVIDENCE_TEMP_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\.bak(?:\..*)?$", re.IGNORECASE),
    re.compile(r"\.(?:tmp|temp|swp|part|crdownload)$", re.IGNORECASE),
    re.compile(r"~$"),
    re.compile(r"^~"),
    re.compile(r"^\."),
    re.compile(r"^#.*#$"),
    re.compile(r"^(?:Thumbs\.db|desktop\.ini)$", re.IGNORECASE),
)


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


def _is_ignored_evidence_file(path: Path) -> bool:
    """识别临时/备份文件（*.bak、*.tmp、*~、~*、点文件、#*# 等）。"""
    return any(pattern.search(path.name) for pattern in _EVIDENCE_TEMP_PATTERNS)


def _display_path(path: Path, config_path: Path | None) -> str:
    """输出可定位的证据路径：优先相对配置目录的路径，其次绝对路径，便于现场核对。"""
    if config_path is not None:
        try:
            return path.relative_to(config_path.parent).as_posix()
        except ValueError:
            pass
    return str(path)


def _expand_evidence_item(
    item: str, config_path: Path | None
) -> tuple[list[Path], list[str]]:
    """将单一声明项展开为 (参与哈希的文件, 被排除的临时/备份文件)；展开为空时保守触发不可读阻断。"""
    import glob as _glob
    path = Path(item)
    if not path.is_absolute() and config_path is not None:
        path = (config_path.parent / path).resolve()

    def split_files(candidates: list[Path]) -> tuple[list[Path], list[str]]:
        matched = sorted(p.resolve() for p in candidates if p.is_file())
        ignored = sorted({
            _display_path(p, config_path) for p in candidates
            if p.is_file() and _is_ignored_evidence_file(p)
        })
        return [p for p in matched if not _is_ignored_evidence_file(p)], ignored

    if any(ch in item for ch in ("*", "?", "[")):
        matched, ignored = split_files([Path(p) for p in _glob.glob(str(path), recursive=True)])
        return (matched or [path]), ignored
    if path.is_dir():
        candidates = list(path.rglob("*"))
        matched, ignored = split_files(candidates)
        return (matched or [path / "__EMPTY_EVIDENCE_DIR__"]), ignored
    return [path], []


def _declared_evidence_paths(
    gate: dict[str, Any], config_path: Path | None
) -> tuple[list[Path], bool, list[str]]:
    """解析 evidence_ref / g5_verify_report 声明的全部本地路径（含目录/glob 展开）、受控 URI 与排除清单。"""
    refs = [str(gate.get("evidence_ref") or "")]
    if gate.get("g5_verify_report"):
        refs.append(str(gate.get("g5_verify_report")))
    out: list[Path] = []
    excluded: list[str] = []
    has_controlled = False
    for raw in refs:
        for part in re.split(r"\s+\+\s+|;", raw):
            item = part.strip()
            if not item:
                continue
            if item.startswith("controlled://"):
                has_controlled = True
                continue
            paths, ignored = _expand_evidence_item(item, config_path)
            for name in ignored:
                if name not in excluded:
                    excluded.append(name)
            for path in paths:
                if path not in out:
                    out.append(path)
    return out, has_controlled, excluded


def _hash_key_for_path(
    path: Path, expected_map: dict[str, str], config_path: Path | None
) -> str | None:
    """候选键顺序：相对配置目录路径 → 绝对路径 → 文件名（仅作最后兜底）。"""
    candidates: list[str] = []
    if config_path is not None:
        try:
            candidates.append(path.relative_to(config_path.parent).as_posix())
        except ValueError:
            pass
    candidates.append(str(path))
    candidates.append(path.name)
    for key in candidates:
        if key in expected_map:
            return key
    return None


def _expected_hash_for_path(
    path: Path,
    expected_map: dict[str, str],
    expected: str,
    paths: list[Path],
    config_path: Path | None,
) -> str:
    """按相对路径优先、绝对路径次之、文件名最后的顺序匹配签字哈希，保证每个展开文件都有归属。"""
    if expected_map:
        key = _hash_key_for_path(path, expected_map, config_path)
        return expected_map[key] if key is not None else ""
    return expected if len(paths) == 1 else ""


def _ambiguous_hash_keys(
    paths: list[Path], expected_map: dict[str, str], config_path: Path | None
) -> dict[str, list[str]]:
    """检测多个不同文件命中同一个签字哈希键（同名不同目录按文件名登记时暴露冲突）。"""
    groups: dict[str, list[str]] = {}
    for path in paths:
        key = _hash_key_for_path(path, expected_map, config_path)
        if key is not None:
            groups.setdefault(key, []).append(_display_path(path, config_path))
    return {key: items for key, items in groups.items() if len(items) > 1}


def _local_evidence_paths(gate: dict[str, Any], config_path: Path | None) -> list[Path]:
    """解析 evidence_ref / g5_verify_report 中本机可读的证据文件路径。"""
    declared, _, _ = _declared_evidence_paths(gate, config_path)
    return [path for path in declared if path.is_file()]


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _evidence_hash_status(gate: dict[str, Any], config_path: Path | None) -> dict[str, Any]:
    """P0：签字证据哈希运行时校验；任何证据不可读或篡改即阻断对应门禁。"""
    declared, has_controlled, excluded = _declared_evidence_paths(gate, config_path)
    paths = [path for path in declared if path.is_file()]
    unreadable = [_display_path(path, config_path) for path in declared if not path.is_file()]
    # 排除清单本身是审计信号（可能有人试图用 .bak 绕过哈希校验），须显式披露而非静默丢弃
    excluded_info = (
        {"excluded_files": excluded, "excluded_temp_files": excluded,
         "relative_path_base": EVIDENCE_RELATIVE_BASE,
         "relative_path_base_dir": str(config_path.parent) if config_path is not None else None}
        if excluded else
        {"relative_path_base": EVIDENCE_RELATIVE_BASE,
         "relative_path_base_dir": str(config_path.parent) if config_path is not None else None}
    )
    # 硬断言「本地证据不可读 → BLOCKED」：无论是否绑定哈希，声明的本地证据缺失都不得静默跳过
    if unreadable:
        return {
            "evidence_hash_verified": False,
            "evidence_hash_status": "EVIDENCE_UNREADABLE",
            "unreadable_files": unreadable,
            **excluded_info,
        }
    expected = str(gate.get("evidence_sha256") or "").strip().lower()
    if not expected:
        # 未绑定哈希：不重算哈希，维持受控归档回填披露口径，不伪称已验证、也不误判阻断
        return {
            "evidence_hash_verified": False,
            "evidence_hash_status": (
                "CONTROLLED_ARCHIVE_UNVERIFIED" if has_controlled else "MISSING_EVIDENCE_SHA256"
            ),
            **excluded_info,
        }
    if not paths and has_controlled:
        # 已绑定哈希的受控 URI 本机不可读：无法重算哈希，不得因回填字段放行
        return {
            "evidence_hash_verified": False,
            "evidence_hash_status": "CONTROLLED_ARCHIVE_UNREADABLE",
            **excluded_info,
        }
    if not paths:
        return {
            "evidence_hash_verified": False,
            "evidence_hash_status": "EVIDENCE_HASH_SCOPE_INCOMPLETE",
            **excluded_info,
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
                    **excluded_info,
                }
        except ValueError:
            return {
                "evidence_hash_verified": False,
                "evidence_hash_status": "EVIDENCE_SHA256_MALFORMED",
                **excluded_info,
            }
    ambiguous = _ambiguous_hash_keys(paths, expected_map, config_path)
    if ambiguous:
        # 同名不同目录却仅按文件名登记：多个文件命中同一哈希键，禁止静默取第一个匹配
        return {
            "evidence_hash_verified": False,
            "evidence_hash_status": "EVIDENCE_HASH_KEY_AMBIGUOUS",
            "ambiguous_keys": ambiguous,
            **excluded_info,
        }
    mismatches: list[str] = []
    uncovered: list[str] = []
    for path in paths:
        want = _expected_hash_for_path(path, expected_map, expected, paths, config_path)
        display = _display_path(path, config_path)
        if not want:
            uncovered.append(display)
            continue
        try:
            actual = _sha256_file(path)
        except OSError:
            uncovered.append(display)
            continue
        if actual != want:
            mismatches.append(display)
    if mismatches:
        return {
            "evidence_hash_verified": False,
            "evidence_hash_status": "EVIDENCE_TAMPERED",
            "tampered_files": mismatches,
            "uncovered_files": uncovered,
            **excluded_info,
        }
    if uncovered:
        # 多证据文件但签字哈希只覆盖部分文件时 fail-closed，禁止替换未覆盖文件
        return {
            "evidence_hash_verified": False,
            "evidence_hash_status": "EVIDENCE_HASH_SCOPE_INCOMPLETE",
            "uncovered_files": uncovered,
            **excluded_info,
        }
    return {
        "evidence_hash_verified": True,
        "evidence_hash_status": "VERIFIED",
        **excluded_info,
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
        "audit_field_trust_levels": cfg.get("audit_field_trust_levels") or {},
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
        if hash_status["evidence_hash_status"] in EVIDENCE_HASH_BLOCKING_STATUSES:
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
    # 顺序无关的终态收口：任何门禁的 evidence_hash_status 落入阻断集合，
    # 必须出现在 gate_blocking_reasons / blocking_reasons 中，与 _g5_local_report 调用顺序无关。
    for gid, status in evidence_hash_checks.items():
        code = status.get("evidence_hash_status")
        if code in EVIDENCE_HASH_BLOCKING_STATUSES:
            reason = f"EVIDENCE_HASH:{code}"
            gate_reasons = gate_blocking_reasons.setdefault(gid, [])
            if reason not in gate_reasons:
                gate_reasons.append(reason)
            if gid not in blockers:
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
    # 独立终态遍历：不依赖 blocking_reasons 列表的构建顺序，任何门禁证据哈希落入阻断集合
    # 即强制 release_allowed=False；若最终仍算出 True 则视为不变量破坏并抛异常。
    hash_forced_block = any(
        st.get("evidence_hash_status") in EVIDENCE_HASH_BLOCKING_STATUSES
        for st in evidence_hash_checks.values()
    )
    release_allowed = (
        bool(gates) and not hash_forced_block and not blocking_reasons and not machine_blockers
    )
    if hash_forced_block and release_allowed:
        raise RuntimeError("门禁不变量破坏：证据哈希处于阻断态却计算出 release_allowed=true")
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
        "evidence_hash_relative_base": EVIDENCE_RELATIVE_BASE,
        "evidence_hash_unverified_gates": [
            gid for gid, st in evidence_hash_checks.items() if not st.get("evidence_hash_verified")
        ],
        "machine_blockers": machine_blockers,
        "machine_blocker_ids": [str(b.get("id")) for b in machine_blockers],
        "auth_scope": auth,
        "release_allowed": release_allowed,
        "hash_forced_block": hash_forced_block,
        # 第 47 轮 C-3：<60s informational 警示带出至 /release-gate，签字人可见但不阻断
        # None 表示本地无可读复算报告（受控归档路径），签字人须查阅受控报告
        "g5_recheck_advised": g5_recheck_advised,
        "g5_short_interval_warning": g5_short_interval_warning,
        "g5_independent_recheck_by": g5_independent_recheck_by,
        "g5_recheck_acknowledged": recheck_acknowledged,
        "g5_recheck_warning": recheck_warning,
        "notice": "代码侧闭环 ≠ 可上市；缺任一门禁签字不得宣称生产可用",
    }
