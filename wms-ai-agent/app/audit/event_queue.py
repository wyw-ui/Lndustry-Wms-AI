"""事件网关持久化队列：去重、背压、异步消费与重启恢复。

设计边界（已在《WMS-AI全能力总览.md》与《现场验收checklist.md》同步）：
- 事件本身 SQLite 持久化并按 event_id 去重，60 秒冷却只作用于 trigger_proactive 巡检触发，
  绝不因冷却丢弃扫码/任务完成事件；
- SQLite 启用 WAL + busy_timeout，并发写入由 SQLite 写锁串行化；容量判断与写入在
  BEGIN IMMEDIATE 事务内完成，避免并发 16 写入出现超容或 database is locked；
- 队列有界，待处理量达到上限时返回 429（背压），由调用方重试，不静默丢事件；
- 服务重启后 recover() 把 status=pending 的记录重新入内存队列，**只恢复队列消费与审计留痕，
  不重放 trigger_proactive 主动巡检**（巡检由调度器自身周期与 60 秒冷却控制）；
- 去重表按 TTL 清理 status=done 的历史行（默认 7 天，AI_EVENT_QUEUE_TTL_HOURS）；
  pending 行永不清理，保证事件不丢；超过 TTL 后同 event_id 视为新事件，故下游审计须自带幂等。
- 消费端仍调用既有 store.record_operation_log 写审计留痕，保持幂等语义不变。
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sqlite3
import time
from pathlib import Path
from typing import Any, Mapping

logger = logging.getLogger(__name__)

DEFAULT_MAXSIZE = 1000
DEFAULT_TTL_HOURS = 168.0  # 7 天


class PersistentEventQueue:
    def __init__(self, db_path: str | Path | None = None, maxsize: int = DEFAULT_MAXSIZE) -> None:
        raw = str(db_path or os.environ.get("AI_EVENT_QUEUE_DB") or "").strip()
        self.db_path = Path(raw) if raw else Path(__file__).resolve().parents[2] / ".data" / "event_queue.sqlite3"
        self.maxsize = max(1, int(maxsize or DEFAULT_MAXSIZE))
        self.ttl_hours = max(1.0, float(os.environ.get("AI_EVENT_QUEUE_TTL_HOURS", str(DEFAULT_TTL_HOURS))))
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._queue: asyncio.Queue[str] = asyncio.Queue(maxsize=self.maxsize)
        try:
            self._loop = asyncio.get_running_loop()
        except RuntimeError:  # 同步构造（单测/离线）：无事件循环可绑定
            self._loop = None
        self._init_db()
        self.purge_done()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        conn.row_factory = sqlite3.Row
        conn.isolation_level = None  # 显式事务控制，避免隐式事务与 WAL 写锁冲突
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS event_queue (
                    event_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    last_error TEXT
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_event_queue_status ON event_queue(status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_event_queue_updated ON event_queue(updated_at)")

    def journal_mode(self) -> str:
        with self._connect() as conn:
            row = conn.execute("PRAGMA journal_mode").fetchone()
        return str(row[0]) if row else "unknown"

    def pending_count(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS n FROM event_queue WHERE status='pending'").fetchone()
        return int(row["n"]) if row else 0

    def purge_done(self, now: float | None = None) -> int:
        """按 TTL 清理已完成事件，pending 永不清理。"""
        cutoff = (now if now is not None else time.time()) - self.ttl_hours * 3600
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM event_queue WHERE status='done' AND updated_at < ?", (cutoff,)
            )
            return int(cur.rowcount)

    def stats(self) -> dict[str, Any]:
        with self._connect() as conn:
            rows = conn.execute("SELECT status, COUNT(*) AS n FROM event_queue GROUP BY status").fetchall()
        counts = {str(row["status"]): int(row["n"]) for row in rows}
        return {
            "pending": counts.get("pending", 0),
            "processing": counts.get("processing", 0),
            "done": counts.get("done", 0),
            "maxsize": self.maxsize,
            "ttl_hours": self.ttl_hours,
            "journal_mode": self.journal_mode(),
            "in_memory_queue": self._queue.qsize(),
        }

    def enqueue(self, event: Mapping[str, Any]) -> dict[str, Any]:
        """持久化入队；容量判断与写入原子化，返回 queued / duplicate / backpressure。"""
        event_id = str(event.get("event_id") or "")
        if not event_id:
            raise ValueError("事件缺少 event_id")
        now = time.time()
        payload = json.dumps(dict(event), ensure_ascii=False, default=str)
        # 先查重：已存在的 event_id 直接返回 duplicate，不占容量、不受背压影响。
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT 1 FROM event_queue WHERE event_id=?", (event_id,)
            ).fetchone()
        if existing is not None:
            return {"queued": False, "duplicate": True, "backpressure": False}
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            pending = conn.execute(
                "SELECT COUNT(*) AS n FROM event_queue WHERE status='pending'"
            ).fetchone()["n"]
            if int(pending) >= self.maxsize:
                conn.execute("ROLLBACK")
                return {"queued": False, "duplicate": False, "backpressure": True}
            conn.execute(
                "INSERT OR IGNORE INTO event_queue "
                "(event_id, payload_json, status, attempts, created_at, updated_at) "
                "VALUES (?, ?, 'pending', 0, ?, ?)",
                (event_id, payload, now, now),
            )
            inserted = conn.execute("SELECT changes()").fetchone()[0] > 0
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
        if not inserted:
            return {"queued": False, "duplicate": True, "backpressure": False}
        # enqueue 常由 asyncio.to_thread 在 worker 线程调用；asyncio.Queue 非线程安全，
        # 必须切回创建队列的事件循环投递，否则并发入队+消费可能丢内存队列项或抛跨线程错误。
        if self._loop is not None:
            try:
                running = asyncio.get_running_loop()
            except RuntimeError:
                running = None
            if running is not self._loop:
                def _put() -> None:
                    try:
                        self._queue.put_nowait(event_id)
                    except asyncio.QueueFull:
                        logger.warning("内存队列已满，事件 %s 保留在 SQLite pending，重启后恢复", event_id)

                self._loop.call_soon_threadsafe(_put)
                return {"queued": True, "duplicate": False, "backpressure": False}
        try:
            self._queue.put_nowait(event_id)
        except asyncio.QueueFull:
            return {"queued": True, "duplicate": False, "backpressure": True, "recover_on_restart": True}
        return {"queued": True, "duplicate": False, "backpressure": False}

    def recover(self) -> int:
        """服务启动时把持久化 pending/processing 事件重新入内存队列（不重放主动巡检）。

        processing 表示上次消费者在处理中进程中断，未完成审计留痕，必须一并恢复，
        否则该事件会永久滞留且既不计入 pending 也无法被消费。
        """
        with self._connect() as conn:
            # 断点恢复：把上次中断时滞留在 processing 的行回退为 pending，
            # 否则 process_one 的并发抢占会把它们误判为「正在被其他消费者处理」。
            conn.execute(
                "UPDATE event_queue SET status='pending', updated_at=? WHERE status='processing'",
                (time.time(),),
            )
            rows = conn.execute(
                "SELECT event_id FROM event_queue WHERE status='pending' ORDER BY created_at"
            ).fetchall()
        restored = 0
        for row in rows:
            try:
                self._queue.put_nowait(str(row["event_id"]))
                restored += 1
            except asyncio.QueueFull:
                break
        if restored:
            logger.info("事件队列恢复 %d 条 pending/processing 事件", restored)
        return restored

    def process_one(self, event_id: str, store: Any) -> dict[str, Any]:
        """消费单条事件并写审计留痕；原子抢占避免并发重复留痕，失败回滚为 pending 供重试。"""
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT payload_json, status FROM event_queue WHERE event_id=?", (event_id,)
            ).fetchone()
            if row is None:
                conn.execute("ROLLBACK")
                return {"processed": False, "reason": "not_found"}
            status = str(row["status"])
            if status == "done":
                conn.execute("ROLLBACK")
                return {"processed": False, "reason": "already_done"}
            if status == "processing":
                conn.execute("ROLLBACK")
                return {"processed": False, "reason": "already_processing"}
            # 单写锁事务内抢占：并发调用方至多一个进入审计留痕，杜绝同一 event_id 重复落痕。
            conn.execute(
                "UPDATE event_queue SET status='processing', updated_at=? WHERE event_id=?",
                (time.time(), event_id),
            )
            conn.execute("COMMIT")
            payload = str(row["payload_json"])
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:  # noqa: BLE001
                pass
            raise
        finally:
            conn.close()
        try:
            event = json.loads(payload)
            recorded = store.record_operation_log(
                "wms-event-gateway",
                f"event_{event['event_type']}",
                event_id,
                event_id,
                event,
            )
        except Exception as exc:  # noqa: BLE001
            with self._connect() as conn:
                conn.execute(
                    "UPDATE event_queue SET status='pending', attempts=attempts+1, last_error=?, updated_at=? "
                    "WHERE event_id=?",
                    (f"{type(exc).__name__}: {exc}", time.time(), event_id),
                )
            return {"processed": False, "error": str(exc)}
        with self._connect() as conn:
            conn.execute(
                "UPDATE event_queue SET status='done', attempts=attempts+1, last_error=NULL, updated_at=? "
                "WHERE event_id=?",
                (time.time(), event_id),
            )
        return {"processed": True, "recorded": recorded.get("recorded") if isinstance(recorded, Mapping) else None}

    async def worker(self, store: Any, stop_event: asyncio.Event | None = None) -> None:
        """后台消费协程：逐条写审计，失败留在 pending 等待下次恢复/重试；定期按 TTL 清理 done。"""
        last_purge = time.time()
        while True:
            if stop_event is not None and stop_event.is_set():
                return
            if time.time() - last_purge >= 60:
                self.purge_done()
                last_purge = time.time()
            try:
                event_id = await asyncio.wait_for(self._queue.get(), timeout=0.5)
            except asyncio.TimeoutError:
                continue
            try:
                await asyncio.to_thread(self.process_one, event_id, store)
            finally:
                self._queue.task_done()
