"""第 58 轮 P0-A~P0-J 逐条核对回归门禁。"""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_p0_a_single_account_scope_and_multi_account_hard_block(monkeypatch):
    from app.release_gate import load_release_gate, release_gate_status

    auth = yaml.safe_load((ROOT / "config" / "auth_scope.yaml").read_text(encoding="utf-8"))
    assert auth["auth_mode"] == "single_service_account"
    assert auth["approval_identity_trust"] == "unverified_claimed_only"
    state = load_release_gate()
    assert state["release_allowed"] is False
    assert state["auth_scope"]["auth_mode"] == "single_service_account"
    assert "M-1" not in state["machine_blocker_ids"]
    # 第 60 轮：M-2 与 check_deployment_freshness.py 动态一致（重打包 PASS 后解除）
    import importlib.util as _ilu_f
    _f_spec = _ilu_f.spec_from_file_location("_r58_freshness", ROOT / "scripts" / "check_deployment_freshness.py")
    _f_mod = _ilu_f.module_from_spec(_f_spec)
    _f_spec.loader.exec_module(_f_mod)
    assert ("M-2" in state["machine_blocker_ids"]) is (not _f_mod.check()["ok"])
    assert "G-1" in state["blockers"]  # 客户知情签字仍不可省略
    m1 = next(m for m in json.loads((ROOT / "config" / "release_gate.json").read_text(encoding="utf-8"))
              ["machine_release_blockers"] if m["id"] == "M-1")
    assert m1["applies_when"] == "auth_mode=multi_account"
    # 切换多账号：即使 G-1~G-5 全签，M-1 恒 BLOCKED（签字不可替代）
    monkeypatch.setenv("WMS_AUTH_MODE", "multi_account")
    cfg = json.loads((ROOT / "config" / "release_gate.json").read_text(encoding="utf-8"))
    for g in cfg["gates"]:
        g.update({"status": "SIGNED", "signed_by": "张三", "signed_at": "2026-12-26",
                  "evidence_ref": "controlled://acceptance/G-5/sampling_log.json + controlled://acceptance/G-5/g5_sampling_verify.json(ok=true)"})
        if g["id"] == "G-5":
            g.update({"g5_sampling_method": "reproducible_hash", "g5_verify_ok": True})
    # 模拟 M-2 已通过，仅检验 M-1 在 signed 配置下仍阻断
    cfg["machine_release_blockers"] = [m for m in cfg["machine_release_blockers"] if m["id"] == "M-1"]
    result = release_gate_status(cfg)
    assert result["release_allowed"] is False
    assert "M-1" in result["machine_blocker_ids"]
    assert result["auth_scope"]["auth_mode"] == "multi_account"
    # 硬原则 2 与 M-1 不再互相矛盾
    builder = (ROOT / "scripts" / "docgen" / "build_doc.py").read_text(encoding="utf-8")
    assert "NOT_APPLICABLE_SINGLE_ACCOUNT" in builder and "多账号模式属范围外" in builder


def test_p0_b_physical_diagnostics_docstring_and_blocking_not_approvable():
    from app.algorithms.wave import _physical_diagnostics
    from app.domain.models import OutboundOrder, OutboundOrderLine
    from app.main import _blocking_suggestion_items

    src = (ROOT / "app" / "algorithms" / "wave.py").read_text(encoding="utf-8")
    doc = src.split("def _physical_diagnostics(")[1].split('"""')[1]
    assert "blocking=True" in doc and "不可审批执行" in doc
    order = OutboundOrder(
        id=1, order_no="O1", warehouse_code="ck1", priority=2,
        lines=[OutboundOrderLine(sku_id=1, sku_code="S1", quantity=Decimal("1"),
                                 location_code="L1")],
    )
    diag = _physical_diagnostics([order], {"L1": (1.0, 1.0)}, {"enabled": True})
    assert diag["blocking"] is True and diag["suggestion_center_whitelisted"] is False
    assert diag["fail_closed"] is True
    content = {
        "data": [{"wave_index": 1, "physical_diagnostics": diag}],
        "meta": {"auto_approve_allowed": False},
    }
    assert _blocking_suggestion_items(content) == [1]
    tools_src = (ROOT / "app" / "tools" / "algorithm_tools.py").read_text(encoding="utf-8")
    assert 'auto_approve_allowed=effective_strategy != "SAVINGS" and not blocking_waves' in tools_src


