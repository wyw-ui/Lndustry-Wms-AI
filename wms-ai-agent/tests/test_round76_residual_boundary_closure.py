"""第 76 轮：委托审查残余 5 条边界风险闭环回归锁。

1. SHOW GRANTS 列级授权与 MySQL 8 角色继承展开/诊断；
2. asyncio.wait_for 超时与有副作用工具的语义区分；
3. algorithm_code_hash 覆盖算法核心 + 包装层 + 回放脚本；
4. 无基线观测显式披露 OBSERVATION_WITHOUT_BASELINE；
5. 受控 URI 四象限（evidence_sha256 绑定 × 可读性）真值表。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
from pathlib import Path

import pytest
import yaml

from app.adapters import sql_adapter
from app.adapters.sql_adapter import AdapterError, _assert_readonly_grants
from app.agent import orchestrator as orchestrator_mod
from app.agent.orchestrator import Orchestrator
from app.agent.tool_guard import guard_tool_execution
from app.audit.strategy_health import evaluate_consecutive_demotion, strategy_health_guard
from app.release_gate import release_gate_status
from app.tools.registry import ToolDefinition, ToolRegistry
from scripts import check_algorithm_contract as contract_gate

ROOT = Path(__file__).resolve().parents[1]


class _RoutingCursor:
    def __init__(self, responses: dict[str, list], fail_sql: set[str] | None = None):
        self.responses = responses
        self.fail_sql = fail_sql or set()
        self.executed: list[str] = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        self.executed.append(sql)
        if sql in self.fail_sql:
            raise RuntimeError("query failed")

    def fetchall(self):
        sql = self.executed[-1]
        for prefix, rows in sorted(self.responses.items(), key=lambda kv: len(kv[0]), reverse=True):
            if sql.startswith(prefix):
                return rows
        return self.responses.get("*", [])


class _RoutingConnection:
    def __init__(self, cursor: _RoutingCursor):
        self.cursor_obj = cursor

    def cursor(self):
        return self.cursor_obj


def test_grants_column_level_and_role_inheritance(monkeypatch, caplog):
    monkeypatch.delenv("WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT", raising=False)
    # 列级 SELECT 仅覆盖部分列，默认不得宣称全表物理只读
    col_cursor = _RoutingCursor({"SHOW GRANTS": [
        "GRANT USAGE ON *.* TO 'ro'@'%'",
        "GRANT SELECT (`id`, `code`) ON `wms`.`sku` TO 'ro'@'%'",
    ]})
    with pytest.raises(AdapterError, match="列级 SELECT"):
        _assert_readonly_grants(_RoutingConnection(col_cursor))
    # 显式豁免下允许连接，但必须写 WARNING 披露应用层白名单为唯一防线
    monkeypatch.setenv("WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT", "1")
    with caplog.at_level("WARNING", logger="app.adapters.sql_adapter"):
        _assert_readonly_grants(_RoutingConnection(col_cursor))
    assert any("列级 SELECT 仅覆盖部分列" in rec.message for rec in caplog.records)
    monkeypatch.delenv("WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT", raising=False)

    # 角色继承：展开 ENABLED_ROLES 与 SHOW GRANTS FOR ... USING 后验证全表 SELECT
    role_cursor = _RoutingCursor({
        "SHOW GRANTS": [
            "GRANT USAGE ON *.* TO 'ro'@'%'",
            "GRANT `readonly_role`@`%` TO 'ro'@'%'",
        ],
        "SELECT ROLE_NAME": [{"ROLE_NAME": "readonly_role"}],
        "SHOW GRANTS FOR CURRENT_USER() USING": [
            "GRANT SELECT ON `wms`.* TO `readonly_role`@`%`",
        ],
    })
    conn = _RoutingConnection(role_cursor)
    _assert_readonly_grants(conn)
    assert "SHOW GRANTS FOR CURRENT_USER() USING `readonly_role`" in role_cursor.executed

    # 单引号带 host 的角色授予行同样只提取纯角色名
    quoted_role_cursor = _RoutingCursor({
        "SHOW GRANTS": [
            "GRANT USAGE ON *.* TO 'ro'@'%'",
            "GRANT 'readonly_role'@'%' TO 'ro'@'%'",
        ],
        "SELECT ROLE_NAME": [],
        "SHOW GRANTS FOR CURRENT_USER() USING": [
            "GRANT SELECT ON `wms`.* TO 'readonly_role'@'%'",
        ],
    })
    _assert_readonly_grants(_RoutingConnection(quoted_role_cursor))
    assert "SHOW GRANTS FOR CURRENT_USER() USING `readonly_role`" in quoted_role_cursor.executed

    # 无法展开角色权限：保守 fail-closed，错误信息可诊断（区分确实无权限）
    unexpandable = _RoutingCursor({
        "SHOW GRANTS": [
            "GRANT USAGE ON *.* TO 'ro'@'%'",
            "GRANT `readonly_role`@`%` TO 'ro'@'%'",
        ],
    }, fail_sql={"SELECT ROLE_NAME FROM information_schema.ENABLED_ROLES"})
    with pytest.raises(AdapterError, match="角色继承.*无法展开验证"):
        _assert_readonly_grants(_RoutingConnection(unexpandable))

    # 确实无 SELECT 且无角色：错误信息不得混淆为角色继承问题
    no_select = _RoutingCursor({"SHOW GRANTS": ["GRANT USAGE ON *.* TO 'u'@'%'"]})
    with pytest.raises(AdapterError, match="无 SELECT 权限") as exc:
        _assert_readonly_grants(_RoutingConnection(no_select))
    assert "角色继承" not in str(exc.value)


def test_tool_timeout_distinguishes_side_effects(monkeypatch):
    monkeypatch.setattr(orchestrator_mod, "_TOOL_CALL_TIMEOUT", 0.02)
    registry = ToolRegistry()

    def slow_readonly():
        time.sleep(0.15)
        return {"ok": True}

    def slow_side_effect():
        time.sleep(0.15)
        return {"ok": True}

    registry.register(ToolDefinition(
        name="slow_readonly", description="只读慢工具", parameters={}, side_effect_free=True,
    ), slow_readonly)
    registry.register(ToolDefinition(
        name="slow_side_effect", description="含审计写入的慢工具", parameters={},
        side_effect_free=False,
    ), slow_side_effect)
    assert any(d["side_effect_free"] is False for d in registry.describe() if d["name"] == "slow_side_effect")

    orch = Orchestrator(None, registry)
    executed = asyncio.run(orch._execute([
        {"id": "c1", "function": {"name": "slow_readonly", "arguments": {}}},
        {"id": "c2", "function": {"name": "slow_side_effect", "arguments": {}}},
    ]))
    by_name = {item["name"]: item["result"] for item in executed}
    assert by_name["slow_readonly"]["error_code"] == "TOOL_TIMEOUT"
    assert by_name["slow_readonly"]["side_effect_uncertain"] is False
    assert by_name["slow_side_effect"]["error_code"] == "TOOL_TIMEOUT_SIDE_EFFECT_UNCERTAIN"
    assert by_name["slow_side_effect"]["side_effect_uncertain"] is True

    readonly_guard = guard_tool_execution([executed[0]])
    assert readonly_guard is not None
    assert readonly_guard["tool_failure"]["error_code"] == "TOOL_EXECUTION_TIMEOUT"
    assert readonly_guard["tool_failure"]["side_effect_uncertain"] is False

    guard = guard_tool_execution([executed[1]])
    assert guard is not None
    assert guard["hard_failure"] is True
    assert guard["tool_failure"]["error_code"] == "TOOL_TIMEOUT_SIDE_EFFECT_UNCERTAIN"
    assert guard["tool_failure"]["side_effect_uncertain"] is True
    assert guard["tool_failure"]["bypass_llm_explanation"] is True
    assert "人工核对" in guard["answer"]


def test_algorithm_code_hash_covers_wrapper_and_backtest(monkeypatch, tmp_path):
    scope = contract_gate.ALGORITHM_CODE_HASH_SCOPE
    script_scope = contract_gate.BACKTEST_SCRIPT_HASH_SCOPE
    assert scope == (
        "app/algorithms/*.py",
        "app/analytics/objective.py",
        "app/tools/algorithm_tools.py",
    )
    assert script_scope == ("scripts/algorithm_backtest.py",)
    contract = yaml.safe_load((ROOT / "config" / "algorithm_contract.yaml").read_text(encoding="utf-8"))
    rule = contract["forecast"]["decision_usable_attestation"]["replay_report_schema"]["rule"]
    for token in scope + script_scope:
        assert token in rule

    # 算法核心/包装层严格绑定；回放脚本单独绑定，互不串扰
    baseline_code = contract_gate._algorithm_code_hash()
    baseline_script = contract_gate._backtest_script_hash()
    assert len(baseline_code) == 64 and len(baseline_script) == 64
    monkeypatch.setattr(contract_gate, "ROOT", tmp_path)

    def seed_sandbox():
        for rel in scope + script_scope:
            for src in sorted(ROOT.glob(rel)):
                dst = tmp_path / rel.replace("*.py", src.name)
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(src.read_bytes())

    seed_sandbox()
    assert contract_gate._algorithm_code_hash() == baseline_code
    assert contract_gate._backtest_script_hash() == baseline_script
    for pattern in scope[1:]:
        target = tmp_path / pattern
        target.write_text(target.read_text(encoding="utf-8") + "\n# mutated wrapper\n", encoding="utf-8")
        assert contract_gate._algorithm_code_hash() != baseline_code
        assert contract_gate._backtest_script_hash() == baseline_script
        seed_sandbox()
    script_target = tmp_path / script_scope[0]
    script_target.write_text(
        script_target.read_text(encoding="utf-8") + "\n# mutated backtest script\n", encoding="utf-8"
    )
    assert contract_gate._algorithm_code_hash() == baseline_code
    assert contract_gate._backtest_script_hash() != baseline_script


def test_unattributed_observations_explicitly_disclosed():
    current = hashlib.sha256(b"current-baseline").hexdigest()
    rows = [
        {"strategy": "SAVINGS", "degradation_pct": 13.0, "baseline_hash": current},
        {"strategy": "SAVINGS", "degradation_pct": 15.0, "baseline_hash": current},
        {"strategy": "SAVINGS", "degradation_pct": 99.0, "baseline_hash": None},
        {"strategy": "SAVINGS", "degradation_pct": 99.0},
    ]
    verdict = evaluate_consecutive_demotion(rows, "SAVINGS", threshold_pct=10.0, min_consecutive=2)
    assert verdict["unassigned_baseline_batches"] == 2
    assert len(verdict["unattributed_observations"]) == 2
    assert any("OBSERVATION_WITHOUT_BASELINE" in w for w in verdict["warnings"])
    assert verdict["demoted"] is True
    guard = strategy_health_guard("SAVINGS", observations=rows)
    assert guard["unassigned_baseline_batches"] == 2
    assert any("OBSERVATION_WITHOUT_BASELINE" in w for w in guard["warnings"])


def _gate_template() -> dict:
    return {
        "version": "test",
        "gates": [{
            "id": "G-1",
            "status": "SIGNED",
            "signed_by": "site-owner",
            "signed_at": "2026-12-29T00:00:00Z",
            "evidence_ref": "",
            "evidence_sha256": "",
        }],
    }


def test_controlled_uri_four_quadrants(tmp_path):
    evidence = tmp_path / "sampling_log.json"
    evidence.write_text("{}", encoding="utf-8")
    digest = hashlib.sha256(evidence.read_bytes()).hexdigest()
    config_path = tmp_path / "release_gate.json"

    def status(ref: str, sha: str) -> dict:
        data = _gate_template()
        data["gates"][0]["evidence_ref"] = ref
        data["gates"][0]["evidence_sha256"] = sha
        return release_gate_status(data, config_path)

    # 1) 已绑定 + 不可读（受控 URI）→ CONTROLLED_ARCHIVE_UNREADABLE → BLOCKED
    q1 = status("controlled://vault/sampling_log.json#sha256=" + "a" * 64, digest)
    assert q1["evidence_hash_checks"]["G-1"]["evidence_hash_status"] == "CONTROLLED_ARCHIVE_UNREADABLE"
    assert "G-1:EVIDENCE_HASH:CONTROLLED_ARCHIVE_UNREADABLE" in q1["blocking_reasons"]
    assert q1["release_allowed"] is False

    # 2a) 已绑定 + 可读 + 哈希一致 → VERIFIED → 放行
    q2_ok = status(str(evidence), digest)
    assert q2_ok["evidence_hash_checks"]["G-1"]["evidence_hash_status"] == "VERIFIED"
    assert q2_ok["release_allowed"] is True

    # 2b) 已绑定 + 可读 + 哈希不一致 → EVIDENCE_TAMPERED → BLOCKED
    q2_bad = status(str(evidence), "0" * 64)
    assert q2_bad["evidence_hash_checks"]["G-1"]["evidence_hash_status"] == "EVIDENCE_TAMPERED"
    assert "G-1:EVIDENCE_HASH:EVIDENCE_TAMPERED" in q2_bad["blocking_reasons"]
    assert q2_bad["release_allowed"] is False

    # 3) 未绑定 + 不可读（受控 URI）→ 仅披露 CONTROLLED_ARCHIVE_UNVERIFIED，不阻断
    q3 = status("controlled://vault/sampling_log.json", "")
    assert q3["evidence_hash_checks"]["G-1"]["evidence_hash_status"] == "CONTROLLED_ARCHIVE_UNVERIFIED"
    assert q3["blocking_reasons"] == []
    assert q3["release_allowed"] is True

    # 4) 未绑定 + 可读 → 不重算哈希，仅披露 MISSING_EVIDENCE_SHA256，不阻断
    q4 = status(str(evidence), "")
    assert q4["evidence_hash_checks"]["G-1"]["evidence_hash_status"] == "MISSING_EVIDENCE_SHA256"
    assert q4["blocking_reasons"] == []
    assert q4["release_allowed"] is True
