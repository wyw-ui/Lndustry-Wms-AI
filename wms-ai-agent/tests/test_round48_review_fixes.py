"""第 48 轮机制边界确认（B-1 / B-2 / B-3）与代码侧收敛回归门禁。"""
from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
WEB = REPO / "Web"
sys.path.insert(0, str(ROOT))
from app.release_gate import load_release_gate, release_gate_status  # noqa: E402
from scripts import attest_g5_to_release_gate as attest  # noqa: E402
from scripts.verify_g5_sampling import verify  # noqa: E402
from tests.test_round47_review_fixes import (  # noqa: E402
    _gate_config, _sample_log, _sample_pool, _sign_all,
)


def test_b1_eval_like_escapes_forbidden_and_b2_overlap_fail_closed():
    """B-1：eval-like 动态逃逸禁令补齐 AST 盲区；B-2：正则重叠时故意保守 FAIL。"""
    src = (WEB / "scripts/frontend-gate-selfcheck.mjs").read_text(encoding="utf-8")
    lib = (WEB / "scripts/frontend-gate-lib.mjs").read_text(encoding="utf-8")
    gate = (WEB / "scripts/frontend-gate.mjs").read_text(encoding="utf-8")
    assert "selfcheck_eval_like_escapes_forbidden" in src
    assert "function scanDynamicEscapes" in src
    assert "assert.deepEqual(scanDynamicEscapes(lib), []" in src
    assert "assert.deepEqual(scanDynamicEscapes(gate), []" in src
    debt_doc = (ROOT / "docs/前端技术债清单.md").read_text(encoding="utf-8")
    assert "scanDynamicEscapes" in debt_doc
    assert "`eval` / `Function` / `Reflect`" in debt_doc
    assert "故意" in lib and "CONFIG_BREAKAGE_PATTERNS 优先" in lib
    assert "CONFIG_BREAKAGE_PATTERNS 必须优先" in src

    probe_js = (
        "import fs from 'node:fs';\n"
        "import {createRequire} from 'node:module';\n"
        "import {classifyEslintFailure} from './scripts/frontend-gate-lib.mjs';\n"
        "const src=fs.readFileSync('scripts/frontend-gate-selfcheck.mjs','utf8');\n"
        "const snippet=src.slice(src.indexOf('const espree ='),src.indexOf('function git(cwd'))"
        ".replaceAll('import.meta.url',JSON.stringify(process.cwd()+'/scripts/frontend-gate-selfcheck.mjs'));\n"
        "const {scanProcessEnv,scanDynamicEscapes}=new Function('createRequire',snippet"
        "+'; return {scanProcessEnv,scanDynamicEscapes};')(createRequire);\n"
        "const lib=fs.readFileSync('scripts/frontend-gate-lib.mjs','utf8');\n"
        "const gate=fs.readFileSync('scripts/frontend-gate.mjs','utf8');\n"
        "if(scanDynamicEscapes(lib).length||scanDynamicEscapes(gate).length) "
        "throw new Error('门禁脚本出现动态逃逸');\n"
        "const probes=["
        "'Function(\"return process\")()',"
        "'eval(\"process.env.FE_DEBT_OVERRIDE\")',"
        "'new Function(\"return this.process.env\")()',"
        "'({}).toString.constructor(\"return process\")()',"
        "'Reflect.get(process, \"env\")',"
        "'globalThis[\"eval\"](\"process.env.FE_DEBT_OVERRIDE\")'];\n"
        "for(const p of probes){"
        "if(!scanDynamicEscapes(p).length) throw new Error('动态逃逸漏检: '+p);"
        "if(scanProcessEnv(p).filter(a=>a.startsWith('env.')).length) throw new Error('探针不应由静态路径捕获: '+p);}\n"
        "const overlaps=["
        "'Error: Failed to load parser \"@typescript-eslint/parser\" from eslint.config.mjs: typescript-eslint does not support TS 7.0.2',"
        "'Error: Cannot find module \"typescript\" while loading @typescript-eslint/parser (does not support TS 7.0.2)'];\n"
        "for(const raw of overlaps){const c=classifyEslintFailure(raw,'7.0.2');"
        "if(c.skip||c.reason!=='config_error') throw new Error('重叠场景未保守 FAIL: '+raw);}\n"
        "console.log('B1_B2_PROBES=PASS (6/6 escapes, 2/2 overlaps)');\n"
    )
    r = subprocess.run(["node", "--input-type=module", "-e", probe_js], cwd=WEB, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "B1_B2_PROBES=PASS (6/6 escapes, 2/2 overlaps)" in r.stdout


def test_b3_independent_recheck_evidence_and_continuous_warning(tmp_path: Path):
    """B-3：recheck_advised=true 时「已复核」有机器凭据，未复核持续警告但不阻断。"""
    pool = _sample_pool(tmp_path)
    salt = "G5-20261224-0123456789abcdef0123456789abcdef"
    short_log = _sample_log(tmp_path, salt, "2026-12-23T10:00:00Z", "2026-12-23T10:00:11Z")
    short_res = verify(pool, short_log)
    assert short_res["ok"] is True and short_res["recheck_advised"] is True
    report = tmp_path / "g5_sampling_verify.json"
    report.write_text(json.dumps(short_res, ensure_ascii=False), encoding="utf-8")

    signed = _sign_all(_gate_config())
    g5 = next(g for g in signed["gates"] if g["id"] == "G-5")
    g5.update({
        "g5_sampling_method": "reproducible_hash",
        "g5_verify_report": str(report),
        "g5_verify_ok": True,
        "g5_independent_recheck_by": None,
    })
    gate_file = tmp_path / "release_gate.json"
    gate_file.write_text(json.dumps(signed, ensure_ascii=False), encoding="utf-8")

    # 未填独立复核人：informational 持续警告，但 release_allowed 仍由「人签 + 机器证据」决定
    status = load_release_gate(gate_file)
    assert status["release_allowed"] is True
    assert status["g5_recheck_advised"] is True
    assert status["g5_recheck_acknowledged"] is False
    assert status["g5_independent_recheck_by"] is None
    assert status["g5_recheck_warning"] and "g5_independent_recheck_by" in status["g5_recheck_warning"]

    # 填写独立复核人：声明已复核，持续警告消失，仍不改变放行判定
    signed_ok = copy.deepcopy(signed)
    next(g for g in signed_ok["gates"] if g["id"] == "G-5")["g5_independent_recheck_by"] = "客户独立复核人"
    gate_file.write_text(json.dumps(signed_ok, ensure_ascii=False), encoding="utf-8")
    status_ok = load_release_gate(gate_file)
    assert status_ok["release_allowed"] is True
    assert status_ok["g5_recheck_advised"] is True
    assert status_ok["g5_independent_recheck_by"] == "客户独立复核人"
    assert status_ok["g5_recheck_acknowledged"] is True
    assert status_ok["g5_recheck_warning"] is None

    # 长间隔（>=60s）：无需复核，字段为 None
    long_log = _sample_log(tmp_path, salt, "2026-12-23T10:00:00Z", "2026-12-23T10:02:00Z")
    report.write_text(json.dumps(verify(pool, long_log), ensure_ascii=False), encoding="utf-8")
    status_long = release_gate_status(signed_ok, ROOT / "config/release_gate.json")
    assert status_long["g5_recheck_advised"] is False
    assert status_long["g5_recheck_acknowledged"] is False
    assert status_long["g5_recheck_warning"] is None
    assert status_long["g5_independent_recheck_by"] == "客户独立复核人"

    # 受控归档不可读：未知状态一律 None，不伪造 false
    g5["g5_verify_report"] = "controlled://acceptance/G-5/g5_sampling_verify.json(ok=true)"
    status_remote = release_gate_status(signed, ROOT / "config/release_gate.json")
    assert status_remote["g5_recheck_advised"] is None
    assert status_remote["g5_recheck_acknowledged"] is None
    assert status_remote["g5_recheck_warning"] is None

    # attest 不得回填人签语义字段
    assert "g5_independent_recheck_by" in attest.HUMAN_ONLY_FIELDS
    assert "g5_independent_recheck_by" not in attest.MACHINE_EVIDENCE_FIELDS
    assert "assert not (set(patch) & HUMAN_ONLY_FIELDS)" in (
        ROOT / "scripts/attest_g5_to_release_gate.py"
    ).read_text(encoding="utf-8")


def test_signoff_coverage_g1_g5_55_assumptions_and_fe_debt_1():
    """收敛对账：G-1~G-5 / 55 项假设 / FE-DEBT-1 90 天清偿在签字体系一个不缺。"""
    import re

    checklist = (ROOT / "docs/现场验收checklist.md").read_text(encoding="utf-8")
    signoff = checklist[checklist.index("## 签字栏"):]
    for gid in ("G-1", "G-2", "G-3", "G-4", "G-5"):
        assert f"| {gid} " in signoff, f"签字栏缺少 {gid}"
    assert "| 55 项假设逐项确认" in signoff
    assert "| FE-DEBT-1 90 天清偿" in signoff
    assert "2027-03-23" in signoff

    assumptions = (ROOT / "docs/算法假设与业务确认清单.md").read_text(encoding="utf-8")
    signoff_block = assumptions[assumptions.index("## 7. 签字栏"):]
    numbered = {int(m.group(1)) for m in re.finditer(r"^\|\s*(\d+)\s*\|", signoff_block, re.M)}
    assert numbered == set(range(1, 56)), f"假设逐项签字栏缺项或重复：{sorted(set(range(1, 56)) - numbered)}"
    assert "与 G-4 共用" in signoff_block

    debt_doc = (ROOT / "docs/前端技术债清单.md").read_text(encoding="utf-8")
    assert "FE-DEBT-1 90 天清偿签收栏" in debt_doc
    assert "W1–W2" in debt_doc and "W13 前" in debt_doc
    assert "error TS\\d+:" in debt_doc

    # FE-DEBT-1 是前端清偿签收，不混入 G-1~G-5 上市门禁机器判定
    gate_cfg = _gate_config()
    assert [g["id"] for g in gate_cfg["gates"]] == ["G-1", "G-2", "G-3", "G-4", "G-5"]
    status = load_release_gate(ROOT / "config/release_gate.json")
    assert status["release_allowed"] is False
