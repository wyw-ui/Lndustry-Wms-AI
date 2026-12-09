"""WMS 后台算法融合工具的确定性测试（不发真实 HTTP）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.models import ToolResult  # noqa: E402
from app.tools.registry import ToolDefinition, ToolRegistry  # noqa: E402
from app.tools.wms_backend_tools import (  # noqa: E402
    _get,
    _humanize_putaway_rows,
    register_wms_backend_tools,
    wms_base_var,
    wms_token_var,
)


def _registry():
    registry = ToolRegistry()
    register_wms_backend_tools(registry)
    return registry


def test_tools_registered_and_readonly():
    registry = _registry()
    names = registry.names()
    assert "wms_recommend_putaway" in names
    assert "wms_recommend_pick" in names
    for name in ("wms_recommend_putaway", "wms_recommend_pick"):
        assert registry.get(name).read_only is True


def test_no_token_returns_actionable_error():
    token = wms_token_var.set("")
    try:
        result = _get("/api/x", {"a": 1})
        assert result.get("ok") is False
        assert "token" in result.get("error", "")
    finally:
        wms_token_var.reset(token)


def test_missing_wave_and_order_ids():
    registry = _registry()
    result = registry._handlers["wms_recommend_pick"]()
    # 走 registry.call 的同步路径需要事件循环，这里直接读 ToolResult
    assert isinstance(result, ToolResult) or isinstance(result, dict)
    payload = result if isinstance(result, dict) else result.model_dump()
    assert payload.get("ok") is False
    assert "波次" in payload.get("error", "")


def test_aisle_weight_is_not_mistaken_for_kg():
    rows = _humanize_putaway_rows([{
        "candidates": [{
            "locationCode": "1-1-1-2", "aisleWeight": 1012,
            "remainWeight": 1000.0, "remainQty": -1,
        }]
    }])
    candidate = rows[0]["candidates"][0]
    assert "aisleWeight" not in candidate
    assert candidate["策略排序权重"] == "1012（无单位，非公斤）"
    assert candidate["剩余承重kg"] == 1000.0
    assert "remainQty" not in candidate


def test_token_is_not_stored_in_tool_definition():
    registry = _registry()
    for definition in registry.definitions():
        blob = definition.model_dump_json()
        assert "Wms@" not in blob
        assert "password" not in blob.lower()


if __name__ == "__main__":
    passed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
            passed += 1
    print(f"===== {passed} PASS =====")
