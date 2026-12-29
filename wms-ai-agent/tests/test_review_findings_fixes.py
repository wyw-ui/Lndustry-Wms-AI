"""用户代码审查意见中对已确认成立问题的回归测试。"""
from __future__ import annotations

import asyncio
import time
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.agent.ollama_client import message_content
from app.agent.render import has_hallucinated_number
from app.audit.config import ExecutionConfig, StartupConfigError
from app.audit.executor import ApiExecutor
from app.audit.state import (
    ALLOWED_TRANSITIONS,
    CANCELLED,
    ROLLED_BACK,
    AuditConflict,
    transition,
)
from app.algorithms.params import section
from app.config import load_adapter
from app.analytics.roi import compute_roi
from app.algorithms.intelligence import (
    detect_anomalies,
    forecast_demand,
    forecast_labor,
    predict_fulfillment_risk,
    predict_maintenance,
    predict_stockout,
    suggest_pick_path,
    suggest_replenishment,
)
from app.algorithms.slotting import suggest_locations
from app.adapters.sql_adapter import SqlAdapter
from app.domain.models import (
    Device,
    FulfillmentOrder,
    InboundReceipt,
    InventoryItem,
    Location,
    MaintenanceRecord,
    OutboundOrder,
    OutboundOrderLine,
    Sku,
    StockMovement,
    StockWarning,
    TaskRecord,
)
from app.ocr.engine import reconcile_documents
from app.simulation.mapf import plan_mapf
from app.tools.registry import ToolDefinition, ToolRegistry
from app.twin.adapters import OpcUaSignalAdapter, SimulatedAgvAdapter
from app.tools.wms_backend_tools import wms_base_var, wms_token_var


def test_message_content_tolerates_malformed_response():
    assert message_content("not-a-dict") == ""
    assert message_content({"message": None}) == ""
    assert message_content({"message": {"content": "ok"}}) == "ok"


def test_tool_registry_filters_extra_args_and_coerces_integer_string():
    registry = ToolRegistry()
    seen = {}

    def handler(days: int = 7) -> dict:
        seen["days"] = days
        return {"ok": True}

    registry.register(
        ToolDefinition(
            name="demo",
            description="demo",
            parameters={
                "type": "object",
                "properties": {"days": {"type": "integer", "description": "天数"}},
                "required": [],
            },
        ),
        handler,
    )
    result = asyncio.run(registry.call("demo", {"days": "7", "hallucinated": "x"}))
    assert result == {"ok": True}
    assert seen["days"] == 7


def test_semantic_correction_recovers_required_sku_code():
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="suggest_locations",
            description="demo",
            parameters={
                "type": "object",
                "properties": {"sku_code": {"type": "string", "description": "物料编码"}},
                "required": ["sku_code"],
            },
        ),
        lambda **kwargs: kwargs,
    )
    from app.agent.orchestrator import _recover_intent_arguments

    assert _recover_intent_arguments("请给物料 SKU-1 推荐库位", "suggest_locations", registry) == {
        "sku_code": "SKU-1"
    }


def test_hallucination_check_accepts_thousands_separator_and_ordinal():
    executed = [{"result": {"qty": "1000"}}]
    assert has_hallucinated_number("库存 1,000 件，第 1 步查询", executed) is False


def test_api_executor_rejects_missing_endpoint():
    config = ExecutionConfig(mode="api", raw={"api": {"base_url": "http://127.0.0.1:5005"}})
    outcome = ApiExecutor(config).execute({"suggestion_type": "unknown_type"}, override_token="test-approver-token")
    assert outcome.status == "failed"
    assert "未配置" in outcome.message
    assert "请联系管理员" in outcome.message


def test_roi_excludes_audit_only_execution():
    class Store:
        def list(self, status, limit, offset=0):
            if offset:
                return []
            return [
                {
                    "status": "executed",
                    "suggestion_type": "suggest_waves",
                    "content": {},
                    "execution_result": '{"status":"executed","detail":{"business_write":false}}',
                },
                {
                    "status": "executed",
                    "suggestion_type": "suggest_waves",
                    "content": {},
                    "execution_result": '{"status":"executed","detail":{"business_write":true}}',
                },
                {
                    "status": "rejected",
                    "suggestion_type": "suggest_waves",
                    "content": {},
                    "execution_result": "",
                },
            ]

    data = compute_roi(Store())  # type: ignore[arg-type]
    assert data["available"]["executed_count"] == 1
    assert data["available"]["execution_rate"] == 0.5
    assert data["data_source"]["audit_only_executed_rows"] == 1
    assert data["data_source"]["execution_result_rows"] == 1


def test_predict_maintenance_handles_none_numeric_fields():
    device = Device(id=1, code="D1", name="堆垛机", maintain_cycle=30)
    record = MaintenanceRecord(
        id=1,
        record_no="M1",
        device_id=1,
        report_time=datetime(2026, 12, 1),
    )
    # Pydantic 模型本身不接受 None；这里模拟外部脏数据绕过校验，验证纯函数兜底。
    object.__setattr__(record, "labor_minutes", None)
    object.__setattr__(record, "total_cost", None)
    rows = predict_maintenance([device], [record], as_of=datetime(2026, 12, 19))
    assert rows[0]["avg_labor_hours"] == 0.0
    assert rows[0]["avg_cost"] == "0.00"


