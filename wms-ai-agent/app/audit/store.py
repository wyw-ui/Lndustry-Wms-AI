""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from typing import Any, Mapping

import pymysql
from pymysql.cursors import DictCursor

from .config import AuditSchema, ExecutionConfig
from .identity import identity_hash as _identity_hash
from .state import AuditConflict, AuditNotFound, transition

_JSON_FIELDS = {"input_params", "content", "execution_result", "rows_json"}


EXECUTION_TRACE_ACTION = "execution_trace"
EXECUTION_TRACE_STATUSES = frozenset({"approved", "executed"})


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
                for logical in ("suggestion", "approval_log", "snapshot"):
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
                self._log(
                    cursor,
                    suggestion_id,
                    action,
                    actor,
                    {"from": current.get("status"), "to": next_status, detail_field: detail_value},
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return self.get(suggestion_id) or {}

    def approve(self, suggestion_id: int, approver: str, note: str) -> dict:
        return self._approve_or_reject(suggestion_id, "approve", approver, "note", note)

    def reject(self, suggestion_id: int, approver: str, reason: str) -> dict:
        return self._approve_or_reject(suggestion_id, "reject", approver, "reason", reason)

    def _transition_status(
        self, suggestion_id: int, action: str, actor: str, note: str = ""
    ) -> dict:
        """cancel/retry 只推进审计状态并留痕，不触碰业务快照。"""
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
                    f"WHERE {_ident(self.schema.column('suggestion', 'id'))}=%s",
                    (next_status, now, suggestion_id),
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

    def retry(self, suggestion_id: int, actor: str, note: str = "") -> dict:
        """失败后回到 pending，必须重新人工审批才能再次执行。"""
        return self._transition_status(suggestion_id, "retry", actor, note)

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
                if current.get("status") != "approved":
                    raise AuditConflict(
                        f"状态冲突：仅 approved 可执行，当前为 {current.get('status')!r}"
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
                    {"from": "approved", "to": status, "result": dict(result)},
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
        ""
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
        ""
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
        ""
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
        ""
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
        ""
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
        ""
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
        ""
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
        result = [
            {"key": row.get(primary_key), "existed": True, "data": row}
            for row in rows
        ]
        wanted = where.get(primary_key)
        if wanted is not None and not any(
            str(item["key"]) == str(wanted) for item in result
        ):
            result.append({"key": wanted, "existed": False})
        return result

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

    def rollback(
        self,
        suggestion_id: int,
        actor: str,
        execution_config: ExecutionConfig,
        note: str = "",
    ) -> dict:
        ""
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
                business = pymysql.connect(**self._business_kwargs(execution_config))
                try:
                    with business.cursor() as business_cursor:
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
                                    business_cursor.execute(
                                        f"DELETE FROM {_ident(physical)} "
                                        f"WHERE {_ident(primary_key)} = %s",
                                        (key,),
                                    )
                                applied.append({"table": physical, "key": key})
                    business.commit()
                except Exception:
                    business.rollback()
                    raise
                finally:
                    business.close()

                now = datetime.now()
                cursor.execute(
                    f"UPDATE {table} SET "
                    f"{_ident(self.schema.column('suggestion', 'status'))}=%s, "
                    f"{_ident(self.schema.column('suggestion', 'updated_at'))}=%s "
                    f"WHERE {_ident(self.schema.column('suggestion', 'id'))}=%s",
                    ("rolled_back", now, suggestion_id),
                )
                self._log(
                    cursor,
                    suggestion_id,
                    "rollback",
                    actor,
                    {
                        "from": current.get("status"),
                        "to": "rolled_back",
                        "note": note,
                        "applied": applied,
                    },
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()
        return self.get(suggestion_id) or {}
