"""生成可识别、可回滚的模拟数据（8 周流水 / SKU 尺寸与保质期 / 批次 / 库区 / 承运商）。

安全约束：
- 只写 admin_wms_biz；所有新增行 ID 落在保留段 [ID_FROM, ID_TO]，不覆盖原始导入数据。
- 写前备份所有受影响表为 `<原名>_bak_20261207`（若备份已存在则不覆盖）。
- 操作明细写入 .seed-manifest.json；清理脚本 clear_mock_data.py 与之配套。
- 幂等策略：逐表、逐 ID 段检查与补齐；不再因任一张表有数据而整体 return。
-  schema 先行：所有使用 ai_carrier_code 的 INSERT 之前先确保该列存在。
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timedelta
from decimal import Decimal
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
BACKUP_SUFFIX = "_bak_20261207"
MARKER = "AI-SEED-20261207"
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


def connect() -> pymysql.connections.Connection:
    return pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user=os.environ["DB_ROOT_USER"],
        password=os.environ["DB_ROOT_PASSWORD"],
        database=CONFIG.database,
        charset="utf8mb4",
        autocommit=True,
    )


def table_exists(cursor: pymysql.cursors.Cursor, name: str) -> bool:
    cursor.execute("SHOW TABLES LIKE %s", (name,))
    return cursor.fetchone() is not None


def backup(cursor: pymysql.cursors.Cursor, logical: str) -> bool:
    source = TABLES[logical]
    target = f"{source}{BACKUP_SUFFIX}"
    if table_exists(cursor, target):
        print(f"[backup] 已存在，跳过: {target}")
        return False
    cursor.execute(f"CREATE TABLE {ident(target)} AS SELECT * FROM {ident(source)}")
    print(f"[backup] 已创建: {target}")
    return True


def backup_if_needed(cursor: pymysql.cursors.Cursor, logical: str, manifest: dict) -> None:
    if backup(cursor, logical):
        manifest["backups_created"].append(TABLES[logical])


def ensure_ai_carrier_column(cursor: pymysql.cursors.Cursor, manifest: dict) -> None:
    """必须在任何写 ai_carrier_code 的 INSERT 之前调用。"""
    order_table = TABLES["outbound_order"]
    cursor.execute(
        """SELECT COUNT(*) FROM information_schema.COLUMNS
           WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND COLUMN_NAME=%s""",
        (CONFIG.database, order_table, "ai_carrier_code"),
    )
    if cursor.fetchone()[0]:
        print(f"[schema] 列 {order_table}.ai_carrier_code 已存在")
        return
    cursor.execute(
        f"ALTER TABLE {ident(order_table)} ADD COLUMN ai_carrier_code "
        "VARCHAR(64) NULL COMMENT 'AI 模拟数据：承运商编码，20261207'"
    )
    manifest["schema_changes"].append(f"{order_table}.ai_carrier_code (ADD)")
    print(f"[schema] 已新增列 {order_table}.ai_carrier_code")


def seed_segment(
    cursor: pymysql.cursors.Cursor,
    manifest: dict,
    logical: str,
    lo: int,
    hi: int,
    expected: int,
    rows: list,
    insert_sql: str,
    key: str | None = None,
) -> None:
    """逐表、逐 ID 段幂等补齐：已完整则跳过，残缺则先清理该段再重写。"""
    table = TABLES[logical]
    cursor.execute(
        f"SELECT COUNT(*) FROM {ident(table)} WHERE id BETWEEN %s AND %s",
        (ID_FROM + lo, ID_FROM + hi),
    )
    existing = int(cursor.fetchone()[0])
    name = key or logical
    if existing >= expected:
        print(f"[skip] {table} 段 {lo}-{hi} 已存在 {existing} 行")
        manifest["inserted"][name] = f"already present: {existing} rows"
        return
    if existing:
        cursor.execute(
            f"DELETE FROM {ident(table)} WHERE id BETWEEN %s AND %s",
            (ID_FROM + lo, ID_FROM + hi),
        )
        print(f"[repair] {table} 段 {lo}-{hi} 清理残缺 {existing} 行后补齐")
    backup_if_needed(cursor, logical, manifest)
    cursor.executemany(insert_sql, rows)
    manifest["inserted"][name] = expected
    print(f"[seed] {table} 段 {lo}-{hi} 写入 {expected} 行")


def main() -> None:
    connection = connect()
    manifest: dict = {
        "marker": MARKER,
        "backup_suffix": BACKUP_SUFFIX,
        "id_range": [ID_FROM, ID_TO],
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "backups_created": [],
        "inserted": {},
        "schema_changes": [],
    }
    try:
        with connection.cursor() as cursor:
            # ---- 0. schema 先行：clear 删列后 seed 必须一次跑通 ----
            ensure_ai_carrier_column(cursor, manifest)

            # ---- 公共上下文 ----
            cursor.execute(f"SELECT id FROM {ident(TABLES['warehouse'])} ORDER BY id LIMIT 1")
            warehouse_id = cursor.fetchone()[0]
            cursor.execute(f"SELECT id FROM {ident(TABLES['aisle'])} ORDER BY id LIMIT 1")
            aisle_id = cursor.fetchone()[0]
            cursor.execute(
                f"SELECT category_id FROM {ident(TABLES['sku'])} ORDER BY id LIMIT 1"
            )
            category_row = cursor.fetchone()
            category_id = category_row[0] if category_row else 0
            cursor.execute(f"SELECT id FROM {ident(TABLES['device'])} ORDER BY id LIMIT 3")
            device_ids = [row[0] for row in cursor.fetchall()]
            cursor.execute(
                f"SELECT id FROM {ident(TABLES['warehouse'])} WHERE code = %s LIMIT 1", ("ck2",)
            )
            warehouse_ck2 = cursor.fetchone()[0]
            cursor.execute(
                f"SELECT id FROM {ident(TABLES['warehouse'])} WHERE code = %s LIMIT 1", ("123",)
            )
            warehouse_123 = cursor.fetchone()[0]

            now = datetime.now().replace(microsecond=0)
            intel_now = now
            start = datetime(2026, 12, 7) - timedelta(weeks=8)

            skus = [
                (ID_FROM + 201, "AI-MOTOR-01", "AI模拟电机", 12.5, 0.4, 0.3, 0.25, 180),
                (ID_FROM + 202, "AI-BATTERY-01", "AI模拟电池", 2.2, 0.2, 0.15, 0.1, 365),
                (ID_FROM + 203, "AI-GEAR-01", "AI模拟齿轮", 1.1, 0.15, 0.15, 0.08, 0),
            ]
            zone_id = ID_FROM + 1
            locations = [
                (
                    ID_FROM + 101 + index,
                    warehouse_id,
                    aisle_id,
                    zone_id,
                    f"AI-LOC-{index + 1:02d}",
                    f"AI模拟库位{index + 1}",
                    "PICK",
                    index + 1,
                    index + 1,
                    1,
                    1,
                    "1",
                    500.000,
                    2.000,
                    "AVAILABLE",
                    MARKER,
                    now,
                    now,
                )
                for index in range(6)
            ]
            inventory_base_rows = []
            batch_rows = []
            history_rows = []
            for index, (sid, code, _name, weight, length, width, height, shelf) in enumerate(skus):
                inventory_base_rows.append(
                    (
                        ID_FROM + 301 + index,
                        warehouse_id,
                        sid,
                        f"AI-BATCH-{index + 1:02d}",
                        500 - index * 100,
                        10 + index,
                        5 + index,
                        now,
                        now,
                        now,
                        now,
                    )
                )
                expiry = now.date() + timedelta(days=180)
                batch_rows.append(
                    (
                        ID_FROM + 401 + index,
                        warehouse_id,
                        sid,
                        f"AI-BATCH-{index + 1:02d}",
                        now.date(),
                        expiry,
                        now.date(),
                        "{}",
                        MARKER,
                        now,
                        now,
                    )
                )
            history_id = ID_FROM + 501
            for week in range(8):
                for sku_index, (sid, *_rest) in enumerate(skus):
                    for seq in range(3):
                        change = 5 + week + seq + sku_index
                        after = 500 - sku_index * 100 - change
                        history_rows.append(
                            (
                                history_id,
                                warehouse_id,
                                ID_FROM + 101 + sku_index,
                                f"AI-LOC-{sku_index + 1:02d}",
                                sid,
                                f"AI-BATCH-{sku_index + 1:02d}",
                                "AI-CTN-01",
                                5,
                                -1,
                                change,
                                0,
                                after + change,
                                after,
                                0,
                                "SALES_OUT",
                                None,
                                f"AI-W{week + 1}-{seq + 1}",
                                MARKER,
                                start + timedelta(weeks=week, days=seq),
                                start + timedelta(weeks=week, days=seq),
                            )
                        )
                        history_id += 1

            order_base_rows = [
                (
                    ID_FROM + 601 + index,
                    f"AI-ORD-{index + 1:03d}",
                    "",
                    1,
                    "AI模拟客户",
                    "AI模拟地址",
                    warehouse_id,
                    1,
                    2,
                    "",
                    MARKER,
                    0,
                    carrier,
                    now,
                    now,
                )
                for index, carrier in enumerate(["AI-CARRIER-SF", "AI-CARRIER-JD", "AI-CARRIER-EMS"])
            ]

            detail_rows = []
            detail_id = ID_FROM + 701
            for order_index in range(3):
                order_id = ID_FROM + 601 + order_index
                for sku_index in range(2):
                    sku_id = ID_FROM + 201 + ((order_index + sku_index) % 3)
                    detail_rows.append(
                        (
                            detail_id,
                            order_id,
                            sku_id,
                            10 + order_index * 5 + sku_index,
                            0,
                            0,
                            f"AI-BATCH-{(sku_id - (ID_FROM + 200)):02d}",
                            MARKER,
                            now,
                            now,
                        )
                    )
                    detail_id += 1

            maintenance_rows = []
            for index in range(8):
                device_id = device_ids[index % len(device_ids)] if device_ids else 0
                report = intel_now - timedelta(days=35 * (index + 1))
                maintenance_rows.append(
                    (
                        ID_FROM + 801 + index,
                        f"AI-MNT-{index + 1:03d}",
                        device_id,
                        (index % 3) + 1,
                        f"AI模拟维护-{index + 1}",
                        report,
                        3,
                        60 + index * 15,
                        Decimal(100 + index * 25),
                        MARKER,
                    )
                )

            check_order_rows = [
                (ID_FROM + 821, "AI-PD-001", "AI模拟盘点1", 870236199186501, 1, 2, 5, 3, MARKER, 0),
                (ID_FROM + 822, "AI-PD-002", "AI模拟盘点2", 870236199186501, 1, 9, 4, 4, MARKER, 0),
            ]
            check_detail_rows = [
                (ID_FROM + 831, ID_FROM + 821, ID_FROM + 201, ID_FROM + 101, "AI-LOC-01", "AI-BATCH-01", "AI-CTN-01", 100, 92, MARKER),
                (ID_FROM + 832, ID_FROM + 821, ID_FROM + 202, ID_FROM + 102, "AI-LOC-02", "AI-BATCH-02", "AI-CTN-01", 80, 80, MARKER),
                (ID_FROM + 833, ID_FROM + 822, ID_FROM + 203, ID_FROM + 103, "AI-LOC-03", "AI-BATCH-03", "AI-CTN-01", 60, 58, MARKER),
            ]
            inbound_order_rows = [
                (ID_FROM + 841, "AI-RK-001", "", 1, "AI模拟供应商", 870236199186501, "AI收货员", 0, 9, "", MARKER, 0),
                (ID_FROM + 842, "AI-RK-002", "", 1, "AI模拟供应商", 870236199186501, "AI收货员", 0, 3, "", MARKER, 0),
            ]
            inbound_detail_rows = [
                (ID_FROM + 851, ID_FROM + 841, ID_FROM + 201, 200, 185, "AI-BATCH-01", "AI-CTN-01", MARKER),
                (ID_FROM + 852, ID_FROM + 841, ID_FROM + 202, 100, 100, "AI-BATCH-02", "AI-CTN-01", MARKER),
                (ID_FROM + 853, ID_FROM + 842, ID_FROM + 203, 50, 45, "AI-BATCH-03", "AI-CTN-01", MARKER),
            ]
            order_delayed_rows = [
                (ID_FROM + 861, "AI-DLY-001", "", 1, "AI延迟客户", "AI地址", 870236199186501,
                 9, 1, intel_now - timedelta(days=3), intel_now - timedelta(days=1), "", MARKER, 0, "AI-CARRIER-SF", intel_now - timedelta(days=4), intel_now),
                (ID_FROM + 862, "AI-DLY-002", "", 1, "AI延迟客户", "AI地址", 870236199186501,
                 9, 2, intel_now - timedelta(days=2), intel_now - timedelta(days=1, hours=6), "", MARKER, 0, "AI-CARRIER-JD", intel_now - timedelta(days=3), intel_now),
            ]
            task_rows = [
                (ID_FROM + 871, "AI-TK-001", 870236199186501, 0, "AI-WAVE", ID_FROM + 861,
                 "AI工程师", "堆垛机定位超时", 1, 1, 1, 2, 2, 1, 1, 6, 0,
                 intel_now - timedelta(days=2), MARKER),
                (ID_FROM + 872, "AI-TK-002", 870236199186501, 0, "AI-WAVE", ID_FROM + 862,
                 "AI工程师", "输送线拥堵", 1, 2, 1, 3, 3, 2, 2, 1, 0,
                 intel_now - timedelta(days=1), MARKER),
                (ID_FROM + 873, "AI-TK-003", 870236199186501, 0, "AI-WAVE", None,
                 "AI工程师", "", 2, 1, 1, 4, 4, 1, 3, 4, 1,
                 intel_now - timedelta(days=1), MARKER),
            ]
            warning_rows = [
                (ID_FROM + 881, ID_FROM + 201, 870236199186501, 200, 1000, 1),
                (ID_FROM + 882, ID_FROM + 202, 870236199186501, 150, 800, 1),
            ]
            inventory_cross_rows = [
                (ID_FROM + 891, warehouse_ck2, ID_FROM + 201, "AI-BATCH-01", 300, 0, 0, intel_now, intel_now),
                (ID_FROM + 892, warehouse_123, ID_FROM + 201, "AI-BATCH-01", 50, 0, 0, intel_now, intel_now),
                (ID_FROM + 893, warehouse_ck2, ID_FROM + 202, "AI-BATCH-02", 20, 0, 0, intel_now, intel_now),
            ]

            # ---- 1. 基础主数据 ----
            seed_segment(
                cursor, manifest, "sku", 201, 203, 3,
                [
                    (
                        sid, code, name, category_id, code, "AI-SPEC", "件", 100, weight,
                        length, width, height, shelf, 1 if shelf else 0, 0, 1, MARKER, now, now,
                    )
                    for sid, code, name, weight, length, width, height, shelf in skus
                ],
                f"""INSERT INTO {ident(TABLES['sku'])}
                    (id, code, name, category_id, barcode, spec, unit, price, weight,
                     length, width, height, shelf_life_days, is_batch_manage, is_sn_manage,
                     status, remark, create_time, update_time)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            )
            seed_segment(
                cursor, manifest, "zone", 1, 1, 1,
                [(zone_id, warehouse_id, "AI模拟拣货区", "AI-PICK-ZONE", 2, 99, MARKER, 1, now, now)],
                f"""INSERT INTO {ident(TABLES['zone'])}
                    (id, warehouse_id, name, code, type, order_no, remark, status, create_time, update_time)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            )
            seed_segment(
                cursor, manifest, "location", 101, 106, 6, locations,
                f"""INSERT INTO {ident(TABLES['location'])}
                    (id, warehouse_id, aisle_id, zone_id, code, name, location_type,
                     row_no, col_no, layer_no, depth_no, depth_type, max_weight, max_volume,
                     status, remark, create_time, update_time)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            )
            seed_segment(
                cursor, manifest, "inventory", 301, 303, 3, inventory_base_rows,
                f"""INSERT INTO {ident(TABLES['inventory'])}
                    (id, warehouse_id, sku_id, batch_no, qty, frozen_qty, locked_qty,
                     last_in_time, last_out_time, create_time, update_time)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                key="inventory",
            )
            seed_segment(
                cursor, manifest, "batch", 401, 403, 3, batch_rows,
                f"""INSERT INTO {ident(TABLES['batch'])}
                    (id, warehouse_id, sku_id, batch_no, production_date, expiry_date,
                     inbound_date, attributes, remark, create_time, update_time)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            )
            seed_segment(
                cursor, manifest, "inventory_history", 501, 572, 72, history_rows,
                f"""INSERT INTO {ident(TABLES['inventory_history'])}
                    (id, warehouse_id, location_id, location_code, sku_id, batch_no,
                     container_code, oper_type, direction, change_qty, change_frozen_qty,
                     before_qty, after_qty, after_frozen_qty, biz_type, biz_id, biz_no,
                     remark, create_time, update_time)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            )

            # ---- 2. 订单 / 明细 ----
            seed_segment(
                cursor, manifest, "outbound_order", 601, 603, 3, order_base_rows,
                f"""INSERT INTO {ident(TABLES['outbound_order'])}
                    (id, order_no, reserve_no, type, merchant_name, address, warehouse_id,
                     status, priority, cancel_reason, remark, is_delete, ai_carrier_code,
                     create_time, update_time)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                key="outbound_order",
            )
            seed_segment(
                cursor, manifest, "outbound_order_detail", 701, 706, 6, detail_rows,
                f"""INSERT INTO {ident(TABLES['outbound_order_detail'])}
                    (id, order_id, sku_id, expect_qty, picked_qty, recheck_qty,
                     batch_no, remark, create_time, update_time)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            )

            # ---- 3. 预测 / 预警 / 异常类 ----
            seed_segment(
                cursor, manifest, "maintenance_record", 801, 808, 8, maintenance_rows,
                f"""INSERT INTO {ident(TABLES['maintenance_record'])}
                    (id, record_no, device_id, maintenance_type, title, report_time,
                     status, labor_minutes, total_cost, description)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            )
            seed_segment(
                cursor, manifest, "check_order", 821, 822, 2, check_order_rows,
                f"""INSERT INTO {ident(TABLES['check_order'])}
                    (id, order_no, name, warehouse_id, scope, status, item_count,
                     input_count, remark, is_delete)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            )
            seed_segment(
                cursor, manifest, "check_order_detail", 831, 833, 3, check_detail_rows,
                f"""INSERT INTO {ident(TABLES['check_order_detail'])}
                    (id, check_order_id, sku_id, location_id, location_code, batch_no,
                     container_code, book_qty, real_qty, remark)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            )
            seed_segment(
                cursor, manifest, "inbound_order", 841, 842, 2, inbound_order_rows,
                f"""INSERT INTO {ident(TABLES['inbound_order'])}
                    (id, order_no, reserve_no, type, merchant_name, warehouse_id,
                     receiver_user_name, need_qc, status, cancel_reason, remark, is_delete)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            )
            seed_segment(
                cursor, manifest, "inbound_order_detail", 851, 853, 3, inbound_detail_rows,
                f"""INSERT INTO {ident(TABLES['inbound_order_detail'])}
                    (id, order_id, sku_id, expect_qty, recv_qty, batch_no,
                     container_code, remark)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
            )
            seed_segment(
                cursor, manifest, "outbound_order", 861, 862, 2, order_delayed_rows,
                f"""INSERT INTO {ident(TABLES['outbound_order'])}
                    (id, order_no, reserve_no, type, merchant_name, address, warehouse_id,
                     status, priority, plan_time, ship_time, cancel_reason, remark, is_delete,
                     ai_carrier_code, create_time, update_time)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                key="outbound_order_delayed",
            )
            seed_segment(
                cursor, manifest, "task", 871, 873, 3, task_rows,
                f"""INSERT INTO {ident(TABLES['task'])}
                    (id, task_no, warehouse_id, wave_id, wave_no, order_id,
                     executor_user_name, abnormal_reason, source_row_no, source_col_no,
                     source_layer_no, target_row_no, target_col_no, target_layer_no,
                     sort_order, status, is_settled, create_time, remark)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            )
            seed_segment(
                cursor, manifest, "stock_warning", 881, 882, 2, warning_rows,
                f"""INSERT INTO {ident(TABLES['stock_warning'])}
                    (id, sku_id, warehouse_id, min_stock, max_stock, status)
                    VALUES (%s,%s,%s,%s,%s,%s)""",
            )
            seed_segment(
                cursor, manifest, "inventory", 891, 893, 3, inventory_cross_rows,
                f"""INSERT INTO {ident(TABLES['inventory'])}
                    (id, warehouse_id, sku_id, batch_no, qty, frozen_qty, locked_qty,
                     create_time, update_time)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                key="inventory_cross_warehouse",
            )

    finally:
        manifest["finished_at"] = datetime.now().isoformat(timespec="seconds")
        manifest_path = BASE_DIR / ".seed-manifest.json"
        if manifest_path.exists():
            try:
                previous = json.loads(manifest_path.read_text(encoding="utf-8"))
                merged_inserted = dict(previous.get("inserted") or {})
                merged_inserted.update(manifest.get("inserted") or {})
                manifest["inserted"] = merged_inserted
                merged_backups = list(previous.get("backups_created") or [])
                for name in manifest.get("backups_created") or []:
                    if name not in merged_backups:
                        merged_backups.append(name)
                manifest["backups_created"] = merged_backups
                merged_changes = list(previous.get("schema_changes") or [])
                for change in manifest.get("schema_changes") or []:
                    if change not in merged_changes:
                        merged_changes.append(change)
                manifest["schema_changes"] = merged_changes
                manifest["started_at"] = previous.get("started_at", manifest["started_at"])
            except Exception:
                pass
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[done] 模拟数据写入/复核完成，清单: {manifest_path}")
        connection.close()


if __name__ == "__main__":
    main()