def test_anomalies_skip_unknown_receipt_status():
    unknown = InboundReceipt(
        id=1, order_no="UNKNOWN", sku_id=1, expect_qty=100, recv_qty=90, order_status=None
    )
    numeric_unknown = InboundReceipt(
        id=3, order_no="UNKNOWN-99", sku_id=1, expect_qty=100, recv_qty=90, order_status=99
    )
    done = InboundReceipt(
        id=2, order_no="DONE", sku_id=1, expect_qty=100, recv_qty=90, order_status=9
    )
    rows = detect_anomalies([unknown, numeric_unknown, done], [], [])
    assert [row["doc_no"] for row in rows] == ["DONE"]


def test_forecast_demand_filters_future_and_deduplicates_sku():
    as_of = datetime(2026, 12, 19)
    movements = [
        StockMovement(
            id=1, sku_id=1, sku_code="SKU-1", quantity=Decimal("10"),
            movement_type="SALES_OUT", direction=2, occurred_at=as_of - timedelta(days=2),
        ),
        StockMovement(
            id=2, sku_id=1, sku_code="SKU-1-OLD", quantity=Decimal("5"),
            movement_type="SALES_OUT", direction=2, occurred_at=as_of - timedelta(days=1),
        ),
        StockMovement(
            id=3, sku_id=1, sku_code="SKU-1", quantity=Decimal("999"),
            movement_type="SALES_OUT", direction=2, occurred_at=as_of + timedelta(days=3),
        ),
    ]
    rows = forecast_demand(movements, days=7, as_of=as_of)
    assert len(rows) == 1
    assert rows[0]["historical_out_qty"] == "15"
    # 窗口覆盖到决策日（as_of）：12-17、12-18 有出库，12-19 为零出库日，共 3 天
    assert rows[0]["sample_days"] == 3


def test_forecast_demand_sku_code_exact_match_beats_substring():
    as_of = datetime(2026, 12, 19)
    movements = [
        StockMovement(
            id=1, sku_id=1, sku_code="SKU-1", quantity=Decimal("10"),
            movement_type="SALES_OUT", direction=2, occurred_at=as_of - timedelta(days=1),
        ),
        StockMovement(
            id=2, sku_id=2, sku_code="SKU-10", quantity=Decimal("999"),
            movement_type="SALES_OUT", direction=2, occurred_at=as_of - timedelta(days=1),
        ),
    ]
    rows = forecast_demand(movements, sku_code="SKU-1", days=7, as_of=as_of)
    assert len(rows) == 1
    assert rows[0]["sku_code"] == "SKU-1"
    assert rows[0]["historical_out_qty"] == "10"


def test_forecast_demand_clamps_zero_days():
    movements = [
        StockMovement(
            id=1, sku_id=1, sku_code="SKU-1", quantity=Decimal("10"),
            movement_type="SALES_OUT", direction=2,
            occurred_at=datetime(2026, 12, 18),
        )
    ]
    rows = forecast_demand(movements, days=0, as_of=datetime(2026, 12, 19))
    assert rows[0]["horizon_days"] == 1


def test_predict_stockout_clamps_zero_horizon():
    forecasts = [{"sku_id": 1, "sku_code": "SKU-1", "avg_daily_demand": "1"}]
    rows = predict_stockout(forecasts, [], [], horizon_days=0)
    assert rows[0]["horizon_days"] == 1


def test_pick_path_uses_pick_zone_anchor_and_null_distance_without_coords():
    no_coords = suggest_pick_path(None, [], [], [])
    assert no_coords["estimated_distance"]["value"] is None
    assert "不是0" in no_coords["estimated_distance"]["note"]

    locations = [
        Location(id=1, code="PICK-1", warehouse_id=1, row_no=10, col_no=10, zone_type=2),
        Location(id=2, code="PICK-2", warehouse_id=1, row_no=20, col_no=20, zone_type=2),
        Location(id=3, code="PICK-3", warehouse_id=1, row_no=1, col_no=1, zone_type=1),
    ]
    result = suggest_pick_path("W1", locations, ["PICK-3"], [], params={"active_task_statuses": []})
    assert "拣货区库区中心" in result["method"]
    assert "无活跃任务" in result["method"]


def test_slotting_missing_weight_is_not_marked_as_fit():
    sku = Sku(id=1, code="SKU-1", name="无重量")
    location = Location(id=1, code="L1", warehouse_id=1, row_no=1, col_no=1, max_weight=Decimal("10"))
    rows = suggest_locations(sku, [location], [], quantity=1)
    assert "WEIGHT_FIT" not in rows[0].matched_strategies
    assert any("重量缺失" in risk for risk in rows[0].risks)


