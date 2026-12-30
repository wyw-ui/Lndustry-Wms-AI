"""第 80 轮：单账号永久前提下的六项残余边界真值表与回归锁。

1. WMS_OFFLINE_SAMPLE_DB 豁免的机器强制隔离（WMS_ENV=test + 白名单入口 + 显式开关）
2. 历史基线回放改为真实入口校验，不接受自报 caller 字符串
3. backtest_metrics_hash AST 归一化保留内嵌计算 Call 节点
4. 审计字段级可信等级显式锁定（自述姓名 ≠ 请求锚点 ≠ 身份）
5. SHOW GRANTS 角色诊断对外哈希前缀、内部映射反查
6. hash_forced_block 兜底断言与 blocking_reasons 披露分离
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

import app.release_gate as rg
from app.adapters.sql_adapter import (
    AdapterError,
    _assert_readonly_grants,
    enforce_single_account_sql_readonly,
    role_hash_prefix,
)
from app.audit import store as audit_store
from app.audit.strategy_health import (
    HISTORICAL_BASELINE_ALLOWED_ENTRY,
    __all__ as strategy_health_exports,
    contract_baseline_hash,
    record_historical_observation,
    record_observation,
)
from app.release_gate import release_gate_status
from scripts import check_algorithm_contract as contract_gate

ROOT = Path(__file__).resolve().parents[1]
PRESENTATION_LINE = '    lines.append("- 本地样例数据的小样本结果仅用于证明脚本可复跑，不作为算法选型依据。")'


def _argv(monkeypatch, entry: str) -> None:
    monkeypatch.setattr(sys, "argv", [entry])


def test_offline_sample_exemption_is_machine_isolated(monkeypatch):
    """离线样例库豁免三条件真值表：生产进程即使误设全部变量也拒绝启动。"""
    from app.main import app as fastapi_app
    from fastapi.testclient import TestClient

    monkeypatch.setenv("WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT", "1")
    monkeypatch.setenv("WMS_OFFLINE_SAMPLE_DB", "1")

    # 生产入口（uvicorn）：即便 WMS_ENV=test + 双开关，仍拒绝启动
    monkeypatch.setenv("WMS_ENV", "test")
    _argv(monkeypatch, "/usr/local/bin/uvicorn")
    with pytest.raises(RuntimeError, match="单账号启动拒绝"):
        enforce_single_account_sql_readonly()
    with pytest.raises(RuntimeError, match="单账号启动拒绝"):
        with TestClient(fastapi_app):
            pass

    # WMS_ENV 缺失或为 prod：pytest 入口亦不得豁免
    monkeypatch.delenv("WMS_ENV", raising=False)
    _argv(monkeypatch, "/usr/local/bin/pytest")
    with pytest.raises(RuntimeError, match="单账号启动拒绝"):
        enforce_single_account_sql_readonly()
    monkeypatch.setenv("WMS_ENV", "prod")
    with pytest.raises(RuntimeError, match="单账号启动拒绝"):
        enforce_single_account_sql_readonly()

    # 三条件齐备（pytest / algorithm_backtest.py）：仅离线样例库放行
    monkeypatch.setenv("WMS_ENV", "test")
    _argv(monkeypatch, "/usr/local/bin/pytest")
    enforce_single_account_sql_readonly()
    _argv(monkeypatch, str(ROOT / "scripts" / "algorithm_backtest.py"))
    enforce_single_account_sql_readonly()

    # 未开启提权开关时无需任何豁免
    monkeypatch.delenv("WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT", raising=False)
    _argv(monkeypatch, "/usr/local/bin/uvicorn")
    enforce_single_account_sql_readonly()


def test_historical_baseline_requires_verified_entry_not_claimed_caller(monkeypatch, tmp_path):
    """历史基线入口校验：同名伪造脚本/自报字符串均无效，仅真源回测脚本可写。"""
    obs = tmp_path / "strategy_health.jsonl"
    old = "b" * 64
    assert HISTORICAL_BASELINE_ALLOWED_ENTRY == "scripts/algorithm_backtest.py"
    assert "record_historical_observation" not in strategy_health_exports

    # 在线入口不接受覆盖参数
    with pytest.raises(TypeError):
        record_observation({"strategy": "SAVINGS", "baseline_hash": old}, path=obs,
                           allow_historical_baseline=True, caller="algorithm_backtest")
    # 伪造同名脚本路径（非真源）→ 拒绝
    fake = tmp_path / "scripts" / "algorithm_backtest.py"
    fake.parent.mkdir(parents=True)
    fake.write_text("# forged\n", encoding="utf-8")
    _argv(monkeypatch, str(fake))
    with pytest.raises(ValueError, match="仅允许由 scripts/algorithm_backtest.py 入口调用"):
        record_historical_observation(
            {"strategy": "SAVINGS", "degradation_pct": 12.0, "baseline_hash": old},
            path=obs, reason="伪造入口",
        )

    # 真源入口 → 放行并写入已验证入口审计块
    _argv(monkeypatch, str(ROOT / "scripts" / "algorithm_backtest.py"))
    row = record_historical_observation(
        {"strategy": "SAVINGS", "degradation_pct": 12.0, "baseline_hash": old},
        path=obs, reason="历史批次回放验证",
    )
    assert row["baseline_hash"] == old
    assert row["baseline_override"]["verified_entry"] == HISTORICAL_BASELINE_ALLOWED_ENTRY
    assert "caller" not in row["baseline_override"]
    assert row["baseline_override"]["current_baseline_hash_at_write"] == contract_baseline_hash()


def test_ast_normalization_preserves_embedded_computation_calls(monkeypatch, tmp_path):
    """lines.append 内嵌计算调用必须计入 backtest_metrics_hash；纯文案改动不触发漂移。"""
    script = (ROOT / "scripts" / "algorithm_backtest.py").read_text(encoding="utf-8")
    assert PRESENTATION_LINE in script
    dst = tmp_path / "scripts" / "algorithm_backtest.py"
    dst.parent.mkdir(parents=True)
    monkeypatch.setattr(contract_gate, "ROOT", tmp_path)

    probe_line = '    lines.append(f"WMAPE: {_compute_probe(rows):.2f}")'
    dst.write_text(script.replace(PRESENTATION_LINE, probe_line), encoding="utf-8")
    baseline = contract_gate._backtest_computation_ast_hash()

    # 纯文案模板调整：计算调用不变 → 计算逻辑哈希不变
    dst.write_text(script.replace(PRESENTATION_LINE, '    lines.append(f"加权误差: {_compute_probe(rows):.2f}")'),
                   encoding="utf-8")
    assert contract_gate._backtest_computation_ast_hash() == baseline

    # 内嵌计算调用参数变化：必须触发 BACKTEST_METRICS_DRIFT 级哈希变化
    dst.write_text(script.replace(PRESENTATION_LINE,
                                  '    lines.append(f"WMAPE: {_compute_probe(rows, weighted=True):.2f}")'),
                   encoding="utf-8")
    assert contract_gate._backtest_computation_ast_hash() != baseline

    # 内嵌函数引用变化：同样必须触发
    dst.write_text(script.replace(PRESENTATION_LINE,
                                  '    lines.append(f"WMAPE: {_compute_other_metric(rows):.2f}")'),
                   encoding="utf-8")
    assert contract_gate._backtest_computation_ast_hash() != baseline


def test_audit_field_trust_levels_explicitly_separate_fingerprint_from_identity():
    """审计 schema 与 detail_json 均须标注「请求锚点 ≠ 身份」，防止指纹被当作准身份。"""
    cfg = yaml.safe_load((ROOT / "config" / "auth_scope.yaml").read_text(encoding="utf-8"))
    levels = cfg["audit_field_trust_levels"]
    assert levels["approver_claimed"]["trust"] == "unverified_self_declaration"
    assert levels["approver_claimed"]["proves_identity"] is False
    assert levels["session_fingerprint_sha256"]["trust"] == "request_anchor_not_identity"
    assert levels["session_fingerprint_sha256"]["proves_identity"] is False

    state = release_gate_status({"gates": []}, ROOT / "config" / "release_gate.json")
    assert state["auth_scope"]["audit_field_trust_levels"] == levels
    assert audit_store.AUDIT_FIELD_TRUST_ANNOTATIONS["approver_claimed_trust"] == "unverified_self_declaration"
    assert audit_store.AUDIT_FIELD_TRUST_ANNOTATIONS["session_fingerprint_trust"] == "request_anchor_not_identity"
    assert "no_field_proves_operator_identity" in audit_store.AUDIT_FIELD_TRUST_ANNOTATIONS["identity_evidence_boundary"]


class _FailCursor:
    def __init__(self, first_rows, fail_prefix):
        self.first_rows = first_rows
        self.fail_prefix = fail_prefix
        self.executed: list[str] = []

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def execute(self, sql, params=()):
        self.executed.append(sql)
        if sql.startswith(self.fail_prefix):
            raise RuntimeError("simulated expansion failure")

    def fetchall(self):
        return self.first_rows if len(self.executed) == 1 else []


def test_role_diagnostic_hash_prefix_only_in_external_error(monkeypatch, tmp_path):
    """角色展开失败对外只给哈希前缀，完整角色名仅存内部映射/可选审计文件。"""
    monkeypatch.delenv("WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT", raising=False)
    mapping_file = tmp_path / "role_map.jsonl"
    monkeypatch.setenv("WMS_ROLE_DIAGNOSTIC_MAP", str(mapping_file))
    cursor = _FailCursor(
        ["GRANT USAGE ON *.* TO 'u'@'%'", "GRANT 'ro_prod_analyst_2024'@'%' TO 'u'@'%'"],
        "SHOW GRANTS FOR CURRENT_USER() USING",
    )
    with pytest.raises(AdapterError) as exc_info:
        _assert_readonly_grants(type("Conn", (), {"cursor": lambda self: cursor})())
    msg = str(exc_info.value)
    prefix = role_hash_prefix("ro_prod_analyst_2024")
    assert prefix in msg and "ro_prod_analyst_2024" not in msg
    assert mapping_file.is_file()
    entries = [json.loads(line) for line in mapping_file.read_text(encoding="utf-8").splitlines()]
    assert any(e["role_hash_prefix"] == prefix and e["role_name_internal"] == "ro_prod_analyst_2024"
               for e in entries)


def test_hash_forced_block_keeps_specific_reasons_in_blocking_reasons():
    """hash_forced_block 是兜底断言不是披露替代：blocking_reasons 必含具体哈希阻断原因。"""
    result = release_gate_status({
        "gates": [{
            "id": "G-5", "status": "SIGNED", "signed_by": "张三",
            "signed_at": "2026-12-30", "evidence_ref": "controlled://acceptance/g5.pdf",
            "evidence_sha256": "a" * 64,
        }]
    }, ROOT / "config" / "release_gate.json")
    assert result["release_allowed"] is False
    assert result["hash_forced_block"] is True
    assert "G-5:EVIDENCE_HASH:CONTROLLED_ARCHIVE_UNREADABLE" in result["blocking_reasons"]
    assert "EVIDENCE_HASH:CONTROLLED_ARCHIVE_UNREADABLE" in result["gate_blocking_reasons"]["G-5"]
    assert "G5_EVIDENCE_FAILED" in result["gate_blocking_reasons"]["G-5"]
