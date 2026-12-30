"""第90轮：路径 A 事务性发件箱崩溃注入真值表（纯标准库 unittest，可独立运行）。

只验证代码侧事务编排语义，不冒充真实 MySQL/Admin.NET 现场崩溃注入验收；
现场验收口径见 docs/现场验收checklist.md §14.5.2。
"""
from __future__ import annotations

import copy
import json
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 环境缺 pymysql 时注入最小驱动桩，保证真值表在离线环境也可运行。
try:
    import pymysql  # noqa: F401
except ImportError:
    _fake = types.ModuleType("pymysql")
    _err = types.ModuleType("pymysql.err")

    class IntegrityError(Exception):
        pass

    _err.IntegrityError = IntegrityError
    _fake.err = _err
    _cursors = types.ModuleType("pymysql.cursors")

    class DictCursor:
        pass

    _cursors.DictCursor = DictCursor
    _fake.cursors = _cursors
    _fake.connect = lambda **kwargs: None
    sys.modules["pymysql"] = _fake
    sys.modules["pymysql.err"] = _err
    sys.modules["pymysql.cursors"] = _cursors
    pymysql = _fake

from app.audit.config import ExecutionConfig, load_audit_schema  # noqa: E402
from app.audit.rollback_outbox import (  # noqa: E402
    OUTBOX_TABLE,
    claim_rollback,
    is_duplicate_key,
    load_outbox_payload,
    outbox_table_name,
)
from app.audit.store import AuditStore  # noqa: E402
from app.audit.state import AuditConflict  # noqa: E402


class CrashInjection(Exception):
    pass


class FakeCursor:
    def __init__(self, conn: "FakeConnection") -> None:
        self.conn = conn
        self.lastrowid = 0

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql: str, params=None) -> None:
        self.conn.execute(sql, list(params or []))
        self.lastrowid = self.conn.lastrowid

    def fetchone(self):
        return self.conn.fetchone()

    def fetchall(self):
        return self.conn.fetchall()


class FakeConnection:
    """内存双库事务桩：commit/rollback 均对各自库状态做快照恢复。"""

    def __init__(self, db: "FakeDualDatabase", side: str) -> None:
        self.db = db
        self.side = side
        self._snapshot = None
        self._rows = []
        self.lastrowid = 0
        self._closed = False
        self.crash_after_business_commit = False
        self.crash_before_business_commit = False
        self.crash_on_audit_deliver = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def cursor(self):
        return FakeCursor(self)

    def commit(self) -> None:
        if self.side == "business":
            self.db.business = self._snapshot
            if self.crash_after_business_commit:
                raise CrashInjection("crash_after_business_commit")
        else:
            self.db.audit = self._snapshot
        self._snapshot = None
        self._rows = []

    def rollback(self) -> None:
        self._snapshot = None
        self._rows = []

    def close(self) -> None:
        self._closed = True

    def execute(self, sql: str, params: list) -> None:
        if self.crash_before_business_commit and self.side == "business" and "UPDATE `wms_inventory`" in sql:
            raise CrashInjection("crash_before_business_commit")
        if self._snapshot is None:
            self._snapshot = copy.deepcopy(self.db.business if self.side == "business" else self.db.audit)
        state = self._snapshot
        if sql.startswith("SELECT"):
            self._select(sql, params, state)
            return
        if sql.startswith("INSERT INTO `ai_approval_log`"):
            state["approval_log"].append({
                "id": len(state["approval_log"]) + 1,
                "suggestion_id": params[0],
                "action": params[1],
                "actor": params[2],
                "detail": params[3],
            })
            return
        if sql.startswith("INSERT INTO `wms_ai_rollback_outbox`"):
            key = (params[0], params[1])
            if key in {(r["suggestion_id"], r["action"]) for r in state["outbox"]}:
                exc = pymysql.err.IntegrityError(1062, "Duplicate entry")
                raise exc
            row = {
                "id": max([r["id"] for r in state["outbox"]] or [0]) + 1,
                "suggestion_id": params[0],
                "action": params[1],
                "payload_json": params[2],
                "status": params[3],
                "attempts": 0,
            }
            state["outbox"].append(row)
            self.lastrowid = row["id"]
            return
        if sql.startswith("UPDATE `ai_suggestion` SET `status`=%s"):
            if self.crash_on_audit_deliver:
                raise CrashInjection("crash_on_audit_deliver")
            state["suggestion"][params[2]]["status"] = params[0]
            return
        if sql.startswith("UPDATE `wms_inventory` SET"):
            state["inventory"][str(params[-1])] = params[0]
            return
        if sql.startswith("UPDATE `wms_ai_rollback_outbox` SET `payload_json` = %s"):
            for row in state["outbox"]:
                if row["id"] == params[1] and row["status"] == params[2]:
                    row["payload_json"] = params[0]
            return
        if sql.startswith("UPDATE `wms_ai_rollback_outbox` SET `status`=%s"):
            for row in state["outbox"]:
                if row["id"] == params[1]:
                    row["status"] = params[0]
                    row["attempts"] += 1
            return
        if sql.startswith("UPDATE `wms_ai_rollback_outbox` SET `attempts`"):
            for row in state["outbox"]:
                if row["id"] == params[1]:
                    row["attempts"] += 1
                    row["last_error"] = params[0]
            return
        raise AssertionError(f"unexpected SQL: {sql}")

    def _select(self, sql: str, params: list, state: dict) -> None:
        if "`ai_suggestion`" in sql:
            if "FOR UPDATE" in sql:
                sid = int(params[0])
                self._rows = [state["suggestion"][sid]] if sid in state["suggestion"] else []
            else:
                self._rows = [state["suggestion"].get(int(params[0]))] if int(params[0]) in state["suggestion"] else []
        elif "`ai_approval_log`" in sql:
            self._rows = [
                r for r in state["approval_log"]
                if r["suggestion_id"] == int(params[0]) and r["action"] == params[1]
            ][:1]
        elif "`ai_execution_snapshot`" in sql:
            self._rows = [r for r in state["snapshots"] if r["suggestion_id"] == int(params[0])]
        elif "`wms_ai_rollback_outbox`" in sql:
            self._rows = [
                r for r in state["outbox"] if r["status"] == params[0] and r["action"] == params[1]
            ][: int(params[2])]
        else:
            raise AssertionError(f"unexpected SELECT: {sql}")

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class FakeDualDatabase:
    def __init__(self) -> None:
        self.audit = {
            "suggestion": {1: {"id": 1, "status": "executed"}},
            "approval_log": [],
            "snapshots": [{
                "suggestion_id": 1,
                "table_name": "wms_inventory",
                "rows_json": json.dumps({
                    "table": "wms_inventory",
                    "primary_key": "id",
                    "rows": [{"key": 10, "existed": True, "data": {"id": 10, "qty": 100}}],
                }),
            }],
        }
        self.business = {"inventory": {"10": 5}, "outbox": []}
        self.business_connect_kwargs = []
        self.pending_crash = None