def test_mapf_agv_count_zero_is_clamped():
    locations = [Location(id=1, code="L1", warehouse_id=1, row_no=1, col_no=1)]
    orders = []
    result = plan_mapf(orders=orders, locations=locations, agv_count=0)
    assert result["ok"] is False
    assert "无目标" in result["error"]

    grid_locations = [
        Location(id=1, code="L1", warehouse_id=1, row_no=1, col_no=1),
        Location(id=2, code="L2", warehouse_id=1, row_no=1, col_no=2),
        Location(id=3, code="L3", warehouse_id=1, row_no=2, col_no=1),
        Location(id=4, code="L4", warehouse_id=1, row_no=2, col_no=2),
    ]
    order = OutboundOrder(
        id=1, order_no="OUT-1", warehouse_id=1,
        lines=[OutboundOrderLine(id=1, order_id=1, sku_id=1, location_code="L4", quantity=Decimal("1"))],
    )
    routed = plan_mapf(orders=[order], locations=grid_locations, agv_count=0)
    assert routed["ok"] is True
    assert routed["agent_count"] == 1


def test_sql_adapter_rejects_unresolved_template_token():
    adapter = object.__new__(SqlAdapter)
    adapter.config = SimpleNamespace(
        name="test",
        columns={"sku": {"code": "code"}},
        tables={"sku": "wms_sku"},
        derived={},
    )
    with pytest.raises(Exception, match="未映射字段 sku.typo"):
        adapter._resolve("{sku.typo}")


def test_opcua_source_does_not_treat_localhost_port_as_simulation(monkeypatch):
    monkeypatch.setattr(
        OpcUaSignalAdapter,
        "_post",
        lambda self, path, body: {
            "ok": True,
            "data": {"connected": True, "endpoint": "opc.tcp://127.0.0.1:53530/OPCUA/RealServer"},
        },
    )
    wms_base_var.set("http://127.0.0.1:5005")
    wms_token_var.set("")
    result = OpcUaSignalAdapter().read_status()
    # 第 57 轮 P1-J：端点字符串既不是仿真判据，也不是 real 判据；未声明 source 一律 unknown。
    assert result["source"] == "unknown" and result["source_explicitly_declared"] is False


def test_ocr_blocking_difference_sets_ok_false():
    receipt = {"text": "收货单\n单号：RK-1\n物料编码：SKU-1\n数量：12\n日期：2026-12-18"}
    shipment = {"text": "发货单\n单号：FH-1\n物料编码：SKU-1\n数量：10\n金额：1000\n日期：2026-12-18"}
    invoice = {"text": "发票\n发票号码：FP-1\n物料编码：SKU-1\n价税合计：1000\n日期：2026-12-18"}
    result = reconcile_documents(receipt, shipment, invoice)
    assert result["ok"] is False
    assert result["business_ok"] is False
    assert result["summary"]["blocking_count"] >= 1


def test_simulated_agv_adapter_is_bounded():
    adapter = SimulatedAgvAdapter()
    adapter.MAX_TRACKED = 1
    assert adapter.assign("AGV-1", "L1", "T1")["ok"] is True
    assert adapter.status()["count"] == 1
    assert adapter.assign("AGV-2", "L2", "T2")["ok"] is False
    assert adapter.status()["count"] == 1


def test_forecast_labor_zero_samples_needs_no_staff():
    result = forecast_labor([], [], days=7)
    assert result["suggested_headcount"] is None
    assert result["data_status"] == "insufficient_data"
    assert result["no_demand_note"] and result["insufficient_data_reason"]


def test_rollback_transition_is_documented():
    # approved 未执行，用 cancel 撤销审批；rolled_back 只留给执行后回滚。
    assert ALLOWED_TRANSITIONS["approved"]["cancel"] == CANCELLED
    assert "rollback" not in ALLOWED_TRANSITIONS["approved"]
    assert ALLOWED_TRANSITIONS["executed"]["rollback"] == ROLLED_BACK
    assert ALLOWED_TRANSITIONS["failed"]["rollback"] == ROLLED_BACK


def test_labor_forecast_uses_stream_specific_spans():
    as_of = datetime(2026, 12, 19)
    orders = [
        FulfillmentOrder(id=1, order_no="O1", created_at=as_of - timedelta(days=1)),
        FulfillmentOrder(id=2, order_no="O2", created_at=as_of),
    ]
    tasks = [TaskRecord(id=1, task_no="T1", created_at=as_of - timedelta(days=19))]
    result = forecast_labor(
        orders,
        tasks,
        days=7,
        params={
            "weight_per_order": 1,
            "weight_per_task": 1,
            "weight_per_pick_line": 0,
            "shift_hours": 8,
        },
    )
    assert result["history_days"] == 20
    assert result["order_history_days"] == 2
    assert result["task_history_days"] == 1
    assert result["avg_orders_per_day"] == 1.0
    assert result["avg_tasks_per_day"] == 1.0


