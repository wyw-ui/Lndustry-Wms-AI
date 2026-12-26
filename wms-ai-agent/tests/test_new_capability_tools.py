"""本轮新增 AI 工具测试：仿真/路径/盘点复盘/对账/回退/AGV 配置。"""
import asyncio
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace

from app.agent.render import render_query_answer
from app.domain.models import CheckResult, Device, Location, OutboundOrder, OutboundOrderLine, TaskRecord
from app.tools.registry import ToolRegistry
from app.tools.reconciliation_tools import register_reconciliation_tools
from app.tools.simulation_tools import register_simulation_tools


def _snapshot_adapter() -> SimpleNamespace:
    orders = [
        OutboundOrder(
            id=i + 1, order_no=f"CK{i + 1}", warehouse_code="ck1", priority=2,
            lines=[OutboundOrderLine(
                sku_id=1, sku_code="sku1", quantity=Decimal("5"),
                location_code=f"L{i + 1}", volume_cm3=Decimal("1000"), weight_kg=Decimal("2"),
            )],
        )
        for i in range(4)
    ]
    locations = [
        Location(id=i + 1, code=f"L{i + 1}", warehouse_id=1, row_no=(i % 5) + 1, col_no=(i // 5) + 1)
        for i in range(10)
    ]
    devices = [
        Device(id=1, code="STACKER-1", name="堆垛机1", status=1, warehouse_code="ck1"),
        Device(id=2, code="STACKER-2", name="堆垛机2", status=1, warehouse_code="ck1"),
    ]
    return SimpleNamespace(
        pending_outbound_orders=lambda warehouse_code=None, limit=200: orders,
        list_locations=lambda warehouse_code=None, limit=500: locations,
        device_records=lambda: devices,
    )


def _audit_adapter() -> SimpleNamespace:
    checks = [
        CheckResult(id=1, order_no="PD001", warehouse_code="ck1", sku_id=1, sku_code="sku1",
                    location_code="L1", book_qty=Decimal("10"), real_qty=None, item_count=2, input_count=1),
        CheckResult(id=2, order_no="PD001", warehouse_code="ck1", sku_id=2, sku_code="sku2",
                    location_code="L2", book_qty=Decimal("5"), real_qty=Decimal("4"), item_count=2, input_count=1),
    ]
    tasks = [
        TaskRecord(id=1, task_no="TK001", status=1, warehouse_code="ck1"),
        TaskRecord(id=2, task_no="TK002", status=1, warehouse_code="ck1", finish_time=datetime(2026, 1, 1)),
    ]
    store = SimpleNamespace(
        all_execution_traces=lambda limit=200: [
            {"external_no": "TK001", "detail": {"task_no": "TK001"}},
            {"external_no": "TK001", "detail": {"task_no": "TK001"}},
        ],
        list=lambda status, limit: [{"id": 1, "status": "executed"}],
    )
    return SimpleNamespace(
        check_results=lambda: checks,
        task_records=lambda warehouse_code=None, limit=1000: tasks,
        pending_outbound_orders=lambda warehouse_code=None, limit=200: [],
    ), store


def _call(registry: ToolRegistry, name: str, **kwargs: object) -> dict:
    return asyncio.run(registry.call(name, kwargs))


def test_simulation_tools_registered_and_read_only():
    registry = register_simulation_tools(ToolRegistry(), _snapshot_adapter())
    assert set(registry.names()) == {"run_simulation", "plan_mapf", "solve_jobasrp"}
    assert all(defn.read_only for defn in registry.definitions())


def test_simulation_tools_return_chinese_final_answer():
    registry = register_simulation_tools(ToolRegistry(), _snapshot_adapter())
    result = _call(registry, "run_simulation")
    assert result["ok"] is True
    answer = result["meta"]["final_answer"]
    assert "仿真已完成" in answer
    assert result["data"]["metrics"]["wave_count"] >= 1
    assert "机器" not in answer and "algorithm" not in answer
    # 确定性渲染路径：客户只看中文 final_answer，不经过模型改写。
    executed = [{"name": "run_simulation", "result": result}]
    assert render_query_answer(executed) == answer


def test_mapf_and_jobasrp_report_simulation_source():
    registry = register_simulation_tools(ToolRegistry(), _snapshot_adapter())
    mapf = _call(registry, "plan_mapf", agv_count=3)
    jobasrp = _call(registry, "solve_jobasrp", max_batch_size=4)
    assert mapf["ok"] is True and mapf["meta"]["data_source"] == "simulation"
    assert jobasrp["ok"] is True and jobasrp["meta"]["data_source"] == "simulation"
    assert "软件推演" in mapf["meta"]["final_answer"]
    assert "启发式" in jobasrp["meta"]["final_answer"]


def test_simulation_tools_reject_unknown_argument():
    registry = register_simulation_tools(ToolRegistry(), _snapshot_adapter())
    result = _call(registry, "run_simulation", bogus="x")
    # 未声明参数被收敛掉，不影响真实查询；不会把幻觉字段透传到 handler。
    assert result["ok"] is True


def test_reconciliation_tools_registered_and_read_only():
    adapter, store = _audit_adapter()
    registry = register_reconciliation_tools(ToolRegistry(), adapter, store_getter=lambda: store)
    assert set(registry.names()) == {
        "check_blind_input", "check_recheck", "trace_reconcile", "rollback_checklist",
    }
    assert all(defn.read_only for defn in registry.definitions())


def test_blind_input_hides_book_qty_for_unentered_rows():
    adapter, store = _audit_adapter()
    registry = register_reconciliation_tools(ToolRegistry(), adapter, store_getter=lambda: store)
    result = _call(registry, "check_blind_input")
    assert result["ok"] is True
    assert result["data"]["summary"]["blind"] == 1
    assert result["data"]["summary"]["diff"] == 1
    for row in result["data"]["detail"]:
        assert "账面数" not in row
    assert "不展示账面数" in result["meta"]["final_answer"]


def test_recheck_lists_diff_without_writing():
    adapter, store = _audit_adapter()
    registry = register_reconciliation_tools(ToolRegistry(), adapter, store_getter=lambda: store)
    result = _call(registry, "check_recheck")
    assert result["ok"] is True
    assert result["data"]["summary"]["diff"] == 1
    assert result["data"]["detail"][0]["差异数"] == -1.0
    assert "不做库存调整" in result["meta"]["final_answer"]


def test_trace_reconcile_detects_missing_and_duplicate():
    adapter, store = _audit_adapter()
    registry = register_reconciliation_tools(ToolRegistry(), adapter, store_getter=lambda: store)
    result = _call(registry, "trace_reconcile")
    assert result["ok"] is True
    assert result["data"]["summary"]["unlinked"] == 1
    assert result["data"]["summary"]["duplicate"] == 1
    assert "重复回执" in result["meta"]["final_answer"]


def test_trace_reconcile_short_task_no_does_not_false_match():
    """短任务号不能用字符串包含匹配，否则大量留痕被误判为重复回执。"""
    from app.tools.reconciliation_tools import _trace_matches_task

    trace = {"external_no": "TK-1001", "detail": {"task_no": "TK-1001"}}
    assert _trace_matches_task(trace, "TK-1001") is True
    assert _trace_matches_task(trace, "1") is False
    assert _trace_matches_task(trace, "1001") is False
    assert _trace_matches_task(trace, "") is False


def test_trace_reconcile_without_store_states_limitation():
    adapter, _ = _audit_adapter()
    registry = register_reconciliation_tools(ToolRegistry(), adapter, store_getter=lambda: None)
    result = _call(registry, "trace_reconcile")
    assert result["ok"] is True
    assert "审计库未就绪" in result["meta"]["final_answer"]


def test_rollback_checklist_counts_unfinished_tasks():
    adapter, store = _audit_adapter()
    registry = register_reconciliation_tools(ToolRegistry(), adapter, store_getter=lambda: store)
    result = _call(registry, "rollback_checklist")
    assert result["ok"] is True
    items = {item["核查项"]: item["数量"] for item in result["data"]["items"]}
    assert items["在途未结任务"] == 1
    assert items["已执行建议"] == 1
    assert "不执行回退" in result["meta"]["final_answer"]


def test_agv_dispatch_selector_default_simulation():
    from app.twin.adapters import SimulatedAgvAdapter, build_agv_dispatch

    adapter = build_agv_dispatch("simulation")
    assert isinstance(adapter, SimulatedAgvAdapter)
    assert adapter.kind == "simulation"


def test_agv_dispatch_selector_rejects_real_http_without_url():
    from app.twin.adapters import build_agv_dispatch

    try:
        build_agv_dispatch("real_http", "")
    except ValueError:
        return
    raise AssertionError("真实 HTTP 模式缺少 base_url 时应拒绝")


def test_agv_command_returns_evidence_chain():
    from app.main import TwinAgvCommand, twin_agv

    result = asyncio.run(twin_agv(TwinAgvCommand(
        command="assign", agv_id="AGV-1", target="1-2-4-1", task_no="TASK-9",
    )))
    assert result["evidence"]["task_no"] == "TASK-9"
    assert result["evidence"]["trace_id"] == "AGV-TASK-9"
    assert result["evidence"]["source"] in {"simulation", "real_http"}
    asyncio.run(twin_agv(TwinAgvCommand(command="cancel", task_no="TASK-9")))