def test_p0_c_asrs_uncalibrated_default_fail_closed_and_warn_blocked():
    """第 59 轮补强：未标定默认 fail_closed（非 0 候选诊断）、warn 强制阻断、已标定才放行。"""
    import asyncio
    from app.adapters.sql_adapter import SqlAdapter
    from app.algorithms.params import asrs_distance_guard
    from app.algorithms.slotting import suggest_locations
    from app.domain.models import Location, Sku
    from app.tools.algorithm_tools import register_algorithm_tools
    from app.tools.registry import ToolRegistry

    locs = [
        Location(id=i, code=f"K{i}", warehouse_id=1, row_no=i, col_no=1, layer_no=layer,
                 max_weight=Decimal("1000"), max_volume=Decimal("100000"), status="AVAILABLE")
        for i, layer in enumerate([1, 2], start=1)
    ]
    sku = Sku(id=1, code="SKU-ASRS", name="测试物料", weight=Decimal("1"),
              length=10, width=10, height=10)
    # 1) 多层 + vertical/layer 均缺省或 1.0 + distance_calibrated=null → 默认 fail_closed
    for cfg in ({}, {"vertical_weight": 1.0, "layer_height_units": 1.0}):
        default_guard = asrs_distance_guard(cfg, locs)
        assert default_guard["policy"] == "fail_closed"
        assert default_guard["fail_closed"] is True and default_guard["blocking"] is True
        assert default_guard["suggestion_center_whitelisted"] is False
        assert default_guard["auto_approve_allowed"] is False
        rejected: list[dict] = []
        assert suggest_locations(sku, locs, [], quantity=1, params=cfg, rejected_out=rejected) == []
        assert rejected and all(r["reason"] == "asrs_distance_uncalibrated" for r in rejected)
    # 2) 显式 warn → 仍 blocking=true / suggestion_center_whitelisted=false / auto_approve_allowed=false
    warn_guard = asrs_distance_guard({"asrs_uncalibrated_policy": "warn"}, locs)
    assert warn_guard["fail_closed"] is False and warn_guard["data_source"] == "uncalibrated"
    assert warn_guard["blocking"] is True
    assert warn_guard["suggestion_center_whitelisted"] is False
    assert warn_guard["auto_approve_allowed"] is False
    # 3) 真正 calibrated=true（系数≠1.0 或显式 true）才允许正常建议
    for cfg in ({"distance_model": "asrs_3d", "vertical_weight": 10.0, "layer_height_units": 1.0},
                {"distance_model": "asrs_3d", "distance_calibrated": True}):
        cal_guard = asrs_distance_guard(cfg, locs)
        assert cal_guard["calibrated"] is True and cal_guard["blocking"] is False
        assert cal_guard["effective_distance_model"] == "asrs_3d"
        assert suggest_locations(sku, locs, [], quantity=1, params=cfg)
    # 4) 工具层 meta 锁定 fail_closed 与 warn 两种阻断路径
    class _AsrsAdapter(SqlAdapter):
        def __init__(self):
            pass
        def list_skus(self, sku_code=None, limit=5):
            return [sku]
        def list_locations(self, warehouse_code=None, limit=500):
            return locs
        def location_occupancy(self):
            return []
        def analysis_movements(self, since=None):
            return []
        def batch_available(self, sku_code):
            return False

    registry = register_algorithm_tools(ToolRegistry(), _AsrsAdapter())
    for section in ({"asrs_uncalibrated_policy": "fail_closed"},
                    {"asrs_uncalibrated_policy": "warn"}):
        import app.tools.algorithm_tools as at
        old = at.algorithm_section
        at.algorithm_section = lambda name, s=section: s if name == "slotting" else old(name)
        try:
            res = asyncio.run(registry.call("suggest_locations", {"sku_code": "SKU-ASRS"}))
        finally:
            at.algorithm_section = old
        meta = res["meta"]
        assert meta["blocking"] is True
        assert meta["suggestion_center_whitelisted"] is False
        assert meta["auto_approve_allowed"] is False
        if section["asrs_uncalibrated_policy"] == "fail_closed":
            assert meta["fail_closed"] is True and meta["not_zero_candidates"] is True
            assert meta["reason_code"] == "asrs_distance_uncalibrated"
    tools_src = (ROOT / "app" / "tools" / "algorithm_tools.py").read_text(encoding="utf-8")
    assert 'row["physical_diagnostics"]' in tools_src
    assert "suggestion_center_whitelisted=not asrs_blocking" in tools_src
    # 5) 前端红色阻断由 asrsBlockingNotice 与 blocking_excluded 共同承载
    guard_src = (ROOT.parent / "Web" / "src" / "utils" / "decisionGuard.ts").read_text(encoding="utf-8")
    vue_src = (ROOT.parent / "Web" / "src" / "views" / "wms" / "aiCopilot" / "index.vue").read_text(encoding="utf-8")
    assert "asrsBlockingNotice" in guard_src and "asrsBlockingNotice" in vue_src
    assert "copilot__blocked" in vue_src