def test_replenishment_uses_warehouse_specific_warning():
    forecasts = [{"sku_id": 1, "sku_code": "SKU-1", "avg_daily_demand": "1"}]
    inventory = [
        InventoryItem(
            sku_id=1, warehouse_id=1, warehouse_code="WH1", available_qty=Decimal("5")
        )
    ]
    warnings = [
        StockWarning(id=1, sku_id=1, warehouse_code="WH1", min_stock=Decimal("50")),
        StockWarning(id=2, sku_id=1, warehouse_code="WH2", min_stock=Decimal("100")),
    ]
    rows = suggest_replenishment(
        forecasts, inventory, warnings, lead_time_days=0, horizon_days=1
    )
    assert rows[0]["warehouse_code"] == "WH1"
    assert rows[0]["threshold_min_stock"] == "50"


def test_maintenance_ignores_null_report_time_for_intervals():
    device = Device(id=1, code="D1", name="堆垛机", maintain_cycle=30)
    records = [
        MaintenanceRecord(
            id=1, record_no="NULL", device_id=1, report_time=None,
            labor_minutes=10, total_cost=Decimal("1"),
        ),
        MaintenanceRecord(
            id=2, record_no="EARLY", device_id=1, report_time=datetime(2026, 12, 1),
            labor_minutes=20, total_cost=Decimal("2"),
        ),
        MaintenanceRecord(
            id=3, record_no="LATE", device_id=1, report_time=datetime(2026, 12, 10),
            labor_minutes=30, total_cost=Decimal("3"),
        ),
    ]
    rows = predict_maintenance([device], records, as_of=datetime(2026, 12, 19))
    row = rows[0]
    assert row["last_report_time"] == "2026-12-10T00:00:00"
    # 间隔、样本数、均值、文案统一按 2 条有效记录；总数与缺失数单独披露。
    assert row["sample_records"] == 2
    assert row["total_records"] == 3
    assert row["dated_records"] == 2
    assert row["avg_labor_hours"] == 0.42
    assert row["avg_cost"] == "2.50"
    assert "1 条维护记录缺少上报时间" in row["data_warning"]
    assert "近2次有上报时间的维护记录" in row["reason"]


def test_maintenance_type_comes_from_latest_dated_record():
    device = Device(id=1, code="D1", name="堆垛机", maintain_cycle=30)
    records = [
        MaintenanceRecord(id=1, record_no="LATE", device_id=1,
                          report_time=datetime(2026, 12, 10), maintenance_type=2),
        MaintenanceRecord(id=2, record_no="NO-TIME", device_id=1,
                          report_time=None, maintenance_type=1),
    ]
    rows = predict_maintenance([device], records, as_of=datetime(2026, 12, 19))
    assert rows[0]["maintenance_type"] == 2
    assert rows[0]["sample_records"] == 1
    assert "不足2次" in rows[0]["data_warning"]
    assert "按规则周期" in rows[0]["reason"]
    assert "不是真实平均间隔" in rows[0]["reason"]


def test_maintenance_all_records_without_time_degrades_explicitly():
    device = Device(id=1, code="D1", name="堆垛机", maintain_cycle=30)
    records = [
        MaintenanceRecord(id=1, record_no="A", device_id=1, report_time=None,
                          labor_minutes=60, total_cost=Decimal("1")),
    ]
    rows = predict_maintenance([device], records, as_of=datetime(2026, 12, 19))
    assert rows[0]["sample_records"] == 1
    assert rows[0]["last_report_time"] is None
    assert rows[0]["avg_labor_hours"] == 1.0
    assert rows[0]["risk_level"] == "未知"
    assert "均无上报时间" in rows[0]["reason"]


def test_maintenance_fractional_labor_minutes_not_truncated():
    device = Device(id=1, code="D1", name="堆垛机", maintain_cycle=30)
    record = MaintenanceRecord(
        id=1, record_no="M1", device_id=1,
        report_time=datetime(2026, 12, 10), labor_minutes=1,
    )
    # 模拟绕过 Pydantic 的脏数据：分钟带小数，不能被 int() 截断。
    object.__setattr__(record, "labor_minutes", Decimal("1.5"))
    rows = predict_maintenance([device], [record], as_of=datetime(2026, 12, 19))
    assert rows[0]["avg_labor_hours"] == 0.03


def test_anomalies_skip_cancelled_inbound_order():
    cancelled = InboundReceipt(
        id=1, order_no="CANCEL-0", sku_id=1, expect_qty=100, recv_qty=90, order_status=0
    )
    active = InboundReceipt(
        id=2, order_no="ACTIVE-3", sku_id=1, expect_qty=100, recv_qty=90, order_status=3
    )
    assert detect_anomalies([cancelled], [], []) == []
    findings = detect_anomalies([cancelled, active], [], [])
    assert [item["doc_no"] for item in findings] == ["ACTIVE-3"]


def test_anomalies_skip_legacy_inbound_codes_not_in_enum():
    legacy = InboundReceipt(
        id=1, order_no="LEGACY-5", sku_id=1, expect_qty=100, recv_qty=90, order_status=5
    )
    assert detect_anomalies([legacy], [], []) == []


