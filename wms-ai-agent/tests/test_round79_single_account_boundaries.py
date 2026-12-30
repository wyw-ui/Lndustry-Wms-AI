"""第 79 轮：单账号前提下的启动硬门禁、回测漂移分级、证据基准与排除披露、会话指纹、角色诊断真值表。"""
from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

import pytest

import app.release_gate as rg
from app.adapters.sql_adapter import (
    AdapterError,
    _assert_readonly_grants,
    enforce_single_account_sql_readonly,
    role_hash_prefix,
)
from app.agent import orchestrator as orch_mod
from app.agent.orchestrator import Orchestrator
from app.agent.tool_guard import guard_tool_execution
from app.audit.api import fingerprint_hash, session_context_var
from app.audit.strategy_health import HISTORICAL_BASELINE_ALLOWED_ENTRY
from app.release_gate import release_gate_status
from scripts import check_algorithm_contract as contract_gate

ROOT = Path(__file__).resolve().parents[1]
PRESENTATION_ANCHOR = "- 本地样例数据的小样本结果仅用于证明脚本可复跑"
COMPUTATION_ANCHOR = '"wmape_pct": round(wmape * 100, 4),'


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _gate(ref: str, sha: str) -> dict:
    return {"version": "test", "gates": [{
        "id": "G-1", "status": "SIGNED", "signed_by": "site-owner",
        "signed_at": "2026-12-30T00:00:00Z", "evidence_ref": ref, "evidence_sha256": sha,
    }]}


def test_single_account_privileged_sql_exemption_refuses_startup(monkeypatch):
    from app.main import app as fastapi_app
    from fastapi.testclient import TestClient

    monkeypatch.setenv("WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT", "1")
    monkeypatch.delenv("WMS_OFFLINE_SAMPLE_DB", raising=False)
    with pytest.raises(RuntimeError, match="单账号启动拒绝"):
        enforce_single_account_sql_readonly()
    with pytest.raises(RuntimeError, match="单账号启动拒绝"):
        with TestClient(fastapi_app):
            pass

    # 仅离线样例库/测试显式标记豁免；生产严禁设置该标记
    monkeypatch.setenv("WMS_OFFLINE_SAMPLE_DB", "1")
    enforce_single_account_sql_readonly()
    monkeypatch.delenv("WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT", raising=False)
    monkeypatch.delenv("WMS_OFFLINE_SAMPLE_DB", raising=False)
    enforce_single_account_sql_readonly()
    assert "enforce_single_account_sql_readonly()" in (ROOT / "app" / "main.py").read_text(encoding="utf-8")


def test_backtest_presentation_vs_computation_drift(monkeypatch, tmp_path):
    assert HISTORICAL_BASELINE_ALLOWED_ENTRY == "scripts/algorithm_backtest.py"
    script = (ROOT / "scripts" / "algorithm_backtest.py").read_text(encoding="utf-8")
    assert PRESENTATION_ANCHOR in script and COMPUTATION_ANCHOR in script
    dst = tmp_path / "scripts" / "algorithm_backtest.py"
    dst.parent.mkdir(parents=True)
    dst.write_text(script, encoding="utf-8")
    monkeypatch.setattr(contract_gate, "ROOT", tmp_path)

    baseline_script = contract_gate._backtest_script_hash()
    baseline_metrics = contract_gate._backtest_computation_ast_hash()
    assert len(baseline_script) == 64 and len(baseline_metrics) == 64

    # 1) Markdown 文案/列宽级改动：全文哈希变化，计算逻辑 AST 哈希不变 → 仅披露
    dst.write_text(script.replace(PRESENTATION_ANCHOR, PRESENTATION_ANCHOR + "（列宽调整）"), encoding="utf-8")
    assert contract_gate._backtest_script_hash() != baseline_script
    assert contract_gate._backtest_computation_ast_hash() == baseline_metrics

    # 2) docstring 改动：同样不改变计算逻辑哈希
    dst.write_text(script.replace('"""第 ', '"""修订：'), encoding="utf-8")
    assert contract_gate._backtest_computation_ast_hash() == baseline_metrics

    # 3) 计算逻辑（指标精度/公式）改动：计算逻辑 AST 哈希变化 → 硬阻断
    dst.write_text(script.replace(COMPUTATION_ANCHOR, '"wmape_pct": round(wmape * 100, 3),'), encoding="utf-8")
    assert contract_gate._backtest_computation_ast_hash() != baseline_metrics


