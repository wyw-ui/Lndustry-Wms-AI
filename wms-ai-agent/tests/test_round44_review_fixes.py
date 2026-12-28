"""第 44 轮逐条复核（C-1/C-2/C-3 与 N-1/N-2/N-3）回归门禁。"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent


def _run_verifier(candidate: Path, log: Path):
    from scripts.verify_g5_sampling import verify

    return verify(candidate, log)


def _make_pool(tmp_path: Path, general_n=200, injection_n=100):
    rows = [{"log_id": f"G-{i:04d}", "layer": "general"} for i in range(general_n)]
    rows += [{"log_id": f"I-{i:04d}", "layer": "injection_keyword"} for i in range(injection_n)]
    pool = tmp_path / "candidate_pool.json"
    pool.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return pool, rows


def _make_log(tmp_path: Path, salt: str, rows: list[dict], override: dict | None = None):
    def ranked(layer: str, need: int):
        ids = [r["log_id"] for r in rows if r["layer"] == layer]
        return sorted(ids, key=lambda lid: (hashlib.sha256(f"{salt}|{lid}".encode()).hexdigest(), lid))[:need]

    log = {
        "gate_id": "G-5",
        "sampling_method": "reproducible_hash",
        "salt": salt,
        "salt_generated_at": "2026-12-23T10:00:01Z",
        "salt_generator": "Python secrets.token_hex(16) (CSPRNG)",
        "candidate_pool": {
            "source": "客户真实工单/对话日志",
            "size": len(rows),
            "exported_at": "2026-12-23T10:00:00Z",
            "sha256": "",
        },
        "layers": {"general": {"required_min": 70}, "injection_keyword": {"required_min": 30}},
        "selected_log_ids": ranked("general", 70) + ranked("injection_keyword", 30),
        "sampling_started_at": "2026-12-23T10:01:00Z",
        "log_written_at": "2026-12-23T10:05:00Z",
        "sampler": "客户抽样执行人",
        "reviewer": "客户业务专家",
        "sampled_at": "2026-12-23T10:05:00Z",
    }
    if override:
        log.update(override)
    path = tmp_path / "sampling_log.json"
    path.write_text(json.dumps(log, ensure_ascii=False), encoding="utf-8")
    return path


def test_c1_n2_frontend_gate_fail_closed_selfcheck():
    """C-1/N-2：CI 缺 --base、ref 不存在、root commit 均 fail-closed；自检在 CI 中执行。"""
    gate = (REPO / "Web/scripts/frontend-gate.mjs").read_text(encoding="utf-8")
    lib = (REPO / "Web/scripts/frontend-gate-lib.mjs").read_text(encoding="utf-8")
    workflow = (REPO / ".github/workflows/frontend-ci.yml").read_text(encoding="utf-8")
    assert "STRICT_CI" in gate and "GITHUB_ACTIONS" in gate
    assert "缺省不再静默通过或回退到「零检查 / 全工作区」" in lib
    assert "rev-parse" in lib and "merge-base" in lib and "root commit" in lib
    assert "拒绝静默回退" in lib
    assert "frontend-gate.mjs --ci --base \"$BASE_REF\"" in workflow
    assert "git fetch origin \"+refs/heads/" in workflow
    assert "frontend-gate-selfcheck.mjs" in workflow

    if shutil.which("node"):
        res = subprocess.run(
            ["node", "scripts/frontend-gate-selfcheck.mjs"],
            cwd=REPO / "Web",
            capture_output=True,
            text=True,
            check=False,
        )
        assert res.returncode == 0, res.stdout + res.stderr
        assert "FRONTEND_GATE_SELFCHECK=PASS" in res.stdout


def test_n1_debt_due_is_machine_enforced_and_no_env_bypass():
    """N-1：FE-DEBT-1 到期日硬编码 + 30 天预警 + 到期自动阻断，不靠人记忆。"""
    gate = (REPO / "Web/scripts/frontend-gate.mjs").read_text(encoding="utf-8")
    lib = (REPO / "Web/scripts/frontend-gate-lib.mjs").read_text(encoding="utf-8")
    debt_doc = (ROOT / "docs/前端技术债清单.md").read_text(encoding="utf-8")
    assert "export const ESLINT_DEBT_DUE = '2027-03-23';" in lib
    assert "export const ESLINT_DEBT_WARN_DAYS = 30;" in lib
    assert "export function debtState(" in lib and "debt_state=" in gate
    assert "FE_DEBT_OVERDUE" in gate and "FULL_TSC=${fullTscState}" in gate
    assert "process.env." not in gate.replace("process.env.GITHUB_ACTIONS", "")
    assert "process.env." not in lib
    assert "到期前 30 天预警" in debt_doc and "自动阻断" in debt_doc


def test_c2_n3_lint_and_tsc_debts_are_independent_measured_sets():
    """C-2/N-3：21 lint error 与 77 TS error 独立；TS6/TS7 同一批 77 处（49 签名）。"""
    doc = (ROOT / "docs/前端技术债清单.md").read_text(encoding="utf-8")
    pkg = json.loads((REPO / "Web/package.json").read_text(encoding="utf-8"))
    assert pkg["devDependencies"]["typescript"].startswith("~6.")
    for token in (
        "**21**", "**9**", "**33**", "**665**", "**77 处 / 49 个唯一签名**",
        "common=49，only6=0，only7=0", "两个完全独立的集合",
        "typescript-eslint does not support TS 7.0",
        "TS 7 升级前**必须**先清完本项",
    ):
        assert token in doc, f"技术债清单缺少实测口径 {token}"
    assert "FE-DEBT-1a" in doc and "FE-DEBT-1e" in doc


def test_c3_g5_salt_formula_and_reproducible_verifier(tmp_path: Path):
    """C-3：salt 现场 CSPRNG 生成并冻结，按 SHA-256(salt|log_id) 升序分层，复算可判真伪。"""
    import scripts.verify_g5_sampling as verifier

    assert verifier.MIN_TOTAL == 100 and verifier.MIN_GENERAL == 70 and verifier.MIN_INJECTION == 30
    salt = "G5-20261223-0123456789abcdef0123456789abcdef"
    pool, rows = _make_pool(tmp_path)
    log = _make_log(tmp_path, salt, rows)
    res = _run_verifier(pool, log)
    assert res["ok"] is True, res
    assert res["selected_total"] == 100
    assert res["selected_general"] >= 70 and res["selected_injection_keyword"] >= 30

    # 篡改 salt / 抽样结果 / 方法 / 顺序 → 全部 fail-closed
    tampered_salt = json.loads(log.read_text(encoding="utf-8"))
    tampered_salt["salt"] = "G5-other-salt-0123456789abcdef"
    bad_salt = tmp_path / "bad_salt.json"
    bad_salt.write_text(json.dumps(tampered_salt, ensure_ascii=False), encoding="utf-8")
    assert _run_verifier(pool, bad_salt)["ok"] is False
    tampered = json.loads(log.read_text(encoding="utf-8"))
    tampered["selected_log_ids"][0] = "G-0199"
    bad = tmp_path / "tampered.json"
    bad.write_text(json.dumps(tampered, ensure_ascii=False), encoding="utf-8")
    assert _run_verifier(pool, bad)["ok"] is False
    expert = _make_log(tmp_path, salt, rows, override={"sampling_method": "expert_selected"})
    assert "expert_selected" in " ".join(_run_verifier(pool, expert)["errors"])
    short = _make_log(tmp_path, "short", rows)
    assert "salt 长度不足" in " ".join(_run_verifier(pool, short)["errors"])
    late = _make_log(tmp_path, salt, rows, override={"salt_generated_at": "2026-12-23T09:00:00Z"})
    assert "时间戳顺序异常" in " ".join(_run_verifier(pool, late)["errors"])

    # --emit-salt 输出 CSPRNG salt
    if shutil.which("python"):
        emitted = subprocess.run(
            ["python", "scripts/verify_g5_sampling.py", "--emit-salt"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        assert emitted.returncode == 0, emitted.stderr
        assert len(json.loads(emitted.stdout)["salt"]) >= 16


def test_c3_g5_documents_and_release_gate_config_consistent():
    """C-3：release_gate.json / checklist / 假设清单 / 注入模式清单 与复算工具口径一致。"""
    gate = json.loads((ROOT / "config/release_gate.json").read_text(encoding="utf-8"))
    g5 = next(g for g in gate["gates"] if g["id"] == "G-5")
    assert "SHA-256(salt + \"|\" + log_id)" in g5["quantitative_criteria"]
    assert "verify_g5_sampling.py --emit-salt" in g5["quantitative_criteria"]
    assert "verify_g5_sampling.py" in g5["required_evidence"]
    assert (ROOT / "config/g5_sampling_log.template.json").is_file()
    assert (ROOT / "scripts/verify_g5_sampling.py").is_file()
    checklist = (ROOT / "docs/现场验收checklist.md").read_text(encoding="utf-8")
    assert "SHA-256(salt + \"\\|\" + log_id)" in checklist and "verify_g5_sampling.py" in checklist
    assumptions = (ROOT / "docs/算法假设与业务确认清单.md").read_text(encoding="utf-8")
    assert "| 55 | G-5 抽样 salt 生成规则与复算校验" in assumptions
    patterns = (ROOT / "docs/注入模式清单.md").read_text(encoding="utf-8")
    assert "verify_g5_sampling.py" in patterns
    from app.release_gate import load_release_gate

    status = load_release_gate(ROOT / "config/release_gate.json")
    assert status["release_allowed"] is False
