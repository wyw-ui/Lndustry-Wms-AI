""
from __future__ import annotations

from pathlib import Path

import yaml

from app.agent.intent_router import _apply_guardrails, _build_prompt, _load_config

CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "intent_examples.yaml"


def test_max_examples_is_config_driven():
    config = _load_config()
    assert config is not None
    settings = config.get("settings") or {}
    assert int(settings.get("max_examples_per_tool", 0)) >= 20


def test_prompt_includes_distinguishing_examples():
    config = _load_config()
    assert config is not None
    prompt = _build_prompt(
        config,
        "每个仓库各有多少库存",
        ["inventory_summary", "query_inventory"],
    )
    assert "每个仓库各有多少库存" in prompt
    assert "每个物料各有多少库存" in prompt
    assert "查一下库存数量" in prompt


def test_prompt_honors_custom_limit():
    config = {
        "settings": {"max_examples_per_tool": 2},
        "tools": {"inventory_summary": ["一", "二", "三"]},
    }
    prompt = _build_prompt(config, "测试", ["inventory_summary"])
    assert "一、二" in prompt
    assert "三" not in prompt


def test_config_has_warehouse_summary_examples():
    raw = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    summary = [str(x) for x in raw["tools"]["inventory_summary"]]
    warehouse_examples = [x for x in summary if "仓库" in x]
    assert len(warehouse_examples) >= 3
    assert any("每个仓库" in x for x in warehouse_examples)


def test_config_keeps_material_detail_examples():
    raw = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    detail = [str(x) for x in raw["tools"]["query_inventory"]]
    assert any("每种物料" in x for x in detail)
    assert any("每个物料" in x for x in detail)


def test_guardrail_routes_sku_putaway_question_to_location_advice():
    config = _load_config()
    assert config is not None
    tools = ["suggest_locations", "wms_recommend_putaway"]
    tool, name = _apply_guardrails(
        "物料 AI-MOTOR-01 推荐上架库位",
        "wms_recommend_putaway",
        config,
        tools,
    )
    assert tool == "suggest_locations"
    assert name == "sku_location_advice"


def test_guardrail_keeps_real_inbound_order_on_final_putaway():
    config = _load_config()
    assert config is not None
    tools = ["suggest_locations", "wms_recommend_putaway"]
    tool, name = _apply_guardrails(
        "入库单876256749105221上架放哪个库位",
        "suggest_locations",
        config,
        tools,
    )
    assert tool == "wms_recommend_putaway"
    assert name == "inbound_final_putaway"
