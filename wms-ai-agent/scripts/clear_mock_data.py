"""一键清理 seed_mock_data.py 生成的模拟数据（与其成对提供）。

只删除保留 ID 段内的行，并移除新增的 ai_carrier_code 列；
不删除备份表（<原名>_bak_20261207），便于人工复核后再决定如何处理。
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import pymysql

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import BASE_DIR, load_adapter, load_dotenv  # noqa: E402

load_dotenv()
CONFIG = load_adapter()
TABLES = CONFIG.tables

ID_FROM = 990000000000000
ID_TO = 990999999999999
AFFECTED = [
    "outbound_order_detail",
    "outbound_order",
    "inventory_history",
    "inventory",
    "batch",
    "location",
    "zone",
    "sku",
    "maintenance_record",
    "check_order_detail",
    "check_order",
    "inbound_order_detail",
    "inbound_order",
    "task",
    "stock_warning",
]


def ident(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        raise ValueError(f"非法标识符: {name}")
    return f"`{name}`"


def main() -> None:
    connection = pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user=os.environ["DB_ROOT_USER"],
        password=os.environ["DB_ROOT_PASSWORD"],
        database=CONFIG.database,
        charset="utf8mb4",
        autocommit=True,
    )
    deleted: dict[str, int] = {}
    try:
        with connection.cursor() as cursor:
            for logical in AFFECTED:
                table = TABLES[logical]
                cursor.execute(
                    f"DELETE FROM {ident(table)} WHERE id BETWEEN %s AND %s",
                    (ID_FROM, ID_TO),
                )
                deleted[table] = cursor.rowcount
                print(f"[clear] {table}: 删除 {cursor.rowcount} 行")

            order_table = TABLES["outbound_order"]
            cursor.execute(
                """SELECT COUNT(*) FROM information_schema.COLUMNS
                   WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND COLUMN_NAME=%s""",
                (CONFIG.database, order_table, "ai_carrier_code"),
            )
            if cursor.fetchone()[0]:
                cursor.execute(f"ALTER TABLE {ident(order_table)} DROP COLUMN ai_carrier_code")
                print(f"[clear] 已删除列 {order_table}.ai_carrier_code")
            else:
                print("[clear] 承运商列不存在，跳过")

        log = {
            "cleared_at": datetime.now().isoformat(timespec="seconds"),
            "id_range": [ID_FROM, ID_TO],
            "deleted_rows": deleted,
            "backups": "保留 <原名>_bak_20261207，未删除",
        }
        path = BASE_DIR / ".clear-manifest.json"
        path.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[done] 清理完成，记录: {path}")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
