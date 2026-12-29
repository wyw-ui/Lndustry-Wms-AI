""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from datetime import datetime, timedelta

from app.adapters.sql_adapter import SqlAdapter
from app.config import BASE_DIR, load_adapter, load_dotenv
from app.tools.algorithm_tools import register_algorithm_tools
from app.tools.inventory_tools import build_inventory_tools

load_dotenv()


def _adapter() -> SqlAdapter:
    return SqlAdapter(load_adapter())


def test_analysis_movements_exposes_warehouse_id() -> None:
    movements = _adapter().analysis_movements(
        since=datetime.now() - timedelta(weeks=8)
    )
    assert movements
    assert all(movement.warehouse_id is not None for movement in movements)


def test_suggest_reslot_keeps_samples_for_any_warehouse_argument(monkeypatch) -> None:
    # 第 58 轮 P0-C：生产默认多层未标定 fail_closed；本用例显式回退 warn 验证跨仓样本保留。
    import app.tools.algorithm_tools as at

    orig = at.algorithm_section
    monkeypatch.setattr(
        at, "algorithm_section",
        lambda section: (
            {**orig(section), "asrs_uncalibrated_policy": "warn"}
            if section == "reslot" else orig(section)
        ),
    )
    # 离线样例库为静态快照（max_day=2026-12-23）：8 周窗口若跟随 datetime.now()
    # 会随日期推进逐条滑出历史样本，导致 >=100 的时间相关假失败。
    # 用 decision_time()（算法历史回放唯一时间入口）固定到样例快照时点，保持断言强度。
    monkeypatch.setattr(at, "decision_time", lambda: datetime(2026, 12, 23, 12, 0, 0))
    adapter = _adapter()
    registry = register_algorithm_tools(build_inventory_tools(adapter), adapter)
    for warehouse_code in (None, "ck1", "ck2", "WRONG"):
        arguments = {"warehouse_code": warehouse_code} if warehouse_code else {}
        outcome = asyncio.run(registry.call("suggest_reslot", arguments))
        assert outcome["ok"] is True
        data = outcome["data"]
        assert data["data_quality"]["movement_count"] >= 100
        assert data["suggestions"]


def test_mock_api_positive_chain_passes() -> None:
    completed = subprocess.run(
        [sys.executable, "scripts/verify_api_mock.py"],
        cwd=str(BASE_DIR),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    result = json.loads(completed.stdout)
    assert result["PASS"] is True
    assert result["execution"]["status"] == "executed"
    assert result["execution"]["detail"]["business_write"] is True
    assert result["execution"]["detail"]["body_code"] == 200
    assert result["final_status"] == "executed"
