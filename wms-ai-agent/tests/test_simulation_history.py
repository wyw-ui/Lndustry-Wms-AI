"""仿真回放存储测试：验证 run_id、上限淘汰、按 id 回放。"""
from app.simulation.history import SimulationHistory


def test_save_and_replay():
    h = SimulationHistory()
    run_id = h.save("run", {"metrics": {"makespan_minutes": 10}}, {"wave_strategy": "AUTO"})
    record = h.get(run_id)
    assert record is not None
    assert record["run_id"] == run_id
    assert record["kind"] == "run"
    assert record["payload"]["metrics"]["makespan_minutes"] == 10
    assert record["scenario"]["wave_strategy"] == "AUTO"


def test_missing_id_returns_none():
    assert SimulationHistory().get("not-exist") is None


def test_history_is_bounded():
    h = SimulationHistory(max_runs=3)
    ids = [h.save("run", {"i": i}, {}) for i in range(5)]
    items = h.list()
    assert len(items) == 3
    assert items[0]["run_id"] == ids[-1]  # 最新在前
    assert h.get(ids[0]) is None  # 最旧被淘汰


def test_list_returns_metadata_only():
    h = SimulationHistory()
    h.save("compare", {"baseline": {"x": 1}, "candidate": {"y": 2}}, {"a": 1})
    item = h.list()[0]
    assert "payload" not in item  # 列表不返回大对象
    assert item["kind"] == "compare"
