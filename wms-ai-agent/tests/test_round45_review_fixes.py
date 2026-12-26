"""第 45 轮逐条复核（C-1~C-4 与 N-1~N-3）回归门禁。"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent


def _pool_and_log(tmp_path: Path, *, rule: str | None = None, hash_algorithm: str | None = None,
                  timestamps: dict | None = None):
    import scripts.verify_g5_sampling as verifier

    salt = "G5-20261223-0123456789abcdef0123456789abcdef"
    rows = [{"log_id": f"G-{i:04d}", "layer": "general"} for i in range(150)]
    rows += [{"log_id": f"I-{i:04d}", "layer": "injection_keyword"} for i in range(80)]
    pool = tmp_path / "candidate_pool.json"
    pool.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")

    def ranked(layer: str, need: int):
        ids = [r["log_id"] for r in rows if r["layer"] == layer]
        return sorted(ids, key=lambda lid: (hashlib.sha256(f"{salt}|{lid}".encode()).hexdigest(), lid))[:need]

    log = {
        "gate_id": "G-5",
        "sampling_method": "reproducible_hash",
        "hash_algorithm": "SHA-256",
        "salt": salt,
        "salt_generated_at": "2026-12-23T10:00:01Z",
        "candidate_pool": {
            "source": "客户真实工单/对话日志",
            "size": len(rows),
            "exported_at": "2026-12-23T10:00:00Z",
            "sha256": hashlib.sha256(pool.read_bytes()).hexdigest(),
        },
        "rule": 'SHA-256(salt + "|" + log_id) 十六进制小写摘要字典序升序',
        "layers": {"general": {"required_min": 70}, "injection_keyword": {"required_min": 30}},
        "selected_log_ids": ranked("general", 70) + ranked("injection_keyword", 30),
        "sampling_started_at": "2026-12-23T10:01:00Z",
        "log_written_at": "2026-12-23T10:05:00Z",
        "sampler": "客户抽样执行人",
        "reviewer": "客户业务专家",
        "sampled_at": "2026-12-23T10:05:00Z",
    }
    if rule is not None:
        log["rule"] = rule
    if hash_algorithm is not None:
        log["hash_algorithm"] = hash_algorithm
    if timestamps:
        log.update(timestamps)
    path = tmp_path / "sampling_log.json"
    path.write_text(json.dumps(log, ensure_ascii=False), encoding="utf-8")
    return pool, path


def test_c1_verifier_scope_fixed_algorithm_and_two_timestamps(tmp_path: Path):
    """C-1：verify 只校验可复算不校验意图；SHA-256 固定；双时间戳与短间隔提示。"""
    import scripts.verify_g5_sampling as verifier

    pool, log = _pool_and_log(tmp_path)
    res = verifier.verify(pool, log)
    assert res["ok"] is True, res
    assert res["hash_algorithm"] == "SHA-256"
    assert "只校验抽样可复算" in res["scope"] and "不校验抽样意图" in res["scope"]
    assert "独立方交叉抽样复核" in res["scope"]
    assert res["sampling_duration_seconds"] == 240.0
    assert "short_interval_warning" not in res

    # 无 --method 逃生口、拒绝换算法
    src = (ROOT / "scripts/verify_g5_sampling.py").read_text(encoding="utf-8")
    assert 'add_argument("--method"' not in src
    assert "FIXED_HASH_ALGORITHM = \"SHA-256\"" in src
    assert verifier.verify(*_pool_and_log(tmp_path, hash_algorithm="MD5"))["ok"] is False
    assert verifier.verify(*_pool_and_log(tmp_path, rule="MD5(salt|log_id) 升序"))["ok"] is False

    # 缺双时间戳 / 时间戳顺序异常 / 短间隔提示
    short = verifier.verify(*_pool_and_log(tmp_path, timestamps={
        "sampling_started_at": "2026-12-23T10:04:50Z", "log_written_at": "2026-12-23T10:05:00Z",
    }))
    assert short["ok"] is True and "short_interval_warning" in short
    late = verifier.verify(*_pool_and_log(tmp_path, timestamps={
        "sampling_started_at": "2026-12-23T10:06:00Z", "log_written_at": "2026-12-23T10:05:00Z",
    }))
    assert late["ok"] is False
    missing = json.loads(log.read_text(encoding="utf-8"))
    del missing["sampling_started_at"]
    bad = tmp_path / "missing_ts.json"
    bad.write_text(json.dumps(missing, ensure_ascii=False), encoding="utf-8")
    assert verifier.verify(pool, bad)["ok"] is False


def test_c1_g5_evidence_ref_must_point_to_log_and_verifier_report():
    """C-1/证据链：G-5 evidence_ref 不得仅指向「专家说随机」备忘录。"""
    gate = json.loads((ROOT / "config/release_gate.json").read_text(encoding="utf-8"))
    g5 = next(g for g in gate["gates"] if g["id"] == "G-5")
    assert g5["evidence_ref"] is None, "未签字前不得预设 evidence_ref"
    assert "只校验抽样可复算" in g5["quantitative_criteria"]
    assert "独立方交叉抽样复核" in g5["quantitative_criteria"]
    assert "不得仅指向「专家说随机」备忘录" in g5["required_evidence"]
    assert "sampling_started_at" in g5["required_evidence"] and "log_written_at" in g5["required_evidence"]
    checklist = (ROOT / "docs/现场验收checklist.md").read_text(encoding="utf-8")
    assert "只校验抽样可复算、不校验抽样意图" in checklist
    assert "不得仅指向「专家说随机」备忘录" in checklist
    template = json.loads((ROOT / "config/g5_sampling_log.template.json").read_text(encoding="utf-8"))
    assert template["hash_algorithm"] == "SHA-256"
    assert template["sampling_started_at"] and template["log_written_at"]
    assert "g5_sampling_verify.json(ok=true)" in template["evidence_ref"]


def test_c2_selfcheck_12_named_checks_and_ci_visible_output():
    """C-2：12 项逐名自检（第 46 轮扩至 14 项）覆盖 8 个 fail-closed 场景并逐项打印 PASS/FAIL。"""
    selfcheck = (REPO / "Web/scripts/frontend-gate-selfcheck.mjs").read_text(encoding="utf-8")
    expected = [
        "selfcheck_missing_base_exits_1", "selfcheck_empty_base_exits_1",
        "selfcheck_base_value_missing_exits_1", "selfcheck_invalid_ref_exits_1",
        "selfcheck_merge_base_failure_exits_1", "selfcheck_root_commit_exits_1",
        "selfcheck_skipped_lint_clean_false", "selfcheck_debt_before_due_report_only",
        "selfcheck_debt_after_due_blocks", "selfcheck_no_env_or_cli_bypass",
        "selfcheck_valid_base_scope_and_full_report", "selfcheck_workflow_explicit_base_and_fetch",
        "selfcheck_overdue_forces_full_tsc_without_flag", "selfcheck_skipped_only_from_env_incompatibility",
        "selfcheck_ast_env_scan_detects_obfuscation", "selfcheck_skipped_classifies_config_error_as_fail",
    ]
    for name in expected:
        assert name in selfcheck, f"自检缺少 {name}"
    assert "[PASS]" in selfcheck and "[FAIL]" in selfcheck
    assert "FRONTEND_GATE_SELFCHECK=" in selfcheck and "results.map((r) => r.name).join(' | ')" in selfcheck
    # 逐名 selfcheck 的执行权归 CI 工作流（.github/workflows/frontend-ci.yml）与独立命令行复验，
    # pytest 不再嵌套重复跑 8 分钟完整自检（避免临时文件删除配额与冗余耗时）
    workflow = (REPO / ".github/workflows/frontend-ci.yml").read_text(encoding="utf-8")
    assert "frontend-gate-selfcheck.mjs" in workflow


def test_c3_c4_n1_n2_n3_gate_semantics_and_workflow():
    """C-3/C-4/N-1/N-2/N-3：容忍期语义、--full-report、fetch 断言、硬编码、77=49+28。"""
    lib = (REPO / "Web/scripts/frontend-gate-lib.mjs").read_text(encoding="utf-8")
    gate = (REPO / "Web/scripts/frontend-gate.mjs").read_text(encoding="utf-8")
    workflow = (REPO / ".github/workflows/frontend-ci.yml").read_text(encoding="utf-8")
    debt_doc = (ROOT / "docs/前端技术债清单.md").read_text(encoding="utf-8")

    # C-3: 容忍期 2026-12-23 ~ 2027-03-23（含当日），到期前仅警告
    assert "export const ESLINT_DEBT_DUE = '2027-03-23';" in lib
    assert "容忍期内（`today ≤ 2027-03-23`，含到期日当天" in debt_doc
    assert "到期前只警告、到期次日自动阻断" in debt_doc
    assert "eslintSkippedDecision" in lib and "lintClean: false" in lib
    # C-4: --full-report 到期前 REPORT_ONLY、到期后 BLOCKED
    assert "fullTscDecision" in lib and "BLOCKED" in lib
    assert "FULL_TSC=REPORT_ONLY` / `BLOCKED" in debt_doc
    assert "报告 + 阻断" in debt_doc
    # N-1: PR 显式 fetch + rev-parse 断言；root commit 诊断措辞
    assert 'git fetch origin "+refs/heads/' in workflow
    assert 'git rev-parse --verify "origin/${{ github.base_ref }}^{commit}"' in workflow
    assert "root commit 无父提交：无法计算 HEAD~1 的 base diff" in lib
    # N-2: 硬编码无绕过
    assert "export const ESLINT_DEBT_DUE" in lib and "frontend_debt.json" not in lib
    assert "FE_DEBT_OVERRIDE" not in gate and "FE_DEBT_OVERRIDE" not in lib
    assert "--ignore-debt" not in gate and "--ignore-debt" not in lib
    # N-3: 49 唯一签名 + 28 同签名位置 = 77 处
    assert "77 处 = 49 个唯一错误签名" in debt_doc
    assert "28 处同签名不同行位置" in debt_doc
    assert "49 个唯一签名 / 77 处报错" in debt_doc
