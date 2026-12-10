import pytest

from app.adapters.sql_adapter import SqlAdapter
from app.config import BASE_DIR, AdapterConfig
from app.domain.ports import AdapterError

CONFIG_PATH = BASE_DIR / "config" / "adapters" / "admin_net_wms.yaml"


@pytest.fixture(scope="module")
def adapter() -> SqlAdapter:
    return SqlAdapter(AdapterConfig.from_yaml(CONFIG_PATH), connection_kwargs={})


def test_query_inventory_uses_yaml_mapping_and_parameters(adapter):
    sql, params = adapter.build_sql(
        "query_inventory",
        {"sku_code": "电机", "warehouse_code": "ck1", "limit": 7},
    )
    assert sql.startswith("SELECT")
    assert "LIMIT %s" in sql
    assert adapter.config.tables["inventory"] in sql
    assert adapter.config.tables["sku"] in sql
    assert "电机" not in sql
    assert params.count("电机") == 2
    assert "ck1" in params
    assert params[-1] == 7


def test_user_input_never_concatenated_into_sql(adapter):
    payload = "x' OR 1=1 --"
    sql, params = adapter.build_sql("query_inventory", {"sku_code": payload})
    assert payload not in sql
    assert payload in params
    assert sql.count("%s") == len(params)


def test_summary_and_movement_queries(adapter):
    sql, params = adapter.build_sql("inventory_summary", {"warehouse_code": "ck1"})
    assert "COUNT(DISTINCT" in sql
    assert "COALESCE(SUM" in sql
    assert params == ["ck1"]

    sql, params = adapter.build_sql("stock_movements", {"sku_code": "电机", "limit": 3})
    assert "ORDER BY" in sql
    assert params[0] == "电机" and params[1] == "电机" and params[-1] == 3


def test_limit_is_clamped(adapter):
    _sql, params = adapter.build_sql("query_inventory", {"limit": 99999})
    assert params[-1] == 200


def test_unknown_query_raises(adapter):
    with pytest.raises(Exception):
        adapter.build_sql("not_exist", {})


def test_inventory_summary_empty_rows_must_not_become_zero(adapter, monkeypatch):
    monkeypatch.setattr(adapter, "_fetchall", lambda query, filters: [])
    with pytest.raises(AdapterError, match="inventory_summary"):
        adapter.inventory_summary()


def test_inventory_summary_keeps_real_row_values(adapter, monkeypatch):
    row = {
        "total_items": 10,
        "total_skus": 7,
        "total_warehouses": 3,
        "on_hand_qty": "1810.0000",
        "frozen_qty": "100",
        "locked_qty": "100",
        "available_qty": "1610.0000",
    }
    monkeypatch.setattr(adapter, "_fetchall", lambda query, filters: [row])
    summary = adapter.inventory_summary()
    assert summary.total_items == 10
    assert str(summary.available_qty) == "1610.0000"
