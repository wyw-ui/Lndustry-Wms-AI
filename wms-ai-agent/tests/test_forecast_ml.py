"""ML 预测 + 外部因子的契约测试：验证无伪造数据、可降级、可回测。"""
from datetime import datetime, timedelta
from decimal import Decimal

from app.domain.models import StockMovement
from app.forecast.external_factors import FactorConfig, load_factors, factor_vector
from app.forecast.ml_forecast import backtest_and_forecast


def test_external_factors_missing_returns_neutral(tmp_path):
    cfg = FactorConfig(enabled=True, csv_path=str(tmp_path / "missing.csv"), http_url="",
                       http_token="", lookback_days=180)
    factors = load_factors(cfg, datetime(2026, 12, 21).date())
    assert factors == {}
    vector, source = factor_vector(datetime(2026, 12, 21).date(), factors)
    assert vector == [1.0, 1.0, 1.0, 1.0]
    assert source == "fallback"


def test_external_factors_csv_loaded(tmp_path):
    csv_file = tmp_path / "factors.csv"
    csv_file.write_text("date,promotion,holiday,weather,shutdown\n2026-12-21,1.5,1,1,0.8\n", encoding="utf-8")
    cfg = FactorConfig(enabled=True, csv_path=str(csv_file), http_url="", http_token="", lookback_days=180)
    factors = load_factors(cfg, datetime(2026, 12, 21).date())
    vector, source = factor_vector(datetime(2026, 12, 21).date(), factors)
    assert vector == [1.5, 1.0, 1.0, 0.8]
    assert source == "external"


def test_ml_backtest_degrades_when_history_insufficient():
    movements = [
        StockMovement(id=1, sku_id=1, quantity=Decimal("5"),
                      movement_type="SALES_OUT", direction=2,
                      occurred_at=datetime(2026, 12, 20))
    ]
    result = backtest_and_forecast(
        movements, 1, datetime(2026, 12, 21), 14,
        factor_cfg={"enabled": False},
        model_cfg={"enabled": True, "min_train_days": 45, "holdout_days": 14},
    )
    assert result["status"] == "insufficient"


def test_ml_backtest_produces_metrics_with_sufficient_history():
    base = datetime(2026, 12, 21)
    movements = []
    for index in range(120):
        day = base - timedelta(days=index)
        movements.append(
            StockMovement(
                id=index, sku_id=1, quantity=Decimal(10 + (index % 7) * 2),
                movement_type="SALES_OUT", direction=2, occurred_at=day,
            )
        )
    result = backtest_and_forecast(
        movements, 1, base, 14,
        factor_cfg={"enabled": False},
        model_cfg={"enabled": True, "min_train_days": 45, "holdout_days": 14},
    )
    assert result["status"] == "ok"
    assert result["model"] in {"ridge", "lightgbm"}
    assert result["mape"] >= 0 and result["wmape"] >= 0
    assert result["forecast_qty"] > 0
    assert "留出" in result["method"]
