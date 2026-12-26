"""第 47 轮逐条确认（C-1 / C-2 / C-3 / N-1）回归门禁。"""
from __future__ import annotations

import copy
import hashlib
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
WEB = REPO / "Web"

import sys  # noqa: E402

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


def _gate_config() -> dict:
    return json.loads((ROOT / "config/release_gate.json").read_text(encoding="utf-8"))


def _sign_all(data: dict) -> dict:
    out = copy.deepcopy(data)
    # 第 57 轮 P1-E/P1-F：machine_release_blockers 属代码/发布条件，不是现场签字门禁；
    # 本测试聚焦 G-5 证据逻辑，构造不含 M 门禁的等价配置（M 门禁单独由第 57 轮测试锁定）。
    out.pop("machine_release_blockers", None)
    for g in out["gates"]:
        g["status"] = "SIGNED"
        g["signed_by"] = "客户业务专家"
        g["signed_at"] = "2026-12-24T10:00:00Z"
        g["evidence_ref"] = (
            "controlled://acceptance/G-5/sampling_log.json + "
            "controlled://acceptance/G-5/g5_sampling_verify.json(ok=true)"
        )
    return out


def test_c1_attest_field_whitelist_and_human_signature_required(tmp_path: Path):
    """C-1：attest 仅改 4 个机器证据字段；运行后 release_allowed 仍为 false，须人签才放行。"""
    pool = _sample_pool(tmp_path)
    salt = "G5-20261224-abcdef0123456789abcdef0123456789"
    log = _sample_log(tmp_path, salt, "2026-12-23T10:00:00Z", "2026-12-23T10:00:20Z")
    report = tmp_path / "g5_sampling_verify.json"
    res = verify(pool, log)
    assert res["ok"] is True and "short_interval_warning" in res
    report.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")

    gate_file = tmp_path / "release_gate.json"
    original = _gate_config()
    gate_file.write_text(json.dumps(original, ensure_ascii=False, indent=2), encoding="utf-8")
    out = attest.attest(report, log, gate_file, apply=True)

    assert out["ok"] is True
    assert set(out["patch"]) == attest.MACHINE_EVIDENCE_FIELDS
    assert attest.MACHINE_EVIDENCE_FIELDS == {
        "evidence_ref", "g5_sampling_method", "g5_verify_report", "g5_verify_ok",
    }
    assert not (set(out["patch"]) & attest.SIGNATURE_FIELDS)
    assert attest.SIGNATURE_FIELDS == {"status", "signed_by", "signed_at"}

    patched = json.loads(gate_file.read_text(encoding="utf-8"))
    # 逐门禁逐字段对账：除 G-5 四项机器证据外，所有字段（尤其签字字段）必须逐字不变
    for before, after in zip(original["gates"], patched["gates"]):
        for key in set(before) | set(after):
            if before["id"] == "G-5" and key in attest.MACHINE_EVIDENCE_FIELDS:
                continue
            assert before.get(key) == after.get(key), f"attest 不得改动字段 {before['id']}.{key}"

    # 关键断言：仅运行 attest 后 release_allowed 仍为 false，G-5 在 blockers 内
    status = release_gate_status(patched, gate_file)
    assert status["release_allowed"] is False
    assert "G-5" in status["blockers"]
    assert status["blockers"] == ["G-1", "G-2", "G-3", "G-4", "G-5"]

    # 人签齐 + 机器证据齐 → 才允许 release_allowed=true
    signed = _sign_all(patched)
    status_signed = release_gate_status(signed, gate_file)
    assert status_signed["release_allowed"] is True
    assert status_signed["blockers"] == []
    # 签字字段齐全但 g5_verify_ok 缺失 → 仍阻断
    bad = copy.deepcopy(signed)
    next(g for g in bad["gates"] if g["id"] == "G-5")["g5_verify_ok"] = None
    assert "G-5" in release_gate_status(bad, gate_file)["blockers"]


