"""审计建议归档：把已终态且过期的建议及审批日志转存到历史表后删除原行。

选择“历史表”而不是 JSON 文件：保留关系结构与索引，便于后续审计查询；
归档动作默认 dry-run，必须显式 --apply 才写库。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pymysql

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.audit.config import load_audit_schema  # noqa: E402
from app.config import BASE_DIR, load_dotenv  # noqa: E402

ARCHIVE_STATUSES = ("executed", "rejected", "failed")


def _ident(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        raise ValueError(f"非法标识符: {name}")
    return f"`{name}`"


def _connect(database: str) -> pymysql.connections.Connection:
    return pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user=os.environ["DB_ROOT_USER"],
        password=os.environ["DB_ROOT_PASSWORD"],
        database=database,
        charset="utf8mb4",
        autocommit=False,
    )


def _ensure_archive_tables(cursor: Any, schema: Any) -> None:
    for logical in ("suggestion", "approval_log"):
        source = _ident(schema.table(logical))
        target = _ident(schema.table(f"{logical}_archive"))
        cursor.execute(f"CREATE TABLE IF NOT EXISTS {target} LIKE {source}")
        cursor.execute(
            """SELECT COUNT(*) FROM information_schema.COLUMNS
               WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND COLUMN_NAME=%s""",
            (schema.database, schema.table(f"{logical}_archive"), "archived_at"),
        )
        if not cursor.fetchone()[0]:
            cursor.execute(
                f"ALTER TABLE {target} ADD COLUMN archived_at DATETIME(6) NULL"
            )


def archive(
    days: int = 90,
    apply: bool = False,
    manifest_path: Path | None = None,
) -> dict[str, Any]:
    load_dotenv()
    schema = load_audit_schema()
    cutoff = datetime.now() - timedelta(days=int(days))
    now = datetime.now()
    path = manifest_path or (BASE_DIR / ".archive-manifest.json")

    suggestion_table = _ident(schema.table("suggestion"))
    log_table = _ident(schema.table("approval_log"))
    suggestion_archive = _ident(schema.table("suggestion_archive"))
    log_archive = _ident(schema.table("approval_log_archive"))
    status_column = _ident(schema.column("suggestion", "status"))
    created_column = _ident(schema.column("suggestion", "created_at"))
    suggestion_id_column = _ident(schema.column("suggestion", "id"))
    log_suggestion_column = _ident(schema.column("approval_log", "suggestion_id"))

    connection = _connect(schema.database)
    manifest: dict[str, Any] = {
        "generated_at": now.isoformat(timespec="seconds"),
        "database": schema.database,
        "days": int(days),
        "cutoff": cutoff.isoformat(timespec="seconds"),
        "statuses": list(ARCHIVE_STATUSES),
        "applied": bool(apply),
        "archive_tables": [
            schema.table("suggestion_archive"),
            schema.table("approval_log_archive"),
        ],
        "planned_suggestions": 0,
        "planned_approval_logs": 0,
        "archived_suggestions": 0,
        "archived_approval_logs": 0,
    }
    try:
        with connection.cursor() as cursor:
            placeholders = ",".join(["%s"] * len(ARCHIVE_STATUSES))
            where = (
                f"{status_column} IN ({placeholders}) AND {created_column} < %s"
            )
            cursor.execute(
                f"SELECT COUNT(*) FROM {suggestion_table} WHERE {where}",
                [*ARCHIVE_STATUSES, cutoff],
            )
            manifest["planned_suggestions"] = int(cursor.fetchone()[0])
            cursor.execute(
                f"SELECT {suggestion_id_column} FROM {suggestion_table} WHERE {where}",
                [*ARCHIVE_STATUSES, cutoff],
            )
            ids = [int(row[0]) for row in cursor.fetchall()]
            if ids:
                id_placeholders = ",".join(["%s"] * len(ids))
                cursor.execute(
                    f"SELECT COUNT(*) FROM {log_table} "
                    f"WHERE {log_suggestion_column} IN ({id_placeholders})",
                    ids,
                )
                manifest["planned_approval_logs"] = int(cursor.fetchone()[0])

            if apply:
                _ensure_archive_tables(cursor, schema)
                suggestion_fields = list(schema.columns_map("suggestion").values())
                log_fields = list(schema.columns_map("approval_log").values())
                suggestion_columns = ", ".join(
                    [_ident(field) for field in suggestion_fields] + ["archived_at"]
                )
                log_columns = ", ".join(
                    [_ident(field) for field in log_fields] + ["archived_at"]
                )
                selected_suggestion_columns = ", ".join(
                    _ident(field) for field in suggestion_fields
                )
                selected_log_columns = ", ".join(_ident(field) for field in log_fields)
                cursor.execute(
                    f"INSERT INTO {suggestion_archive} ({suggestion_columns}) "
                    f"SELECT {selected_suggestion_columns}, %s FROM {suggestion_table} "
                    f"WHERE {where}",
                    [now, *ARCHIVE_STATUSES, cutoff],
                )
                manifest["archived_suggestions"] = cursor.rowcount
                if ids:
                    id_placeholders = ",".join(["%s"] * len(ids))
                    cursor.execute(
                        f"INSERT INTO {log_archive} ({log_columns}) "
                        f"SELECT {selected_log_columns}, %s FROM {log_table} "
                        f"WHERE {log_suggestion_column} IN ({id_placeholders})",
                        [now, *ids],
                    )
                    manifest["archived_approval_logs"] = cursor.rowcount
                    cursor.execute(
                        f"DELETE FROM {log_table} "
                        f"WHERE {log_suggestion_column} IN ({id_placeholders})",
                        ids,
                    )
                    cursor.execute(
                        f"DELETE FROM {suggestion_table} "
                        f"WHERE {suggestion_id_column} IN ({id_placeholders})",
                        ids,
                    )
            connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest["manifest"] = str(path)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="归档已终态且过期的 AI 建议")
    parser.add_argument("--days", type=int, default=90, help="归档多少天前的记录，默认 90")
    parser.add_argument("--apply", action="store_true", help="真正转存并删除；默认仅 dry-run")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="显式 dry-run（默认行为；与 --apply 同时出现时以本项为准，不写库）",
    )
    args = parser.parse_args()
    result = archive(days=args.days, apply=args.apply and not args.dry_run)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