def test_api_service_token_startup_validation(monkeypatch):
    """api 启动校验：单账号现场用 WMS_API_TOKEN 服务账号，缺失拒绝启动。"""
    monkeypatch.delenv("WMS_API_TOKEN", raising=False)
    config = ExecutionConfig(mode="api", raw={"api": {"require_token": True}})
    with pytest.raises(StartupConfigError, match="WMS_API_TOKEN"):
        config.validate_startup()
    monkeypatch.setenv("WMS_API_TOKEN", "test-token")
    config.validate_startup()  # 不应抛错

    # 非 api 模式即使配置里留了 require_token 也不阻断启动。
    monkeypatch.delenv("WMS_API_TOKEN", raising=False)
    ExecutionConfig(mode="audit_only", raw={"api": {"require_token": True}}).validate_startup()
    ExecutionConfig(mode="dry_run", raw={"api": {"require_token": True}}).validate_startup()


def test_fulfillment_status_9_is_normal_terminal_for_order():
    """缺陷修复：9=已出库是出库单正常终态，不得按异常判高风险。"""
    order = FulfillmentOrder(
        id=1, order_no="ABN-9", status=9, plan_time=datetime(2026, 12, 19)
    )
    rows = predict_fulfillment_risk(
        [order],
        params={
            "cancel_statuses": [7, 8],
            "order_abnormal_statuses": [5, 6, 8],
            "task_abnormal_statuses": [5, 6, 7, 8, 9],
        },
    )
    assert rows[0]["risk_level"] != "高"


def test_fulfillment_status_9_still_abnormal_for_task():
    """任务侧 9 仍是异常完成态，单独配置不能被订单口径牵连。"""
    order = FulfillmentOrder(
        id=2, order_no="ABN-9-TASK", status=2, task_status=9,
        plan_time=datetime(2026, 12, 19),
    )
    rows = predict_fulfillment_risk(
        [order],
        params={
            "cancel_statuses": [7, 8],
            "order_abnormal_statuses": [5, 6, 8],
            "task_abnormal_statuses": [5, 6, 7, 8, 9],
        },
    )
    assert rows[0]["risk_level"] == "高"


def test_state_machine_splits_cancel_and_rollback():
    assert transition("approved", "cancel") == CANCELLED
    assert transition("pending", "cancel") == CANCELLED
    # 撤销审批不能再走“执行后回滚”，避免同一终态承载两种语义。
    with pytest.raises(AuditConflict):
        transition("approved", "rollback")
    assert transition("executed", "rollback") == ROLLED_BACK
    assert transition("failed", "rollback") == ROLLED_BACK
    assert transition("failed", "retry") == "pending"
    assert ALLOWED_TRANSITIONS[CANCELLED] == {}
    assert ALLOWED_TRANSITIONS[ROLLED_BACK] == {}


def test_status_config_matches_real_wms_enums():
    anomaly = section("anomaly")
    assert anomaly["known_inbound_statuses"] == [0, 1, 2, 3, 4, 9]
    assert anomaly["cancelled_inbound_statuses"] == [0]
    assert section("fulfillment")["cancel_statuses"] == [0]


def test_cancelled_outbound_order_is_excluded_by_default():
    order = FulfillmentOrder(
        id=1, order_no="VOID-0", status=0, plan_time=datetime(2026, 12, 19)
    )
    assert predict_fulfillment_risk([order], params=section("fulfillment")) == []


def test_roi_failed_counts_in_execution_rate_denominator():
    class Store:
        def list(self, status=None, limit=100, offset=0):  # type: ignore[no-untyped-def]
            if offset:
                return []
            return [
                {"status": "executed", "suggestion_type": "suggest_waves", "content": {}, "execution_result": ""},
                {"status": "failed", "suggestion_type": "suggest_waves", "content": {}, "execution_result": ""},
            ]

    data = compute_roi(Store())  # type: ignore[arg-type]
    assert data["available"]["execution_rate"] == 0.5


def test_registry_rejects_args_when_tool_has_no_schema():
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(name="no_args", description="不接受参数", parameters={}),
        lambda: {"ok": True},
    )
    assert asyncio.run(registry.call("no_args", {})) == {"ok": True}
    with pytest.raises(ValueError, match="不接受参数"):
        asyncio.run(registry.call("no_args", {"hallucinated": 1}))


def test_in_transit_without_expected_time_discloses_estimate():
    rows = predict_stockout(
        [{"sku_id": 9, "sku_code": "S9", "avg_daily_demand": "1"}],
        [InventoryItem(sku_id=9, sku_code="S9", warehouse_id=1,
                       warehouse_code="WH1", available_qty=Decimal("100"))],
        [],
        horizon_days=14,
        receipts=[InboundReceipt(
            id=9, order_no="IN-NO-DATE", sku_id=9, expect_qty=Decimal("50"),
            recv_qty=Decimal("0"), order_status=1, expect_time=None,
        )],
        params={"in_transit_statuses": [1, 2], "default_arrival_days": 3},
        as_of=datetime(2026, 12, 19),
    )
    assert "按默认 3 天估算" in rows[0]["in_transit_note"]
    assert rows[0]["in_transit_arrival_days"] == 3