def _make_store(db: FakeDualDatabase) -> tuple[AuditStore, ExecutionConfig, object]:
    store = AuditStore(load_audit_schema())
    config = ExecutionConfig(
        mode="api",
        raw={"sql": {
            "whitelist": {"inventory": {"table": "wms_inventory", "columns": ["id", "qty"], "primary_key": "id"}},
            "rollback_outbox": {"table": OUTBOX_TABLE, "relay_batch_size": 50},
        }},
    )
    orig_connect = pymysql.connect
    orig_root = store._root_kwargs
    orig_business = store._business_kwargs

    def root_kwargs(database=None):
        return {**orig_root(database), "_side": "audit"}

    def business_kwargs(execution_config):
        return {**orig_business(execution_config), "_side": "business"}

    # 生产两侧可能使用同一批连接参数，桩用显式 _side 标记区分，避免误判。
    store._root_kwargs = root_kwargs
    store._business_kwargs = business_kwargs

    def connect(**kwargs):
        side = kwargs.pop("_side", "audit")
        conn = FakeConnection(db, side)
        if side == "business":
            db.business_connect_kwargs.append(kwargs)
            if db.pending_crash == "before_commit":
                conn.crash_before_business_commit = True
            elif db.pending_crash == "after_commit":
                conn.crash_after_business_commit = True
            db.pending_crash = None
        elif side == "audit" and db.pending_crash == "audit_deliver":
            conn.crash_on_audit_deliver = True
            db.pending_crash = None
        return conn

    pymysql.connect = connect
    return store, config, (orig_connect, orig_root, orig_business)


