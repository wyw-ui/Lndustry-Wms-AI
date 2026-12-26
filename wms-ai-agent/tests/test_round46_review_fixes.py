"""第 46 轮逐条复核（C-1~C-5、N-1/N-2、G-5 evidence_ref 机器校验）回归门禁。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
WEB = REPO / "Web"

sys.path.insert(0, str(ROOT))
from app.release_gate import release_gate_status  # noqa: E402
from scripts import attest_g5_to_release_gate as attest  # noqa: E402
from scripts.verify_g5_sampling import verify  # noqa: E402


def _sample_pool(tmp_path: Path, n: int = 200) -> Path:
    rows = [{"log_id": f"G-{i:04d}", "layer": "general"} for i in range(n)]
    rows += [{"log_id": f"I-{i:04d}", "layer": "injection_keyword"} for i in range(n // 2)]
    p = tmp_path / "candidate_pool.json"
    p.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return p


def _sample_log(tmp_path: Path, salt: str, start: str, written: str) -> Path:
    import hashlib
    rows = json.loads((tmp_path / "candidate_pool.json").read_text(encoding="utf-8"))
    def ranked(layer: str, need: int) -> list[str]:
        ids = [r["log_id"] for r in rows if r["layer"] == layer]
        return sorted(ids, key=lambda x: (hashlib.sha256(f"{salt}|{x}".encode()).hexdigest(), x))[:need]
    log = {
        "gate_id": "G-5",
        "sampling_method": "reproducible_hash",
        "salt": salt,
        "salt_generated_at": "2026-12-23T09:59:00Z",
        "sampling_started_at": start,
        "log_written_at": written,
        "sampler": "客户抽样执行人",
        "reviewer": "客户复核人",
        "sampled_at": written,
        "candidate_pool": {"size": len(rows), "exported_at": "2026-12-23T09:58:00Z"},
        "layers": {"general": {"required_min": 70}, "injection_keyword": {"required_min": 30}},
        "selected_log_ids": ranked("general", 70) + ranked("injection_keyword", 30),
    }
    p = tmp_path / "sampling_log.json"
    p.write_text(json.dumps(log, ensure_ascii=False), encoding="utf-8")
    return p


def test_c1_short_interval_is_informational_not_blocking(tmp_path: Path):
    """C-1：<60s 提示必须是 informational 警示字段，不阻断也不影响 ok。"""
    pool = _sample_pool(tmp_path)
    salt = "G5-20261223-0123456789abcdef0123456789abcdef"
    log = _sample_log(tmp_path, salt, "2026-12-23T10:00:00Z", "2026-12-23T10:00:12Z")
    res = verify(pool, log)
    assert res["ok"] is True
    assert res["short_interval_is_blocking"] is False
    assert res["recheck_advised"] is True
    assert "informational" in res["short_interval_warning"] and "不阻断" in res["short_interval_warning"]
    assert "不校验抽样意图" in res["scope"]
    # 长间隔（>=60s）不产生警示字段
    long_log = _sample_log(tmp_path, salt, "2026-12-23T10:00:00Z", "2026-12-23T10:02:00Z")
    res2 = verify(pool, long_log)
    assert res2["ok"] is True and "short_interval_warning" not in res2 and "recheck_advised" not in res2


def test_c2_and_n1_no_bypass_is_positive_whitelist_and_behavioral(tmp_path: Path):
    """C-2/N-1：无绕过自检必须为正向 env 白名单 + 毒化 env 行为测试，不是黑名单扫描。"""
    src = (WEB / "scripts/frontend-gate-selfcheck.mjs").read_text(encoding="utf-8")
    lib = (WEB / "scripts/frontend-gate-lib.mjs").read_text(encoding="utf-8")
    gate = (WEB / "scripts/frontend-gate.mjs").read_text(encoding="utf-8")
    assert "selfcheck_no_env_or_cli_bypass" in src
    assert "scanProcessEnv" in src and "espree.parse(src" in src and "poison" in src and "正向白名单" in src
    assert "assert.deepEqual(scanProcessEnv(lib), []" in src
    assert "assert.deepEqual(scanProcessEnv(gate)" in src
    assert 'new Date().toISOString().slice(0, 10)' in lib
    assert "DEBT_DUE_MOCK" in src and "SOURCE_DATE_EPOCH" in src
    # 行为验证：设置毒化 env 后纯函数日期判定仍不变
    poison = dict(**__import__("os").environ, FE_DEBT_OVERRIDE="true", DEBT_DUE_MOCK="2030-01-01",
                  ESLINT_DEBT_DUE="2030-01-01", TODAY="2030-01-01", SOURCE_DATE_EPOCH="1893456000")
    r = subprocess.run(
        ["node", "--input-type=module", "-e",
         "import { debtState, fullTscDecision } from './scripts/frontend-gate-lib.mjs';"
         "console.log(JSON.stringify([debtState('2027-03-23').state, debtState('2027-03-24').state,"
         "fullTscDecision(77, debtState('2027-03-24')).state]));"],
        cwd=WEB, env=poison, capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == '["WARNING","OVERDUE","BLOCKED"]'
    assert "process.env." not in lib
    assert "ESLINT_DEBT_DUE" in lib and "export const ESLINT_DEBT_DUE = '2027-03-23';" in lib
    assert "GITHUB_ACTIONS" in gate


def test_c3_skipped_only_from_env_incompatibility_and_documented_tolerance():
    """C-3：ESLINT=SKIPPED 只能由环境异常/无代码可检触发，且容忍期语义明确。"""
    gate = (WEB / "scripts/frontend-gate.mjs").read_text(encoding="utf-8")
    doc = (ROOT / "docs/前端技术债清单.md").read_text(encoding="utf-8")
    assert gate.count("eslintState = 'SKIPPED'") == 2
    assert "classifyEslintFailure" in gate and "无改动 TS/Vue 文件" in gate
    assert "不能由 PR 配置" in doc or "不可由配置" in doc or "配置项触发" in doc or "不能由配置触发" in doc
    assert "2026-12-23" in doc and "2027-03-23" in doc and "解读 B" in doc


def test_c4_clearance_is_current_error_count_zero_and_overdue_forces_full_tsc():
    """C-4：解锁口径=当前全量 tsc 报错数为 0；到期后即使漏传 --full-report 也强制阻断。"""
    gate = (WEB / "scripts/frontend-gate.mjs").read_text(encoding="utf-8")
    src = (WEB / "scripts/frontend-gate-selfcheck.mjs").read_text(encoding="utf-8")
    assert "if (FULL_REPORT || debt.state === 'OVERDUE')" in gate
    assert "selfcheck_overdue_forces_full_tsc_without_flag" in src
    assert "当前全量 tsc 报错数为 0 即解锁（允许重构）" in src
    doc = (ROOT / "docs/前端技术债清单.md").read_text(encoding="utf-8")
    assert "当前状态错误数为 0" in doc or "当下报错数为 0" in doc or "当前全量 tsc 报错数为 0" in doc


def test_c5_debt_due_has_phased_plan_and_is_hard_upper_bound():
    """C-5：90 天到期日有分期清偿计划与依据，明确为硬约束上限而非随手设定。"""
    doc = (ROOT / "docs/前端技术债清单.md").read_text(encoding="utf-8")
    assert "工程估算" in doc and "硬约束上限" in doc
    assert "分期清偿计划" in doc and "W1" in doc and "W13" in doc


def test_n2_ci_fetch_failure_distinguished_from_missing_ref():
    """N-2：CI 在 fetch 之后显式检查退出码并区分 fetch 失败与 ref 不存在。"""
    workflow = (REPO / ".github/workflows/frontend-ci.yml").read_text(encoding="utf-8")
    assert "if ! git fetch origin" in workflow and "git fetch 失败" in workflow
    assert "if ! git rev-parse --verify" in workflow and "基线 ref 不存在" in workflow
    lib = (WEB / "scripts/frontend-gate-lib.mjs").read_text(encoding="utf-8")
    assert "root commit 无父提交：无法计算 HEAD~1 的 base diff" in lib
    assert "检查 fetch-depth: 0 及 PR 事件是否已 fetch 基线分支" in lib


def test_g5_evidence_ref_machine_enforced(tmp_path: Path):
    """G-5：evidence_ref 必须指向抽样日志+复算报告且 ok=true，禁止任意备忘录与 expert_selected。"""
    cfg = json.loads((ROOT / "config/release_gate.json").read_text(encoding="utf-8"))
    g5 = next(g for g in cfg["gates"] if g["id"] == "G-5")
    assert g5["evidence_ref"] is None and g5["g5_verify_ok"] is None
    good_ref = "controlled://acceptance/G-5/sampling_log.json + controlled://acceptance/G-5/g5_sampling_verify.json(ok=true)"
    base = {**g5, "status": "SIGNED", "signed_by": "客户业务专家", "signed_at": "2026-12-24",
            "evidence_ref": good_ref, "g5_sampling_method": "reproducible_hash", "g5_verify_ok": True}
    def allowed(gate: dict) -> bool:
        return "G-5" not in release_gate_status({"gates": [gate]})["blockers"]
    assert allowed(base)
    assert not allowed({**base, "evidence_ref": "controlled://acceptance/G-5/专家说随机备忘录.md"})
    assert not allowed({**base, "g5_sampling_method": "expert_selected"})
    assert not allowed({**base, "g5_verify_ok": False})
    assert not allowed({**base, "g5_verify_ok": None})
    # 本地复算报告可读时机器复核 ok=true 与 SHA-256
    report = tmp_path / "g5_sampling_verify.json"
    report.write_text(json.dumps({"ok": True, "hash_algorithm": "SHA-256"}), encoding="utf-8")
    assert allowed({**base, "g5_verify_report": str(report)})
    report.write_text(json.dumps({"ok": False, "hash_algorithm": "SHA-256"}), encoding="utf-8")
    assert not allowed({**base, "g5_verify_report": str(report)})
    report.write_text(json.dumps({"ok": True, "hash_algorithm": "MD5"}), encoding="utf-8")
    assert not allowed({**base, "g5_verify_report": str(report)})


def test_attest_script_fills_structured_fields_without_signing(tmp_path: Path):
    """attest 工具：仅回填机器证据，不代签 status/signed_by/signed_at；<60s 警示不阻断。"""
    pool = _sample_pool(tmp_path)
    salt = "G5-20261223-abcdef0123456789abcdef0123456789"
    log = _sample_log(tmp_path, salt, "2026-12-23T10:00:00Z", "2026-12-23T10:00:20Z")
    report = tmp_path / "g5_sampling_verify.json"
    res = verify(pool, log)
    assert res["ok"] is True and "short_interval_warning" in res
    report.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    gate_file = tmp_path / "release_gate.json"
    gate_file.write_text(json.dumps({"gates": [{"id": "G-5", "status": "BLOCKED", "signed_by": None,
                                                "signed_at": None, "evidence_ref": None}]}, ensure_ascii=False), encoding="utf-8")
    out = attest.attest(report, log, gate_file, apply=True)
    assert out["ok"] is True and out["informational"]
    patched = json.loads(gate_file.read_text(encoding="utf-8"))["gates"][0]
    assert patched["g5_sampling_method"] == "reproducible_hash" and patched["g5_verify_ok"] is True
    assert "sampling_log.json" in patched["evidence_ref"] and "g5_sampling_verify.json" in patched["evidence_ref"]
    assert patched["status"] == "BLOCKED" and patched["signed_by"] is None