def test_c1_attest_assertion_crashes_on_signature_field_tamper(tmp_path: Path, monkeypatch):
    """C-1：若脚本尝试把签字字段纳入补丁，断言直接 crash（用断言锁死而非承诺）。"""
    pool = _sample_pool(tmp_path)
    salt = "G5-20261224-0123456789abcdef0123456789abcdef"
    log = _sample_log(tmp_path, salt, "2026-12-23T10:00:00Z", "2026-12-23T10:02:00Z")
    report = tmp_path / "g5_sampling_verify.json"
    report.write_text(json.dumps(verify(pool, log), ensure_ascii=False), encoding="utf-8")
    gate_file = tmp_path / "release_gate.json"
    gate_file.write_text(json.dumps(_gate_config(), ensure_ascii=False), encoding="utf-8")

    # 把任一机器字段划入禁签区，验证「补丁触碰签字字段」会直接 crash 且零写入
    monkeypatch.setattr(attest, "SIGNATURE_FIELDS", attest.SIGNATURE_FIELDS | {"g5_verify_ok"})
    with pytest.raises(AssertionError, match="禁止回填 status/signed_by/signed_at"):
        attest.attest(report, log, gate_file, apply=True)
    assert json.loads(gate_file.read_text(encoding="utf-8")) == _gate_config()
    src = (ROOT / "scripts/attest_g5_to_release_gate.py").read_text(encoding="utf-8")
    assert "assert set(patch) == MACHINE_EVIDENCE_FIELDS" in src
    assert "assert gate == expected" in src


def test_c3_short_interval_informational_visible_in_release_gate_response(tmp_path: Path):
    """C-3：<60s 三字段写入 JSON 报告并在 /release-gate 响应可见，但不阻断放行。"""
    pool = _sample_pool(tmp_path)
    salt = "G5-20261224-fedcba9876543210fedcba9876543210"
    short_log = _sample_log(tmp_path, salt, "2026-12-23T10:00:00Z", "2026-12-23T10:00:12Z")
    short_res = verify(pool, short_log)
    assert short_res["ok"] is True
    assert short_res["short_interval_is_blocking"] is False
    assert short_res["recheck_advised"] is True
    assert "informational" in short_res["short_interval_warning"]
    assert "informational_fields_schema" in short_res
    assert set(short_res["informational_fields_schema"]) == {
        "short_interval_is_blocking", "recheck_advised", "short_interval_warning",
    }
    report = tmp_path / "g5_sampling_verify.json"
    report.write_text(json.dumps(short_res, ensure_ascii=False), encoding="utf-8")

    signed = _sign_all(_gate_config())
    g5 = next(g for g in signed["gates"] if g["id"] == "G-5")
    g5.update({
        "g5_sampling_method": "reproducible_hash",
        "g5_verify_report": str(report),
        "g5_verify_ok": True,
    })
    status = release_gate_status(signed, ROOT / "config/release_gate.json")
    assert status["release_allowed"] is True, "informational 警示不得阻断 release_allowed"
    assert status["g5_recheck_advised"] is True
    assert status["g5_short_interval_warning"] == short_res["short_interval_warning"]

    # 长间隔（>=60s）：不带警示
    long_log = _sample_log(tmp_path, salt, "2026-12-23T10:00:00Z", "2026-12-23T10:02:00Z")
    long_res = verify(pool, long_log)
    assert long_res["ok"] is True and "recheck_advised" not in long_res
    report.write_text(json.dumps(long_res, ensure_ascii=False), encoding="utf-8")
    status_long = release_gate_status(signed, ROOT / "config/release_gate.json")
    assert status_long["g5_recheck_advised"] is False
    assert status_long["g5_short_interval_warning"] is None

    # 受控归档路径不在本机：响应如实返回 null（未知），不伪造 false
    g5["g5_verify_report"] = "controlled://acceptance/G-5/g5_sampling_verify.json(ok=true)"
    status_remote = release_gate_status(signed, ROOT / "config/release_gate.json")
    assert status_remote["g5_recheck_advised"] is None
    assert status_remote["g5_short_interval_warning"] is None