def test_p0_d_calibration_limits_single_source():
    from app.simulation.engine import CALIBRATION_LIMITS

    assert CALIBRATION_LIMITS == {
        "meters_per_grid": 10.0,
        "walk_speed_m_per_min": 180.0,
        "pick_minutes_per_stop": 15.0,
    }
    checker = (ROOT / "scripts" / "check_algorithm_contract.py").read_text(encoding="utf-8")
    assert "CALIBRATION_LIMITS" in checker and "≤100m" in checker
    for path in (ROOT / "docs" / "WMS-AI全能力总览.md", ROOT / "docs" / "审查意见逐条核对结论.md"):
        txt = path.read_text(encoding="utf-8")
        assert "meters_per_grid=10" in txt and "walk_speed_m_per_min=180" in txt
        assert "pick_minutes_per_stop=15" in txt
        for stale in ("≤100m", "600m/min", "≤120分"):
            assert stale not in txt, path.name


def test_p0_e_dock_capacity_real_queue_modeled():
    from app.domain.models import Device, Location, OutboundOrder, OutboundOrderLine
    from app.simulation.engine import run_simulation

    orders = [
        OutboundOrder(
            id=i, order_no=f"O{i}", warehouse_code="ck1", priority=2,
            lines=[OutboundOrderLine(sku_id=1, sku_code="S1", quantity=Decimal("1"),
                                     location_code="L1")],
        )
        for i in range(1, 6)
    ]
    locations = [
        Location(id=i, code=f"L{i}", warehouse_id=1, row_no=i, col_no=1, layer_no=1)
        for i in range(1, 6)
    ]
    devices = [Device(id=1, code="STACKER-1", name="堆垛机1", device_type=1, status=1)]
    base = run_simulation(orders=orders, locations=locations, devices=devices)
    limited = run_simulation(
        orders=orders, locations=locations, devices=devices,
        dock_capacity=1, dock_service_minutes=5,
    )
    # 第 59 轮 P0-E：capacity 唯一决定建模，queue_model 为派生标签，三种组合无死代码/误读
    zero_finite = run_simulation(
        orders=orders, locations=locations, devices=devices,
        dock_capacity=0, dock_queue_model="finite", dock_service_minutes=5,
    )
    limited_infinite = run_simulation(
        orders=orders, locations=locations, devices=devices,
        dock_capacity=1, dock_queue_model="infinite", dock_service_minutes=5,
    )
    assert base["data_source"]["dock_queue_model"] == "infinite"
    assert zero_finite["data_source"]["dock_queue_model"] == "infinite"
    assert zero_finite["model_assumptions"]["station_zero_queue"] is True
    assert zero_finite["metrics"]["makespan_minutes"] == base["metrics"]["makespan_minutes"]
    assert limited["data_source"]["dock_queue_model"] == "finite"
    assert limited_infinite["data_source"]["dock_queue_model"] == "finite"
    assert limited_infinite["metrics"]["makespan_minutes"] == limited["metrics"]["makespan_minutes"]
    assert base["model_assumptions"]["station_zero_queue"] is True
    assert limited["model_assumptions"]["station_zero_queue"] is False
    assert limited["model_assumptions"]["station_capacity"] == 1
    assert limited["metrics"]["makespan_minutes"] > base["metrics"]["makespan_minutes"]
    assert any(ev["event"] == "站台排队开始" for ev in limited["timeline"])


