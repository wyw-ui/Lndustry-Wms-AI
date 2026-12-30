from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

import pymysql
import yaml
from pymysql.cursors import DictCursor

from .config import AuditSchema, ExecutionConfig
from .identity import identity_hash as _identity_hash
from .rollback_outbox import (
    claim_rollback,
    is_duplicate_key,
    list_pending_outbox,
    load_outbox_payload,
    mark_outbox_attempt,
    outbox_table_name,
    update_outbox_payload,
)
from .state import ROLLED_BACK, AuditConflict, AuditNotFound, RetryExhausted, transition

_JSON_FIELDS = {"input_params", "content", "execution_result", "rows_json"}


EXECUTION_TRACE_ACTION = "execution_trace"
EXECUTION_TRACE_STATUSES = frozenset({"approved", "executed"})

# 单账号审计字段级可信边界：自述姓名 ≠ 请求锚点，任何字段均不证明操作人身份。
# 与 config/auth_scope.yaml::audit_field_trust_levels 保持同口径。
AUDIT_FIELD_TRUST_ANNOTATIONS: dict[str, str] = {
    "approver_claimed_trust": "unverified_self_declaration",
    "session_fingerprint_trust": "request_anchor_not_identity",
    "identity_evidence_boundary": (
        "approver_claimed=unverified_self_declaration; "
        "session_fingerprint_sha256=request_anchor_not_identity; "
        "no_field_proves_operator_identity_in_single_account_mode"
    ),
}


def load_retry_policy() -> dict[str, float]:
    """P3-12：执行重试上限与指数退避参数真源 config/execution.yaml。"""
    path = Path(__file__).resolve().parents[2] / "config" / "execution.yaml"
    raw: dict[str, Any] = {}
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if isinstance(loaded, dict) and isinstance(loaded.get("retry_policy"), dict):
            raw = loaded["retry_policy"]
    except Exception:  # noqa: BLE001
        raw = {}
    try:
        max_retries = int(os.environ.get("AI_RETRY_MAX", raw.get("max_retries", 3)))
    except (TypeError, ValueError):
        max_retries = 3
    try:
        base = float(os.environ.get("AI_RETRY_BACKOFF_BASE_SECONDS", raw.get("backoff_base_seconds", 30)))
    except (TypeError, ValueError):
        base = 30.0
    try:
        ceiling = float(os.environ.get("AI_RETRY_BACKOFF_MAX_SECONDS", raw.get("backoff_max_seconds", 600)))
    except (TypeError, ValueError):
        ceiling = 600.0
    return {
        "max_retries": max(0, max_retries),
        "backoff_base_seconds": max(0.0, base),
        "backoff_max_seconds": max(0.0, ceiling),
    }


