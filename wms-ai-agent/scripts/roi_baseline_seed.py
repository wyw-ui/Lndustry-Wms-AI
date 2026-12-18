"""用真实快照生成仿真口径的成对基线，供 ROI 看板验证计算链路。

重要：写入的 source=simulation，只代表策略对比，不代表真实执行收益。
真实执行收益必须由业务在审批执行前后登记 source=real_execution。
"""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

from app.analytics.baseline import BaselineStore  # noqa: E402
from app.adapters.sql_adapter import SqlAdapter  # noqa: E402
from app.config import load_adapter, load_dotenv  # noqa: E402
from app.simulation.engine import run_simulation  # noqa: E402

load_dotenv()


def _run(adapter: SqlAdapter, **scenario) -> dict:
    return run_simulation(
        orders=adapter.pending_outbound_orders(limit=200),
        locations=adapter.list_locations(limit=500),
        devices=adapter.device_records(),
        calibration={"meters_per_grid": 2.5, "walk_speed_m_per_min": 50, "pick_minutes_per_stop": 1},
        **scenario,
    )


def main() -> None:
    run_id = uuid.uuid4().hex[:12]
    adapter = SqlAdapter(load_adapter())
    baseline_path = _run(adapter, wave_strategy="AUTO", routing_strategy="NEAREST", seed=42)
    route_case = _run(adapter, wave_strategy="AUTO", routing_strategy="S_SHAPE", seed=42)
    wave_case = _run(adapter, wave_strategy="SAVINGS", routing_strategy="NEAREST", seed=42)

    store = BaselineStore()
    store.initialize()
    written = []
    for prefix, before, after in (
        ("pick_path", baseline_path, route_case),
        ("wave", baseline_path, wave_case),
    ):
        left = before["metrics"]["total_distance_grids"]
        right = after["metrics"]["total_distance_grids"]
        if left and right is not None:
            metric, unit = f"{prefix}_distance", "坐标格"
        else:
            # 真实订单集中在少数库位时距离为 0，退化用完工分钟作仿真成对指标
            left, right = before["metrics"]["makespan_minutes"], after["metrics"]["makespan_minutes"]
            metric, unit = f"{prefix}_minutes", "分钟"
        if not left or right is None:
            continue
        store.add(
            metric=metric, before_value=left, after_value=right,
            source="simulation", unit=unit, biz_no=run_id,
            note=f"仿真口径：{before['scenario']['wave_strategy']}/{before['scenario']['routing_strategy']} "
                 f"对比 {after['scenario']['wave_strategy']}/{after['scenario']['routing_strategy']}；非真实执行收益",
        )
        written.append({"metric": metric, "before": left, "after": right, "unit": unit})
    print(json.dumps({
        "run_id": run_id,
        "written": written,
        "note": "source=simulation，仅验证 ROI 计算链路，不是真实节省金额",
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
