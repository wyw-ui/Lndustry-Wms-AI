""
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
    assert state["question"] == ""


def test_max_missing_limit():
    state = build_form_state("item_sku", {})
    max_missing = len(state["missing"]) if state["missing"] else 0
    assert max_missing >= 1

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
    ""

    async def chat(self, messages, options=None):
        return {"message": {"content": "{}"}}


def test_extract_fields_fills_detail_without_format_error():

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


class _ItemSkuFakeClient:
    ""

    async def chat(self, messages, options=None):
        return {"message": {"content": '{"Name":"IPHONE"}'}}


def test_item_sku_extracts_name_and_spec_without_fake_category():
    got = asyncio.run(
        extract_fields("item_sku", "我要新增个物料，手机，IPHONE", _ItemSkuFakeClient())
    )
    assert got.get("Name") == "手机"
    assert got.get("Spec") == "IPHONE"
    assert "CategoryId" not in got


def test_item_sku_name_with_connector_word_is_not_polluted():
    got = asyncio.run(
        extract_fields(
            "item_sku",
            "我要新增个物料，名称是测试手机，规格是IPHONE，编码是AI-TEST-PHONE-9",
            _ItemSkuFakeClient(),
        )
    )
    assert got.get("Name") == "测试手机"
    assert got.get("Spec") == "IPHONE"
    assert got.get("Code") == "AI-TEST-PHONE-9"


def test_item_sku_keeps_explicit_code():
    got = asyncio.run(
        extract_fields(
            "item_sku",
            "新建物料，名称小米，编码MI-14，型号XIAOMI14",
            _ItemSkuFakeClient(),
        )
    )
    assert got.get("Name") == "小米"
    assert got.get("Code") == "MI-14"
    assert got.get("Spec") == "XIAOMI14"


class _CategoryReplyFakeClient:
    ""

    async def chat(self, messages, options=None):
        return {"message": {"content": '{"Name":"分类选择电器","CategoryId":"电器"}'}}


def test_item_sku_category_reply_does_not_overwrite_name():
    got = asyncio.run(
        extract_fields("item_sku", "分类选择电器", _CategoryReplyFakeClient())
    )
    assert got.get("CategoryId") == "电器"
    assert "Name" not in got
    assert "Spec" not in got


def test_recheck_order_create_is_blocked_with_business_reason():
    state = build_form_state("recheck_order", {})
    assert state.get("error")
    assert "自动生成" in state["error"]


def test_item_sku_code_is_optional():
    state = build_form_state("item_sku", {"Name": "手机"})
    keys = {m["key"] for m in state["missing"]}
    assert "Code" not in keys
    assert "CategoryId" in keys


def test_item_sku_update_name_with_change_connector():
    got = asyncio.run(
        extract_fields(
            "item_sku",
            "名称改成AI-FE-TEST修改手机",
            _ItemSkuFakeClient(),
        )
    )
    assert got.get("Name") == "AI-FE-TEST修改手机"
    assert "改成" not in str(got.get("Name"))


if __name__ == "__main__":
    passed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
            passed += 1
    print(f"===== {passed} PASS =====")