def _ident(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        raise ValueError(f"非法审计标识符: {name}")
    return f"`{name}`"


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


class AuditStore:
    def __init__(self, schema: AuditSchema) -> None:
        self.schema = schema

    
    def _root_kwargs(self, database: str | None) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "host": os.environ["DB_HOST"],
            "port": int(os.environ["DB_PORT"]),
            "user": os.environ["DB_ROOT_USER"],
            "password": os.environ["DB_ROOT_PASSWORD"],
            "charset": "utf8mb4",
            "autocommit": True,
            "cursorclass": DictCursor,
        }
        if database:
            kwargs["database"] = database
        return kwargs

    def initialize(self) -> None:
        connection = pymysql.connect(**self._root_kwargs(None))
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"CREATE DATABASE IF NOT EXISTS {_ident(self.schema.database)} "
                    "DEFAULT CHARSET utf8mb4"
                )
                cursor.execute(f"USE {_ident(self.schema.database)}")
                for logical in ("suggestion", "approval_log", "snapshot", "executor_dedup", "calibration"):
                    cursor.execute(
                        self.schema.ddl[logical].format(
                            table=_ident(self.schema.table(logical))
                        )
                    )
                # 幂等迁移：老库可能没有 identity_hash 列/索引。CREATE TABLE IF NOT EXISTS
                # 不会修改已存在表，因此这里显式补齐，保证幂等写入在所有环境生效。
                cursor.execute(
                    "SELECT COUNT(*) AS n FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND COLUMN_NAME='identity_hash'",
                    (self.schema.database, self.schema.table("suggestion")),
                )
                if not cursor.fetchone()["n"]:
                    cursor.execute(
                        f"ALTER TABLE {_ident(self.schema.table('suggestion'))} "
                        "ADD COLUMN identity_hash VARCHAR(32) NULL"
                    )
                cursor.execute(
                    "SELECT COUNT(*) AS n FROM information_schema.STATISTICS "
                    "WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND INDEX_NAME='idx_identity'",
                    (self.schema.database, self.schema.table("suggestion")),
                )
                if not cursor.fetchone()["n"]:
                    cursor.execute(
                        f"ALTER TABLE {_ident(self.schema.table('suggestion'))} "
                        "ADD KEY idx_identity (identity_hash, status)"
                    )
                # 回填/刷新历史行的身份哈希。每次启动全量重算（幂等）：
                # 身份算法升级后旧 hash 会过期，全量重算能保证写入去重与读取去重一致。
                table = _ident(self.schema.table("suggestion"))
                type_col = _ident(self.schema.column("suggestion", "suggestion_type"))
                content_col = _ident(self.schema.column("suggestion", "content"))
                id_col = _ident(self.schema.column("suggestion", "id"))
                hash_col = _ident(self.schema.column("suggestion", "identity_hash"))
                cursor.execute(
                    f"SELECT {id_col} AS id, {type_col} AS suggestion_type, {content_col} AS content "
                    f"FROM {table}"
                )
                for row in cursor.fetchall():
                    try:
                        content = row["content"]
                        if isinstance(content, str):
                            content = json.loads(content)
                        digest = _identity_hash(
                            str(row["suggestion_type"] or ""), content
                        )
                    except (TypeError, ValueError):
                        digest = ""
                    cursor.execute(
                        f"UPDATE {table} SET {hash_col}=%s WHERE {id_col}=%s",
                        (digest, row["id"]),
                    )
        finally:
            connection.close()

    
    def _to_logical(self, logical_table: str, row: Mapping[str, Any] | None) -> dict | None:
        if row is None:
            return None
        reverse = {
            physical: logical
            for logical, physical in self.schema.columns_map(logical_table).items()
        }
        result = {reverse.get(key, key): value for key, value in row.items()}
        for field in _JSON_FIELDS:
            if field in result and isinstance(result[field], str):
                try:
                    result[field] = json.loads(result[field])
                except (TypeError, ValueError):
                    pass
        return result

    def _columns(self, logical_table: str, *fields: str) -> str:
        return ", ".join(
            _ident(self.schema.column(logical_table, field)) for field in fields
        )

    def _log(
        self,
        cursor: Any,
        suggestion_id: int,
        action: str,
        actor: str,
        detail: Mapping[str, Any],
    ) -> int:
        table = _ident(self.schema.table("approval_log"))
        cursor.execute(
            f"INSERT INTO {table} ("
            f"{self._columns('approval_log', 'suggestion_id', 'action', 'actor', 'detail', 'created_at')}"
            ") VALUES (%s, %s, %s, %s, %s)",
            (suggestion_id, action, actor, _dump(dict(detail)), datetime.now()),
        )
        return int(cursor.lastrowid)

    
    def get_executor_dedup(self, suggestion_id: int) -> list[dict]:
        """P0-C：跨实例/重启查询执行器写去重留痕。"""
        connection = pymysql.connect(**self._root_kwargs(self.schema.database))
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT * FROM {_ident(self.schema.table('executor_dedup'))} "
                    f"WHERE {_ident(self.schema.column('executor_dedup', 'suggestion_id'))} = %s",
                    (suggestion_id,),
                )
                return list(cursor.fetchall() or [])
        finally:
            connection.close()

    def put_executor_dedup(
        self, suggestion_id: int, digest: str, status: str
    ) -> None:
        """P0-C：写前登记 uncertain / 写后更新 written 或 failed_business。"""
        now = datetime.now()
        connection = pymysql.connect(**self._root_kwargs(self.schema.database))
        try:
            with connection.cursor() as cursor:
                table = _ident(self.schema.table("executor_dedup"))
                cursor.execute(
                    f"INSERT INTO {table} ("
                    f"{self._columns('executor_dedup', 'suggestion_id', 'digest', 'status', 'created_at', 'updated_at')}"
                    ") VALUES (%s, %s, %s, %s, %s) "
                    "ON DUPLICATE KEY UPDATE "
                    f"{_ident(self.schema.column('executor_dedup', 'status'))}=VALUES("
                    f"{_ident(self.schema.column('executor_dedup', 'status'))}), "
                    f"{_ident(self.schema.column('executor_dedup', 'updated_at'))}=VALUES("
                    f"{_ident(self.schema.column('executor_dedup', 'updated_at'))})",
                    (suggestion_id, digest, status, now, now),
                )
            connection.commit()
        finally:
            connection.close()

    def get_calibration_values(self) -> dict[str, float]:
        """P3-B：跨实例读取审计库中的现场标定真源。"""
        connection = pymysql.connect(**self._root_kwargs(self.schema.database))
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT * FROM {_ident(self.schema.table('calibration'))}"
                )
                return {
                    str(row[self.schema.column("calibration", "param_key")]): float(
                        row[self.schema.column("calibration", "param_value")]
                    )
                    for row in (cursor.fetchall() or [])
                }
        finally:
            connection.close()

    def put_calibration_values(
        self, values: Mapping[str, float | int], actor: str, evidence: Any = None
    ) -> None:
        """P3-B：把现场标定值写入审计库，所有实例共用同一份真源。"""
        now = datetime.now()
        connection = pymysql.connect(**self._root_kwargs(self.schema.database))
        try:
            with connection.cursor() as cursor:
                table = _ident(self.schema.table("calibration"))
                for key, value in values.items():
                    cursor.execute(
                        f"INSERT INTO {table} ("
                        f"{self._columns('calibration', 'param_key', 'param_value', 'saved_at', 'saved_by', 'evidence_json')}"
                        ") VALUES (%s, %s, %s, %s, %s) "
                        "ON DUPLICATE KEY UPDATE "
                        f"{_ident(self.schema.column('calibration', 'param_value'))}=VALUES("
                        f"{_ident(self.schema.column('calibration', 'param_value'))}), "
                        f"{_ident(self.schema.column('calibration', 'saved_at'))}=VALUES("
                        f"{_ident(self.schema.column('calibration', 'saved_at'))}), "
                        f"{_ident(self.schema.column('calibration', 'saved_by'))}=VALUES("
                        f"{_ident(self.schema.column('calibration', 'saved_by'))}), "
                        f"{_ident(self.schema.column('calibration', 'evidence_json'))}=VALUES("
                        f"{_ident(self.schema.column('calibration', 'evidence_json'))})",
                        (key, value, now, actor, _dump(evidence)),
                    )
            connection.commit()
        finally:
            connection.close()

    def get(self, suggestion_id: int) -> dict | None:
        connection = pymysql.connect(**self._root_kwargs(self.schema.database))
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT * FROM {_ident(self.schema.table('suggestion'))} "
                    f"WHERE {_ident(self.schema.column('suggestion', 'id'))} = %s",
                    (suggestion_id,),
                )
                return self._to_logical("suggestion", cursor.fetchone())
        finally:
            connection.close()

    def list(self, status: str | None, limit: int, offset: int = 0) -> list[dict]:
        connection = pymysql.connect(**self._root_kwargs(self.schema.database))
        try:
            with connection.cursor() as cursor:
                sql = f"SELECT * FROM {_ident(self.schema.table('suggestion'))}"
                params: list[Any] = []
                if status:
                    sql += (
                        f" WHERE {_ident(self.schema.column('suggestion', 'status'))} = %s"
                    )
                    params.append(status)
                sql += (
                    f" ORDER BY {_ident(self.schema.column('suggestion', 'id'))} DESC "
                    "LIMIT %s OFFSET %s"
                )
                params.append(int(limit))
                params.append(max(0, int(offset)))
                cursor.execute(sql, params)
                return [
                    self._to_logical("suggestion", row) or {}
                    for row in cursor.fetchall()
                ]
        finally:
            connection.close()

    def list_deduped(
        self,
        status: str | None,
        suggestion_type: str | None,
        limit: int,
    ) -> list[dict]:
        """按业务身份全局去重：同一 identity_hash 只返回 id 最大（最新）的一条。

        与状态无关——已驳回/已执行的旧快照不再重复展示，但数据库记录与审计日志
        全部保留。SQL 层面完成去重，避免 API 分页取不到最新记录。
        """
        table = _ident(self.schema.table("suggestion"))
        id_col = _ident(self.schema.column("suggestion", "id"))
        hash_col = _ident(self.schema.column("suggestion", "identity_hash"))
        type_col = _ident(self.schema.column("suggestion", "suggestion_type"))
        status_col = _ident(self.schema.column("suggestion", "status"))
        # 每个身份取最大 id；hash 为空的历史行用自身 id 作为独立身份（不互相合并）。
        sql = (
            f"SELECT * FROM {table} WHERE {id_col} IN ("
            f"  SELECT MAX({id_col}) FROM {table} WHERE 1=1"
        )
        params: list[Any] = []
        if status:
            sql += f" AND {status_col}=%s"
            params.append(status)
        if suggestion_type:
            sql += f" AND {type_col}=%s"
            params.append(suggestion_type)
        sql += (
            f"  GROUP BY CASE WHEN {hash_col} IS NULL OR {hash_col}='' "
            f"THEN CONCAT('id:', {id_col}) ELSE {hash_col} END"
            f") ORDER BY {id_col} DESC LIMIT %s"
        )
        params.append(int(limit))
        connection = pymysql.connect(**self._root_kwargs(self.schema.database))
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                return [
                    self._to_logical("suggestion", row) or {}
                    for row in cursor.fetchall()
                ]
        finally:
            connection.close()

    def create(
        self,
        suggestion_type: str,
        adapter: str,
        agent_mode: str,
        execution_mode: str,
        input_params: Mapping[str, Any],
        content: Mapping[str, Any],
    ) -> dict:
        connection = pymysql.connect(**self._root_kwargs(self.schema.database))
        try:
            with connection.cursor() as cursor:
                now = datetime.now()
                digest = _identity_hash(suggestion_type, content)
                table = _ident(self.schema.table("suggestion"))
                id_col = _ident(self.schema.column("suggestion", "id"))
                status_col = _ident(self.schema.column("suggestion", "status"))
                hash_col = _ident(self.schema.column("suggestion", "identity_hash"))
                content_col = _ident(self.schema.column("suggestion", "content"))
                params_col = _ident(self.schema.column("suggestion", "input_params"))
                created_col = _ident(self.schema.column("suggestion", "created_at"))
                updated_col = _ident(self.schema.column("suggestion", "updated_at"))
                # 幂等：同一业务对象的待处理建议已存在时刷新它，不新增。
                # 只合并 pending —— 已审批/执行/驳回的是历史决策，必须保留。
                cursor.execute(
                    f"SELECT {id_col} AS id FROM {table} "
                    f"WHERE {hash_col}=%s AND {status_col}='pending' "
                    f"ORDER BY {id_col} DESC LIMIT 1",
                    (digest,),
                )
                existing = cursor.fetchone()
                if existing:
                    suggestion_id = int(existing["id"])
                    cursor.execute(
                        f"UPDATE {table} SET {content_col}=%s, {params_col}=%s, "
                        f"{created_col}=%s, {updated_col}=%s WHERE {id_col}=%s",
                        (
                            _dump(dict(content)),
                            _dump(dict(input_params)),
                            now,
                            now,
                            suggestion_id,
                        ),
                    )
                    self._log(
                        cursor,
                        suggestion_id,
                        "refresh",
                        "ai",
                        {
                            "suggestion_type": suggestion_type,
                            "identity_hash": digest,
                            "status": "pending",
                        },
                    )
                else:
                    cursor.execute(
                        f"INSERT INTO {table} ("
                        f"{self._columns('suggestion', 'suggestion_type', 'adapter', 'agent_mode', 'input_params', 'content', 'status', 'created_at', 'execution_mode', 'updated_at', 'identity_hash')}"
                        ") VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (
                            suggestion_type,
                            adapter,
                            agent_mode,
                            _dump(dict(input_params)),
                            _dump(dict(content)),
                            "pending",
                            now,
                            execution_mode,
                            now,
                            digest,
                        ),
                    )
                    suggestion_id = int(cursor.lastrowid)
                    self._log(
                        cursor,
                        suggestion_id,
                        "create",
                        "ai",
                        {
                            "suggestion_type": suggestion_type,
                            "status": "pending",
                            "execution_mode": execution_mode,
                            "identity_hash": digest,
                        },
                    )
            connection.commit()
            return self.get(suggestion_id) or {}
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _approve_or_reject(
        self,
        suggestion_id: int,
        action: str,
        actor: str,
        detail_field: str,
        detail_value: str,
        approver_verified: str | None = None,
        session_fingerprint: dict | None = None,
        duplicate_dispatch_risk: bool = False,
        risk_acknowledgement: str | None = None,
    ) -> dict:
        next_status = transition("pending", action)
        connection = pymysql.connect(
            **{**self._root_kwargs(self.schema.database), "autocommit": False}
        )
        try:
            with connection.cursor() as cursor:
                table = _ident(self.schema.table("suggestion"))
                cursor.execute(
                    f"SELECT * FROM {table} "
                    f"WHERE {_ident(self.schema.column('suggestion', 'id'))} = %s FOR UPDATE",
                    (suggestion_id,),
                )
                row = cursor.fetchone()
                if row is None:
                    raise AuditNotFound(f"建议不存在: {suggestion_id}")
                current = self._to_logical("suggestion", row) or {}
                next_status = transition(str(current.get("status")), action)
                now = datetime.now()
                if action == "approve":
                    cursor.execute(
                        f"UPDATE {table} SET "
                        f"{_ident(self.schema.column('suggestion', 'status'))}=%s, "
                        f"{_ident(self.schema.column('suggestion', 'approved_by'))}=%s, "
                        f"{_ident(self.schema.column('suggestion', 'approved_at'))}=%s, "
                        f"{_ident(self.schema.column('suggestion', 'approval_note'))}=%s, "
                        f"{_ident(self.schema.column('suggestion', 'updated_at'))}=%s "
                        f"WHERE {_ident(self.schema.column('suggestion', 'id'))}=%s",
                        (next_status, actor, now, detail_value, now, suggestion_id),
                    )
                else:
                    cursor.execute(
                        f"UPDATE {table} SET "
                        f"{_ident(self.schema.column('suggestion', 'status'))}=%s, "
                        f"{_ident(self.schema.column('suggestion', 'approved_by'))}=%s, "
                        f"{_ident(self.schema.column('suggestion', 'approved_at'))}=%s, "
                        f"{_ident(self.schema.column('suggestion', 'reject_reason'))}=%s, "
                        f"{_ident(self.schema.column('suggestion', 'updated_at'))}=%s "
                        f"WHERE {_ident(self.schema.column('suggestion', 'id'))}=%s",
                        (next_status, actor, now, detail_value, now, suggestion_id),
                    )
                # P0-4：自述与认证身份分字段留痕；当前单账号口径 approver_verified 为空，
                # 仅作现场知情记录，明确标注不可信，不满足 GMP/FDA 21 CFR Part 11 等合规审计。
                import hashlib
                import json
                detail = {
                    "from": current.get("status"),
                    "to": next_status,
                    detail_field: detail_value,
                    "approver_claimed": actor,
                    "approver_verified": approver_verified,
                    "approval_identity_status": (
                        "verified" if approver_verified else "unverified_claimed_only"
                    ),
                }
                detail.update(AUDIT_FIELD_TRUST_ANNOTATIONS)
                if session_fingerprint:
                    # 3.2 弱审计增强：不验证身份，仅提供争议交叉比对锚点。
                    detail["session_fingerprint"] = session_fingerprint
                    detail["session_fingerprint_sha256"] = hashlib.sha256(
                        json.dumps(session_fingerprint, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                    ).hexdigest()
                if duplicate_dispatch_risk:
                    detail["duplicate_dispatch_risk"] = True
                    detail["risk_acknowledgement"] = risk_acknowledgement
                self._log(cursor, suggestion_id, action, actor, detail)
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return self.get(suggestion_id) or {}

    def approve(
        self, suggestion_id: int, approver: str, note: str,
        approver_verified: str | None = None,
        session_fingerprint: dict | None = None,
        duplicate_dispatch_risk: bool = False,
        risk_acknowledgement: str | None = None,
    ) -> dict:
        return self._approve_or_reject(
            suggestion_id, "approve", approver, "note", note, approver_verified,
            session_fingerprint, duplicate_dispatch_risk, risk_acknowledgement,
        )

    def reject(
        self, suggestion_id: int, approver: str, reason: str,
        approver_verified: str | None = None,
        session_fingerprint: dict | None = None,
    ) -> dict:
        return self._approve_or_reject(
            suggestion_id, "reject", approver, "reason", reason, approver_verified,
            session_fingerprint,
        )

    def _transition_status(
        self, suggestion_id: int, action: str, actor: str, note: str = ""
    ) -> dict:
        """cancel/retry/claim 只推进审计状态并留痕，不触碰业务快照。

        P1-6 多实例并发控制：在 autocommit=False 事务内先 SELECT ... FOR UPDATE
        拿行锁，再按 prev_status 条件 UPDATE 并核对受影响行数；两个实例同时 claim
        同一条 approved 建议时，只有一个能拿到锁并推进 approved→executing，
        另一个在锁释放后读到 executing 并由 transition 拒绝，杜绝竞态双写。
        """
        connection = pymysql.connect(
            **{**self._root_kwargs(self.schema.database), "autocommit": False}
        )
        try:
            with connection.cursor() as cursor:
                table = _ident(self.schema.table("suggestion"))
                cursor.execute(
                    f"SELECT * FROM {table} "
                    f"WHERE {_ident(self.schema.column('suggestion', 'id'))} = %s FOR UPDATE",
                    (suggestion_id,),
                )
                row = cursor.fetchone()
                if row is None:
                    raise AuditNotFound(f"建议不存在: {suggestion_id}")
                current = self._to_logical("suggestion", row) or {}
                previous = str(current.get("status") or "")
                next_status = transition(previous, action)
                now = datetime.now()
                cursor.execute(
                    f"UPDATE {table} SET "
                    f"{_ident(self.schema.column('suggestion', 'status'))}=%s, "
                    f"{_ident(self.schema.column('suggestion', 'updated_at'))}=%s "
                    f"WHERE {_ident(self.schema.column('suggestion', 'id'))}=%s "
                    f"AND {_ident(self.schema.column('suggestion', 'status'))}=%s",
                    (next_status, now, suggestion_id, previous),
                )
                if cursor.rowcount != 1:
                    raise AuditConflict(
                        f"状态并发变更冲突：{suggestion_id} 预期 {previous}，受影响行数 {cursor.rowcount}"
                    )
                self._log(
                    cursor,
                    suggestion_id,
                    action,
                    actor,
                    {
                        "from": previous,
                        "to": next_status,
                        "note": note or f"{action} 操作",
                        "business_write": False,
                    },
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return self.get(suggestion_id) or {}

    def cancel(self, suggestion_id: int, actor: str, note: str = "") -> dict:
        """撤销审批：approved/pending → cancelled，未执行，不做快照回滚。"""
        return self._transition_status(suggestion_id, "cancel", actor, note)

    def claim_execution(self, suggestion_id: int) -> dict:
        """approved → executing 原子占位；占位后 cancel 被拒绝，避免执行中被撤销。"""
        return self._transition_status(
            suggestion_id, "claim", "system:executor", "开始执行，锁定状态"
        )

    def retry(self, suggestion_id: int, actor: str, note: str = "") -> dict:
        """P3-12：失败后回到 pending，必须重新人工审批；重试次数上限+指数退避，超限转人工。"""
        policy = load_retry_policy()
        max_retries = int(policy["max_retries"])
        base = float(policy["backoff_base_seconds"])
        ceiling = float(policy["backoff_max_seconds"])
        connection = pymysql.connect(
            **{**self._root_kwargs(self.schema.database), "autocommit": False}
        )
        try:
            with connection.cursor() as cursor:
                table = _ident(self.schema.table("suggestion"))
                cursor.execute(
                    f"SELECT * FROM {table} "
                    f"WHERE {_ident(self.schema.column('suggestion', 'id'))} = %s FOR UPDATE",
                    (suggestion_id,),
                )
                row = cursor.fetchone()
                if row is None:
                    raise AuditNotFound(f"建议不存在: {suggestion_id}")
                current = self._to_logical("suggestion", row) or {}
                previous = str(current.get("status") or "")
                next_status = transition(previous, "retry")
                cursor.execute(
                    f"SELECT {_ident(self.schema.column('approval_log', 'action'))} AS action, "
                    f"{_ident(self.schema.column('approval_log', 'created_at'))} AS created_at "
                    f"FROM {_ident(self.schema.table('approval_log'))} "
                    f"WHERE {_ident(self.schema.column('approval_log', 'suggestion_id'))} = %s "
                    f"AND {_ident(self.schema.column('approval_log', 'action'))} IN ('retry', 'execute') "
                    f"ORDER BY {_ident(self.schema.column('approval_log', 'id'))} ASC",
                    (suggestion_id,),
                )
                logs = cursor.fetchall() or []
                retry_count = sum(1 for item in logs if item.get("action") == "retry")
                failures = [
                    item.get("created_at") for item in logs
                    if item.get("action") == "execute" and item.get("created_at")
                ]
                if retry_count >= max_retries:
                    raise RetryExhausted(
                        f"执行失败重试已达上限 {max_retries} 次，禁止再次 retry；"
                        "请转人工核查业务结果与后端故障，勿重复下发任务"
                    )
                wait = min(base * (2 ** retry_count), ceiling) if base > 0 else 0.0
                if failures and wait > 0:
                    last = failures[-1]
                    if isinstance(last, datetime):
                        elapsed = (datetime.now() - last).total_seconds()
                        if elapsed < wait:
                            raise RetryExhausted(
                                f"退避期内禁止重试：本次需等待 {wait - elapsed:.0f} 秒"
                                f"（指数退避基数 {base:g}s，已重试 {retry_count} 次）"
                            )
                now = datetime.now()
                cursor.execute(
                    f"UPDATE {table} SET "
                    f"{_ident(self.schema.column('suggestion', 'status'))}=%s, "
                    f"{_ident(self.schema.column('suggestion', 'updated_at'))}=%s "
                    f"WHERE {_ident(self.schema.column('suggestion', 'id'))}=%s "
                    f"AND {_ident(self.schema.column('suggestion', 'status'))}=%s",
                    (next_status, now, suggestion_id, previous),
                )
                if cursor.rowcount != 1:
                    raise AuditConflict(f"重试状态并发变更冲突：{suggestion_id}")
                self._log(
                    cursor,
                    suggestion_id,
                    "retry",
                    actor,
                    {
                        "from": previous,
                        "to": next_status,
                        "note": note or "retry 操作",
                        "business_write": False,
                        "retry_count": retry_count + 1,
                        "max_retries": max_retries,
                        "backoff_seconds": wait,
                    },
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return self.get(suggestion_id) or {}

    def mark_execution(
        self, suggestion_id: int, status: str, result: Mapping[str, Any]
    ) -> dict:
        connection = pymysql.connect(
            **{**self._root_kwargs(self.schema.database), "autocommit": False}
        )
        try:
            with connection.cursor() as cursor:
                table = _ident(self.schema.table("suggestion"))
                cursor.execute(
                    f"SELECT * FROM {table} "
                    f"WHERE {_ident(self.schema.column('suggestion', 'id'))} = %s FOR UPDATE",
                    (suggestion_id,),
                )
                row = cursor.fetchone()
                if row is None:
                    raise AuditNotFound(f"建议不存在: {suggestion_id}")
                current = self._to_logical("suggestion", row) or {}
                if current.get("status") not in ("approved", "executing"):
                    raise AuditConflict(
                        f"状态冲突：仅 approved/executing 可执行，当前为 {current.get('status')!r}"
                    )
                now = datetime.now()
                cursor.execute(
                    f"UPDATE {table} SET "
                    f"{_ident(self.schema.column('suggestion', 'status'))}=%s, "
                    f"{_ident(self.schema.column('suggestion', 'execution_result'))}=%s, "
                    f"{_ident(self.schema.column('suggestion', 'executed_at'))}=%s, "
                    f"{_ident(self.schema.column('suggestion', 'updated_at'))}=%s "
                    f"WHERE {_ident(self.schema.column('suggestion', 'id'))}=%s",
                    (status, _dump(dict(result)), now, now, suggestion_id),
                )
                self._log(
                    cursor,
                    suggestion_id,
                    "execute",
                    "system:executor",
                    {"from": current.get("status"), "to": status, "result": dict(result)},
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return self.get(suggestion_id) or {}

    def approval_log(self, suggestion_id: int) -> list[dict]:
        connection = pymysql.connect(**self._root_kwargs(self.schema.database))
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT * FROM {_ident(self.schema.table('approval_log'))} "
                    f"WHERE {_ident(self.schema.column('approval_log', 'suggestion_id'))} = %s "
                    f"ORDER BY {_ident(self.schema.column('approval_log', 'id'))} ASC",
                    (suggestion_id,),
                )
                return [
                    self._to_logical("approval_log", row) or {}
                    for row in cursor.fetchall()
                ]
        finally:
            connection.close()

    
    def _execution_traces_from_log(self, cursor: Any, suggestion_id: int) -> list[dict]:
        cursor.execute(
            f"SELECT {self._columns('approval_log', 'detail')} "
            f"FROM {_ident(self.schema.table('approval_log'))} "
            f"WHERE {_ident(self.schema.column('approval_log', 'suggestion_id'))} = %s "
            f"AND {_ident(self.schema.column('approval_log', 'action'))} = %s "
            f"ORDER BY {_ident(self.schema.column('approval_log', 'id'))} ASC",
            (suggestion_id, EXECUTION_TRACE_ACTION),
        )
        traces: list[dict] = []
        for row in cursor.fetchall():
            detail = row.get(self.schema.column("approval_log", "detail"))
            if isinstance(detail, str):
                try:
                    detail = json.loads(detail)
                except (TypeError, ValueError):
                    continue
            if isinstance(detail, Mapping):
                traces.append(dict(detail))
        return traces

    @staticmethod
    def _append_execution_trace(existing: Any, trace: Mapping[str, Any]) -> dict:
        if isinstance(existing, Mapping):
            result = dict(existing)
        elif isinstance(existing, str):
            try:
                parsed = json.loads(existing)
            except (TypeError, ValueError):
                parsed = None
            result = dict(parsed) if isinstance(parsed, Mapping) else {}
        else:
            result = {}
        traces = result.get("execution_traces")
        if not isinstance(traces, list):
            traces = []
        traces.append(dict(trace))
        result["execution_traces"] = traces
        return result

    def execution_traces(self, suggestion_id: int) -> list[dict]:
        connection = pymysql.connect(**self._root_kwargs(self.schema.database))
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT {_ident(self.schema.column('suggestion', 'id'))} "
                    f"FROM {_ident(self.schema.table('suggestion'))} "
                    f"WHERE {_ident(self.schema.column('suggestion', 'id'))} = %s",
                    (suggestion_id,),
                )
                if cursor.fetchone() is None:
                    raise AuditNotFound(f"建议不存在: {suggestion_id}")
                return self._execution_traces_from_log(cursor, suggestion_id)
        finally:
            connection.close()

    def record_execution_trace(
        self,
        suggestion_id: int,
        actor: str,
        execution_type: str,
        external_id: str,
        external_no: str,
        detail: Mapping[str, Any],
    ) -> dict:
        external_id = str(external_id)
        connection = pymysql.connect(
            **{**self._root_kwargs(self.schema.database), "autocommit": False}
        )
        try:
            with connection.cursor() as cursor:
                table = _ident(self.schema.table("suggestion"))
                cursor.execute(
                    f"SELECT * FROM {table} "
                    f"WHERE {_ident(self.schema.column('suggestion', 'id'))} = %s FOR UPDATE",
                    (suggestion_id,),
                )
                row = cursor.fetchone()
                if row is None:
                    raise AuditNotFound(f"建议不存在: {suggestion_id}")
                current = self._to_logical("suggestion", row) or {}
                status = str(current.get("status"))
                if status not in EXECUTION_TRACE_STATUSES:
                    raise AuditConflict(
                        f"状态冲突：仅 approved/executed 可登记执行留痕，当前为 {status!r}"
                    )
                
                for existing in self._execution_traces_from_log(cursor, suggestion_id):
                    if (
                        existing.get("execution_type") == execution_type
                        and str(existing.get("external_id")) == external_id
                    ):
                        connection.rollback()
                        return {
                            "recorded": False,
                            "message": "该执行结果已留痕，跳过重复登记",
                            "trace": existing,
                            "suggestion": current,
                        }
                now = datetime.now()
                trace = {
                    "execution_type": execution_type,
                    "external_id": external_id,
                    "external_no": external_no,
                    "actor": actor,
                    "detail": dict(detail),
                    "recorded_at": now.isoformat(timespec="seconds"),
                }
                log_id = self._log(
                    cursor, suggestion_id, EXECUTION_TRACE_ACTION, actor, trace
                )
                trace["log_id"] = log_id
                result = self._append_execution_trace(
                    current.get("execution_result"), trace
                )
                cursor.execute(
                    f"UPDATE {table} SET "
                    f"{_ident(self.schema.column('suggestion', 'execution_result'))}=%s, "
                    f"{_ident(self.schema.column('suggestion', 'updated_at'))}=%s "
                    f"WHERE {_ident(self.schema.column('suggestion', 'id'))}=%s",
                    (_dump(result), now, suggestion_id),
                )
            connection.commit()
            final = self.get(suggestion_id) or {}
            return {
                "recorded": True,
                "message": "真实执行结果已留痕",
                "trace": trace,
                "suggestion": final,
            }
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def record_operation_log(
        self,
        actor: str,
        execution_type: str,
        external_id: str,
        external_no: str,
        detail: Mapping[str, Any],
    ) -> dict:
        trace = {
            "execution_type": execution_type,
            "external_id": str(external_id),
            "external_no": external_no,
            "actor": actor,
            "detail": dict(detail),
            "recorded_at": datetime.now().isoformat(timespec="seconds"),
        }
        connection = pymysql.connect(
            **{**self._root_kwargs(self.schema.database), "autocommit": False}
        )
        try:
            with connection.cursor() as cursor:
                log_id = self._log(cursor, 0, EXECUTION_TRACE_ACTION, actor, trace)
            connection.commit()
            trace["log_id"] = log_id
            return {"recorded": True, "message": "AI 操作已留痕", "trace": trace}
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def all_execution_traces(self, limit: int = 200) -> list[dict]:
        connection = pymysql.connect(**self._root_kwargs(self.schema.database))
        try:
            with connection.cursor() as cursor:
                log_table = _ident(self.schema.table("approval_log"))
                sug_table = _ident(self.schema.table("suggestion"))
                lc = self.schema.column
                cursor.execute(
                    f"SELECT "
                    f"l.{_ident(lc('approval_log', 'id'))} AS log_id, "
                    f"l.{_ident(lc('approval_log', 'suggestion_id'))} AS sid, "
                    f"l.{_ident(lc('approval_log', 'actor'))} AS actor, "
                    f"l.{_ident(lc('approval_log', 'detail'))} AS detail_json, "
                    f"l.{_ident(lc('approval_log', 'created_at'))} AS created_at, "
                    f"s.{_ident(lc('suggestion', 'suggestion_type'))} AS suggestion_type "
                    f"FROM {log_table} l "
                    f"LEFT JOIN {sug_table} s "
                    f"ON s.{_ident(self.schema.column('suggestion', 'id'))} = "
                    f"l.{_ident(self.schema.column('approval_log', 'suggestion_id'))} "
                    f"WHERE l.{_ident(self.schema.column('approval_log', 'action'))} = %s "
                    f"ORDER BY l.id DESC LIMIT %s",
                    (EXECUTION_TRACE_ACTION, limit),
                )
                items: list[dict] = []
                for row in cursor.fetchall():
                    detail = row.get("detail_json")
                    if isinstance(detail, str):
                        try:
                            detail = json.loads(detail)
                        except (TypeError, ValueError):
                            continue
                    if not isinstance(detail, Mapping):
                        continue
                    items.append({
                        "log_id": row.get("log_id"),
                        "suggestion_id": row.get("sid"),
                        "suggestion_type": row.get("suggestion_type"),
                        "actor": row.get("actor"),
                        "created_at": row.get("created_at"),
                        **dict(detail),
                    })
                return items
        finally:
            connection.close()

    
    def _business_kwargs(self, execution_config: ExecutionConfig) -> dict[str, Any]:
        env_map = (execution_config.raw.get("sql") or {}).get("connection_env") or {}
        kwargs: dict[str, Any] = {
            "charset": "utf8mb4",
            "autocommit": True,
            "cursorclass": DictCursor,
        }
        for key, env_name in env_map.items():
            value = os.environ.get(str(env_name))
            if value is None or value == "":
                raise ValueError(f"业务库连接缺少环境变量 {env_name}")
            kwargs[str(key)] = int(value) if str(key) == "port" else value
        return kwargs

    def fetch_business_rows(
        self,
        execution_config: ExecutionConfig,
        table: str,
        columns: list[str],
        where: Mapping[str, Any],
        primary_key: str,
    ) -> list[dict[str, Any]]:
        if not columns or primary_key not in columns:
            raise ValueError("快照白名单缺少列或主键")
        for name in [table, *columns, *where.keys(), primary_key]:
            _ident(str(name))
        selection = ", ".join(_ident(str(column)) for column in columns)
        sql = f"SELECT {selection} FROM {_ident(str(table))}"
        params: list[Any] = []
        if where:
            sql += " WHERE " + " AND ".join(
                f"{_ident(str(column))} = %s" for column in where
            )
            params = list(where.values())
        connection = pymysql.connect(**self._business_kwargs(execution_config))
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                rows = [dict(row) for row in cursor.fetchall()]
        finally:
            connection.close()
        # 快照只记录执行前真实存在的行；不再为缺失主键合成 existed=False 行，
        # 否则回滚会把"执行前根本不存在"的行当成"本次执行新建"而误删。
        return [
            {"key": row.get(primary_key), "existed": True, "data": row}
            for row in rows
        ]

    def save_snapshot(
        self, suggestion_id: int, table_name: str, payload: Mapping[str, Any]
    ) -> None:
        connection = pymysql.connect(**self._root_kwargs(self.schema.database))
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"INSERT INTO {_ident(self.schema.table('snapshot'))} ("
                    f"{self._columns('snapshot', 'suggestion_id', 'table_name', 'rows_json', 'created_at')}"
                    ") VALUES (%s, %s, %s, %s)",
                    (suggestion_id, str(table_name), _dump(dict(payload)), datetime.now()),
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def list_snapshots(self, suggestion_id: int) -> list[dict]:
        connection = pymysql.connect(**self._root_kwargs(self.schema.database))
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT * FROM {_ident(self.schema.table('snapshot'))} "
                    f"WHERE {_ident(self.schema.column('snapshot', 'suggestion_id'))} = %s "
                    f"ORDER BY {_ident(self.schema.column('snapshot', 'id'))} ASC",
                    (suggestion_id,),
                )
                return [
                    self._to_logical("snapshot", row) or {}
                    for row in cursor.fetchall()
                ]
        finally:
            connection.close()

    def _deliver_rollback(
        self,
        cursor: Any,
        suggestion_id: int,
        actor: str,
        note: str,
        from_status: str | None,
        applied: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """在审计库事务内落地回滚终态；已落地时按 approval_log 幂等跳过，不重复写日志。"""
        table = _ident(self.schema.table("suggestion"))
        cursor.execute(
            f"SELECT * FROM {table} "
            f"WHERE {_ident(self.schema.column('suggestion', 'id'))} = %s FOR UPDATE",
            (suggestion_id,),
        )
        row = cursor.fetchone()
        if row is None:
            raise AuditNotFound(f"建议不存在: {suggestion_id}")
        current = self._to_logical("suggestion", row) or {}
        status = str(current.get("status") or "")
        log_table = _ident(self.schema.table("approval_log"))
        cursor.execute(
            f"SELECT {_ident(self.schema.column('approval_log', 'id'))} "
            f"FROM {log_table} WHERE "
            f"{_ident(self.schema.column('approval_log', 'suggestion_id'))} = %s AND "
            f"{_ident(self.schema.column('approval_log', 'action'))} = %s LIMIT 1",
            (suggestion_id, "rollback"),
        )
        already_logged = cursor.fetchone() is not None
        if status == ROLLED_BACK or already_logged:
            return {"delivered": True, "idempotent_replay": True}
        transition(status, "rollback")
        cursor.execute(
            f"UPDATE {table} SET "
            f"{_ident(self.schema.column('suggestion', 'status'))}=%s, "
            f"{_ident(self.schema.column('suggestion', 'updated_at'))}=%s "
            f"WHERE {_ident(self.schema.column('suggestion', 'id'))}=%s",
            (ROLLED_BACK, datetime.now(), suggestion_id),
        )
        self._log(
            cursor,
            suggestion_id,
            "rollback",
            actor,
            {
                "from": from_status or status,
                "to": ROLLED_BACK,
                "note": note,
                "applied": applied,
                "outbox_at_least_once": True,
            },
        )
        return {"delivered": True, "idempotent_replay": False}

    def _mark_outbox(self, execution_config: ExecutionConfig, outbox_id: int, *, delivered: bool, error: str | None = None) -> None:
        business = pymysql.connect(**self._business_kwargs(execution_config))
        try:
            with business.cursor() as business_cursor:
                mark_outbox_attempt(
                    business_cursor, execution_config, outbox_id, delivered=delivered, error=error
                )
            business.commit()
        except Exception:
            business.rollback()
            raise
        finally:
            business.close()

    def drain_rollback_outbox(
        self, execution_config: ExecutionConfig, limit: int | None = None
    ) -> dict[str, Any]:
        """中继：至少一次投递业务库 pending outbox 到审计库，投递失败保持 pending 并显式披露。"""
        business = pymysql.connect(**self._business_kwargs(execution_config))
        try:
            with business.cursor() as business_cursor:
                pending = list_pending_outbox(business_cursor, execution_config, limit)
        finally:
            business.close()

        delivered: list[int] = []
        failed: list[dict[str, Any]] = []
        for row in pending:
            try:
                event = load_outbox_payload(row)
            except Exception as exc:  # noqa: BLE001
                failed.append({"outbox_id": row.get("id"), "error": f"INVALID_OUTBOX_PAYLOAD: {exc}"})
                continue
            connection = pymysql.connect(
                **{**self._root_kwargs(self.schema.database), "autocommit": False}
            )
            try:
                with connection.cursor() as cursor:
                    self._deliver_rollback(
                        cursor,
                        event["suggestion_id"],
                        event["actor"],
                        event["note"],
                        event["from_status"],
                        event["applied"],
                    )
                connection.commit()
            except Exception as exc:  # noqa: BLE001
                connection.rollback()
                failed.append({
                    "outbox_id": event["outbox_id"],
                    "suggestion_id": event["suggestion_id"],
                    "error": f"{type(exc).__name__}: {exc}",
                })
                continue
            finally:
                connection.close()
            try:
                self._mark_outbox(execution_config, int(event["outbox_id"]), delivered=True)
            except Exception as exc:  # noqa: BLE001
                failed.append({
                    "outbox_id": event["outbox_id"],
                    "error": f"OUTBOX_MARK_DELIVERED_FAILED: {exc}",
                })
            else:
                delivered.append(int(event["outbox_id"]))
        return {
            "scanned": len(pending),
            "delivered": delivered,
            "failed": failed,
            "ok": not failed,
            "semantics": "at_least_once_delivery_with_audit_idempotency",
        }

    def rollback(
        self,
        suggestion_id: int,
        actor: str,
        execution_config: ExecutionConfig,
        note: str = "",
    ) -> dict:
        """路径 A：业务库本地事务原子占位+回写，审计库经 outbox 至少一次投递。"""
        connection = pymysql.connect(
            **{**self._root_kwargs(self.schema.database), "autocommit": False}
        )
        outbox_id: int | None = None
        delivery: dict[str, Any] = {"status": "delivered"}
        try:
            with connection.cursor() as cursor:
                table = _ident(self.schema.table("suggestion"))
                cursor.execute(
                    f"SELECT * FROM {table} "
                    f"WHERE {_ident(self.schema.column('suggestion', 'id'))} = %s FOR UPDATE",
                    (suggestion_id,),
                )
                row = cursor.fetchone()
                if row is None:
                    raise AuditNotFound(f"建议不存在: {suggestion_id}")
                current = self._to_logical("suggestion", row) or {}
                if current.get("status") not in ("executed", "failed"):
                    raise AuditConflict(
                        f"状态冲突：仅 executed/failed 可执行后回滚；"
                        f"审批后未执行请用 cancel 撤销审批，当前为 {current.get('status')!r}"
                    )
                log_table = _ident(self.schema.table("approval_log"))
                cursor.execute(
                    f"SELECT {_ident(self.schema.column('approval_log', 'id'))} "
                    f"FROM {log_table} WHERE "
                    f"{_ident(self.schema.column('approval_log', 'suggestion_id'))} = %s AND "
                    f"{_ident(self.schema.column('approval_log', 'action'))} = %s LIMIT 1",
                    (suggestion_id, "rollback"),
                )
                if cursor.fetchone():
                    raise AuditConflict(f"建议 {suggestion_id} 已回滚，禁止重复回滚")

                snapshots = self.list_snapshots(suggestion_id)
                if not snapshots:
                    raise AuditConflict(f"建议 {suggestion_id} 没有可执行快照")
                whitelist = (execution_config.raw.get("sql") or {}).get("whitelist") or {}
                by_table = {
                    str(spec.get("table")): spec
                    for spec in whitelist.values()
                    if isinstance(spec, dict) and spec.get("table")
                }
                applied: list[dict[str, Any]] = []
                business_kwargs = dict(self._business_kwargs(execution_config))
                business_kwargs["autocommit"] = False
                business = pymysql.connect(**business_kwargs)
                try:
                    with business.cursor() as business_cursor:
                        # 幂等占位必须与快照回写处于同一业务库本地事务：
                        # 两库间崩溃后重放回滚由 uk_suggestion_action 唯一键挡住，
                        # 不会覆盖期间发生的新业务变更。
                        payload = {
                            "suggestion_id": suggestion_id,
                            "actor": actor,
                            "note": note,
                            "from_status": current.get("status"),
                            "outbox_table": outbox_table_name(execution_config),
                            "applied": [],
                        }
                        try:
                            outbox_id = claim_rollback(
                                business_cursor,
                                execution_config,
                                suggestion_id,
                                payload,
                            )
                        except Exception as exc:
                            if is_duplicate_key(exc):
                                raise AuditConflict(
                                    f"建议 {suggestion_id} 已回滚，禁止重复回滚"
                                    "（业务库 outbox 幂等占位）"
                                ) from exc
                            raise
                        for snapshot in snapshots:
                            payload = snapshot.get("rows_json") or {}
                            if isinstance(payload, str):
                                payload = json.loads(payload)
                            if not isinstance(payload, Mapping):
                                raise AuditConflict("快照内容格式非法")
                            physical = str(
                                payload.get("table") or snapshot.get("table_name") or ""
                            )
                            spec = by_table.get(physical)
                            if not isinstance(spec, dict):
                                raise AuditConflict(f"快照表 {physical} 不在白名单")
                            columns = {str(item) for item in (spec.get("columns") or [])}
                            primary_key = str(
                                payload.get("primary_key") or spec.get("primary_key") or ""
                            )
                            if not primary_key or primary_key not in columns:
                                raise AuditConflict(f"快照表 {physical} 缺少主键口径")
                            for item in payload.get("rows") or []:
                                if not isinstance(item, Mapping):
                                    raise AuditConflict("快照行格式非法")
                                key = item.get("key")
                                if key is None:
                                    raise AuditConflict("快照行缺少主键值")
                                if item.get("existed"):
                                    data = item.get("data") or {}
                                    fields = [
                                        column
                                        for column in columns
                                        if column != primary_key and column in data
                                    ]
                                    if not fields:
                                        raise AuditConflict("快照行缺少可恢复字段")
                                    sql = (
                                        f"UPDATE {_ident(physical)} SET "
                                        + ", ".join(f"{_ident(column)} = %s" for column in fields)
                                        + f" WHERE {_ident(primary_key)} = %s"
                                    )
                                    business_cursor.execute(
                                        sql, [data[column] for column in fields] + [key]
                                    )
                                else:
                                    # 执行前不存在的行无法证明由本次执行创建，拒绝自动删除。
                                    raise AuditConflict(
                                        f"快照表 {physical} 主键 {key} 执行前不存在，"
                                        "无法确认由本次执行创建，拒绝回滚删除"
                                    )
                                applied.append({"table": physical, "key": key})
                        # 第 91 轮 D6：把实际回写清单补进 outbox payload；
                        # 与回写同事务提交，保证中继补投的审计日志不丢 applied 明细。
                        update_outbox_payload(
                            business_cursor,
                            execution_config,
                            outbox_id,
                            {**payload, "applied": applied},
                        )
                    business.commit()
                except Exception:
                    business.rollback()
                    raise
                finally:
                    business.close()

                # 请求内同步尝试投递 outbox；失败则保持 pending，由独立中继至少一次补投。
                try:
                    self._deliver_rollback(
                        cursor, suggestion_id, actor, note, current.get("status"), applied
                    )
                    connection.commit()
                except Exception as exc:  # noqa: BLE001
                    connection.rollback()
                    delivery = {
                        "status": "pending_relay",
                        "outbox_id": outbox_id,
                        "reason": f"{type(exc).__name__}: {exc}",
                    }
                    if outbox_id is not None:
                        try:
                            self._mark_outbox(
                                execution_config, outbox_id, delivered=False, error=delivery["reason"]
                            )
                        except Exception:  # noqa: BLE001
                            pass
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

        if delivery["status"] == "delivered" and outbox_id is not None:
            try:
                self._mark_outbox(execution_config, outbox_id, delivered=True)
            except Exception as exc:  # noqa: BLE001
                # 审计库已提交 rolled_back，outbox 仍 pending；中继重复投递由审计侧幂等兜住。
                delivery = {
                    "status": "pending_outbox_ack",
                    "outbox_id": outbox_id,
                    "reason": f"OUTBOX_MARK_DELIVERED_FAILED: {exc}",
                }
        result = self.get(suggestion_id) or {}
        if delivery["status"] != "delivered":
            result["rollback_delivery"] = {
                **delivery,
                "human_approval_required": True,
                "disclosure": (
                    "业务库已在同一本地事务原子回写并写入回滚幂等占位；"
                    "审计库终态由中继至少一次投递，补投完成前不得视为审计闭环"
                ),
            }
        return result
