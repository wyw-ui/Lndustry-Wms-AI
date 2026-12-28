"""第 61 轮：M-2 实测、P0-2 幂等清单、总览零手工摘要、AuditOnly UI/日志与 OPC UA 片段回归门禁。"""
from __future__ import annotations

import importlib.util
import json
import os
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT.parent / "Web"
OVERVIEW = ROOT / "docs" / "WMS-AI全能力总览.md"


def _live_snippets() -> dict[str, dict[str, dict]]:
    spec = importlib.util.spec_from_file_location(
        "_r61_extract_code", ROOT / "scripts" / "docgen" / "extract_code.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cache = json.loads((ROOT / "scripts" / "docgen" / "code_snippets.json").read_text(encoding="utf-8"))
    prev = Path.cwd()
    os.chdir(ROOT)
    try:
        return {
            path: mod.extract_all(path, set(entries.keys()))
            for path, entries in cache.items()
        }
    finally:
        os.chdir(prev)


def test_m2_freshness_and_release_gate_live_state():
    """第 1 项：M-2 关键清单覆盖核心入口；未重打包时阻断可见，release-gate 默认禁发。"""
    from app.release_gate import load_release_gate
    from scripts.check_deployment_freshness import CRITICAL_RELATIVE_PATHS, check

    fresh = check()
    assert fresh["package_exists"] is True
    assert len(CRITICAL_RELATIVE_PATHS) >= 40
    assert "wms-ai-agent/app/main.py" in CRITICAL_RELATIVE_PATHS
    assert fresh["checked_files"] == len(CRITICAL_RELATIVE_PATHS)
    assert fresh["matching_files"] + len(fresh["missing_in_package"]) + len(fresh["stale_files"]) == fresh["checked_files"]
    if fresh["ok"]:
        assert fresh["matching_files"] == fresh["checked_files"]
        assert not fresh["missing_in_package"] and not fresh["stale_files"]
    else:
        changed = {x["path"] for x in fresh["stale_files"] + fresh["missing_in_package"]}
        assert "wms-ai-agent/app/main.py" in changed
        assert fresh["next_action"] == "rebuild_release_package_before_deployment_or_sync_files_after_deploy"
    state = load_release_gate()
    assert state["release_allowed"] is False
    assert ("M-2" in state["machine_blocker_ids"]) == (not fresh["ok"])
    assert state["blockers"] == ["G-1", "G-2", "G-3", "G-4", "G-5"]
    assert state["auth_scope"]["auth_mode"] == "single_service_account"


def test_p0_2_idempotency_inventory_and_current_config_explicit():
    """第 2 项：P0-2 仅部分闭环；端点清单、配置默认值与 G-2 阻断关系机器可读。"""
    from app.release_gate import load_release_gate

    exec_cfg = yaml.safe_load((ROOT / "config" / "execution.yaml").read_text(encoding="utf-8"))
    idem = exec_cfg["api"]["idempotency"]
    assert exec_cfg["mode"] == "audit_only"
    assert idem["enabled"] is True
    assert idem["apply_contract_refs"] == ["wmsAiExecution.create"]
    assert exec_cfg["api"]["execution_requires_backend_idempotency"] is False
    assert "execution_requires_backend_idempotency" not in idem  # 禁止错层写入 api.idempotency
    assert exec_cfg["api"]["execution_requires_postcheck"] is True
    # 锁定执行器读取路径与本配置同层，避免开启 true 后门禁不生效
    executor_src = (ROOT / "app" / "audit" / "executor.py").read_text(encoding="utf-8")
    assert 'self.config.raw.get("api") or {}).get("execution_requires_backend_idempotency")' in executor_src

    api_contract = json.loads((ROOT / "config" / "api-contract.json").read_text(encoding="utf-8"))
    scope = api_contract["executionIdempotency"]["scope"]
    assert scope == ["wmsAiExecution.create"]
    unsupported = " ".join(str(x.get("scope", "")) for x in api_contract["executionIdempotency"]["unsupportedScopes"])
    assert "wmsInventory.refreshTotal" in unsupported and "wmsWave.addWave" in unsupported
    write_cfg = yaml.safe_load((ROOT / "config" / "write_tool_contract.yaml").read_text(encoding="utf-8"))
    assert "refreshTotal" in json.dumps(write_cfg, ensure_ascii=False)
    assert "non_idempotent_overwrite" in json.dumps(write_cfg, ensure_ascii=False)
    assert "never_auto_retry" in json.dumps(write_cfg, ensure_ascii=False)

    gate_cfg = json.loads((ROOT / "config" / "release_gate.json").read_text(encoding="utf-8"))
    g2 = next(g for g in gate_cfg["gates"] if g["id"] == "G-2")
    assert g2["status"] == "BLOCKED" and "addWave" in g2["title"]
    assert "G-2" in load_release_gate()["blockers"]

    text = OVERVIEW.read_text(encoding="utf-8")
    for token in ("P0-2 端点幂等清单与当前配置", "execution_requires_backend_idempotency=false",
                  "仅部分闭环", "现场联调证据", "G-2 BLOCKED"):
        assert token in text, token


def test_overview_has_zero_handwritten_python_blocks():
    """第 3 项：总览所有 python 块必须来自实时源码，5.2.2 跨仓消费不再手工摘要。"""
    from scripts.check_algorithm_contract import EXPECTED_OVERVIEW_PYTHON_BLOCKS

    text = OVERVIEW.read_text(encoding="utf-8")
    live = _live_snippets()
    trunc = "\n> （下略，完整实现见源码文件）"
    blocks = re.findall(
        r'(?:\*\*源码\*\*：`wms-ai-agent/([^`]+):\d+-\d+`[^\n]*\n\n)?```python\n(.*?)\n```',
        text, re.S,
    )
    # 第 62 轮：与 CI 精确双向锁定（字面 40 + CI 常量），防止删块绕过逐字校验
    assert len(blocks) == 40
    assert EXPECTED_OVERVIEW_PYTHON_BLOCKS == 40
    for path, body in blocks:
        if body.endswith(trunc):
            body = body[: -len(trunc)]
        assert path, f"发现无源码真源头的手工 python 块：{body[:60]!r}"
        assert body in {info["text"] for info in live.get(path, {}).values()}, f"源码片段漂移：{path}"
    cross = live["app/algorithms/intelligence.py"]["cross_warehouse_shortage_consumption"]["text"]
    assert "shortage_details = _warehouse_shortage_details" in cross
    assert "单仓缺口（全局聚合掩盖）" in cross
    assert "按真实行区间自动抽取" in text


def test_asrs_and_mapf_three_layer_gate_regression_locked():
    """第 4/5 项：AS/RS 未标定默认 fail_closed 与 MAPF 三层门禁锁在可复跑测试中。"""
    r58 = (ROOT / "tests" / "test_round58_review_fixes.py").read_text(encoding="utf-8")
    r37 = (ROOT / "tests" / "test_round37_review_fixes.py").read_text(encoding="utf-8")
    ci = (ROOT / "scripts" / "check_algorithm_contract.py").read_text(encoding="utf-8")
    for token in ("asrs_distance_uncalibrated", 'asrs_uncalibrated_policy": "warn"', "distance_calibrated"):
        assert token in r58, token
    # 正向断言：测试显式传 distance_calibrated=True（校准后的 3D 距离权重验证）；
    # 反向断言仅阻止旧「注释写默认 fail_closed 却同时传 warn」的矛盾组合回潮，并非禁止陈述默认策略本身。
    assert '"distance_calibrated": True' in r37
    assert "calibrated=true" in r37
    assert "多层未标定默认 fail_closed" not in r37
    for token in ("TwinMapfRequest.model_fields", "projection_accepted", "WMS_ALLOW_MULTILEVEL_PROJECTION"):
        assert token in r58, token
    assert "allow_multilevel_projection" in ci and "TwinMapfRequest" in ci


def test_audit_only_executed_explicitly_marked_no_business_write():
    """第 6 项：AuditOnlyExecutor 的 executed 在后端 detail、UI 状态与审批日志明确未写业务库。"""
    from app.audit.executor import AuditOnlyExecutor
    from app.audit.config import load_execution_config

    outcome = AuditOnlyExecutor(load_execution_config()).execute({"id": 1, "suggestion_type": "suggest_waves"})
    assert outcome.status == "executed"
    assert outcome.detail["business_write"] is False
    assert outcome.detail["mode"] == "audit_only"
    assert outcome.detail["audit_only_no_business_write"] is True
    assert "未对业务库写入" in outcome.message

    guard = (WEB / "src" / "utils" / "decisionGuard.ts").read_text(encoding="utf-8")
    vue = (WEB / "src" / "views" / "wms" / "aiCopilot" / "index.vue").read_text(encoding="utf-8")
    smoke = (WEB / "scripts" / "smoke-decision-guard.mjs").read_text(encoding="utf-8")
    assert "AUDIT_ONLY_EXECUTED_LABEL = '已执行（仅审计留痕·未写库）'" in guard
    assert "AUDIT_ONLY_NOTICE" in guard and "未写业务库" in guard
    assert "AUDIT_ONLY_EXECUTED_LABEL" in vue
    assert 'data-testid="audit-only-notice"' in vue
    assert "AUDIT_ONLY_NOTICE" in smoke
    overview = OVERVIEW.read_text(encoding="utf-8")
    assert "已执行（仅审计留痕·未写库）" in overview
    assert "detail.business_write=False" in overview


def test_opc_ua_read_status_unknown_in_overview_and_tests():
    """第 8 项：OPC UA 未声明 source 返回 unknown 在总览源码片段与测试中均可见。"""
    live = _live_snippets()
    read_status = live["app/twin/adapters.py"]["opc_ua_read_status_unknown"]["text"]
    assert "def read_status(" in read_status
    assert 'source = "unknown"' in read_status
    assert 'source = "unconnected"' in read_status
    assert "拒绝默认 real" in read_status
    text = OVERVIEW.read_text(encoding="utf-8")
    assert read_status in text
    assert "未声明 `source/data_source` 返回 `unknown`" in text
    r57 = (ROOT / "tests" / "test_round57_review_fixes.py").read_text(encoding="utf-8")
    assert 'status["source"] == "unknown"' in r57


def test_p0_2_external_risk_sentence_and_doc_bloat_gate():
    """第 62 轮：固定 P0-2 对外风险表述；三份核心文档行数/旧轮次流水密度锁定不回潮。"""
    from scripts.check_algorithm_contract import DOC_LINE_LIMITS, P0_2_EXTERNAL_RISK_SENTENCE, check

    limits = {
        "WMS-AI全能力总览.md": 1750,
        "审查意见逐条核对结论.md": 80,
        "前端技术债清单.md": 80,
    }
    assert DOC_LINE_LIMITS == limits
    for name, limit in limits.items():
        lines = (ROOT / "docs" / name).read_text(encoding="utf-8").splitlines()
        assert len(lines) <= limit, f"{name} 行数 {len(lines)} 超过 {limit}"
        assert not [ln for ln in lines if re.match(r"^#{1,4}\s*第\s*\d+\s*轮", ln)], name

    assert P0_2_EXTERNAL_RISK_SENTENCE == (
        "`api.execution_requires_backend_idempotency=false` 期间，addWave/issue/createTask "
        "多实例重复下发风险由客户知情签字接受，或开启 true 后由后端唯一键兜底。"
    )
    for name in ("WMS-AI全能力总览.md", "审查意见逐条核对结论.md"):
        assert P0_2_EXTERNAL_RISK_SENTENCE in (ROOT / "docs" / name).read_text(encoding="utf-8"), name
    assert check() == []


def test_frontend_gate_baseline_uses_single_process_eslint_api():
    """第 62 轮：大提交（数百 Web 文件）下基线 ESLint 不逐文件 spawn CLI，避免耗时线性放大。"""
    gate = (WEB / "scripts" / "frontend-gate.mjs").read_text(encoding="utf-8")
    assert "async function eslintBaseline(targets)" in gate
    assert "createRequire(path.join(WEB_ROOT, 'package.json'))('eslint')" in gate
    assert "engine.lintText(old, { filePath: path.resolve(WEB_ROOT, rel) })" in gate
    assert "const base = await eslintBaseline(eslintTarget);" in gate
    assert "'--stdin', '--stdin-filename', rel" not in gate