def test_p0_f_cross_warehouse_shortages_in_stockout_and_replenishment():
    from app.algorithms.intelligence import predict_stockout, suggest_replenishment
    from app.domain.models import InventoryItem, StockWarning

    sku_id = 42
    forecasts = [{"sku_id": sku_id, "sku_code": "SKU-X", "avg_daily_demand": 1.0}]
    inventory = [
        InventoryItem(sku_id=sku_id, sku_code="SKU-X", warehouse_id=1, warehouse_code="WH1",
                      available_qty=Decimal("5")),
        InventoryItem(sku_id=sku_id, sku_code="SKU-X", warehouse_id=2, warehouse_code="WH2",
                      available_qty=Decimal("100")),
    ]
    warnings = [
        StockWarning(id=1, sku_id=sku_id, warehouse_code="WH1", min_stock=Decimal("20")),
        StockWarning(id=2, sku_id=sku_id, warehouse_code="WH2", min_stock=Decimal("10")),
    ]
    stockout = predict_stockout(forecasts, inventory, warnings)[0]
    assert stockout["risk_level"] == "高"
    assert stockout["warehouse_shortages"] and "缺口 15.00" in stockout["warehouse_shortages"][0]
    assert "单仓缺口" in stockout["reason"]
    replenish = suggest_replenishment(forecasts, inventory, warnings)[0]
    assert replenish["trigger"] == "单仓缺口（全局聚合掩盖）"
    assert Decimal(replenish["suggested_qty"]) >= Decimal("15")
    assert replenish["warehouse_shortages"] and "单仓缺口" in replenish["in_transit_note"]
    assert "调拨" in replenish["transfer_hint"] and replenish["transfer_priority"]
    # 单仓查询不受跨仓单仓缺口逻辑影响
    single = suggest_replenishment(forecasts, inventory[:1], warnings[:1])[0]
    assert single["warehouse_shortages"] == []
    assert "单仓缺口（全局聚合掩盖）" not in single["trigger"]


def test_p0_g_interval_origin_reported_and_json():
    report = (ROOT / "docs" / "当前评测与证据基线.md").read_text(encoding="utf-8")
    for token in ("interval_mode=auto", "effective_interval_mode=", "interval_source=",
                  "interval_degraded=true", "sample_count=", "global_decision_usable=false",
                  "配置经验包络", "区间来源（P0-G）"):
        assert token in report, token
    data = json.loads((ROOT / "docs" / "ai-fulltest" / "algorithm-backtest-2026-12-19.json")
                      .read_text(encoding="utf-8"))
    origin = data["interval_origin"]
    assert origin["interval_mode"] == "auto"
    assert origin["effective_interval_mode"] == ["envelope", "residual"]
    assert origin["interval_degraded"] is True
    assert "经验包络" in str(origin["interval_source"])
    assert origin["sample_count"] > 0 and origin["evaluated_sample_count"] == 3
    fd = data["sections"]["forecast_demand"]
    assert fd["interval_degraded"] is True and fd["train_sample_count"] > 0
    assert fd["effective_interval_mode"] == ["envelope", "residual"]
    assert data["global_decision_usable"] is False and fd["global_decision_usable"] is False


