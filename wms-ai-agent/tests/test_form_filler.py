"""对话式表单引擎确定性逻辑测试（不依赖 LLM）。"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.agent.form_filler import (  # noqa: E402
    build_form_state, list_forms, _field_value_present,
    _extract_detail_rows, extract_fields,
)


def test_config_loaded():
    forms = list_forms()
    keys = {f["key"] for f in forms}
    assert "inbound_order" in keys
    assert "outbound_order" in keys
    assert "item_sku" in keys
    assert len(forms) >= 6


def test_new_form_missing_required():
    state = build_form_state("inbound_order", {})
    assert state["ready"] is False
    keys = {m["key"] for m in state["missing"]}
    assert "WarehouseId" in keys
    assert "Details" in keys
    assert "仓库" in state["question"] or "哪个仓库" in state["question"]


def test_defaults_applied():
    state = build_form_state("inbound_order", {"WarehouseId": "1", "Details": [{"SkuId": "X", "ExpectQty": 1}]})
    # Type 有默认 1，NeedQc 有默认 true，都不应再追问
    missing_keys = {m["key"] for m in state["missing"]}
    assert "Type" not in missing_keys
    assert "NeedQc" not in missing_keys
    assert state["values"].get("Type") == "1"
    assert state["values"].get("NeedQc") is True


def test_ready_when_all_required():
    state = build_form_state(
        "inbound_order",
        {"WarehouseId": "1", "Details": [{"SkuId": "AI-BATTERY-01", "ExpectQty": 100}]},
    )
    assert state["ready"] is True
    assert state["missing"] == []
    assert state["question"] == ""  # 无缺失，无需追问；前端据此弹预览


def test_max_missing_limit():
    state = build_form_state("item_sku", {})
    max_missing = len(state["missing"]) if state["missing"] else 0
    assert max_missing >= 1
    # question 只列前几项
    numbered = sum(1 for line in state["question"].split("\n") if line.strip()[:2] in ("1.", "2.", "3."))
    assert numbered <= 3


def test_field_value_present():
    assert _field_value_present("x")
    assert not _field_value_present("")
    assert not _field_value_present(None)
    assert _field_value_present([1])
    assert not _field_value_present([])


def test_detail_fallback_extraction():
    field = {
        "key": "Details",
        "type": "detail_list",
        "item_fields": [
            {"key": "SkuCode", "type": "lookup", "lookup": "sku"},
            {"key": "ExpectQty", "type": "number"},
            {"key": "BatchNo", "type": "text"},
        ],
    }
    rows = _extract_detail_rows(field, "入到仓库1，物料AI-BATTERY-01 100个")
    assert len(rows) == 1
    assert rows[0]["SkuCode"] == "AI-BATTERY-01"
    assert rows[0]["ExpectQty"] == 100


class _FakeClient:
    """返回空 JSON，模拟 LLM 漏抽明细的场景。"""

    async def chat(self, messages, options=None):
        return {"message": {"content": "{}"}}


def test_extract_fields_fills_detail_without_format_error():
    # 提示词含示例 JSON 花括号，str.format 会 KeyError；这里保证修复后不回归
    got = asyncio.run(extract_fields("inbound_order", "物料AI-BATTERY-01 100个", _FakeClient()))
    assert got.get("Details")
    assert got["Details"][0]["SkuId"] == "AI-BATTERY-01"
    assert got["Details"][0]["ExpectQty"] == 100


def test_detail_fallback_movement_locations():
    field = {
        "key": "Details",
        "type": "detail_list",
        "item_fields": [
            {"key": "LocationId", "type": "lookup", "lookup": "location"},
            {"key": "TargetLocationId", "type": "lookup", "lookup": "location"},
        ],
    }
    rows = _extract_detail_rows(field, "从AI-LOC-01移到AI-LOC-03")
    assert len(rows) == 1
    assert rows[0]["LocationId"] == "AI-LOC-01"
    assert rows[0]["TargetLocationId"] == "AI-LOC-03"


def test_warehouse_lookup_fallback():
    got = asyncio.run(
        extract_fields("inbound_order", "入到仓库1，物料AI-BATTERY-01 100个", _FakeClient())
    )
    assert got.get("WarehouseId") == "仓库1"
    assert got.get("Details")[0]["ExpectQty"] == 100


if __name__ == "__main__":
    passed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
            passed += 1
    print(f"===== {passed} PASS =====")
