"""第75轮委托代码审查回归锁：事件队列原子抢占与中断恢复。"""
from __future__ import annotations

import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.audit.event_queue import PersistentEventQueue


class _SlowStore:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self._lock = threading.Lock()

    def record_operation_log(self, *args: object, **kwargs: object) -> dict[str, object]:
        time.sleep(0.05)  # 放大并发窗口，验证抢占而非靠调度巧合
        with self._lock:
            self.calls.append(str(args[3]))
        return {"recorded": True}


def _event(event_id: str) -> dict[str, object]:
    return {
        "event_id": event_id,
        "event_type": "SCAN",
        "warehouse_code": "WH1",
        "occurred_at": "2026-12-22T10:00:00",
    }


def test_concurrent_process_one_never_duplicates_audit_log(tmp_path: Path) -> None:
    """同一 event_id 并发消费：至多一次审计留痕，其余返回 already_processing。"""
    db = tmp_path / "queue.sqlite3"
    queue = PersistentEventQueue(db, maxsize=10)
    assert queue.enqueue(_event("E-CONC"))["queued"] is True
    store = _SlowStore()
    barrier = threading.Barrier(2)

    def consume() -> dict[str, object]:
        barrier.wait()
        return queue.process_one("E-CONC", store)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: consume(), range(2)))
    processed = [r for r in results if r.get("processed") is True]
    skipped = [r for r in results if r.get("reason") == "already_processing"]
    assert len(processed) == 1
    assert len(skipped) == 1
    assert store.calls == ["E-CONC"]
    assert queue.stats()["done"] == 1
    assert queue.stats()["processing"] == 0


def test_processing_state_crash_recovers_and_completes(tmp_path: Path) -> None:
    """进程在 processing 中断时，recover() 必须恢复并允许后续消费完成。"""
    db = tmp_path / "queue.sqlite3"
    queue = PersistentEventQueue(db, maxsize=10)
    assert queue.enqueue(_event("E-CRASH"))["queued"] is True
    with sqlite3.connect(str(db)) as conn:
        conn.execute("UPDATE event_queue SET status='processing' WHERE event_id='E-CRASH'")
    restarted = PersistentEventQueue(db, maxsize=10)
    assert restarted.recover() == 1
    assert restarted.stats()["processing"] == 0
    assert restarted.stats()["pending"] == 1
    assert restarted.process_one("E-CRASH", _SlowStore())["processed"] is True
    assert restarted.stats()["done"] == 1