def test_p0_h_i_j_hard_gates():
    from app.algorithms.wave import evaluate_savings_demotion
    from app.tools.registry import ToolRegistry
    from app.tools.simulation_tools import register_simulation_tools

    report = (ROOT / "docs" / "当前评测与证据基线.md").read_text(encoding="utf-8")
    assert "suggested_headcount = max(1, round" not in report
    assert "无 `max(1, ...)`" in report
    schema = register_simulation_tools(ToolRegistry(), None).get("plan_mapf").parameters["properties"]
    assert "allow_multilevel_projection" not in schema
    review = yaml.safe_load((ROOT / "config" / "savings_demotion_review.yaml").read_text(encoding="utf-8"))
    assert review["synthetic_only_permanent"] is False
    assert (ROOT / "scripts" / "review_savings_demotion.py").is_file()
    demotion = evaluate_savings_demotion({"150": 18.1, "300": 14.4})
    assert demotion["demoted"] is True
    assert demotion["basis"] == "synthetic_stress_test" and demotion["calibrated"] is False
    assert demotion["review_required"] is True and demotion["synthetic_only_permanent"] is False
    assert "review_savings_demotion.py" in demotion["restore_entry"]
    guard = (ROOT.parent / "Web" / "src" / "utils" / "decisionGuard.ts").read_text(encoding="utf-8")
    assert "合成降级非永久结论" in guard


def test_p0_i_http_tool_handler_algorithm_three_layer_projection_gate(monkeypatch):
    """第 59 轮 P0-I：LLM schema / HTTP /twin/mapf / 工具 handler / 算法层均默认 fail-closed。"""
    import asyncio
    from types import SimpleNamespace
    from app.domain.models import Location
    from app.main import TwinMapfRequest, twin_mapf
    from app.simulation.mapf import plan_mapf
    from app.tools.registry import ToolRegistry
    from app.tools.simulation_tools import register_simulation_tools

    locations = [
        Location(id=i, code=f"K{i}", warehouse_id=1, row_no=i, col_no=1, layer_no=layer)
        for i, layer in enumerate([1, 2], start=1)
    ]
    # 算法层默认 false
    denied = plan_mapf(orders=[], locations=locations)
    assert denied["ok"] is False and denied["projection_accepted"] is False
    # HTTP 端点不接收 allow_multilevel_projection，传 true 无效且 fail-closed
    assert "allow_multilevel_projection" not in TwinMapfRequest.model_fields
    payload = TwinMapfRequest(warehouse_code="WH1", allow_multilevel_projection=True)
    assert not hasattr(payload, "allow_multilevel_projection")
    captured: dict = {}

    def _captured_mapf(**kwargs):
        captured.update(kwargs)
        return plan_mapf(**kwargs)

    monkeypatch.setattr("app.main._load_simulation_snapshot", lambda adapter, code: {"orders": [], "locations": locations})
    monkeypatch.setattr("app.main.plan_mapf", _captured_mapf)
    http_res = asyncio.run(twin_mapf(
        payload, SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(adapter=object())))
    ))
    assert captured.get("allow_multilevel_projection", False) is False
    assert http_res["ok"] is False and http_res["projection_accepted"] is False
    # 工具 handler：无 env 审批时传 true 恒 fail-closed
    monkeypatch.delenv("WMS_ALLOW_MULTILEVEL_PROJECTION", raising=False)
    import app.tools.simulation_tools as st
    monkeypatch.setattr(st, "_snapshot", lambda adapter, code: {"orders": [], "locations": locations})
    registry = register_simulation_tools(ToolRegistry(), object())
    assert "allow_multilevel_projection" not in registry.get("plan_mapf").parameters["properties"]
    handler = registry._handlers["plan_mapf"]
    blocked = handler(warehouse_type="multilevel", allow_multilevel_projection=True)
    if not isinstance(blocked, dict):
        blocked = blocked.model_dump()
    assert blocked["ok"] is False and blocked["meta"]["projection_accepted"] is False
    assert blocked["meta"]["manual_approval_required"] is True
    # 唯一例外：人工直调 + 显式环境开关
    monkeypatch.setenv("WMS_ALLOW_MULTILEVEL_PROJECTION", "true")
    approved = handler(warehouse_type="multilevel", allow_multilevel_projection=True)
    if not isinstance(approved, dict):
        approved = approved.model_dump()
    assert approved["meta"]["projection_accepted"] is True
    assert approved["meta"]["manual_approval_required"] is True


