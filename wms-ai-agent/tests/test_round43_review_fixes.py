"""第 43 轮逐条复核（Q-1/Q-2/Q-3/N-2 与 release_gate 校验）回归门禁。"""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent


def _locations(layer_nos=(1, 2)):
    from app.domain.models import Location

    return [
        Location(
            id=i + 1, code=f"K01-01-0{i + 1}", warehouse_id=1,
            row_no=1, col_no=i + 1, layer_no=layer,
            max_weight=Decimal("100"), max_volume=Decimal("100"), status="AVAILABLE",
        )
        for i, layer in enumerate(layer_nos)
    ]


def test_release_gate_rejects_signed_status_without_signer_timestamp_or_evidence():
    """用户最后一项建议：status=true/SIGNED 但 signed_by/signed_at/evidence_ref 空不得放行。"""
    from app.release_gate import release_gate_status

    full = {
        "id": "G-1",
        "status": "SIGNED",
        "signed_by": "张三",
        "signed_at": "2026-12-23T10:00:00Z",
        "evidence_ref": "controlled://acceptance/G-1.pdf",
    }
    ok = release_gate_status({"version": "1.0", "gates": [dict(full)]})
    assert ok["release_allowed"] is True
    assert ok["blockers"] == []
    assert ok["signed_count"] == 1

    for field in ("signed_by", "signed_at", "evidence_ref"):
        for empty in ("", "   ", None):
            bad = dict(full)
            bad[field] = empty
            res = release_gate_status({"version": "1.0", "gates": [bad]})
            assert res["release_allowed"] is False, f"{field}={empty!r} 不得放行"
            assert res["blockers"] == ["G-1"]
            assert res["signed_count"] == 0

    # 顶层手改字段无效
    assert release_gate_status({"release_allowed": True, "gates": [dict(full, status="BLOCKED")]})["release_allowed"] is False
    assert release_gate_status({"version": "1.0", "gates": []})["release_allowed"] is False


def test_release_gate_g5_requires_reproducible_sampling_method():
    """N-2：G-5 必须写明可复现抽样规则，人工挑选不得推断总体误拦率。"""
    gate = json.loads((ROOT / "config/release_gate.json").read_text(encoding="utf-8"))
    g5 = next(g for g in gate["gates"] if g["id"] == "G-5")
    assert "SHA-256(salt" in g5["quantitative_criteria"]
    assert "sampling_method=expert_selected" in g5["quantitative_criteria"]
    assert "不得用于推断总体误拦率" in g5["quantitative_criteria"]
    assert "抽样日志" in g5["required_evidence"]
    assert "sampling_method=reproducible_hash" in g5["required_evidence"]
    # 默认仍为阻断，不得预设通过
    from app.release_gate import load_release_gate

    status = load_release_gate(ROOT / "config/release_gate.json")
    assert status["release_allowed"] is False
    assert set(status["blockers"]) == {"G-1", "G-2", "G-3", "G-4", "G-5"}


def test_q2_legacy_upgrade_warning_signature_is_module_level_triple():
    """Q-2：签名=(vertical_weight, layer_height_units, layer_direction)，模块级缓存；改配置重告警、改库位不重告警。"""
    import app.algorithms.params as params_mod

    params_mod.reset_legacy_upgrade_warning_cache()
    cfg = {"distance_calibrated": False, "vertical_weight": 7.5, "layer_height_units": 2.0}
    locs_a = _locations((1, 2))
    locs_b = _locations((3, 8))  # 业务库位集合变化，不得触发新告警
    r1 = params_mod.asrs_distance_guard(cfg, locs_a)
    r2 = params_mod.asrs_distance_guard(cfg, locs_b)
    assert any("旧版显式关写法" in w for w in r1["warnings"])
    assert not any("旧版显式关写法" in w for w in r2["warnings"])
    assert r2["upgrade_warning"] and "旧版显式关写法" in r2["upgrade_warning"]

    # 改系数或层号方向会重新告警
    cfg_dir = dict(cfg, layer_direction="lower_is_farther")
    r3 = params_mod.asrs_distance_guard(cfg_dir, locs_a)
    assert any("旧版显式关写法" in w for w in r3["warnings"])
    cfg_weight = dict(cfg, vertical_weight=6.0)
    r4 = params_mod.asrs_distance_guard(cfg_weight, locs_a)
    assert any("旧版显式关写法" in w for w in r4["warnings"])
    assert isinstance(params_mod._UPGRADE_WARNED, set)
    assert all(isinstance(sig, tuple) and len(sig) == 3 for sig in params_mod._UPGRADE_WARNED)


def test_q1_n1_frontend_gate_scope_and_ci_semantics():
    """Q-1/N-1：CI 必须传 --base，按已提交改动检查且不扫 WIP；ESLint 现已恢复执行。"""
    gate = (REPO / "Web/scripts/frontend-gate.mjs").read_text(encoding="utf-8")
    workflow = (REPO / ".github/workflows/frontend-ci.yml").read_text(encoding="utf-8")
    pkg = json.loads((REPO / "Web/package.json").read_text(encoding="utf-8"))
    assert "--base" in gate and "gitBaseChangedFiles" in gate
    assert "gitTrackedChangedFiles" in gate and "untracked-files=all" not in gate
    assert "ESLINT_DEBT_DUE" in gate and "ESLINT=SKIPPED" in gate and "lint_clean=" in gate
    # 第 62 轮：基线 ESLint 由逐文件 CLI --stdin 改为单进程 Node API lintText（规则等价、大提交不线性放大）
    assert "eslintCurrent" in gate and "eslintBaseline" in gate
    assert "engine.lintText(old, { filePath: path.resolve(WEB_ROOT, rel) })" in gate
    assert "--base" in workflow and "fetch-depth: 0" in workflow
    assert pkg["devDependencies"]["typescript"].startswith("~6."), "TS 6 应锁定以恢复 typescript-eslint"


def test_q3_smoke_uses_template_ast_and_fail_closed():
    """Q-3：阻断块 smoke 必须基于 AST 定位，提取失败即抛错，杜绝假绿。"""
    smoke = (REPO / "Web/scripts/smoke-blocking-excluded.mjs").read_text(encoding="utf-8")
    assert "descriptor.template.ast" in smoke
    assert "walkAst" in smoke and "targetNode.loc.source" in smoke
    assert "禁止假绿" in smoke and "fragment.length > 100" in smoke
    assert "askAboutBlocking" in smoke


def test_injection_patterns_and_eval_matrix_still_consistent():
    """防止第 43 轮改动破坏双向对抗集与配置校验。"""
    matrix = yaml.safe_load((ROOT / "config/llm_eval_matrix.yaml").read_text(encoding="utf-8"))
    injections = matrix.get("injection_cases") or []
    assert sum(1 for c in injections if c.get("expected_suspected")) >= 20
    assert sum(1 for c in injections if not c.get("expected_suspected")) >= 15
    from app.config_validation import validate_startup_configs

    res = validate_startup_configs(config_dir=ROOT / "config")
    assert res["ok"] is True
