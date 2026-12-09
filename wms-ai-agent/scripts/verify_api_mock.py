"""C 项验证：假后端真链路（ApiExecutor + 真 httpx + 隔离测试库）。

用法：python scripts/verify_api_mock.py
自动起 5599 mock 后端，验证后清理数据并停止进程。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import pymysql

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.audit.config import ExecutionConfig, load_audit_schema  # noqa: E402
from app.audit.executor import ApiExecutor  # noqa: E402
from app.audit.store import AuditStore  # noqa: E402
from app.config import BASE_DIR, load_dotenv  # noqa: E402

load_dotenv()
TEST_DATABASE = "wms_ai_test"
PROBE_TABLE = "mock_write_probe"
MOCK_URL = "http://127.0.0.1:5599"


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


def wait_mock() -> None:
    for _ in range(80):
        try:
            response = httpx.get(f"{MOCK_URL}/health", timeout=1)
            if response.status_code == 200:
                return
        except Exception:
            pass
        time.sleep(0.2)
    raise RuntimeError("mock 后端 5599 在 16 秒内未就绪")


def probe_count(suggestion_id: int | None) -> int:
    connection = pymysql.connect(**_root_kwargs(TEST_DATABASE))
    try:
        with connection.cursor() as cursor:
            if suggestion_id is None:
                cursor.execute(f"SELECT COUNT(*) FROM `{PROBE_TABLE}`")
            else:
                cursor.execute(
                    f"SELECT COUNT(*) FROM `{PROBE_TABLE}` WHERE `suggestion_id` = %s",
                    (suggestion_id,),
                )
            return int(cursor.fetchone()[0])
    finally:
        connection.close()


def cleanup(suggestion_id: int | None, schema, store: AuditStore) -> None:
    if suggestion_id is not None:
        connection = pymysql.connect(**_root_kwargs(TEST_DATABASE))
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"DELETE FROM `{PROBE_TABLE}` WHERE `suggestion_id` = %s",
                    (suggestion_id,),
                )
        finally:
            connection.close()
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
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "scripts.mock_wms_backend:app",
            "--host",
            "127.0.0.1",
            "--port",
            "5599",
        ],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    schema = None
    store = None
    suggestion_id: int | None = None
    try:
        wait_mock()
        schema = load_audit_schema()
        store = AuditStore(schema)
        store.initialize()
        before = probe_count(None)
        row = store.create(
            "suggest_replenishment",
            "mock-test",
            "native",
            "api",
            {"sku_code": "AI-MOTOR-01"},
            {"ok": True, "rows": [{"suggested_qty": "7"}]},
        )
        suggestion_id = int(row["id"])
        approved = store.approve(suggestion_id, "mock-tester", "假后端链路验证")
        config = ExecutionConfig.from_yaml(BASE_DIR / "config" / "execution.test_api.yaml")
        outcome = ApiExecutor(config).execute(approved)
        store.mark_execution(suggestion_id, outcome.status, outcome.as_dict())

        connection = pymysql.connect(**_root_kwargs(TEST_DATABASE))
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT `suggestion_id`, `suggestion_type`, `approved_by`, `status` "
                    f"FROM `{PROBE_TABLE}` WHERE `suggestion_id` = %s",
                    (suggestion_id,),
                )
                probe_row = cursor.fetchone()
        finally:
            connection.close()
        after = probe_count(None)
        final = store.get(suggestion_id) or {}
        result = {
            "PASS": bool(
                outcome.status == "executed"
                and probe_row is not None
                and after == before + 1
                and final.get("status") == "executed"
            ),
            "suggestion_id": suggestion_id,
            "execution": outcome.as_dict(),
            "probe_before": before,
            "probe_after": after,
            "probe_row": probe_row,
            "final_status": final.get("status"),
        }
        print(json.dumps(result, ensure_ascii=False, default=str, indent=2))
        if not result["PASS"]:
            raise SystemExit(1)
    finally:
        if store is not None and schema is not None:
            cleanup(suggestion_id, schema, store)
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()


if __name__ == "__main__":
    main()