def test_p0_j_restore_requires_manual_signoff_real_backtest_and_jsonl_audit(monkeypatch, tmp_path):
    """第 59 轮 P0-J：恢复仅人工 CLI、需业务签字+真实回测、写 JSONL 审计且不自动改 calibrated。"""
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location(
        "_wms_savings_review", ROOT / "scripts" / "review_savings_demotion.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cfg_path = tmp_path / "savings_demotion_review.yaml"
    audit_path = tmp_path / "savings_demotion_review_log.jsonl"
    cfg_path.write_text(
        (ROOT / "config" / "savings_demotion_review.yaml").read_text(encoding="utf-8")
        .replace("docs/ai-fulltest/savings_demotion_review_log.jsonl", str(audit_path)),
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "CONFIG", cfg_path)
    # 无业务签字 / restore 无真实回测均拒绝
    monkeypatch.setattr(sys, "argv", ["review_savings_demotion.py", "--action", "confirm", "--reviewer", "张三"])
    try:
        mod.main()
        raise AssertionError("缺业务签字必须拒绝")
    except SystemExit as exc:
        assert exc.code == 2  # argparse 强制 --business-signoff-ref 必填
    monkeypatch.setattr(sys, "argv", [
        "review_savings_demotion.py", "--action", "restore", "--reviewer", "张三",
        "--business-signoff-ref", "controlled://acceptance/savings_signoff.pdf",
    ])
    try:
        mod.main()
        raise AssertionError("restore 缺真实回测必须拒绝")
    except SystemExit as exc:
        assert "真实回测报告" in str(exc)
    assert not audit_path.exists()
    # 受控恢复必须写 JSONL 审计（谁/何时/依据/真实回测文件/业务签字），恢复前 calibrated 不变
    monkeypatch.setattr(sys, "argv", [
        "review_savings_demotion.py", "--action", "restore", "--reviewer", "张三",
        "--business-signoff-ref", "controlled://acceptance/savings_signoff.pdf",
        "--real-backtest-report", "controlled://acceptance/real_backtest_8w.pdf",
        "--note", "8 周真实回测复核通过",
    ])
    assert mod.main() == 0
    rows = [json.loads(line) for line in audit_path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 1
    row = rows[0]
    assert row["reviewer"] == "张三" and row["reviewed_at"]
    assert row["business_signoff_ref"] == "controlled://acceptance/savings_signoff.pdf"
    assert row["real_backtest_report"] == "controlled://acceptance/real_backtest_8w.pdf"
    assert row["basis"] == "synthetic_stress_test" and row["calibrated"] is False
    assert row["synthetic_only_permanent"] is False
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    assert cfg["status"] == "restored_for_real_backtest" and cfg["calibrated"] is False
    # 恢复入口未注册为 LLM/工具，不可自动调用
    tools_src = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "app" / "tools").glob("*.py"))
    assert "review_savings_demotion" not in tools_src
