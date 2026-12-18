"""仿真结果回放存储（进程内，有上限）。

仅保存仿真输出（只读推演结果），不写 WMS、不写审计库。进程重启后历史清空——
这是内部测试台的预期行为，长期留档需另行导出。
"""
from __future__ import annotations

import threading
import uuid
from typing import Any

MAX_RUNS = 50


class SimulationHistory:
    def __init__(self, max_runs: int = MAX_RUNS) -> None:
        self._max = max_runs
        self._runs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def save(self, kind: str, payload: dict[str, Any], scenario: dict[str, Any]) -> str:
        run_id = uuid.uuid4().hex[:12]
        record = {
            "run_id": run_id,
            "kind": kind,
            "scenario": scenario,
            "payload": payload,
        }
        with self._lock:
            self._runs[run_id] = record
            while len(self._runs) > self._max:
                oldest = next(iter(self._runs))
                self._runs.pop(oldest, None)
        return run_id

    def get(self, run_id: str) -> dict[str, Any] | None:
        with self._lock:
            record = self._runs.get(run_id)
            return dict(record) if record else None

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "run_id": item["run_id"],
                    "kind": item["kind"],
                    "scenario": item["scenario"],
                }
                for item in reversed(list(self._runs.values()))
            ]
