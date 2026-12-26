"""事件持久化队列：去重、背压、失败保留与重启恢复。"""
from __future__ import annotations

import asyncio
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from app.audit.event_queue import PersistentEventQueue


class FakeStore:
    def __init__(self, fail: bool = False) -> None:
        self.calls: list[str] = []
        self.fail = fail

    def record_operation_log(self, *args: object, **kwargs: object) -> dict[str, object]:
        if self.fail:
            raise RuntimeError("audit db down")
        self.calls.append(str(args[3]))
        return {"recorded": True}


def _event(event_id: str) -> dict[str, object]:
    return {
        "event_id": event_id,
        "event_type": "SCAN",
        "warehouse_code": "WH1",
        "occurred_at": "2026-12-22T10:00:00",
    }


def test_event_queue_dedupe_recovery_and_consume(tmp_path: Path) -> None:
    db = tmp_path / "queue.sqlite3"
    queue = PersistentEventQueue(db, maxsize=10)
    first = queue.enqueue(_event("E-1"))
    dup = queue.enqueue(_event("E-1"))
    assert first == {"queued": True, "duplicate": False, "backpressure": False}
    assert dup == {"queued": False, "duplicate": True, "backpressure": False}
    assert queue.pending_count() == 1

    # 模拟重启：新实例从持久化表恢复 pending
    restarted = PersistentEventQueue(db, maxsize=10)
    assert restarted.recover() == 1
    store = FakeStore()
    assert restarted.process_one("E-1", store)["processed"] is True
    assert store.calls == ["E-1"]
    assert restarted.process_one("E-1", store)["reason"] == "already_done"
    assert restarted.stats()["done"] == 1
    assert restarted.stats()["pending"] == 0


def test_event_queue_backpressure(tmp_path: Path) -> None:
    queue = PersistentEventQueue(tmp_path / "q.sqlite3", maxsize=2)
    assert queue.enqueue(_event("E-1"))["queued"] is True
    assert queue.enqueue(_event("E-2"))["queued"] is True
    blocked = queue.enqueue(_event("E-3"))
    assert blocked["backpressure"] is True
    assert blocked["queued"] is False
    assert queue.pending_count() == 2  # 被背压拒绝的事件未入库、未静默丢弃


def test_event_queue_failure_keeps_pending(tmp_path: Path) -> None:
    queue = PersistentEventQueue(tmp_path / "q.sqlite3", maxsize=10)
    queue.enqueue(_event("E-FAIL"))
    result = queue.process_one("E-FAIL", FakeStore(fail=True))
    assert result["processed"] is False
    assert "audit db down" in result["error"]
    assert queue.pending_count() == 1  # 失败不丢事件，等待恢复重试
    assert queue.process_one("E-FAIL", FakeStore())["processed"] is True


def test_event_queue_worker_consumes_pending(tmp_path: Path) -> None:
    async def run() -> None:
        queue = PersistentEventQueue(tmp_path / "q.sqlite3", maxsize=10)
        queue.enqueue(_event("E-W"))
        store = FakeStore()
        stop = asyncio.Event()
        task = asyncio.create_task(queue.worker(store, stop))
        for _ in range(20):
            if queue.stats()["done"] >= 1:
                break
            await asyncio.sleep(0.02)
        stop.set()
        await task
        assert store.calls == ["E-W"]

    asyncio.run(run())


def test_event_queue_backpressure_429_retry_and_recovery(tmp_path: Path) -> None:
    """小容量队列 + 高频 50 事件：429 背压、同 event_id 重试去重、消费后恢复。"""
    queue = PersistentEventQueue(tmp_path / "small.sqlite3", maxsize=10)
    assert queue.journal_mode().lower() == "wal"
    accepted, rejected, duplicates = [], [], []
    for i in range(50):
        res = queue.enqueue(_event(f"E-{i:03d}"))
        if res["backpressure"]:
            rejected.append(i)
        elif res["duplicate"]:
            duplicates.append(i)
        else:
            accepted.append(i)
    assert len(accepted) == 10
    assert len(rejected) == 40
    assert queue.pending_count() == 10

    # 客户端带同一 event_id 重试：背压拒绝的事件全部被去重命中，不重复入队
    for i in rejected:
        assert queue.enqueue(_event(f"E-{i:03d}"))["backpressure"] is True
    assert queue.pending_count() == 10

    store = FakeStore()
    for i in accepted:
        assert queue.process_one(f"E-{i:03d}", store)["processed"] is True
    assert queue.pending_count() == 0
    # 队列消费后恢复接收
    assert queue.enqueue(_event("E-RECOVER"))["queued"] is True
    assert queue.pending_count() == 1
    assert queue.process_one("E-RECOVER", store)["processed"] is True
    assert len(store.calls) == 11


def test_event_queue_ttl_purge_keeps_pending(tmp_path: Path) -> None:
    """去重表按 TTL 清理 done 行，pending 永不清理。"""
    queue = PersistentEventQueue(tmp_path / "ttl.sqlite3", maxsize=10)
    queue.enqueue(_event("E-DONE"))
    queue.enqueue(_event("E-PENDING"))
    store = FakeStore()
    assert queue.process_one("E-DONE", store)["processed"] is True
    assert queue.purge_done(now=time.time() + queue.ttl_hours * 3600 + 10) == 1
    assert queue.pending_count() == 1
    assert queue.stats()["pending"] == 1
    assert queue.stats()["done"] == 0


def test_event_queue_concurrent_enqueue_and_consume(tmp_path: Path) -> None:
    """入队 200 与消费并发：无 database is locked、无丢事件、终态 pending→0 done=200。"""
    async def run() -> None:
        queue = PersistentEventQueue(tmp_path / "concurrent.sqlite3", maxsize=300)
        store = FakeStore()
        stop = asyncio.Event()
        worker_task = asyncio.create_task(queue.worker(store, stop))

        def enqueue_all() -> list[str]:
            errors: list[str] = []
            with ThreadPoolExecutor(max_workers=16) as pool:
                futures = [pool.submit(queue.enqueue, _event(f"C-{i:03d}")) for i in range(200)]
                for future in as_completed(futures):
                    try:
                        result = future.result()
                        assert result["queued"] is True
                    except Exception as exc:  # noqa: BLE001
                        errors.append(f"{type(exc).__name__}: {exc}")
            return errors

        errors = await asyncio.to_thread(enqueue_all)
        assert errors == []
        for _ in range(300):
            if queue.stats()["pending"] == 0:
                break
            await asyncio.sleep(0.02)
        stop.set()
        await worker_task
        stats = queue.stats()
        assert stats["pending"] == 0
        assert stats["done"] == 200
        assert len(store.calls) == 200
        with sqlite3.connect(str(tmp_path / "concurrent.sqlite3")) as conn:
            locked = conn.execute(
                "SELECT COUNT(*) FROM event_queue WHERE last_error LIKE '%locked%'"
            ).fetchone()[0]
        assert locked == 0

    asyncio.run(run())

