"""架构铁律守护：domain/ 与 agent/ 不得出现任何具体 WMS 结构名。"""
from pathlib import Path

FORBIDDEN = ("wms_inventory", "admin_wms", "wms_item_sku", "wms_location", "wms_warehouse")


def test_domain_and_agent_are_source_agnostic():
    base = Path(__file__).resolve().parents[1] / "app"
    files = (
        list((base / "domain").glob("*.py"))
        + list((base / "agent").glob("*.py"))
        + list((base / "algorithms").glob("*.py"))
        + list((base / "tools").glob("intelligence_tools.py"))
    )
    assert files
    for path in files:
        text = path.read_text(encoding="utf-8")
        for token in FORBIDDEN:
            assert token not in text, f"{path} 出现具体结构名 {token}"


def test_adapter_config_holds_concrete_mapping():
    from app.config import BASE_DIR, AdapterConfig

    config = AdapterConfig.from_yaml(BASE_DIR / "config" / "adapters" / "admin_net_wms.yaml")
    assert "wms_inventory" in config.tables.values()
    assert config.connection_env["password"] == "DB_PASSWORD"


def test_second_adapter_can_be_swapped_without_code_change():
    from app.adapters.sql_adapter import SqlAdapter
    from app.config import BASE_DIR, AdapterConfig

    config = AdapterConfig.from_yaml(BASE_DIR / "config" / "adapters" / "example_other_wms.yaml")
    assert config.name == "example_other_wms"
    assert all(name.startswith("t_") for name in config.tables.values())
    adapter = SqlAdapter(config, connection_kwargs={})
    sql, _params = adapter.build_sql("query_inventory", {"sku_code": "x"})
    assert "t_stock" in sql and "wms_inventory" not in sql
