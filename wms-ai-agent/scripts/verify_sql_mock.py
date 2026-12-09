"""D 项验证：sql 模式只写隔离测试表 wms_ai_test.mock_write_probe。

用法：python scripts/verify_sql_mock.py
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import pymysql

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.audit.config import ExecutionConfig, load_audit_schema  # noqa: E402
from app.audit.executor import SqlExecutor  # noqa: E402
from app.audit.store import AuditStore  # noqa: E402
from app.config import BASE_DIR, load_dotenv  # noqa: E402
from scripts.mock_wms_backend import PROBE_TABLE, TEST_DATABASE, init_db  # noqa: E402

load_dotenv()
PROBE_KEY = 990001


def _root_kwargs(database: str | None) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "host": os.environ["DB_HOST"],
        "port": int(os.environ["DB_PORT"]),
        "user": os.environ["DB_ROOT_USER"],
        "password": os.environ["DB_ROOT_PASSWORD"],
        "charset": "utf8mb4",
        "autocommit": True,
    }
    if database:
        kwargs["database"] = database
    return kwargs


def cleanup(suggestion_id: int | None, schema, store: AuditStore) -> None:
    connection = pymysql.connect(**_root_kwargs(TEST_DATABASE))
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                f"DELETE FROM `{PROBE_TABLE}` WHERE `suggestion_id` = %s", (PROBE_KEY,)
            )
    finally:
        connection.close()
    if suggestion_id is not None:
        connection = pymysql.connect(**_root_kwargs(schema.database))
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"DELETE FROM `{schema.table('approval_log')}` "
                    f"WHERE `{schema.column('approval_log', 'suggestion_id')}` = %s",
                    (suggestion_id,),
                )
                cursor.execute(
                    f"DELETE FROM `{schema.table('suggestion')}` "
                    f"WHERE `{schema.column('suggestion', 'id')}` = %s",
                    (suggestion_id,),
                )
        finally:
            connection.close()


def main() -> None:
    init_db()
    schema = load_audit_schema()
    store = AuditStore(schema)
    store.initialize()
    suggestion_id: int | None = None
    original_db_name = os.environ.get("DB_NAME", "")
    try:
        connection = pymysql.connect(**_root_kwargs(TEST_DATABASE))
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"DELETE FROM `{PROBE_TABLE}` WHERE `suggestion_id` = %s", (PROBE_KEY,)
                )
                cursor.execute(
                    f"""INSERT INTO `{PROBE_TABLE}`
                        (`suggestion_id`, `suggestion_type`, `content_json`, `approved_by`, `status`, `remark`, `created_at`)
                        VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                    (
                        PROBE_KEY,
                        "sql_probe",
                        "{}",
                        "seed",
                        "PROBE",
                        "before",
                        datetime.now(),
                    ),
                )
        finally:
            connection.close()

        row = store.create(
            "sql_probe",
            "sql-test",
            "native",
            "sql",
            {"probe_key": PROBE_KEY},
            {
                "suggestion_id": PROBE_KEY,
                "status": "UPDATED",
                "remark": "sql-mode-verified",
            },
        )
        suggestion_id = int(row["id"])
        approved = store.approve(suggestion_id, "sql-tester", "隔离写库验证")

        # 测试配置通过 DB_NAME 指向隔离库；主配置 DB_NAME 保持 admin_wms_biz。
        os.environ["DB_NAME"] = TEST_DATABASE
        config = ExecutionConfig.from_yaml(BASE_DIR / "config" / "execution.test_sql.yaml")
        outcome = SqlExecutor(config).execute(approved)
        os.environ["DB_NAME"] = original_db_name
        store.mark_execution(suggestion_id, outcome.status, outcome.as_dict())

        connection = pymysql.connect(**_root_kwargs(TEST_DATABASE))
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT `suggestion_id`, `status`, `remark` FROM `{PROBE_TABLE}` "
                    f"WHERE `suggestion_id` = %s",
                    (PROBE_KEY,),
                )
                probe_row = cursor.fetchone()
        finally:
            connection.close()
        final = store.get(suggestion_id) or {}
        result = {
            "PASS": bool(
                outcome.status == "executed"
                and probe_row is not None
                and probe_row[1] == "UPDATED"
                and probe_row[2] == "sql-mode-verified"
                and final.get("status") == "executed"
            ),
            "suggestion_id": suggestion_id,
            "execution": outcome.as_dict(),
            "probe_row_after": probe_row,
            "final_status": final.get("status"),
        }
        print(json.dumps(result, ensure_ascii=False, default=str, indent=2))
        if not result["PASS"]:
            raise SystemExit(1)
    finally:
        os.environ["DB_NAME"] = original_db_name
        cleanup(suggestion_id, schema, store)


if __name__ == "__main__":
    main()