def test_route_by_meaning_corrects_only_unknown_call(monkeypatch):
    from app.agent import orchestrator

    registry = ToolRegistry()
    for name, prop in (
        ("query_inventory", "keyword"),
        ("predict_stockout", "sku_code"),
    ):
        registry.register(
            ToolDefinition(
                name=name,
                description=name,
                parameters={
                    "type": "object",
                    "properties": {prop: {"type": "string", "description": prop}},
                    "required": [],
                },
            ),
            lambda **kwargs: kwargs,
        )

    async def fake_resolve(question, client, names):  # type: ignore[no-untyped-def]
        return {"tool": "predict_stockout"}

    monkeypatch.setattr(orchestrator, "resolve_intent", fake_resolve)
    calls = [
        {"function": {"name": "query_inventory", "arguments": {"keyword": "A"}}},
        {"function": {"name": "not_a_tool", "arguments": {"sku_code": "S1"}}},
    ]
    corrected, _ = asyncio.run(orchestrator._route_by_meaning("查库存并预测", calls, registry, None))
    assert [call["function"]["name"] for call in corrected] == [
        "query_inventory", "predict_stockout"
    ]


def test_intent_examples_injected_into_system_prompt():
    from app.agent.orchestrator import SYSTEM_PROMPT

    assert "典型问法映射" in SYSTEM_PROMPT
    assert "每种物料的库存" in SYSTEM_PROMPT


def test_chat_entity_table_survives_pronoun_follow_up():
    from app.main import _entity_hint, _extract_chat_entities

    entities = _extract_chat_entities("查 SKU-A1 库存", {})
    assert entities["sku_code"] == "SKU-A1"
    follow_up = _extract_chat_entities("那它的缺货风险？", entities)
    assert follow_up["sku_code"] == "SKU-A1"
    assert "物料=SKU-A1" in _entity_hint(follow_up)


def test_query_scope_injects_warehouse_filter():
    from app.adapters.sql_adapter import SqlAdapter, query_scope_var
    from app.config import load_adapter

    adapter = SqlAdapter(load_adapter())
    token = query_scope_var.set({"warehouse_codes": ["WH1", "WH2"]})
    try:
        sql, params = adapter.build_sql("query_inventory", {})
    finally:
        query_scope_var.reset(token)
    assert "IN (%s, %s)" in sql
    assert "WH1" in params and "WH2" in params
    assert params.index("WH1") + 1 == params.index("WH2")


def test_compact_tool_payload_truncates_large_results():
    from app.agent.orchestrator import _compact_tool_payload

    calls = [{
        "name": "query_inventory",
        "result": {
            "ok": True,
            "data": [{"row": index} for index in range(25)],
            "meta": {},
        },
    }]
    view = _compact_tool_payload(calls)
    assert len(view[0]["result"]["data"]) == 20
    assert view[0]["result"]["meta"]["truncated"] is True
    assert view[0]["result"]["meta"]["total"] == 25