class TestRollbackOutbox(unittest.TestCase):
    def setUp(self) -> None:
        import os

        for key, value in {
            "DB_HOST": "127.0.0.1", "DB_PORT": "3306",
            "DB_ROOT_USER": "root", "DB_ROOT_PASSWORD": "test",
            "DB_NAME": "admin_wms_biz",
        }.items():
            os.environ.setdefault(key, value)
        self.db = FakeDualDatabase()

    def tearDown(self) -> None:
        if hasattr(self, "_orig_connect"):
            orig_connect, orig_root, orig_business = self._orig_connect
            pymysql.connect = orig_connect
            AuditStore._root_kwargs = orig_root
            AuditStore._business_kwargs = orig_business

    def _store(self):
        store, config, orig = _make_store(self.db)
        self._orig_connect = orig
        return store, config

    def test_normal_path_atomic_outbox_and_audit_delivery(self):
        store, config = self._store()
        result = store.rollback(1, "tester", config, "恢复库存")
        self.assertEqual(result["status"], "rolled_back")
        self.assertEqual(self.db.business["inventory"]["10"], 100)
        self.assertEqual(len(self.db.business["outbox"]), 1)
        self.assertEqual(self.db.business["outbox"][0]["status"], "delivered")
        self.assertEqual(len(self.db.audit["approval_log"]), 1)
        # business 连接必须关闭 autocommit，保证占位与回写同事务
        first_business = [k for k in self.db.business_connect_kwargs if k.get("autocommit") is False]
        self.assertTrue(first_business)

    def test_crash_after_business_commit_blocks_replay_and_relay_delivers(self):
        store, config = self._store()
        self.db.pending_crash = "after_commit"
        with self.assertRaises(CrashInjection):
            store.rollback(1, "tester", config)
        # 业务已回写且 outbox 处于 pending，审计库仍为 executed
        self.assertEqual(self.db.business["inventory"]["10"], 100)
        self.assertEqual(self.db.business["outbox"][0]["status"], "pending")
        self.assertEqual(self.db.audit["suggestion"][1]["status"], "executed")

        # 期间发生新业务变更
        self.db.business["inventory"]["10"] = 999
        with self.assertRaises(AuditConflict):
            store.rollback(1, "tester", config)
        self.assertEqual(self.db.business["inventory"]["10"], 999)

        # 中继补投，审计最终一致且无重复日志
        relay = store.drain_rollback_outbox(config)
        self.assertTrue(relay["ok"])
        self.assertEqual(relay["delivered"], [1])
        self.assertEqual(self.db.audit["suggestion"][1]["status"], "rolled_back")
        self.assertEqual(len(self.db.audit["approval_log"]), 1)
        # 第 91 轮 D6：中继补投的审计明细必须保留实际回写清单，与同步投递一致
        self.assertEqual(
            json.loads(self.db.audit["approval_log"][0]["detail"])["applied"],
            [{"table": "wms_inventory", "key": 10}],
        )
        self.assertEqual(self.db.business["outbox"][0]["status"], "delivered")
        self.assertEqual(store.drain_rollback_outbox(config)["scanned"], 0)

    def test_crash_before_business_commit_leaves_no_side_effect(self):
        store, config = self._store()
        self.db.pending_crash = "before_commit"
        with self.assertRaises(CrashInjection):
            store.rollback(1, "tester", config)
        self.assertEqual(self.db.business["inventory"]["10"], 5)
        self.assertEqual(self.db.business["outbox"], [])
        self.assertEqual(self.db.audit["suggestion"][1]["status"], "executed")
        self.assertEqual(store.rollback(1, "tester", config)["status"], "rolled_back")

    def test_outbox_payload_validation_and_duplicate_key(self):
        self.assertTrue(is_duplicate_key(pymysql.err.IntegrityError(1062, "Duplicate entry")))
        self.assertFalse(is_duplicate_key(ValueError("other")))
        row = {
            "id": 7, "suggestion_id": 1, "action": "rollback",
            "payload_json": json.dumps({"suggestion_id": 1, "actor": "a", "note": "n"}),
        }
        self.assertEqual(load_outbox_payload(row)["suggestion_id"], 1)
        with self.assertRaises(ValueError):
            load_outbox_payload({**row, "action": "other"})
        with self.assertRaises(ValueError):
            load_outbox_payload({**row, "payload_json": json.dumps({"suggestion_id": 2})})
        self.assertEqual(outbox_table_name(ExecutionConfig("api", {"sql": {}})), "`wms_ai_rollback_outbox`")

    def test_audit_delivery_failure_discloses_pending_relay_and_recovers(self):
        store, config = self._store()
        self.db.pending_crash = "audit_deliver"
        result = store.rollback(1, "tester", config)
        self.assertEqual(result["status"], "executed")
        self.assertEqual(result["rollback_delivery"]["status"], "pending_relay")
        self.assertEqual(self.db.business["outbox"][0]["status"], "pending")
        self.assertEqual(self.db.business["outbox"][0]["attempts"], 1)
        self.assertEqual(self.db.audit["approval_log"], [])
        relay = store.drain_rollback_outbox(config)
        self.assertTrue(relay["ok"])
        self.assertEqual(self.db.audit["suggestion"][1]["status"], "rolled_back")
        self.assertEqual(len(self.db.audit["approval_log"]), 1)
        self.assertEqual(self.db.business["outbox"][0]["status"], "delivered")

    def test_outbox_claim_requires_unique_key(self):
        store, config = self._store()
        conn = FakeConnection(self.db, "business")
        with conn.cursor() as cur:
            claim_rollback(cur, config, 1, {"actor": "a"})
            conn.commit()
            with self.assertRaises(pymysql.err.IntegrityError):
                claim_rollback(cur, config, 1, {"actor": "a"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
