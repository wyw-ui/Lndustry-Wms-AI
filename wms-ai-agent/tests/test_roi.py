"""ROI 看板测试：验证只用真实审计数据、执行率口径、无基线时收益为空。"""
from app.analytics.roi import compute_roi


class FakeStore:
    def __init__(self, rows: list[dict]) -> None:
        self._rows = rows

    def list(self, status, limit):
        return self._rows[:limit]


def _row(status: str, suggestion_type: str, content: dict | None = None, execution_result: str = "") -> dict:
    return {
        "status": status,
        "suggestion_type": suggestion_type,
        "content": content or {},
        "execution_result": execution_result,
    }


def test_execution_rate_excludes_pending_from_denominator():
    rows = [
        _row("executed", "suggest_waves"),
        _row("rejected", "suggest_waves"),
        _row("pending", "suggest_pick_path"),
        _row("pending", "detect_anomalies"),
    ]
    data = compute_roi(FakeStore(rows))  # type: ignore
    assert data["available"]["total_suggestions"] == 4
    assert data["available"]["execution_rate"] == 0.5  # 1 执行 / 2 已结论
    assert "不计入真实执行数" in data["available"]["execution_rate_basis"]


def test_no_decided_suggestions_yields_null_rate():
    data = compute_roi(FakeStore([_row("pending", "suggest_waves")]))  # type: ignore
    assert data["available"]["execution_rate"] is None


def test_baseline_dependent_metrics_are_explicitly_null():
    data = compute_roi(FakeStore([_row("executed", "suggest_pick_path")]))  # type: ignore
    unavailable = {item["metric"]: item for item in data["unavailable"]}
    assert "pick_path_saving_pct" in unavailable
    assert unavailable["pick_path_saving_pct"]["value"] is None
    assert unavailable["pick_path_saving_pct"]["reason"]
    assert unavailable["roi_amount"]["value"] is None
    assert data["data_source"]["has_baseline_pairs"] is False


def test_high_risk_stockout_counted_from_real_content():
    content = {
        "data": [
            {"sku_code": "SKU-A", "risk_level": "高"},
            {"sku_code": "SKU-A", "risk_level": "高"},  # 同一物料只算一次
            {"sku_code": "SKU-B", "risk_level": "中"},
        ]
    }
    data = compute_roi(FakeStore([_row("pending", "predict_stockout", content)]))  # type: ignore
    assert data["available"]["high_risk_stockout_skus"] == 1
    assert data["available"]["stockout_risk_level_distribution"]["高"] == 2
    assert data["available"]["stockout_risk_level_distribution"]["中"] == 1


def test_type_and_status_distribution_present():
    rows = [
        _row("executed", "suggest_waves"),
        _row("pending", "suggest_waves"),
        _row("rejected", "detect_anomalies"),
    ]
    data = compute_roi(FakeStore(rows))  # type: ignore
    assert data["available"]["type_distribution"]["suggest_waves"] == 2
    assert data["available"]["status_distribution"]["rejected"] == 1