def test_route_by_meaning_skips_classifier_when_model_calls_are_valid(monkeypatch):
    from app.agent import orchestrator

    registry = ToolRegistry()
    registry.register(
        ToolDefinition(name="query_inventory", description="q", parameters={"type": "object", "properties": {"keyword": {"type": "string"}}}),
        lambda **kwargs: kwargs,
    )

    async def forbidden(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("主模型调用合法时不应运行分类器")

    monkeypatch.setattr(orchestrator, "resolve_intent", forbidden)
    calls = [{"function": {"name": "query_inventory", "arguments": {"keyword": "A"}}}]
    corrected, intent = asyncio.run(orchestrator._route_by_meaning("查A库存", calls, registry, None))
    assert corrected == calls
    assert intent is None


def test_ocr_absolute_tolerance_ignores_tiny_pct_on_small_amounts():
    """小额单据的比例差异会被绝对容差兜住，不再误报 blocking。"""
    from app.ocr.engine import reconcile_documents

    receipt = {"text": "收货单\n单号：RK-9\n物料编码：SKU-9\n数量：3\n日期：2026-12-19"}
    shipment = {"text": "发货单\n单号：FH-9\n物料编码：SKU-9\n数量：3\n金额：10\n日期：2026-12-19"}
    invoice = {"text": "发票\n发票号码：FP-9\n物料编码：SKU-9\n价税合计：10.5\n日期：2026-12-19"}
    # 0.5 元差异 / 10 元 = 5%，超过 1% 比例阈值，但小于 1 元绝对容差 → 放行金额项。
    result = reconcile_documents(receipt, shipment, invoice)
    amount_issues = [i for i in result["issues"] if i["field"] == "amount"]
    assert amount_issues == []
    # 绝对容差设为 0 时，比例规则仍需生效。
    strict = reconcile_documents(receipt, shipment, invoice, amount_tolerance_abs=0.0)
    assert any(i["field"] == "amount" and i["level"] == "blocking" for i in strict["issues"])


def test_simulated_agv_complete_frees_slot_and_ttl_expires(monkeypatch):
    adapter = SimulatedAgvAdapter()
    adapter.assign("AGV-1", "L1", "T1")
    assert adapter.status()["agvs"][0]["state"] == "前往目标"
    done = adapter.complete("T1")
    assert done["ok"] is True
    assert adapter.status()["agvs"][0]["state"] == "待命"
    assert adapter.complete("T1")["ok"] is False

    # 老化：把 TTL 调成 0，status 时超时任务被自动取消。
    adapter.assign("AGV-2", "L2", "T2")
    adapter.TASK_TTL_SECONDS = -1
    adapter.status()
    assert adapter.status()["agvs"][0]["state"] == "待命"


def test_opcua_endpoint_string_no_longer_marks_simulation(monkeypatch):
    monkeypatch.setattr(
        OpcUaSignalAdapter,
        "_post",
        lambda self, path, body: {
            "ok": True,
            "data": {
                "connected": True,
                "endpoint": "opc.tcp://sim-lab.local:53530/SimulationServer",
            },
        },
    )
    wms_base_var.set("http://127.0.0.1:5005")
    wms_token_var.set("")
    # 端点含 simulation 字样但后台未显式声明 → 不误判仿真，也不默认 real，须 unknown。
    assert OpcUaSignalAdapter().read_status()["source"] == "unknown"


def test_opcua_requires_explicit_source_for_real(monkeypatch):
    monkeypatch.setattr(
        OpcUaSignalAdapter,
        "_post",
        lambda self, path, body: {
            "ok": True,
            "data": {"connected": True, "source": "real", "endpoint": "opc.tcp://127.0.0.1:53530/OPCUA/RealServer"},
        },
    )
    wms_base_var.set("http://127.0.0.1:5005")
    wms_token_var.set("")
    result = OpcUaSignalAdapter().read_status()
    assert result["source"] == "real" and result["source_explicitly_declared"] is True


def test_collect_warnings_gathers_shapes_and_dedupes():
    """统一告警管道：字符串/数组/data_warning/OCR issues 都能收集，且去重保序。"""
    from app.agent.render import collect_warnings

    executed = [
        {
            "name": "forecast",
            "result": {
                "ok": True,
                "data": {
                    "warnings": ["样本不足", "有未来日期被过滤"],
                    "data_warning": "缺重量字段",
                },
            },
        },
        {
            "name": "reconcile",
            "result": {
                "ok": True,
                "data": {
                    "issues": [
                        {"level": "warning", "reason": "字段缺失需复核"},
                        {"level": "blocking", "reason": "不应被当作提示"},
                    ]
                },
            },
        },
        {
            "name": "wave",
            "result": {"ok": True, "data": {"warnings": ["样本不足"]}},
        },
    ]
    warnings = collect_warnings(executed)
    assert warnings == ["样本不足", "有未来日期被过滤", "缺重量字段", "字段缺失需复核"]
    assert "不应被当作提示" not in warnings


def test_collect_warnings_empty_when_none():
    from app.agent.render import collect_warnings

    assert collect_warnings([]) == []
    assert collect_warnings([{"result": {"ok": True, "data": {}}}]) == []


def test_sql_connection_kwargs_inject_timeouts(monkeypatch):
    """SQL 健壮性：每次连接都带连接/读/写超时，且调用方显式值优先。"""
    from app.adapters import sql_adapter

    captured: dict[str, Any] = {}

    class FakeCursor:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, sql, params=None):
            self._grants = "SHOW GRANTS" in sql
            captured["executed"] = True
        def fetchall(self):
            return [("GRANT SELECT ON `db`.* TO 'ro'@'%'",)] if getattr(self, "_grants", False) else []

    class FakeConn:
        def cursor(self): return FakeCursor()
        def close(self): captured["closed"] = True

    monkeypatch.setattr(sql_adapter.pymysql, "connect", lambda **kw: (captured.update(kw), FakeConn())[1])
    adapter = sql_adapter.SqlAdapter(load_adapter(), connection_kwargs={"host": "x", "read_timeout": 99})
    adapter._fetchall("query_inventory", {})
    assert captured["connect_timeout"] >= 1
    assert captured["read_timeout"] == 99  # 显式值优先
    assert captured["write_timeout"] >= 1
    assert captured["executed"] is True and captured["closed"] is True


def test_sql_slow_query_emits_warning(monkeypatch, caplog):
    """慢查询超过阈值时写 warning 日志，供现场告警采集。"""
    import logging
    from app.adapters import sql_adapter

    class FakeCursor:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, sql, params=None):
            self._grants = "SHOW GRANTS" in sql
            if not self._grants:
                time.sleep(0.01)
        def fetchall(self):
            return [("GRANT SELECT ON `db`.* TO 'ro'@'%'",)] if getattr(self, "_grants", False) else []

    class FakeConn:
        def cursor(self): return FakeCursor()
        def close(self): pass

    monkeypatch.setattr(sql_adapter.pymysql, "connect", lambda **kw: FakeConn())
    monkeypatch.setattr(sql_adapter, "_SQL_SLOW_MS", 1)
    adapter = sql_adapter.SqlAdapter(load_adapter(), connection_kwargs={"host": "x"})
    with caplog.at_level(logging.WARNING, logger="app.adapters.sql_adapter"):
        adapter._fetchall("query_inventory", {})
    assert any("慢查询告警" in rec.message for rec in caplog.records)


