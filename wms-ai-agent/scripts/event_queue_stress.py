"""事件网关高频 POST 压测：不丢事件、按 event_id 去重、冷却只限触发。

用法：python scripts/event_queue_stress.py
依赖：AI 服务已在 8100 运行（本项目 start-all.ps1 拉起）。
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("AI_BASE_URL", "http://127.0.0.1:8100").rstrip("/")
N_UNIQUE = int(os.environ.get("EVENT_STRESS_UNIQUE", "200"))
N_DUP = int(os.environ.get("EVENT_STRESS_DUP", "50"))
CONCURRENCY = int(os.environ.get("EVENT_STRESS_CONCURRENCY", "16"))
REPORT = ROOT / "docs" / "事件网关压测报告.md"
JSON_OUT = ROOT / "docs" / "ai-fulltest" / "event-queue-stress-2026-12-22.json"


def _post(client: httpx.Client, event_id: str, trigger: bool) -> dict[str, Any]:
    body = {
        "event_type": "scan",
        "event_id": event_id,
        "warehouse_code": "WH1",
        "sku_code": "SKU-STRESS",
        "occurred_at": datetime.now().isoformat(timespec="seconds"),
        "trigger_proactive": trigger,
    }
    try:
        response = client.post(f"{BASE}/events/ingest", json=body, timeout=15)
        return {
            "event_id": event_id,
            "status": response.status_code,
            "body": response.json() if response.headers.get("content-type", "").startswith("application/json") else {},
        }
    except Exception as exc:  # noqa: BLE001
        return {"event_id": event_id, "status": 0, "body": {"error": str(exc)}}


def main() -> int:
    stamp = datetime.now().isoformat(timespec="seconds")
    prefix = f"STRESS-{int(time.time() * 1000)}"
    unique_ids = [f"{prefix}-{i}" for i in range(N_UNIQUE)]
    dup_ids = unique_ids[:N_DUP]
    results: list[dict[str, Any]] = []
    started = time.time()
    with httpx.Client(trust_env=False) as client:
        # 先健康探测
        health = client.get(f"{BASE}/health", timeout=5)
        if health.status_code != 200:
            print(f"AI 服务不可用: {BASE}/health -> {health.status_code}")
            return 2
        jobs = [(eid, True) for eid in unique_ids[:5]] + [(eid, False) for eid in unique_ids[5:]]
        jobs += [(eid, False) for eid in dup_ids]
        with ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
            futures = [pool.submit(_post, client, eid, trigger) for eid, trigger in jobs]
            for future in as_completed(futures):
                results.append(future.result())
    elapsed = time.time() - started

    statuses = [r["status"] for r in results]
    queued = sum(1 for r in results if r["body"].get("queued") is True)
    duplicates = sum(1 for r in results if r["body"].get("duplicate") is True)
    throttled = sum(1 for r in results if r["status"] == 429)
    errors = sum(1 for r in results if r["status"] >= 500 or r["status"] == 0)
    cooldown_skips = sum(
        1 for r in results
        if "冷却" in str((r["body"].get("proactive") or {}).get("reason", ""))
    )
    # 终态直接读 SQLite（按本轮事件前缀过滤），避免取到某个请求提前返回的旧快照。
    db_path = Path(os.environ.get("AI_EVENT_QUEUE_DB") or (ROOT / ".data" / "event_queue.sqlite3"))
    final_stats: dict[str, Any] = {"pending": 0, "done": 0}
    journal_mode = "unknown"
    locked_errors = 0
    # 消费追平：入队与消费并发期间，最多等待 60 秒让后台 worker 把 pending 清空。
    wait_started = time.time()
    catch_up_deadline = wait_started + 60
    catching_up = True
    while True:
        if not db_path.exists():
            break
        with sqlite3.connect(str(db_path)) as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) AS n FROM event_queue WHERE event_id LIKE ? GROUP BY status",
                (f"{prefix}%",),
            ).fetchall()
            stats_now = {str(row[0]): int(row[1]) for row in rows}
            if stats_now.get("pending", 0) == 0 or time.time() >= catch_up_deadline:
                final_stats = stats_now
                journal_mode = str(conn.execute("PRAGMA journal_mode").fetchone()[0])
                locked_errors = int(conn.execute(
                    "SELECT COUNT(*) FROM event_queue WHERE event_id LIKE ? AND last_error LIKE '%locked%'",
                    (f"{prefix}%",),
                ).fetchone()[0])
                catching_up = False
                break
        time.sleep(0.25)
    catch_up_seconds = round(time.time() - wait_started, 2)
    persisted_total = final_stats.get("pending", 0) + final_stats.get("done", 0)
    no_event_loss = queued + duplicates + throttled == len(results)
    all_unique_accepted = queued == N_UNIQUE
    all_dups_deduplicated = duplicates == N_DUP

    report: dict[str, Any] = {
        "generated_at": stamp,
        "base_url": BASE,
        "config": {"unique": N_UNIQUE, "duplicates": N_DUP, "concurrency": CONCURRENCY},
        "elapsed_seconds": round(elapsed, 2),
        "requests": len(results),
        "status_counts": {str(code): statuses.count(code) for code in sorted(set(statuses))},
        "queued": queued,
        "duplicates": duplicates,
        "throttled_429": throttled,
        "server_errors": errors,
        "cooldown_skips": cooldown_skips,
        "queue_stats": final_stats,
        "journal_mode": journal_mode,
        "consumer_catch_up_seconds": catch_up_seconds,
        "consumer_locked_errors": locked_errors,
        "checks": {
            "no_event_loss": no_event_loss,
            "all_unique_accepted": all_unique_accepted,
            "all_duplicates_deduplicated": all_dups_deduplicated,
            "persisted_all_unique": persisted_total == N_UNIQUE,
            "no_5xx": errors == 0,
            "consumer_caught_up": final_stats.get("pending", 0) == 0 and final_stats.get("done", 0) == N_UNIQUE,
            "no_sqlite_lock_errors": locked_errors == 0,
        },
    }
    JSON_OUT.parent.mkdir(parents=True, exist_ok=True)
    JSON_OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# 事件网关高频 POST 压测报告",
        "",
        f"> 生成时间：{stamp}；目标：{BASE}/events/ingest。",
        "> 口径：事件本身进 SQLite 持久化队列并按 event_id 去重；60 秒冷却只限制 `trigger_proactive` 巡检触发，不丢事件。",
        "",
        "## 1. 配置与结果",
        "",
        "| 项 | 值 |",
        "|---|---|",
        f"| 唯一事件 / 重复事件 / 并发 | {N_UNIQUE} / {N_DUP} / {CONCURRENCY} |",
        f"| 请求总数 / 耗时 | {len(results)} / {elapsed:.2f}s |",
        f"| 新入队 / 去重拒绝 / 背压 429 | {queued} / {duplicates} / {throttled} |",
        f"| 5xx 或连接错误 | {errors} |",
        f"| 触发冷却跳过（仅巡检） | {cooldown_skips} |",
        f"| 队列终态（消费追平后） | {json.dumps(final_stats, ensure_ascii=False)} |",
        f"| 消费追平耗时 / SQLite locked 错误 | {catch_up_seconds:.2f}s / {locked_errors} |",
        f"| SQLite journal_mode | {journal_mode}（WAL + busy_timeout=5000） |",
        "",
        "## 2. 验收判定",
        "",
        "| 检查 | 结果 |",
        "|---|---|",
        f"| 无事件丢失（queued+duplicate+429 == 请求总数） | {'PASS' if no_event_loss else 'FAIL'} |",
        f"| 唯一事件全部入队 | {'PASS' if all_unique_accepted else 'FAIL'} |",
        f"| 重复 event_id 全部去重 | {'PASS' if all_dups_deduplicated else 'FAIL'} |",
        f"| 持久化终态覆盖全部唯一事件（pending+done={persisted_total}） | {'PASS' if persisted_total == N_UNIQUE else 'FAIL'} |",
        f"| 无 5xx | {'PASS' if errors == 0 else 'FAIL'} |",
        f"| 消费追平（pending→0、done={N_UNIQUE}） | {'PASS' if report['checks']['consumer_caught_up'] else 'FAIL'} |",
        f"| 入队+消费并发无 database is locked | {'PASS' if locked_errors == 0 else 'FAIL'} |",
        "",
        "## 3. 边界说明",
        "",
        "- 队列满时返回 429（背压）而非静默丢弃；调用方须重试。小容量 429 + 同 `event_id` 重试去重 + 消费后恢复由 `tests/test_event_queue.py` 锁定。",
        "- 本压测的终态是**等待后台 worker 消费追平后**读取：入队与消费并发执行，断言无 `database is locked`、无 5xx、pending→0 且 done 覆盖全部唯一事件；单测另锁定并发入队+消费的线程安全（`asyncio.Queue` 跨线程投递已改为 `call_soon_threadsafe`）。",
        "- 触发冷却只作用于主动巡检；同一批次 `trigger_proactive=true` 的多数请求返回 skipped，但事件均已入队。",
        "- 服务重启后 `PersistentEventQueue.recover()` 把 pending 事件重新入队，**只恢复队列消费与审计留痕，不重放主动巡检**；重启恢复与 TTL 清理由 `tests/test_event_queue.py` 锁定。",
        "- 去重表按 `AI_EVENT_QUEUE_TTL_HOURS`（默认 168 小时）清理 `done` 行，pending 永不清理；超 TTL 后同 `event_id` 视为新事件，下游审计须自带幂等。",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"压测完成：{REPORT}")
    return 0 if all(report["checks"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
