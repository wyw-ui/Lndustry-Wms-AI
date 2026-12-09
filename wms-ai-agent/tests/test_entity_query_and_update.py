"""全菜单问答(list_records) 与表单修改(update) 的确定性逻辑测试。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.form_filler import (  # noqa: E402
    build_form_state,
    detect_form_mode,
    extract_update_keyword,
)
from app.agent.render import _render_list_records, render_query_answer  # noqa: E402
from app.tools.entity_tools import (  # noqa: E402
    _field_to_column,
    entity_names,
    entity_titles,
    lookup_record,
)


def test_entity_catalog_covers_all_menus():
    names = entity_names()
    assert len(names) >= 28
    for key in ["warehouse", "zone", "location", "brand", "device", "inbound_order",
                "outbound_order", "stock_transfer", "check_order", "inventory_sn"]:
        assert key in names
    assert entity_titles().get("zone") == "库区"


def test_field_to_column_mapping():
    assert _field_to_column("WarehouseId") == "warehouse_id"
    assert _field_to_column("DeviceCode") == "device_code"
    assert _field_to_column("NeedQc") == "need_qc"
    assert _field_to_column("Priority") == "priority"


def test_detect_form_mode():
    assert detect_form_mode("我要新建一个库区") == "create"
    assert detect_form_mode("修改库区A01的名称") == "update"
    assert detect_form_mode("把品牌西门子改成西门子2") == "update"
    assert detect_form_mode("新建设备") == "create"
    assert detect_form_mode("有哪些设备") == "create"  # 查询不是修改


def test_extract_update_keyword_variants():
    class _NoLlm:
        def chat(self, *args, **kwargs):
            raise AssertionError("确定性规则不应调用 LLM")

    client = _NoLlm()
    assert extract_update_keyword("修改库区A01，名称改成AI测试库区", client) == "A01"
    assert extract_update_keyword("修改巷道 AI-AISLE-T，名称改成测试巷道", client) == "AI-AISLE-T"
    assert extract_update_keyword("修改品牌 ximenzi，名称改成西门子改名", client) == "ximenzi"
    assert extract_update_keyword("修改供应商编码：ck1，名称改成测试供应商", client) == "ck1"
    assert extract_update_keyword("修改「西门子」的名称", client) == "西门子"


def test_build_form_state_update_switches_api():
    state = build_form_state("zone", {
        "Id": 123, "WarehouseId": 1, "Name": "测试库区", "Code": "A01"
    }, mode="update")
    assert state.get("wms_api") == "wmsZone.update"
    assert state.get("mode") == "update"
    assert state.get("ready") is True
    assert state.get("values", {}).get("Id") == 123


def test_build_form_state_create_keeps_add_api():
    state = build_form_state("zone", {
        "WarehouseId": 1, "Name": "测试库区", "Code": "A01"
    }, mode="create")
    assert state.get("wms_api") == "wmsZone.add"


def test_build_form_state_sn_no_update():
    state = build_form_state("inventory_sn", {"SnCode": "SN001"}, mode="update")
    assert "不支持修改" in (state.get("error") or "")


def test_render_list_records_deterministic():
    result = {
        "ok": True, "tool": "list_records",
        "data": [
            {"id": 1, "code": "A01", "name": "库区一", "type": 1},
            {"id": 2, "code": "A02", "name": "库区二", "type": 2},
        ],
        "count": 2,
        "meta": {
            "entity": "zone", "title": "库区",
            "columns": ["id", "code", "name", "type"],
            "labels": {"id": "编号", "code": "编码", "name": "名称", "type": "类型"},
        },
    }
    lines = _render_list_records(result)
    joined = "\n".join(lines)
    assert "查询到的库区如下" in joined
    assert "编号 1；编码 A01；名称 库区一；类型 1" in joined
    assert "共 2 条" in joined

    # 走 render_query_answer 也应确定性返回（不经过 LLM 归纳）
    out = render_query_answer([
        {"name": "list_records", "result": result, "arguments": {"entity": "zone"}}
    ])
    assert out and "查询到的库区如下" in out


if __name__ == "__main__":
    passed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
            passed += 1
    print(f"===== {passed} PASS =====")
