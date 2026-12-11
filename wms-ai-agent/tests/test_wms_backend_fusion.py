""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.render import render_query_answer  # noqa: E402
from app.domain.models import ToolResult  # noqa: E402
from app.tools import wms_backend_tools as backend  # noqa: E402
from app.tools.registry import ToolRegistry  # noqa: E402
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


def _putaway_payload():
    return [{
        "detailId": 1,
        "skuId": 9,
        "skuName": "电机",
        "expectQty": 12,
        "allocationRule": "EMPTY_LOCATION",
        "strategyName": "空库位优先",
        "candidates": [
            {
                "locationId": 1,
                "locationCode": "1-1-1-2",
                "status": "AVAILABLE",
                "isEmpty": True,
                "hasPallet": False,
                "aisleWeight": 1012,
                "remainWeight": 800,
                "remainQty": -1,
            },
            {
                "locationId": 2,
                "locationCode": "1-2-1-2",
                "status": "AVAILABLE",
                "isEmpty": False,
                "hasPallet": True,
                "aisleWeight": 300,
                "remainWeight": 100,
                "remainQty": -1,
            },
        ],
    }]


def _pick_payload():
    return [
        {
            "orderId": 88,
            "orderNo": "OUT-1",
            "skuId": 9,
            "skuName": "电机",
            "skuSpec": "Y2-90",
            "skuUnit": "台",
            "locationCode": "1-2-1-2",
            "containerCode": "P2",
            "batchNo": "B2",
            "needQty": 10,
            "allocQty": 5,
            "allocationRule": "PALLET_FIRST",
            "strategyName": "整托优先",
        },
        {
            "orderId": 88,
            "orderNo": "OUT-1",
            "skuId": 9,
            "skuName": "电机",
            "skuSpec": "Y2-90",
            "skuUnit": "台",
            "locationCode": "1-1-1-2",
            "containerCode": "P1",
            "batchNo": "B1",
            "needQty": 10,
            "allocQty": 3,
            "allocationRule": "PALLET_FIRST",
            "strategyName": "整托优先",
        },
    ]


def _with_mocked_get(payload, fn):
    original = backend._get
    backend._get = lambda path, params: {"ok": True, "data": payload}
    try:
        return fn()
    finally:
        backend._get = original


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
        assert "已登录" in result.get("error", "")
        assert "token" not in result.get("error", "")
    finally:
        wms_token_var.reset(token)


def test_missing_wave_and_order_ids():
    registry = _registry()
    result = registry._handlers["wms_recommend_pick"]()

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


def test_tool_definitions_do_not_ask_user_to_choose():
    registry = _registry()
    for name in ("wms_recommend_putaway", "wms_recommend_pick"):
        description = registry.get(name).description
        assert "二选一" not in description
        assert "并列" not in description
        assert "只返回一个最终" in description


def test_putaway_returns_single_result_and_no_comparison_by_default():
    registry = _registry()
    handler = registry._handlers["wms_recommend_putaway"]

    def run():
        return handler(inbound_order_id=1, top_n=3)

    payload = _with_mocked_get(_putaway_payload(), run)
    assert payload["ok"] is True
    assert payload["count"] == 1
    assert payload["data"][0]["最终上架库位"] == "1-1-1-2"
    assert payload["data"][0]["库位状态"] == "可用"
    assert payload["data"][0]["inbound_detail_id"] == 1
    assert payload["data"][0]["sku_id"] == 9
    assert payload["data"][0]["location_id"] == 1
    assert payload["data"][0]["location_code"] == "1-1-1-2"
    assert payload["data"][0]["alloc_qty"] == 12
    assert "剩余承重kg" not in payload["data"][0] or payload["data"][0]["剩余承重kg"] == 800
    meta = payload["meta"]
    assert meta["final_result"] is True
    assert meta["result_mode"] == "final"
    assert "唯一推荐结果" in meta["final_answer"]
    assert "测评对比模式" not in meta["final_answer"]
    for word in ("后台口径", "AI 口径", "AI口径", "二选一", "并列", "仅供参考"):
        assert word not in meta["final_answer"]
    for key in ("inbound_detail_id", "location_id", "alloc_qty"):
        assert key not in meta["final_answer"]


def test_putaway_arbitration_can_override_backend_first_candidate():
    registry = _registry()
    handler = registry._handlers["wms_recommend_putaway"]
    payload_rows = _putaway_payload()
    first = payload_rows[0]["candidates"][0]
    second = payload_rows[0]["candidates"][1]
    first.update({"aisleWeight": 300, "remainWeight": 0, "isEmpty": False, "hasPallet": True})
    second.update({"aisleWeight": 0, "remainWeight": 1000, "isEmpty": True, "hasPallet": False})

    def run():
        return handler(inbound_order_id=1, top_n=2)

    payload = _with_mocked_get(payload_rows, run)
    assert payload["data"][0]["最终上架库位"] == "1-2-1-2"


def test_compare_mode_only_when_explicit():
    registry = _registry()
    handler = registry._handlers["wms_recommend_putaway"]

    def run():
        return handler(inbound_order_id=1, compare=True)

    payload = _with_mocked_get(_putaway_payload(), run)
    meta = payload["meta"]
    assert meta["result_mode"] == "compare"
    assert "测评对比模式" in meta["final_answer"]
    assert "后台原始候选" in meta["final_answer"]
    assert "AI 仲裁后最终推荐" in meta["final_answer"]

    assert payload["count"] == 1


def test_pick_returns_one_execution_order_without_changing_allocations():
    registry = _registry()
    handler = registry._handlers["wms_recommend_pick"]

    def run():
        return handler(wave_id=7)

    payload = _with_mocked_get(_pick_payload(), run)
    assert payload["ok"] is True
    assert [row["执行顺序"] for row in payload["data"]] == [1, 2]
    assert payload["data"][0]["最终拣货库位"] == "1-1-1-2"
    assert payload["data"][0]["order_id"] == 88
    assert payload["data"][0]["sku_id"] == 9
    assert payload["data"][0]["location_code"] == "1-1-1-2"
    assert payload["data"][0]["container_code"] == "P1"
    assert payload["data"][0]["batch_no"] == "B1"
    assert sum(row["建议出库数量"] for row in payload["data"]) == 8
    assert "前两个数字" in payload["meta"]["location_parse_rule"]
    answer = payload["meta"]["final_answer"]
    assert "唯一推荐结果" in answer
    assert "测评对比模式" not in answer


def test_final_answer_is_rendered_deterministically():
    registry = _registry()
    handler = registry._handlers["wms_recommend_putaway"]

    def run():
        return handler(inbound_order_id=1)

    payload = _with_mocked_get(_putaway_payload(), run)
    executed = [{
        "name": "wms_recommend_putaway",
        "arguments": {"inbound_order_id": 1},
        "result": payload,
    }]
    assert render_query_answer(executed) == payload["meta"]["final_answer"]


def test_putaway_arbitration_has_no_default_order_prior():
    cfg = backend.algorithm_section("backend_arbitration")
    assert float(cfg.get("candidate_prior_base", 0)) == 0
    assert float(cfg.get("candidate_prior_step", 0)) == 0

    rows = _putaway_payload()
    for candidate in rows[0]["candidates"]:
        candidate.update({"aisleWeight": 0, "remainWeight": 0, "isEmpty": False, "hasPallet": False})
    result = backend._arbitrate_putaway(rows)
    assert result[0]["location_code"] == "1-1-1-2"


if __name__ == "__main__":
    passed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
            passed += 1
    print(f"===== {passed} PASS =====")
