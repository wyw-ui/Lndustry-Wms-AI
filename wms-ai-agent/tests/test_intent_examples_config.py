"""意图样例库配置与 14B 兼容性回归测试。

背景：切到 qwen2.5:14b 后发现"每个仓库各有多少库存"被稳定误判为
query_inventory。根因不是模型，而是 _build_prompt 硬编码只展示前 6 条样例，
后加的区分样例被截掉。本测试固化两条规则：
1. 样例展示条数由配置驱动，默认值足够覆盖 14B 所需的区分样例；
2. inventory_summary 必须包含按仓库汇总的问法，query_inventory 保留按物料明细。
"""
from __future__ import annotations

from pathlib import Path

import yaml

from app.agent.intent_router import _build_prompt, _load_config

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
