"""第 73 轮攻击面与演化边界闭环：SQL 锁语句/物理只读账号、回放报告代码归因、
三层降级优先级 8 组合、门禁 blocking_reasons 单一收口、工具超时独立硬失败与物理诊断合取。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

import pytest
import yaml

from app.adapters import sql_adapter
from app.adapters.sql_adapter import AdapterError, _assert_read_only_sql, _assert_readonly_grants
from app.agent.orchestrator import Orchestrator
from app.agent.tool_guard import guard_tool_execution
from app.algorithms.wave import _physical_diagnostics
from app.audit.strategy_health import DEMODION_PRECEDENCE, _resolve_demotion
from app.domain.models import OutboundOrder, OutboundOrderLine
from app.release_gate import release_gate_status
from scripts import check_algorithm_contract as contract_gate

ROOT = Path(__file__).resolve().parents[1]


class _FakeCursor:
    def __init__(self, grants=None, fail=False):
        self.grants = grants if grants is not None else []
        self.fail = fail
        self.executed: list[str] = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        self.executed.append(sql)
        if self.fail:
            raise RuntimeError("grants unavailable")

    def fetchall(self):
        return self.grants


class _FakeConnection:
    def __init__(self, cursor):
        self.cursor_obj = cursor

    def cursor(self):
        return self.cursor_obj


def test_sql_rejects_locking_and_file_loading_clauses():
    for bad in (
        "SELECT * FROM t FOR UPDATE",
        "SELECT * FROM t FOR SHARE",
        "SELECT * FROM t LOCK IN SHARE MODE",
        "SELECT * FROM t INTO OUTFILE '/tmp/x'",
        "SELECT * FROM t INTO DUMPFILE '/tmp/x'",
        "SELECT 1 INTO @v",
        "SELECT 1; LOAD DATA LOCAL INFILE '/etc/passwd' INTO TABLE t",
        "SELECT * FROM t /*!50000 FOR UPDATE */",
    ):
        with pytest.raises(AdapterError):
            _assert_read_only_sql(bad, "unit")
    # 字面量与注释内的关键词不误伤
    assert _assert_read_only_sql("SELECT 'FOR UPDATE' AS literal", "unit")["sha256"]
    assert _assert_read_only_sql("SELECT 1 /* FOR UPDATE */", "unit")["sha256"]


def test_readonly_grants_physical_baseline_fail_closed(monkeypatch, caplog):
    # 生产默认 SELECT-only 强制；测试会话的离线样例库豁免在此显式关闭
    monkeypatch.delenv("WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT", raising=False)
    ok = _FakeConnection(_FakeCursor([
        "GRANT USAGE ON *.* TO 'ro'@'%'",
        "GRANT SELECT ON `wms`.* TO 'ro'@'%'",
    ]))
    _assert_readonly_grants(ok)
    assert ok.cursor_obj.executed == ["SHOW GRANTS"]

    # dict cursor（DictCursor）兼容
    dict_conn = _FakeConnection(_FakeCursor([{"Grants for ro@%": "GRANT SELECT ON `wms`.* TO 'ro'@'%"}]))
    _assert_readonly_grants(dict_conn)

    for grants in (
        ["GRANT SELECT, UPDATE ON `wms`.* TO 'rw'@'%'"],
        ["GRANT ALL PRIVILEGES ON *.* TO 'root'@'%'"],
        ["GRANT SELECT ON `wms`.* TO 'ro'@'%'", "GRANT FILE ON *.* TO 'ro'@'%'"],
        ["GRANT SELECT, LOCK TABLES ON `wms`.* TO 'ro'@'%'"],
        ["GRANT 'readonly_role'@'%' TO 'u'@'%'"],
        [],
    ):
        with pytest.raises(AdapterError, match="只读账号校验失败"):
            _assert_readonly_grants(_FakeConnection(_FakeCursor(grants)))

    with pytest.raises(AdapterError, match="只读账号校验失败"):
        _assert_readonly_grants(_FakeConnection(_FakeCursor(fail=True)))

    # 显式风险豁免仅允许已知写权限账号，且必须写 WARNING 披露，不得伪称物理只读
    monkeypatch.setenv("WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT", "1")
    with caplog.at_level("WARNING", logger="app.adapters.sql_adapter"):
        _assert_readonly_grants(_FakeConnection(_FakeCursor([
            "GRANT ALL PRIVILEGES ON *.* TO 'sample'@'%'",
        ])))
    assert any("只读账号基线已显式豁免" in rec.message for rec in caplog.records)
    # 无法验证的情况即使豁免也仍 fail-closed
    with pytest.raises(AdapterError, match="只读账号校验失败"):
        _assert_readonly_grants(_FakeConnection(_FakeCursor(fail=True)))

    # 两条真连接路径均经过 SHOW GRANTS 校验，不存在绕过物理只读基线的旁路
    src = (ROOT / "app" / "adapters" / "sql_adapter.py").read_text(encoding="utf-8")
    assert src.count("_assert_readonly_grants(connection)") == 2


def test_replay_report_bound_to_current_algorithm_code_and_params():
    cfg = yaml.safe_load((ROOT / "config" / "algorithm_contract.yaml").read_text(encoding="utf-8"))
    schema = cfg["forecast"]["decision_usable_attestation"]["replay_report_schema"]
    assert "algorithm_params_hash" in schema["required_fields"]
    assert "algorithm_code_hash" in schema["required_fields"]
    params_hash = str(cfg["algorithm_params_hash"])
    code_hash = contract_gate._algorithm_code_hash()
    assert len(code_hash) == 64
    good = {
        "wmape_pct": 18.7, "mape_pct": 21.5, "sample_size": 30,
        "skus_covered": ["SKU-1", "SKU-2", "SKU-3"],
        "holdout_labels": [f"L{i}" for i in range(1, 12)],
        "min_samples_per_metric_met": True,
        "algorithm_params_hash": params_hash,
        "algorithm_code_hash": code_hash,
        "backtest_script_hash": contract_gate._backtest_script_hash(),
        "backtest_metrics_hash": contract_gate._backtest_computation_ast_hash(),
    }
    assert contract_gate.validate_replay_report_schema(
        good, schema, 30, expected_params_hash=params_hash, expected_code_hash=code_hash
    ) == []
    stale_params = contract_gate.validate_replay_report_schema(
        {**good, "algorithm_params_hash": "0" * 64}, schema, 30,
        expected_params_hash=params_hash, expected_code_hash=code_hash,
    )
    assert any("algorithm_params_hash" in msg for msg in stale_params)
    stale_code = contract_gate.validate_replay_report_schema(
        {**good, "algorithm_code_hash": "0" * 64}, schema, 30,
        expected_params_hash=params_hash, expected_code_hash=code_hash,
    )
    assert any("algorithm_code_hash" in msg for msg in stale_code)
    # _deep_review_checks 使用动态源码哈希校验当前代码归因
    script = (ROOT / "scripts" / "check_algorithm_contract.py").read_text(encoding="utf-8")
    assert "expected_code_hash=_algorithm_code_hash()" in script


def test_three_tier_demotion_precedence_all_eight_combinations():
    assert DEMODION_PRECEDENCE == (
        "real_online_consecutive_degradation > manual_restore > synthetic_demotion"
    )
    for real in (False, True):
        for manual in (False, True):
            for synthetic in (False, True):
                out = _resolve_demotion(
                    real_online_degradation=real,
                    manual_restored=manual,
                    synthetic_demoted=synthetic,
                    observed_batches=2,
                    min_consecutive=2,
                    strategy="SAVINGS",
                    threshold_pct=10.0,
                    consecutive_batches=2,
                )
                assert out["force_demote"] is (real or (not manual and synthetic))
                expected_basis = (
                    "real_online_consecutive_degradation" if real
                    else ("manual_restore" if manual
                          else ("synthetic_demotion" if synthetic else "none"))
                )
                assert out["effective_basis"] == expected_basis
                assert out["status"] == (
                    "DEMOTED_CONSECUTIVE_DEGRADATION" if real
                    else "HEALTHY_NO_CONSECUTIVE_DEGRADATION"
                )


def test_release_gate_blocking_reasons_single_collection():
    cfg_path = ROOT / "config" / "release_gate.json"
    # 已绑定哈希的受控 URI 不可读：_g5_local_report 返回 (True, None) 不构成放行
    controlled = release_gate_status(
        {"gates": [{"id": "G-5", "status": "SIGNED", "signed_by": "张三",
                    "signed_at": "2026-12-29", "evidence_ref": "controlled://acceptance/g5.pdf",
                    "evidence_sha256": "a" * 64}]},
        cfg_path,
    )
    assert controlled["release_allowed"] is False
    assert "G-5:EVIDENCE_HASH:CONTROLLED_ARCHIVE_UNREADABLE" in controlled["blocking_reasons"]
    assert "EVIDENCE_HASH:CONTROLLED_ARCHIVE_UNREADABLE" in controlled["gate_blocking_reasons"]["G-5"]
    assert "G-5" in controlled["blockers"]

    # 本地声明证据缺失：即使未绑定哈希也必须硬阻断
    missing = release_gate_status(
        {"gates": [{"id": "G-1", "status": "SIGNED", "signed_by": "张三",
                    "signed_at": "2026-12-29", "evidence_ref": str(cfg_path.parent / "deleted.pdf")}]},
        cfg_path,
    )
    assert missing["release_allowed"] is False
    assert "G-1:EVIDENCE_HASH:EVIDENCE_UNREADABLE" in missing["blocking_reasons"]


def test_tool_timeout_is_independent_hard_failure():
    # ok=True 但超时标记存在时也必须硬失败，禁止 LLM 用部分结果编造
    for payload in (
        {"ok": True, "tool": "query_inventory", "data": [{"partial": True}], "timed_out": True},
        {"ok": True, "tool": "query_inventory", "data": [{"partial": True}], "error_code": "TOOL_TIMEOUT"},
    ):
        failure = guard_tool_execution([{"name": "query_inventory", "result": payload}])
        assert failure is not None
        assert failure["hard_failure"] is True
        assert failure["tool_failure"]["error_code"] == "TOOL_EXECUTION_TIMEOUT"
        assert failure["tool_failure"]["timed_out"] is True
        assert failure["tool_failure"]["bypass_llm_explanation"] is True

    # orchestrator 超时产生结构化 TOOL_TIMEOUT，直接进 guard 硬失败
        class _SlowRegistry:
            def get(self, name):
                from app.tools.registry import ToolDefinition
                # 显式声明只读无副作用：ToolDefinition 默认 fail-closed=False，
                # 未声明时超时按「副作用不确定」披露，符合单账号 conservative 口径。
                return ToolDefinition(
                    name=name, description="慢查询测试桩", parameters={}, side_effect_free=True
                )

            async def call(self, name, arguments):
                await asyncio.sleep(5)

    orchestrator = Orchestrator.__new__(Orchestrator)
    orchestrator.registry = _SlowRegistry()
    from app.agent import orchestrator as orch_mod
    old_timeout = orch_mod._TOOL_CALL_TIMEOUT
    orch_mod._TOOL_CALL_TIMEOUT = 0.01
    try:
        executed = asyncio.run(orchestrator._execute([
            {"id": "call_0", "function": {"name": "query_inventory", "arguments": {}}},
        ]))
    finally:
        orch_mod._TOOL_CALL_TIMEOUT = old_timeout
    assert executed[0]["result"]["timed_out"] is True
    failure = guard_tool_execution(executed)
    assert failure["tool_failure"]["error_code"] == "TOOL_EXECUTION_TIMEOUT"


def test_physical_diagnostics_conjunction_fail_closed():
    order = OutboundOrder(
        id=1, order_no="O-1",
        lines=[OutboundOrderLine(sku_id=1, quantity=1, location_code="A-01-01")],
    )
    coords = {"A-01-01": (1.0, 2.0)}
    # per_stop_min 已标定，max_aisles_per_wave 与 max_wave_minutes 未标定：
    # 节拍照常参与估算，但任一未标定字段即合取阻断放行。
    diag = _physical_diagnostics([order], coords, {
        "stacker_minutes_per_stop": 0.5,
        "max_aisles_per_wave": 0,
        "max_stops_per_wave": 10,
        "max_wave_minutes": 0,
        "aisle_axis": "row",
        "require_calibration": True,
    })
    assert diag["estimated_wave_minutes"] == 0.5
    assert diag["field_calibration"]["stacker_minutes_per_stop"]["calibrated"] is True
    assert diag["uncalibrated_fields"] == ["max_aisles_per_wave", "max_wave_minutes"]
    assert diag["all_fields_calibrated"] is False
    assert diag["blocking"] is True
    assert diag["suggestion_center_whitelisted"] is False

    full = _physical_diagnostics([order], coords, {
        "stacker_minutes_per_stop": 0.5,
        "max_aisles_per_wave": 5,
        "max_stops_per_wave": 10,
        "max_wave_minutes": 30,
        "aisle_axis": "row",
        "require_calibration": True,
    })
    assert full["all_fields_calibrated"] is True
    assert full["uncalibrated_fields"] == []
    assert full["blocking"] is False
