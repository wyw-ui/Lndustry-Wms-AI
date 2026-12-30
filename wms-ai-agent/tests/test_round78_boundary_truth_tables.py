"""第 78 轮：证据哈希匹配/误匹配、拆分哈希、历史基线、SHOW GRANTS 授权形态、门禁顺序无关硬断言真值表。"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest
import yaml

import app.release_gate as rg
from app.adapters.sql_adapter import (
    AdapterError,
    _assert_readonly_grants,
    role_diagnostic_map,
    role_hash_prefix,
)
from app.audit.strategy_health import (
    contract_baseline_hash,
    evaluate_consecutive_demotion,
    load_observations,
    record_historical_observation,
    record_observation,
)
from app.release_gate import EVIDENCE_HASH_BLOCKING_STATUSES, release_gate_status
from scripts import check_algorithm_contract as contract_gate

ROOT = Path(__file__).resolve().parents[1]


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _gate(ref: str, sha: str) -> dict:
    return {
        "version": "test",
        "gates": [{
            "id": "G-1",
            "status": "SIGNED",
            "signed_by": "site-owner",
            "signed_at": "2026-12-30T00:00:00Z",
            "evidence_ref": ref,
            "evidence_sha256": sha,
        }],
    }


def test_expected_hash_relative_path_first_and_same_name_conflict_fail_closed(tmp_path):
    evidence = tmp_path / "evidence"
    (evidence / "a").mkdir(parents=True)
    (evidence / "b").mkdir(parents=True)
    fa, fb = evidence / "a" / "report.json", evidence / "b" / "report.json"
    fa.write_text("A", encoding="utf-8")
    fb.write_text("B", encoding="utf-8")
    cfg = tmp_path / "release_gate.json"

    # 相对路径键可区分同名不同目录 → VERIFIED
    rel_map = {"evidence/a/report.json": _sha("A"), "evidence/b/report.json": _sha("B")}
    ok = release_gate_status(_gate("evidence", json.dumps(rel_map)), cfg)
    assert ok["evidence_hash_checks"]["G-1"]["evidence_hash_status"] == "VERIFIED"

    # 只按文件名登记 → 两个文件命中同一键，fail-closed 并披露冲突路径
    ambiguous = release_gate_status(_gate("evidence", json.dumps({"report.json": _sha("A")})), cfg)
    st = ambiguous["evidence_hash_checks"]["G-1"]
    assert st["evidence_hash_status"] == "EVIDENCE_HASH_KEY_AMBIGUOUS"
    assert st["ambiguous_keys"]["report.json"] == ["evidence/a/report.json", "evidence/b/report.json"]
    assert "G-1:EVIDENCE_HASH:EVIDENCE_HASH_KEY_AMBIGUOUS" in ambiguous["blocking_reasons"]
    assert ambiguous["release_allowed"] is False

    # 相对路径键优先于文件名兜底键：相对键正确而文件名键错误时按相对键判 VERIFIED
    mixed = {"evidence/a/report.json": _sha("A"), "evidence/b/report.json": _sha("B"),
             "report.json": "0" * 64}
    assert release_gate_status(_gate("evidence", json.dumps(mixed)), cfg)[
        "evidence_hash_checks"]["G-1"]["evidence_hash_status"] == "VERIFIED"
    # 相对键错误而文件名键正确时按相对键判 EVIDENCE_TAMPERED
    mixed_bad = {"evidence/a/report.json": "0" * 64, "evidence/b/report.json": _sha("B"),
                 "report.json": _sha("A")}
    assert release_gate_status(_gate("evidence", json.dumps(mixed_bad)), cfg)[
        "evidence_hash_checks"]["G-1"]["evidence_hash_status"] == "EVIDENCE_TAMPERED"


def test_glob_excludes_temp_backup_files_and_discloses_explicit_paths(tmp_path):
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    real = {
        "sampling_log.json": "sampling",
        "g5_sampling_verify.json": "verify",
        "notes.md": "notes",
    }
    for name, content in real.items():
        (evidence / name).write_text(content, encoding="utf-8")
    ignored = ("notes.md.bak", "~notes.md", ".hidden.json", "report.json.tmp", "#notes.md#")
    for name in ignored:
        (evidence / name).write_text("junk", encoding="utf-8")
    hashes = {f"evidence/{name}": _sha(content) for name, content in real.items()}
    cfg = tmp_path / "release_gate.json"

    ok = release_gate_status(_gate("evidence", json.dumps(hashes)), cfg)
    st = ok["evidence_hash_checks"]["G-1"]
    assert st["evidence_hash_status"] == "VERIFIED"
    assert set(st["excluded_files"]) == {f"evidence/{name}" for name in ignored}
    assert st["excluded_temp_files"] == st["excluded_files"]
    assert ok["release_allowed"] is True

    # 未覆盖文件与篡改文件均给出可定位路径清单，而非仅文件名
    incomplete = release_gate_status(
        _gate("evidence", json.dumps({k: v for k, v in hashes.items() if k != "evidence/notes.md"})), cfg
    )
    assert incomplete["evidence_hash_checks"]["G-1"]["uncovered_files"] == ["evidence/notes.md"]
    (evidence / "notes.md").write_text("tampered", encoding="utf-8")
    tampered = release_gate_status(_gate("evidence", json.dumps(hashes)), cfg)
    assert tampered["evidence_hash_checks"]["G-1"]["tampered_files"] == ["evidence/notes.md"]

    (evidence / "notes.md").write_text("notes", encoding="utf-8")
    # glob 展开同样排除临时/备份模式；点文件即使被显式 glob 命中也被排除并披露
    glob_hashes = {k: v for k, v in hashes.items() if k.endswith(".json")}
    glob_ok = release_gate_status(_gate("evidence/*.json", json.dumps(glob_hashes)), cfg)
    assert glob_ok["evidence_hash_checks"]["G-1"]["evidence_hash_status"] == "VERIFIED"
    glob_all = release_gate_status(_gate("evidence/*", json.dumps(hashes)), cfg)
    assert glob_all["evidence_hash_checks"]["G-1"]["evidence_hash_status"] == "VERIFIED"
    assert "evidence/notes.md.bak" in glob_all["evidence_hash_checks"]["G-1"]["excluded_files"]
    glob_dot = release_gate_status(_gate("evidence/.*", json.dumps({})), cfg)
    assert "evidence/.hidden.json" in glob_dot["evidence_hash_checks"]["G-1"]["excluded_files"]


def test_split_algorithm_and_backtest_script_hash():
    cfg = yaml.safe_load((ROOT / "config" / "algorithm_contract.yaml").read_text(encoding="utf-8"))
    schema = cfg["forecast"]["decision_usable_attestation"]["replay_report_schema"]
    assert "algorithm_code_hash" in schema["required_fields"]
    assert "backtest_script_hash" in schema["required_fields"]
    assert "backtest_metrics_hash" in schema["required_fields"]
    assert contract_gate.ALGORITHM_CODE_HASH_SCOPE == (
        "app/algorithms/*.py", "app/analytics/objective.py", "app/tools/algorithm_tools.py"
    )
    assert contract_gate.BACKTEST_SCRIPT_HASH_SCOPE == ("scripts/algorithm_backtest.py",)
    rule = schema["rule"]
    assert "BACKTEST_SCRIPT_DRIFT" in rule
    for token in contract_gate.ALGORITHM_CODE_HASH_SCOPE + contract_gate.BACKTEST_SCRIPT_HASH_SCOPE:
        assert token in rule

    code_hash = contract_gate._algorithm_code_hash()
    script_hash = contract_gate._backtest_script_hash()
    metrics_hash = contract_gate._backtest_computation_ast_hash()
    assert len(code_hash) == 64 and len(script_hash) == 64 and len(metrics_hash) == 64
    assert code_hash != script_hash and script_hash != metrics_hash
    good = {
        "wmape_pct": 18.7, "mape_pct": 21.5, "sample_size": 30,
        "skus_covered": ["SKU-1", "SKU-2", "SKU-3"],
        "holdout_labels": [f"L{i}" for i in range(1, 12)],
        "min_samples_per_metric_met": True,
        "algorithm_params_hash": cfg["algorithm_params_hash"],
        "algorithm_code_hash": code_hash,
        "backtest_script_hash": script_hash,
        "backtest_metrics_hash": metrics_hash,
    }
    kwargs = {
        "expected_params_hash": cfg["algorithm_params_hash"],
        "expected_code_hash": code_hash,
        "expected_backtest_script_hash": script_hash,
        "expected_metrics_hash": metrics_hash,
    }
    warnings: list[str] = []
    assert contract_gate.validate_replay_report_schema(good, schema, 30, warnings=warnings, **kwargs) == []
    assert warnings == []

    # 格式/文案级漂移：全文哈希不一致但计算逻辑 AST 一致 → 披露，不阻断
    drifted_warnings: list[str] = []
    assert contract_gate.validate_replay_report_schema(
        {**good, "backtest_script_hash": "0" * 64}, schema, 30,
        warnings=drifted_warnings, **kwargs,
    ) == []
    assert any("BACKTEST_SCRIPT_DRIFT" in w and "旧版回测脚本" in w for w in drifted_warnings)

    # 计算逻辑级漂移 → 硬阻断
    logic_errors = contract_gate.validate_replay_report_schema(
        {**good, "backtest_metrics_hash": "0" * 64}, schema, 30, **kwargs,
    )
    assert any("BACKTEST_METRICS_DRIFT" in msg for msg in logic_errors)

    # 算法核心漂移 → 严格阻断；缺必填哈希 → 阻断
    assert any("algorithm_code_hash" in msg for msg in contract_gate.validate_replay_report_schema(
        {**good, "algorithm_code_hash": "0" * 64}, schema, 30, **kwargs,
    ))
    assert any("backtest_script_hash" in msg for msg in contract_gate.validate_replay_report_schema(
        {k: v for k, v in good.items() if k != "backtest_script_hash"}, schema, 30,
    ))
    assert any("backtest_metrics_hash" in msg for msg in contract_gate.validate_replay_report_schema(
        {k: v for k, v in good.items() if k != "backtest_metrics_hash"}, schema, 30,
    ))


def test_historical_baseline_requires_explicit_opt_in_and_audit(tmp_path, monkeypatch):
    obs = tmp_path / "strategy_health.jsonl"
    current = contract_baseline_hash()
    old = "a" * 64
    # 默认仍强制当前基线
    row = record_observation(
        {"strategy": "SAVINGS", "degradation_pct": 12.0, "baseline_hash": old}, path=obs
    )
    assert row["baseline_hash"] == current
    assert "baseline_override" not in row

    # 在线入口不再暴露任何历史基线覆盖开关
    with pytest.raises(TypeError):
        record_observation({"strategy": "SAVINGS", "degradation_pct": 12.0, "baseline_hash": old},
                           path=obs, allow_historical_baseline=True)
    # 非回测脚本入口：即便伪造 caller 字符串或编写理由也必须拒绝
    with pytest.raises(ValueError, match="仅允许由 scripts/algorithm_backtest.py 入口调用"):
        record_historical_observation(
            {"strategy": "SAVINGS", "degradation_pct": 12.0, "baseline_hash": old},
            path=obs, reason="调试脚本伪造 caller",
        )

    # 仅真源 algorithm_backtest.py 进程入口放行；先验证参数校验仍完整
    monkeypatch.setattr(sys, "argv", [str(ROOT / "scripts" / "algorithm_backtest.py")])
    with pytest.raises(ValueError, match="非空 reason"):
        record_historical_observation(
            {"strategy": "SAVINGS", "degradation_pct": 12.0, "baseline_hash": old}, path=obs, reason="",
        )
    with pytest.raises(ValueError, match="非空 baseline_hash"):
        record_historical_observation(
            {"strategy": "SAVINGS", "degradation_pct": 12.0}, path=obs, reason="回放历史批次",
        )

    hist = record_historical_observation(
        {"strategy": "SAVINGS", "degradation_pct": 12.0, "baseline_hash": old},
        path=obs, reason="历史批次回放验证",
    )
    assert hist["baseline_hash"] == old
    assert hist["baseline_version"] == f"historical:{old[:12]}"
    assert hist["baseline_override"]["allowed"] is True
    assert hist["baseline_override"]["mode"] == "historical_replay"
    assert hist["baseline_override"]["verified_entry"] == "scripts/algorithm_backtest.py"
    assert "caller" not in hist["baseline_override"]
    assert hist["baseline_override"]["reason"] == "历史批次回放验证"
    assert hist["baseline_override"]["current_baseline_hash_at_write"] == current
    assert hist["baseline_override"]["recorded_at"]

    verdict = evaluate_consecutive_demotion(load_observations(obs), "SAVINGS", min_consecutive=2)
    assert verdict["unassigned_baseline_batches"] == 0
    assert verdict["observed_batches"] == 1  # 历史基线不与当前基线混算连续劣化


class _RoutingCursor:
    def __init__(self, responses: dict[str, list], fail_on: tuple[str, ...] = ()):
        self.responses = responses
        self.fail_on = fail_on
        self.executed: list[str] = []

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def execute(self, sql, params=()):
        self.executed.append(sql)
        if any(sql.startswith(prefix) for prefix in self.fail_on):
            raise RuntimeError(f"simulated query failure: {sql}")

    def fetchall(self):
        sql = self.executed[-1]
        matches = [(len(prefix), rows) for prefix, rows in self.responses.items()
                   if prefix != "*" and sql.startswith(prefix)]
        if matches:
            return max(matches, key=lambda item: item[0])[1]
        return self.responses.get("*", [])


class _RoutingConnection:
    def __init__(self, responses: dict[str, list], fail_on: tuple[str, ...] = ()):
        self.cursor_obj = _RoutingCursor(responses, fail_on)

    def cursor(self):
        return self.cursor_obj


def test_show_grants_authorization_form_truth_table(monkeypatch):
    monkeypatch.delenv("WMS_SQL_ALLOW_PRIVILEGED_ACCOUNT", raising=False)

    # 1) 全库 SELECT（含 db.* 未加引号与反引号形式）→ 放行
    for grant in (
        "GRANT SELECT ON db.* TO 'ro'@'%'",
        "GRANT SELECT ON `wms`.* TO 'ro'@'%'",
    ):
        conn = _RoutingConnection({"SHOW GRANTS": [
            "GRANT USAGE ON *.* TO 'ro'@'%'", grant,
        ]})
        _assert_readonly_grants(conn)
        assert conn.cursor_obj.executed == ["SHOW GRANTS"]

    # 2) 列级 SELECT → 默认 fail-closed（仅覆盖部分列，不能证明全表物理只读）
    col_conn = _RoutingConnection({"SHOW GRANTS": [
        "GRANT USAGE ON *.* TO 'ro'@'%'",
        "GRANT SELECT (col1, col2) ON db.t TO 'ro'@'%'",
    ]})
    with pytest.raises(AdapterError, match="列级 SELECT"):
        _assert_readonly_grants(col_conn)

    # 3) 仅 USAGE + 角色继承 SELECT：可展开 → 放行；不可展开 → fail-closed 且语义区分
    role_conn = _RoutingConnection({
        "SHOW GRANTS": [
            "GRANT USAGE ON *.* TO 'u'@'%'",
            "GRANT 'readonly_role'@'%' TO 'u'@'%'",
        ],
        "SELECT ROLE_NAME FROM information_schema.ENABLED_ROLES": [{"ROLE_NAME": "readonly_role"}],
        "SHOW GRANTS FOR CURRENT_USER() USING": ["GRANT SELECT ON `wms`.* TO `readonly_role`@`%`"],
    })
    _assert_readonly_grants(role_conn)
    assert any(sql.startswith("SHOW GRANTS FOR CURRENT_USER() USING") for sql in role_conn.cursor_obj.executed)

    unexpandable = _RoutingConnection({
        "SHOW GRANTS": [
            "GRANT USAGE ON *.* TO 'u'@'%'",
            "GRANT 'readonly_role'@'%' TO 'u'@'%'",
        ],
        "SELECT ROLE_NAME FROM information_schema.ENABLED_ROLES": [{"ROLE_NAME": "readonly_role"}],
    }, fail_on=("SHOW GRANTS FOR CURRENT_USER() USING",))
    expected_hash = role_hash_prefix("readonly_role")
    with pytest.raises(AdapterError, match=r"角色继承.*无法展开验证.*attempted_role_hashes=") as exc_info:
        _assert_readonly_grants(unexpandable)
    msg = str(exc_info.value)
    assert expected_hash in msg
    assert "readonly_role" not in msg  # 角色命名结构不进入对外响应
    assert any(
        e["role_hash_prefix"] == expected_hash and e["role_name_internal"] == "readonly_role"
        for e in role_diagnostic_map()
    )

    no_select = _RoutingConnection({
        "SHOW GRANTS": [
            "GRANT USAGE ON *.* TO 'u'@'%'",
            "GRANT 'empty_role'@'%' TO 'u'@'%'",
        ],
        "SELECT ROLE_NAME FROM information_schema.ENABLED_ROLES": [{"ROLE_NAME": "empty_role"}],
        "SHOW GRANTS FOR CURRENT_USER() USING": ["GRANT USAGE ON *.* TO `empty_role`@`%`"],
    })
    with pytest.raises(AdapterError, match="已展开验证.*无全表 SELECT 权限"):
        _assert_readonly_grants(no_select)


def test_release_gate_hash_blocking_is_order_independent(monkeypatch):
    # 模拟 _g5_local_report 被旁路（始终返回 (True, None)）：受控 URI 已绑定哈希仍必须阻断
    monkeypatch.setattr(rg, "_g5_local_report", lambda *_args: (True, None))
    data = {"gates": [{
        "id": "G-5", "status": "SIGNED", "signed_by": "张三",
        "signed_at": "2026-12-30", "evidence_ref": "controlled://acceptance/g5.pdf",
        "evidence_sha256": "a" * 64,
    }]}
    result = release_gate_status(data, ROOT / "config" / "release_gate.json")
    assert result["release_allowed"] is False
    assert "G-5:EVIDENCE_HASH:CONTROLLED_ARCHIVE_UNREADABLE" in result["blocking_reasons"]
    assert "EVIDENCE_HASH:CONTROLLED_ARCHIVE_UNREADABLE" in result["gate_blocking_reasons"]["G-5"]
    # 终态一致性：任一阻断态证据哈希都必须落在 blocking_reasons 中
    for gid, status in result["evidence_hash_checks"].items():
        if status["evidence_hash_status"] in EVIDENCE_HASH_BLOCKING_STATUSES:
            assert f"EVIDENCE_HASH:{status['evidence_hash_status']}" in result["gate_blocking_reasons"][gid]
    assert "CONTROLLED_ARCHIVE_UNVERIFIED" not in EVIDENCE_HASH_BLOCKING_STATUSES