def test_entity_whitelist_blocks_hallucinated_sku_code():
    from app.agent.render import has_hallucinated_entity

    executed = [{"name": "query_inventory", "result": {"ok": True, "sku_code": "SKU-A1", "qty": 5}}]
    # 工具结果里有 SKU-A1，回答里编造 SKU-ZZ99 → 拦截
    assert has_hallucinated_entity("SKU-ZZ99 库存 5 件", executed) is True
    # 合法编码放过
    assert has_hallucinated_entity("SKU-A1 库存 5 件", executed) is False


def test_entity_whitelist_allows_user_question_code():
    from app.agent.render import has_hallucinated_entity

    executed = [{"name": "query_inventory", "result": {"ok": True, "rows": []}}]
    # 用户问题里自带的编码，工具查无结果但回答复述合法 → 不拦截
    assert has_hallucinated_entity(
        "SKU-A1 暂无库存", executed, allowed_text="查 SKU-A1 库存"
    ) is False


def test_entity_whitelist_does_not_hurt_chinese_and_display_values():
    from app.agent.render import has_hallucinated_entity

    executed = [{"name": "query_inventory", "result": {"ok": True, "type": "PALLET"}}]
    # 纯中文状态、无分隔符展示值、纯数字都不匹配编码正则 → 不误伤
    assert has_hallucinated_entity("库位类型 PALLET，共 3 条，已入库", executed) is False
    assert has_hallucinated_entity("库存充足", executed) is False


def test_entity_whitelist_multi_segment_location_code():
    from app.agent.render import has_hallucinated_entity

    executed = [{"name": "query_inventory", "result": {"ok": True, "location": "K01-02-03"}}]
    assert has_hallucinated_entity("库位 K01-02-03 可用", executed) is False
    assert has_hallucinated_entity("库位 K01-02-99 可用", executed) is True


def test_status_contradiction_blocks_flipped_risk():
    from app.agent.render import has_contradictory_status

    executed = [{"name": "predict_stockout", "result": {"ok": True, "risk_level": "高"}}]
    # 工具说高风险，回答改成「风险低」→ 拦截
    assert has_contradictory_status("该物料风险低，可不处理", executed) is True
    assert has_contradictory_status("风险为低，无需补货", executed) is True
    # 工具口径「高风险」放过
    assert has_contradictory_status("该物料高风险，需尽快补货", executed) is False


def test_status_contradiction_avoids_false_positives():
    from app.agent.render import has_contradictory_status

    executed = [{"name": "detect_anomalies", "result": {"ok": True, "severity": "高"}}]
    # 动词/程度前缀不是状态判定 → 不误伤
    assert has_contradictory_status("已降低风险，情况改善", executed) is False
    assert has_contradictory_status("较高风险已提示", executed) is False
    # 无状态字段的工具结果 → 不校验
    assert has_contradictory_status("库存 5 件", [{"result": {"ok": True, "qty": 5}}]) is False
    # 用户问题里出现的值放过
    assert has_contradictory_status(
        "风险低", executed, allowed_text="风险低是什么意思"
    ) is False


def test_known_tool_consistency_check_flags_disagreement_without_overriding(monkeypatch):
    """P0-4：开启一致性校验后，分类器与主模型分歧只打标、不覆盖主模型工具调用。"""
    import asyncio

    from app.agent import orchestrator
    from app.tools.registry import ToolDefinition, ToolRegistry

    registry = ToolRegistry()
    registry.register(
        ToolDefinition(name="query_inventory", description="q", parameters={"type": "object", "properties": {"keyword": {"type": "string"}}}),
        lambda **kwargs: kwargs,
    )
    registry.register(
        ToolDefinition(name="predict_stockout", description="q", parameters={"type": "object", "properties": {}}),
        lambda **kwargs: kwargs,
    )

    async def fake_resolve(question, client, names):
        return {"tool": "predict_stockout", "raw": "predict_stockout", "method": "llm-classification"}

    monkeypatch.setattr(orchestrator, "resolve_intent", fake_resolve)
    monkeypatch.setenv("AI_KNOWN_TOOL_CONSISTENCY_CHECK", "1")
    calls = [{"function": {"name": "query_inventory", "arguments": {"keyword": "A"}}}]
    corrected, intent = asyncio.run(orchestrator._route_by_meaning("哪些货快缺货", calls, registry, None))
    # 主模型调用被保留（不覆盖）
    assert corrected[0]["function"]["name"] == "query_inventory"
    # 分歧被标记
    assert intent is not None and intent.get("disagreement") is True
    assert intent.get("classifier_tool") == "predict_stockout"
    monkeypatch.delenv("AI_KNOWN_TOOL_CONSISTENCY_CHECK", raising=False)
