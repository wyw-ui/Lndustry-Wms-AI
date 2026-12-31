"""子 Agent 会话指纹归因只读 schema（第94轮，纯标准库，不改变执行）。

设计边界：
- 单账号共享前提下，指纹只做「并行子 Agent 结论归因锚点」，不构成身份授权；
- 与单账号共享审计流的 session_fingerprint_sha256 对齐，使用同一 SHA-256 口径；
- 只提供 schema 与只读披露，不创建子 Agent、不执行工具、不写审计库、
  不启用运行时强制，也不点亮 decision_usable / release_allowed / upgrade_ready。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
from datetime import datetime, timezone
from typing import Any, Mapping

_SCHEMA_VERSION = "subagent-attribution-schema-v1"
# 与 app/audit/api.py::fingerprint_hash 严格同口径：SHA-256 小写 64 位十六进制。
_PARENT_FINGERPRINT_RE = re.compile(r"^[0-9a-f]{64}$")
_AUDIT_HASH_CONVENTION = "sha256(json.dumps(sort_keys=True, ensure_ascii=False, separators=(',', ':')))"
AUDIT_FINGERPRINT_SOURCE = "app/audit/api.py::session_fingerprint"
PARENT_FINGERPRINT_INPUT_FIELDS = (
    "request_id", "client_ip", "user_agent", "confirmed_at", "suggestion_id"
)


def _audit_fingerprint_hash(fingerprint: Mapping[str, Any]) -> str:
    """与 app/audit/api.py::fingerprint_hash 同口径的纯标准库计算。"""
    payload = json.dumps(fingerprint, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_parent_fingerprint_against_source(
    parent_fingerprint_sha256: str,
    source_fingerprint: Mapping[str, Any],
) -> dict[str, Any]:
    """只读核验父指纹是否由审计流同源字段计算，防止上游口径污染传递。"""
    parent = str(parent_fingerprint_sha256 or "").strip()
    expected = _audit_fingerprint_hash(dict(source_fingerprint)) if isinstance(source_fingerprint, Mapping) else ""
    ok = bool(_PARENT_FINGERPRINT_RE.fullmatch(parent)) and bool(expected) and hmac.compare_digest(parent, expected)
    return {
        "schema_version": _SCHEMA_VERSION,
        "parent_fingerprint_origin_verified": ok,
        "reason": "PARENT_FINGERPRINT_ORIGIN_MATCH" if ok else "PARENT_FINGERPRINT_ORIGIN_MISMATCH",
        "audit_fingerprint_source": AUDIT_FINGERPRINT_SOURCE,
        "source_fingerprint_input_fields": list(PARENT_FINGERPRINT_INPUT_FIELDS),
        "audit_stream_hash_convention": _AUDIT_HASH_CONVENTION,
        "attribution_only": True,
        "execution_allowed": False,
        "runtime_enforced": False,
        "single_account_shared": True,
        "identity_authorization": False,
        "auto_approval_allowed": False,
        "decision_usable": False,
        "release_allowed": False,
        "evidence_chain_eligible": False,
        "upgrade_ready": False,
        "requires_confirmation": True,
    }


def build_subagent_fingerprint(
    session_id: str,
    parent_fingerprint_sha256: str,
    node_id: str,
    tool_name: str,
    *,
    observed_at: str | None = None,
) -> dict[str, Any]:
    """生成只读归因锚点；同输入确定性，且不改变任何执行或审批语义。"""
    sid = str(session_id or "").strip()
    parent = str(parent_fingerprint_sha256 or "").strip()
    nid = str(node_id or "").strip()
    tool = str(tool_name or "").strip()
    def _rejected(reason: str) -> dict[str, Any]:
        return {
            "schema_version": _SCHEMA_VERSION,
            "subagent_session_fingerprint": None,
            "reason": reason,
            "audit_stream_hash_convention": _AUDIT_HASH_CONVENTION,
            "audit_fingerprint_source": AUDIT_FINGERPRINT_SOURCE,
            "source_fingerprint_input_fields": list(PARENT_FINGERPRINT_INPUT_FIELDS),
            "attribution_only": True,
            "execution_allowed": False,
            "runtime_enforced": False,
            "single_account_shared": True,
            "identity_authorization": False,
            "auto_approval_allowed": False,
            "decision_usable": False,
            "release_allowed": False,
            "evidence_chain_eligible": False,
            "upgrade_ready": False,
            "requires_confirmation": True,
        }

    if not sid or not parent or not nid:
        return _rejected("MISSING_REQUIRED_ATTRIBUTION_FIELDS")
    # 父指纹必须是审计流真实 SHA-256 哈希，禁止任意字符串伪造归因链。
    if not _PARENT_FINGERPRINT_RE.fullmatch(parent):
        return _rejected("INVALID_PARENT_FINGERPRINT_SHA256")
    canonical = json.dumps(
        {
            "schema_version": _SCHEMA_VERSION,
            "session_id": sid,
            "parent_fingerprint_sha256": parent,
            "node_id": nid,
            "tool_name": tool,
        },
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return {
        "schema_version": _SCHEMA_VERSION,
        "subagent_session_fingerprint": digest,
        "audit_stream_hash_convention": _AUDIT_HASH_CONVENTION,
        "audit_fingerprint_source": AUDIT_FINGERPRINT_SOURCE,
        "source_fingerprint_input_fields": list(PARENT_FINGERPRINT_INPUT_FIELDS),
        "parent_session_fingerprint_sha256": parent,
        "session_id": sid,
        "node_id": nid,
        "tool_name": tool,
        "evidence_layer": "L1",
        "attribution_only": True,
        "execution_allowed": False,
        "runtime_enforced": False,
        "single_account_shared": True,
        "identity_authorization": False,
        "auto_approval_allowed": False,
        "decision_usable": False,
        "release_allowed": False,
        "evidence_chain_eligible": False,
        "upgrade_ready": False,
        "requires_confirmation": True,
        "observed_at": observed_at or datetime.now(timezone.utc).isoformat(),
        "disclosure": (
            "单账号共享审计流下的只读子 Agent 归因锚点；指纹用于并行结论溯源，"
            "不代表身份授权或执行许可，不创建子 Agent、不改变编排器与发布门禁。"
        ),
    }