def test_evidence_relative_base_independent_of_cwd_and_temp_disclosure(monkeypatch, tmp_path):
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    (evidence / "sampling_log.json").write_text("s", encoding="utf-8")
    (evidence / "sampling_log.json.bak").write_text("junk", encoding="utf-8")
    (evidence / "~draft.json").write_text("junk", encoding="utf-8")
    sha = {"evidence/sampling_log.json": _sha("s")}
    cfg = tmp_path / "release_gate.json"

    other = tmp_path / "other_cwd"
    other.mkdir()
    monkeypatch.chdir(other)
    result = release_gate_status(_gate("evidence", json.dumps(sha)), cfg)
    st = result["evidence_hash_checks"]["G-1"]
    assert st["evidence_hash_status"] == "VERIFIED"
    assert st["relative_path_base"] == "config_dir"
    assert st["relative_path_base_dir"] == str(cfg.parent)
    assert set(st["excluded_temp_files"]) == {"evidence/sampling_log.json.bak", "evidence/~draft.json"}
    assert result["evidence_hash_relative_base"] == "config_dir"
    gate_cfg = json.loads((ROOT / "config" / "release_gate.json").read_text(encoding="utf-8"))
    assert "config_dir" in gate_cfg["evidence_hash_relative_base"]


def test_side_effect_uncertain_discloses_shared_session_fingerprint(monkeypatch):
    class _SlowRegistry:
        def get(self, name):
            from app.tools.registry import ToolDefinition
            return ToolDefinition(
                name=name, description="有副作用慢工具测试桩", parameters={},
                side_effect_free=False,
            )

        async def call(self, name, arguments):
            await asyncio.sleep(5)

    fp = {
        "request_id": "req-78", "client_ip": "10.0.0.5",
        "user_agent": "wms-client", "confirmed_at": None, "suggestion_id": None,
    }
    fp_hash = fingerprint_hash(fp)
    token = session_context_var.set({
        "session_fingerprint": fp, "session_fingerprint_sha256": fp_hash,
    })
    orch = Orchestrator.__new__(Orchestrator)
    orch.registry = _SlowRegistry()
    old_timeout = orch_mod._TOOL_CALL_TIMEOUT
    orch_mod._TOOL_CALL_TIMEOUT = 0.01
    try:
        executed = asyncio.run(orch._execute([
            {"id": "call_0", "function": {"name": "write_audit", "arguments": {}}},
        ]))
    finally:
        orch_mod._TOOL_CALL_TIMEOUT = old_timeout
        session_context_var.reset(token)

    assert executed[0]["result"]["error_code"] == "TOOL_TIMEOUT_SIDE_EFFECT_UNCERTAIN"
    assert executed[0]["result"]["session_fingerprint_sha256"] == fp_hash
    guard = guard_tool_execution(executed)
    assert guard is not None and guard["hard_failure"] is True
    assert guard["tool_failure"]["session_fingerprint_sha256"] == fp_hash
    assert fp_hash in guard["answer"]
    assert "定位本次请求" in guard["answer"]
    main_src = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    assert "session_context_var.set(" in main_src


class _FailCursor:
    def __init__(self, first_rows, fail_sql_prefix):
        self.first_rows = first_rows
        self.fail_sql_prefix = fail_sql_prefix
        self.executed = []

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def execute(self, sql, params=()):
        self.executed.append(sql)
        if sql.startswith(self.fail_sql_prefix):
            raise RuntimeError("simulated role expansion failure")

    def fetchall(self):
        if len(self.executed) == 1:
            return self.first_rows
        return []


def test_role_expansion_failure_discloses_role_names(monkeypatch):
    monkeypatch.delenv("WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT", raising=False)
    cursor = _FailCursor(
        ["GRANT USAGE ON *.* TO 'u'@'%'", "GRANT 'ro_analyst'@'%' TO 'u'@'%'"],
        "SHOW GRANTS FOR CURRENT_USER() USING",
    )
    # 注入 ENABLED_ROLES 结果：首条自尊授权，其后为角色列表
    orig_execute = cursor.execute

    def execute(sql, params=()):
        if sql.startswith("SELECT ROLE_NAME FROM information_schema.ENABLED_ROLES"):
            cursor.executed.append(sql)
            return
        orig_execute(sql, params)

    def fetchall():
        sql = cursor.executed[-1]
        if sql.startswith("SELECT ROLE_NAME FROM information_schema.ENABLED_ROLES"):
            return [{"ROLE_NAME": "ro_analyst"}]
        return cursor.first_rows

    cursor.execute = execute
    cursor.fetchall = fetchall
    with pytest.raises(AdapterError, match=r"attempted_role_hashes=") as exc_info:
        _assert_readonly_grants(type("Conn", (), {"cursor": lambda self: cursor})())
    assert role_hash_prefix("ro_analyst") in str(exc_info.value)
    assert "ro_analyst" not in str(exc_info.value)


def test_hash_blocking_independent_of_reasons_list(monkeypatch):
    monkeypatch.setattr(rg, "_g5_local_report", lambda *_args: (True, None))
    result = release_gate_status({
        "gates": [{
            "id": "G-5", "status": "SIGNED", "signed_by": "张三",
            "signed_at": "2026-12-30", "evidence_ref": "controlled://acceptance/g5.pdf",
            "evidence_sha256": "a" * 64,
        }]
    }, ROOT / "config" / "release_gate.json")
    assert result["release_allowed"] is False
    assert "hash_forced_block" in (ROOT / "app" / "release_gate.py").read_text(encoding="utf-8")