def test_c2_and_n1_ast_scan_and_skipped_classification_in_selfcheck():
    """C-2/N-1：自检用 espree AST 扫描 + 诱导性探针；SKIPPED 与配置破坏严格分界。"""
    src = (WEB / "scripts/frontend-gate-selfcheck.mjs").read_text(encoding="utf-8")
    lib = (WEB / "scripts/frontend-gate-lib.mjs").read_text(encoding="utf-8")
    gate = (WEB / "scripts/frontend-gate.mjs").read_text(encoding="utf-8")
    assert "espree.parse(src" in src and "function scanProcessEnv" in src
    assert "selfcheck_ast_env_scan_detects_obfuscation" in src
    assert "selfcheck_skipped_classifies_config_error_as_fail" in src
    assert "assert.deepEqual(scanProcessEnv(lib), []" in src
    assert "assert.deepEqual(scanProcessEnv(gate)" in src
    assert "envReads(" not in src, "旧的正则是结构性不可靠实现，必须移除"
    assert "classifyEslintFailure" in lib and "CONFIG_BREAKAGE_PATTERNS" in lib
    assert "if (!lint.parsed && failure.skip)" in gate
    assert "[WARNING][eslint-detail]" in gate
    assert "不得降级 SKIPPED" in gate
    doc = (ROOT / "docs/前端技术债清单.md").read_text(encoding="utf-8")
    assert "故意破坏配置触发 `SKIPPED` 是不允许的" in doc

    # 16 项逐名自检的执行权归 CI 工作流（frontend-ci.yml）与独立命令行复验；
    # pytest 内只做秒级 AST 探针与分类行为验证，不重复嵌套跑完整门禁（避免临时文件删除配额）
    workflow = (REPO / ".github/workflows/frontend-ci.yml").read_text(encoding="utf-8")
    assert "frontend-gate-selfcheck.mjs" in workflow
    probe_js = (
        "import fs from 'node:fs';\n"
        "import {createRequire} from 'node:module';\n"
        "import {classifyEslintFailure} from './scripts/frontend-gate-lib.mjs';\n"
        "const src=fs.readFileSync('scripts/frontend-gate-selfcheck.mjs','utf8');\n"
        "const snippet=src.slice(src.indexOf('const espree ='),src.indexOf('function git(cwd'))"
        ".replaceAll('import.meta.url',JSON.stringify(process.cwd()+'/scripts/frontend-gate-selfcheck.mjs'));\n"
        "const scan=new Function('createRequire',snippet+'; return scanProcessEnv;')(createRequire);\n"
        "const probes=["
        "'process[\"en\" + \"v\"].FE_DEBT_OVERRIDE',"
        "'process.env[\"FE_DEBT\" + \"_OVERRIDE\"]',"
        "'process.env[`FE_DEBT_${ \"OVERRIDE\" }`]',"
        "'const k = \"FE_DEBT_OVERRIDE\"; process.env[k]',"
        "'const p = process; p.env.FE_DEBT_OVERRIDE',"
        "'globalThis[\"process\"][\"env\"][\"FE_DEBT_OVERRIDE\"]',"
        "'const { env } = process; env.FE_DEBT_OVERRIDE',"
        "'const e = process.env; e.FE_DEBT_OVERRIDE'];\n"
        "for(const p of probes){const h=scan(p).filter(a=>a.startsWith('env.')&&a!=='env.<object>');"
        "if(!h.length) throw new Error('AST 漏检: '+p);}\n"
        "if(classifyEslintFailure('Error: Failed to load parser \"x\" from eslint.config.mjs').skip) "
        "throw new Error('配置错误不得 SKIPPED');\n"
        "if(!classifyEslintFailure('Error: typescript-eslint does not support TS 7.0').skip) "
        "throw new Error('工具链兼容异常应允许 SKIPPED');\n"
        "console.log('AST_PROBES=PASS (8/8)');\n"
    )
    r = subprocess.run(["node", "--input-type=module", "-e", probe_js], cwd=WEB, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "AST_PROBES=PASS (8/8)" in r.stdout
