"""归档脚本 dry-run 守护测试：只统计、不删除。"""
from __future__ import annotations

import os

import pymysql

from app.audit.config import load_audit_schema
from app.audit.store import AuditStore
from app.config import load_dotenv
from scripts.archive_audit import archive


def _root_connection(database: str) -> pymysql.connections.Connection:
    return pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user=os.environ["DB_ROOT_USER"],
        password=os.environ["DB_ROOT_PASSWORD"],
        database=database,
        charset="utf8mb4",
        autocommit=True,
    )


def test_dry_run_does_not_delete_data(tmp_path):
    load_dotenv()
    schema = load_audit_schema()
    store = AuditStore(schema)
    store.initialize()
    row = store.create(
        "archive_dry_run_test", "unit-test", "native", "audit_only", {}, {"ok": True}
    )
    suggestion_id = int(row["id"])
    try:
        connection = _root_connection(schema.database)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"UPDATE `{schema.table('suggestion')}` "
                    f"SET `{schema.column('suggestion', 'status')}`='executed', "
                    f"`{schema.column('suggestion', 'created_at')}`=DATE_SUB(NOW(), INTERVAL 100 DAY) "
                    f"WHERE `{schema.column('suggestion', 'id')}`=%s",
                    (suggestion_id,),
                )
        finally:
            connection.close()

        manifest_path = tmp_path / ".archive-manifest.json"
        result = archive(days=90, apply=False, manifest_path=manifest_path)

        assert result["applied"] is False
        assert result["planned_suggestions"] >= 1
        assert result["archived_suggestions"] == 0
        assert result["archived_approval_logs"] == 0
        assert store.get(suggestion_id) is not None
        assert store.approval_log(suggestion_id)
        assert manifest_path.exists()
    finally:
        connection = _root_connection(schema.database)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"DELETE FROM `{schema.table('approval_log')}` "
                    f"WHERE `{schema.column('approval_log', 'suggestion_id')}`=%s",
                    (suggestion_id,),
                )
                cursor.execute(
                    f"DELETE FROM `{schema.table('suggestion')}` "
                    f"WHERE `{schema.column('suggestion', 'id')}`=%s",
                    (suggestion_id,),
                )
        finally:
            connection.close()
