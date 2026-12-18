"""ROI 成对基线测试：真实执行基线才计入收益，仿真基线单独标注。"""
import pytest

from app.analytics.baseline import BaselineStore
from app.analytics.roi import compute_roi


class FakeAuditStore:
    def list(self, status, limit):
        return []


class FakeBaselineStore:
    def __init__(self, rows):
        self.rows = rows

    def pairs(self):
        return self.rows


def test_real_execution_baseline_fills_saving_pct():
    baseline = FakeBaselineStore([
        {"metric": "pick_path_distance", "before_value": "100", "after_value": "80", "source": "real_execution"},
        {"metric": "wave_distance", "before_value": "200", "after_value": "150", "source": "simulation"},
    ])
    data = compute_roi(FakeAuditStore(), baseline)
    available = data["available"]
    assert available["pick_path_saving_pct"] == 20.0
    assert available["real_execution_saving_pct"] == {"pick_path_saving_pct": 20.0}
    assert available["simulation_saving_pct"] == {"wave_distance_saving_pct": 25.0}
    assert data["data_source"]["has_baseline_pairs"] is True
    assert all(item["metric"] != "pick_path_saving_pct" for item in data["unavailable"])
    assert any(item["metric"] == "wave_distance_saving_pct" for item in data["unavailable"])


def test_higher_is_better_metric_uses_inverted_formula():
    baseline = FakeBaselineStore([
        {"metric": "slotting_turnover", "before_value": 10, "after_value": 13, "source": "real_execution"},
    ])
    data = compute_roi(FakeAuditStore(), baseline)
    assert data["available"]["slotting_gain"] == 30.0


def test_baseline_store_rejects_invalid_pairs():
    store = BaselineStore()
    with pytest.raises(ValueError, match="大于 0"):
        store.add("pick_path_distance", 0, 10, "real_execution")
    with pytest.raises(ValueError, match="source"):
        store.add("pick_path_distance", 10, 8, "guess")
