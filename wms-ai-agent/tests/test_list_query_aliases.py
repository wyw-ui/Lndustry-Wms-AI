"""Coverage tests for every WMS menu's natural-language list questions."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

yaml = pytest.importorskip("yaml")

from app.agent.intent_router import _apply_guardrails  # noqa: E402
from app.agent.orchestrator import (  # noqa: E402
    _extract_list_keyword,
    _infer_list_entity,
)
from app.config import BASE_DIR  # noqa: E402

CATALOG_PATH = BASE_DIR / "config" / "entity_catalog.yaml"
FORMS_PATH = BASE_DIR / "config" / "form_definitions.yaml"
INTENT_PATH = BASE_DIR / "config" / "intent_examples.yaml"
ALIASES_PATH = BASE_DIR / "config" / "list_query_aliases.yaml"


def _load(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), path
    return data


def test_every_catalog_entity_has_query_rule() -> None:
    catalog_entities = set((_load(CATALOG_PATH).get("entities") or {}).keys())
    alias_entities = {str(rule.get("entity") or "") for rule in _load(ALIASES_PATH).get("rules") or []}
    assert catalog_entities == alias_entities


def test_configured_examples_infer_correct_entity() -> None:
    checked = 0
    for rule in _load(ALIASES_PATH).get("rules") or []:
        entity = str(rule.get("entity") or "")
        for question in rule.get("examples") or []:
            assert _infer_list_entity(str(question)) == entity, question
            checked += 1
    assert checked >= 145


def test_generated_variants_for_every_menu() -> None:
    catalog = _load(CATALOG_PATH).get("entities") or {}
    forms = _load(FORMS_PATH).get("forms") or {}
    for entity, spec in catalog.items():
        title = str((forms.get(entity) or {}).get("title") or (spec or {}).get("title") or entity)
        questions = [
            f"有哪些{title}",
            f"{title}列表",
            f"列出所有{title}",
            f"当前配置的{title}有哪些",
            f"查一下{title}清单",
        ]
        for question in questions:
            assert _infer_list_entity(question) == entity, (entity, question)


def test_keyword_extraction_from_question() -> None:
    cases = [
        ("查一下编号为AI-ZONE-TEST的库区", "zone", "AI-ZONE-TEST"),
        ("名称包含电机的物料", "item_sku", "电机"),
        ("编码为dq的物料分类", "item_category", "dq"),
        ("单号为AI-RK-001的入库单", "inbound_order", "AI-RK-001"),
        ("查询AI-RK-001的入库单", "inbound_order", "AI-RK-001"),
    ]
    for question, entity, expected in cases:
        assert _extract_list_keyword(question, entity) == expected, question


def test_generic_list_guardrail_overrides_wrong_classifier() -> None:
    config = _load(INTENT_PATH)
    available = [
        "list_records",
        "suggest_waves",
        "suggest_locations",
        "suggest_pick_path",
        "wms_recommend_putaway",
        "wms_recommend_pick",
        "query_inventory",
    ]
    checked = 0
    for rule in _load(ALIASES_PATH).get("rules") or []:
        for question in (rule.get("examples") or [])[:2]:
            tool, name = _apply_guardrails(str(question), "suggest_waves", config, available)
            assert tool == "list_records", (question, tool, name)
            checked += 1
    assert checked >= 58


def test_guardrail_does_not_capture_special_location_flows() -> None:
    config = _load(INTENT_PATH)
    available = [
        "list_records",
        "suggest_locations",
        "suggest_pick_path",
        "wms_recommend_putaway",
        "wms_recommend_pick",
    ]
    question = "物料 AI-MOTOR-01 推荐上架库位"
    tool, _ = _apply_guardrails(question, "suggest_waves", config, available)
    assert tool == "suggest_locations"
