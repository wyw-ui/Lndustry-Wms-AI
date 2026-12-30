#!/usr/bin/env python3
"""第 50 轮：算法口径契约漂移门禁（CI 必过）。

校验 config/algorithm_contract.yaml 与：
  1. config/algorithm_params.yaml（阈值、权重模式、缺层策略、校准标记）；
  2. 源码常量（PRODUCTION_WAVE_STRATEGIES、AUTO_META_CANDIDATES、release_gate 默认）；
  3. 《WMS-AI全能力总览.md》口径锚点（doc_anchors 逐字存在）。
任一项漂移即 exit 1，杜绝「改了代码/文档但口径契约没同步」。

用法：
  python scripts/check_algorithm_contract.py            # 默认 --check
  python scripts/check_algorithm_contract.py --check
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "config" / "algorithm_contract.yaml"
PARAMS = ROOT / "config" / "algorithm_params.yaml"
RELEASE_GATE = ROOT / "config" / "release_gate.json"
OVERVIEW = ROOT / "docs" / "WMS-AI全能力总览.md"
# 第 62 轮：总览源码块精确数量与三份核心文档防回潮阈值（与测试双向锁定，不得单方放宽）
EXPECTED_OVERVIEW_PYTHON_BLOCKS = 40
DOC_LINE_LIMITS = {
    "WMS-AI全能力总览.md": 1750,
    "审查意见逐条核对结论.md": 80,
    "前端技术债清单.md": 80,
}
P0_2_EXTERNAL_RISK_SENTENCE = (
    "`api.execution_requires_backend_idempotency=false` 期间，addWave/issue/createTask "
    "多实例重复下发风险由客户知情签字接受，或开启 true 后由后端唯一键兜底。"
)
# 非阻断披露告警（例如回放报告由旧版回测脚本生成）：与 errors 分离，避免静默丢失。
_REVIEW_WARNINGS: list[str] = []


def deep_review_warnings() -> list[str]:
    """返回最近一次契约检查产生的非阻断披露告警（机器可读）。"""
    return list(_REVIEW_WARNINGS)


def check() -> list[str]:
    errors: list[str] = []
    c = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    p = yaml.safe_load(PARAMS.read_text(encoding="utf-8"))
    forecast = c.get("forecast") or {}
    wave = c.get("wave") or {}
    fc = c.get("fail_closed") or {}
    sim = c.get("simulation") or {}
    gate = c.get("release_gate") or {}
    stats = c.get("statistical_thresholds") or {}

    # 1) 与 algorithm_params.yaml 对齐
    p_forecast = (p.get("forecast") or {}).get("quality") or {}
    for key in ("mape_degrade_threshold", "wmape_degrade_threshold"):
        if float(forecast.get(key, -1)) != float(p_forecast.get(key, -2)):
            errors.append(f"forecast.{key} 漂移：契约={forecast.get(key)} 参数={p_forecast.get(key)}")
    p_obj = p.get("objective") or {}
    if wave.get("uncovered_weight_mode") != p_obj.get("uncovered_weight_mode"):
        errors.append("wave.uncovered_weight_mode 与 objective.uncovered_weight_mode 不一致")
    p_master = p.get("master_data") or {}
    if float(fc.get("missing_layer_high_severity_pct", -1)) != float(
        p_master.get("missing_layer_high_severity_pct", -2)
    ):
        errors.append("fail_closed.missing_layer_high_severity_pct 与 master_data 不一致")
    # 第 52 轮 §3.5：高危阈值来源与未标定状态必须三方一致
    for key in ("missing_layer_high_severity_pct_source", "missing_layer_high_severity_pct_calibrated"):
        if fc.get(key) != p_master.get(key):
            errors.append(f"fail_closed.{key} 与 master_data 不一致")
    if fc.get("missing_layer_high_severity_pct_source") != "expert_guess" or bool(
        fc.get("missing_layer_high_severity_pct_calibrated")
    ):
        errors.append("fail_closed 缺层号高危阈值未标注 expert_guess / 未标定（§3.5）")
    p_cal = p.get("weight_calibration") or {}
    if bool(wave.get("weight_calibrated")) is not bool(p_cal.get("calibrated")):
        errors.append("wave.weight_calibrated 与 weight_calibration.calibrated 不一致")
    if wave.get("weight_source") != p_cal.get("source"):
        errors.append("wave.weight_source 与 weight_calibration.source 不一致")
    for section in ("slotting", "reslot"):
        sec = (p.get(section) or {})
        if fc.get("asrs_missing_layer_policy") and sec.get("asrs_missing_layer_policy") != fc["asrs_missing_layer_policy"]:
            errors.append(f"{section}.asrs_missing_layer_policy 与 fail_closed 契约不一致")

    # 2) 与源码常量对齐
    sys.path.insert(0, str(ROOT))
    from app.algorithms.wave import (
        DIAGNOSTIC_WAVE_STRATEGIES,
        PRODUCTION_WAVE_STRATEGIES,
        SAVINGS_DEMOTION_MIN_CONSECUTIVE_BATCHES,
        SAVINGS_DEMOTION_STATUS,
        SAVINGS_DEMOTION_THRESHOLD_PCT,
    )
    from app.analytics.objective import AUTO_META_CANDIDATES
    from app.release_gate import release_gate_status

    if tuple(wave.get("production_strategies") or ()) != tuple(PRODUCTION_WAVE_STRATEGIES):
        errors.append("wave.production_strategies 与 PRODUCTION_WAVE_STRATEGIES 不一致")
    if tuple(wave.get("diagnostic_strategies") or ()) != tuple(DIAGNOSTIC_WAVE_STRATEGIES):
        errors.append("wave.diagnostic_strategies 与 DIAGNOSTIC_WAVE_STRATEGIES 不一致")
    demotion = wave.get("savings_demotion") or {}
    if (float(demotion.get("threshold_pct", -1)) != float(SAVINGS_DEMOTION_THRESHOLD_PCT)
            or int(demotion.get("min_consecutive_batches", -1)) != int(SAVINGS_DEMOTION_MIN_CONSECUTIVE_BATCHES)
            or str(demotion.get("status")) != SAVINGS_DEMOTION_STATUS):
        errors.append("wave.savings_demotion 与 wave.py 降级常量不一致（P1-1）")
    if not demotion.get("business_signoff_required") or not demotion.get("scenario_signoff_question"):
        errors.append("wave.savings_demotion 缺少业务场景签字要求（P1-1）")
    if tuple(wave.get("auto_meta_candidates") or ()) != tuple(AUTO_META_CANDIDATES):
        errors.append("wave.auto_meta_candidates 与 AUTO_META_CANDIDATES 不一致")
    exclusion = wave.get("auto_meta_exclusion") or {}
    if str(exclusion.get("strategy")) != "CATEGORY" or "CATEGORY" in AUTO_META_CANDIDATES:
        errors.append("wave.auto_meta_exclusion 与 AUTO_META_CANDIDATES 不一致（CATEGORY 排除须显式披露）")
    # 第 52 轮 §3.4：合成数据排除必须标暂定+低置信度+复核条件，防止被误读为生产定论
    for key, expected in (("exclusion_basis", "synthetic_stress_test"), ("confidence", "low"),
                          ("exclusion_provisional", True)):
        if exclusion.get(key) != expected:
            errors.append(f"wave.auto_meta_exclusion.{key} 必须为 {expected!r}（§3.4）")
    if not exclusion.get("recheck_condition"):
        errors.append("wave.auto_meta_exclusion 缺少 recheck_condition（现场 ≥8 周真实回测复核）")
    if forecast.get("interval_display_policy") != "hide_when_decision_unusable":
        errors.append("forecast.interval_display_policy 漂移（decision_usable=false 必须默认隐藏区间）")
    import inspect
    from app.analytics.objective import compare_wave_strategies
    src = inspect.getsource(compare_wave_strategies)
    for field in ("candidates_evaluated", "excluded_candidates", "exclusion_provisional",
                  "synthetic_stress_test", "recheck_condition"):
        if field not in src:
            errors.append(f"compare_wave_strategies 缺少显式披露字段 {field}")
    from app.tools.algorithm_tools import _missing_layer_quality
    qsrc = inspect.getsource(_missing_layer_quality)
    for field in ("threshold_source", "threshold_calibrated", "阈值未校准"):
        if field not in qsrc:
            errors.append(f"_missing_layer_quality 缺少未校准阈值提示 {field}（§3.5）")
    guard_src = (ROOT.parent / "Web" / "src" / "utils" / "decisionGuard.ts")
    gsrc = guard_src.read_text(encoding="utf-8") if guard_src.is_file() else ""
    if guard_src.is_file():
        if "intervalNotice" not in gsrc or "不作为补货依据" not in gsrc:
            errors.append("Web decisionGuard.ts 未消费 interval_display_policy（缺 intervalNotice 或降级提示）")
        if "weight_calibrated" not in gsrc or "auto_is_best" not in gsrc:
            errors.append("Web decisionGuard.ts 未同时渲染 weight_calibrated=false 与 auto_is_best（§3.1）")
        if "exclusion_provisional=true" not in gsrc or "≥8 周真实回测复核" not in gsrc:
            errors.append("Web decisionGuard.ts 未披露 CATEGORY 暂定排除与现场复核条件（§3.4）")
        for field in ("max_urgent_count", "uncovered_weight_mode", "weight_floor_applied"):
            if field not in gsrc:
                errors.append(f"Web decisionGuard.ts 未显示 P1-2 权重口径字段 {field}")
        if "合成数据只证明框架弹性，不是客户精度承诺" not in gsrc:
            errors.append("Web decisionGuard.ts 未显示 P1-4 合成数据边界提示")
        if "SAVINGS" not in gsrc or "仅诊断" not in gsrc:
            errors.append("Web decisionGuard.ts 未显示 P1-1 SAVINGS 仅诊断提示")
    panel = ROOT.parent / "Web" / "src" / "views" / "wms" / "workbench" / "rack3d" / "SimulationPanel.vue"
    if panel.is_file():
        psrc = panel.read_text(encoding="utf-8")
        if "showExperimentalStrategies" not in psrc or "s !== 'SAVINGS'" not in psrc:
            errors.append("SimulationPanel.vue 未默认隐藏 SAVINGS（P1-1）")
        if "仅诊断" not in psrc or "实验/仅诊断" not in psrc:
            errors.append("SimulationPanel.vue 未将 SAVINGS 标为实验/仅诊断（P1-1）")
    twin = ROOT.parent / "Web" / "src" / "views" / "wms" / "workbench" / "digitalTwin" / "index.vue"
    if twin.is_file():
        tsrc = twin.read_text(encoding="utf-8")
        if "production_wave_strategies" not in tsrc or "实验/仅诊断" not in tsrc:
            errors.append("digitalTwin/index.vue 未默认隐藏 SAVINGS 并标注实验/仅诊断（P1-1）")
    syn_report = ROOT / "docs" / "合成数据压力测试报告.md"
    if syn_report.is_file():
        ssrc = syn_report.read_text(encoding="utf-8")
        for token in ("SAVINGS vs AUTO", "自动降级阈值", "合成数据只证明框架弹性，不是客户精度承诺"):
            if token not in ssrc:
                errors.append(f"合成数据压力测试报告缺少 {token}（P1-1/P1-4）")
    status = release_gate_status(json.loads(RELEASE_GATE.read_text(encoding="utf-8")), RELEASE_GATE)
    if bool(status.get("release_allowed")) is not bool(gate.get("default_release_allowed")):
        errors.append("release_gate.default_release_allowed 与 /release-gate 实际结果不一致")
    if [g.get("id") for g in status.get("gates") or []] != list(gate.get("gates") or []):
        errors.append("release_gate.gates 与 /release-gate 门禁清单不一致")
    if str(fc.get("warehouses_empty")) != "deny" or str(fc.get("postcheck_missing_in_api_mode")) != "deny":
        errors.append("fail_closed 契约被放宽（必须为 deny）")
    if not (sim.get("model_assumptions_required") and sim.get("not_site_commitment")):
        errors.append("simulation 契约被放宽（必须强制 model_assumptions 且禁止现场承诺）")

    # 第 53 轮 §3.4：统计/评测阈值来源标注必须与算法质量评估配置、区间对比脚本三方一致
    aq_path = ROOT / "config" / "agent_quality_eval.yaml"
    ci_path = ROOT / "scripts" / "compare_interval_modes.py"
    aq = yaml.safe_load(aq_path.read_text(encoding="utf-8")) or {}
    prov = aq.get("threshold_provenance") or {}
    aq_settings = aq.get("settings") or {}
    if int((aq_settings or {}).get("min_samples_per_metric", -1)) != int(stats.get("min_samples_per_metric", -2)):
        errors.append("agent_quality_eval.settings.min_samples_per_metric 与 statistical_thresholds 不一致（§3.4）")
    min_prov = prov.get("min_samples_per_metric") or {}
    if (int(min_prov.get("value", -1)) != int(stats.get("min_samples_per_metric", -2))
            or min_prov.get("source") != stats.get("source")
            or bool(min_prov.get("calibrated")) is not bool(stats.get("calibrated"))):
        errors.append("agent_quality_eval.threshold_provenance.min_samples_per_metric 与 statistical_thresholds 不一致（§3.4）")
    live_prov = prov.get("live_llm_thresholds") or {}
    if (live_prov.get("source") != stats.get("live_llm_threshold_source")
            or bool(live_prov.get("calibrated")) is not bool(stats.get("live_llm_thresholds_calibrated"))):
        errors.append("agent_quality_eval.threshold_provenance.live_llm_thresholds 来源标注与契约不一致（§3.4）")
    ci_src = ci_path.read_text(encoding="utf-8")
    for field in ("statistical_thresholds", "min_holdout_samples_source", "min_holdout_samples_calibrated"):
        if field not in ci_src:
            errors.append(f"compare_interval_modes.py 缺少阈值真源/来源标注 {field}（§3.4）")

    # 3) 与文档口径锚点对齐
    overview = OVERVIEW.read_text(encoding="utf-8") if OVERVIEW.is_file() else ""
    for anchor in c.get("doc_anchors") or []:
        if anchor not in overview:
            errors.append(f"总览口径漂移，缺少锚点：{anchor}")

    # ---- 第 57 轮 P1-A~P1-J 机器可查门禁 ----
    # P1-A：forecast_labor 公式与标签以源码为唯一真源
    intel_src = (ROOT / "app" / "algorithms" / "intelligence.py").read_text(encoding="utf-8")
    if "max(1, round(labor_hours / shift_hours" in intel_src:
        errors.append("P1-A：forecast_labor 源码仍含 max(1, ...) 旧公式")
    if '"suggested_headcount": round(labor_hours / shift_hours, 1)' not in intel_src:
        errors.append("P1-A：forecast_labor 源码公式漂移")
    for label_path in (
        ROOT / "app" / "agent" / "render.py",
        ROOT / "config" / "field_labels.yaml",
        ROOT.parent / "Web" / "src" / "views" / "wms" / "aiCopilot" / "fieldLabels.ts",
    ):
        if label_path.is_file() and "日均人力当量FTE（非排班人数）" not in label_path.read_text(encoding="utf-8"):
            errors.append(f"P1-A：{label_path.name} 未使用 FTE 标签")
    backtest_report = ROOT / "docs" / "当前评测与证据基线.md"
    breport = backtest_report.read_text(encoding="utf-8") if backtest_report.is_file() else ""
    if "max(1, round(日均人时/班次小时, 1))`" in breport:
        errors.append("P1-A：回测报告仍写 max(1, ...) 旧公式")
    if "max(1, ...)" not in breport or "不是排班人数" not in breport:
        errors.append("P1-A：回测报告未明确无 max(1) 与 FTE 非排班人数口径")

    # P1-B：当前 WMAPE/MAPE 18.7%/21.5% 全仓同步，旧值仅保留回测报告撤回审计记录
    if float(forecast.get("local_sample_wmape_pct", -1)) != 18.7 or float(
        forecast.get("local_sample_mape_pct", -1)) != 21.5:
        errors.append("P1-B：契约本地样例 WMAPE/MAPE 未同步 18.7%/21.5%")
    if forecast.get("global_decision_usable") is not False:
        errors.append("P1-C：契约 forecast.global_decision_usable 必须为 false")
    for token in ("WMAPE 分子/分母可复算审计", "历史数字撤回审计记录", "302.41 / 1620.00 = 18.7%",
                  "AI-MOTOR-01, AI-BATTERY-01, AI-GEAR-01", "含预测=0 行：否"):
        if token not in breport:
            errors.append(f"P1-B：回测报告缺少可审计溯源 {token}")
    withdrawn = ("79.1%", "90.9%", "89.0%")
    audit_lines = [ln for ln in breport.splitlines() if "历史数字撤回审计记录" in ln]
    if not audit_lines:
        errors.append("P1-B：回测报告缺少撤回审计记录行")
    for ln in breport.splitlines():
        if any(t in ln for t in withdrawn) and "历史数字撤回审计记录" not in ln:
            errors.append(f"P1-B：回测报告非审计行出现已撤回旧值：{ln[:90]}")
    active_docs = [
        OVERVIEW,
        ROOT / "docs" / "接口总览.md",
        ROOT / "docs" / "审查意见逐条核对结论.md",
        ROOT / "docs" / "前端技术债清单.md",
        ROOT / "docs" / "现场验收checklist.md",
        ROOT / "config" / "algorithm_contract.yaml",
        ROOT / "scripts" / "docgen" / "build_doc.py",
        ROOT / "app" / "algorithms" / "forecast_quality.py",
        ROOT / "tests" / "test_round55_review_fixes.py",
        ROOT.parent / "Web" / "src" / "utils" / "decisionGuard.ts",
        ROOT.parent / "Web" / "scripts" / "smoke-decision-guard.mjs",
    ]
    for path in active_docs:
        if not path.is_file():
            continue
        for t in withdrawn:
            if t in path.read_text(encoding="utf-8"):
                errors.append(f"P1-B：活动文档 {path.name} 仍含已撤回旧值 {t}")
    if "18.7%" not in overview or "21.5%" not in overview:
        errors.append("P1-B：总览未同步 18.7%/21.5% 当前口径")

    # P1-C：pinball 1.572 > 1 硬口径
    if float(forecast.get("interval_pinball_ratio_to_point", 0)) <= 1:
        errors.append("P1-C：契约 pinball 比值必须 >1 并标劣于零宽参照")
    if "劣于零宽参照" not in breport or "劣于零宽参照" not in gsrc:
        errors.append("P1-C：报告/UI 未明确当前区间按 pinball 口径劣于零宽参照")
    if "覆盖率 100% 不是优点" not in breport or "全局决策可用性" not in breport:
        errors.append("P1-C：报告未写覆盖率非优点与全局 decision_usable=false")

    # P1-G：suggest_reslot deprecated 机器可读 + 前端不渲染旧字段
    models_src = (ROOT / "app" / "domain" / "models.py").read_text(encoding="utf-8")
    fl_src = (ROOT.parent / "Web" / "src" / "views" / "wms" / "aiCopilot" / "fieldLabels.ts").read_text(encoding="utf-8")
    if "deprecated_fields" not in models_src or "interpretation_warning" not in models_src:
        errors.append("P1-G：DataQuality 缺少 deprecated_fields / interpretation_warning")
    if "'recommendation_confidence'" not in fl_src or "inDataQuality" not in (
        ROOT.parent / "Web" / "src" / "views" / "wms" / "aiCopilot" / "index.vue").read_text(encoding="utf-8"):
        errors.append("P1-G：前端未排除旧字段渲染")
    if "reslotNotice" not in gsrc or "不是推荐正确率" not in gsrc:
        errors.append("P1-G：决策护栏未显示 reslot 强提示")

    # P1-H：实验/诊断标注与多种子分布
    for token in ("P1-H 多种子分布", "P1-H JOBASRP 实验/诊断标注", "S_SHAPE 与 RETURN"):
        if token not in breport:
            errors.append(f"P1-H：回测报告缺少 {token}")
    bt_cfg = yaml.safe_load((ROOT / "config" / "algorithm_backtest.yaml").read_text(encoding="utf-8")) or {}
    if len((bt_cfg.get("simulation") or {}).get("seeds") or []) < 10:
        errors.append("P1-H：仿真种子数不足 10，不能 3 个点当稳定结论")

    # P1-I：MAPF 多层投影默认 false + 人工审批/环境开关
    if sim.get("allow_multilevel_projection_default") is not False or not sim.get(
        "multilevel_projection_requires_manual_approval"):
        errors.append("P1-I：契约未锁定多层投影默认 false 与人工审批")
    mapf_src = (ROOT / "app" / "simulation" / "mapf.py").read_text(encoding="utf-8")
    st_src = (ROOT / "app" / "tools" / "simulation_tools.py").read_text(encoding="utf-8")
    if "allow_multilevel_projection: bool = False" not in mapf_src or "projection_accepted" not in mapf_src:
        errors.append("P1-I：MAPF 源码默认开关或 projection_accepted 漂移")
    if "WMS_ALLOW_MULTILEVEL_PROJECTION" not in st_src or "禁止 LLM/工具自动传 true" not in st_src:
        errors.append("P1-I：工具层缺少人工审批环境门禁或禁令")

    # P1-J：夜班跨日归属默认 unknown + 设备 source 未声明不默认 real
    bd = c.get("business_day") or {}
    p_bd = p.get("business_day") or {}
    if bd.get("cutoff_hour") is not None or p_bd.get("cutoff_hour") is not None or bd.get(
        "night_shift_policy") != "unknown" or p_bd.get("night_shift_policy") != "unknown":
        errors.append("P1-J：业务日切默认安全口径漂移（必须 unknown_no_auto_assign）")
    if not (ROOT / "app" / "algorithms" / "business_day.py").is_file():
        errors.append("P1-J：缺少 business_day_of 默认安全纯函数")
    twin_src = (ROOT / "app" / "twin" / "adapters.py").read_text(encoding="utf-8")
    if 'source = "unknown"' not in twin_src or 'source = "unconnected"' not in twin_src:
        errors.append("P1-J：OPC UA 未声明 source 默认安全漂移")

    # P1-E：release-gate 机器阻断（仅多账号权限范围，已移除部署包新鲜度门禁）
    gate_cfg = json.loads(RELEASE_GATE.read_text(encoding="utf-8"))
    m1_cfg = next(
        (m for m in (gate_cfg.get("machine_release_blockers") or []) if m.get("id") == "M-1"),
        {},
    )
    machine_ids = [m.get("id") for m in gate_cfg.get("machine_release_blockers") or []]
    if "M-1" not in machine_ids or "M-2" in machine_ids:
        errors.append("P1-E：release_gate.json 应仅保留 M-1 行级隔离阻断，不得残留 M-2 打包门禁")
    if "machine_blockers" not in status:
        errors.append("P1-E：/release-gate 响应未带出 machine_blockers")

    # ---- 第 58 轮 P0-A~P0-J 机器可查门禁 ----
    # P0-A：单账号口径与 M-1 范围阻断消除自相矛盾
    auth_cfg = yaml.safe_load((ROOT / "config" / "auth_scope.yaml").read_text(encoding="utf-8")) or {}
    rg_src = (ROOT / "app" / "release_gate.py").read_text(encoding="utf-8")
    builder_src = (ROOT / "scripts" / "docgen" / "build_doc.py").read_text(encoding="utf-8")
    if auth_cfg.get("auth_mode") != "single_service_account":
        errors.append("P0-A：auth_scope.yaml 未声明本期单账号口径")
    if m1_cfg.get("applies_when") != "auth_mode=multi_account":
        errors.append("P0-A：M-1 未声明多账号适用条件")
    if "NOT_APPLICABLE_SINGLE_ACCOUNT" not in rg_src or '"auth_scope"' not in rg_src:
        errors.append("P0-A：release_gate.py 未实现单账号不适用判定或 auth_scope 响应")
    if "NOT_APPLICABLE_SINGLE_ACCOUNT" not in builder_src or "多账号模式属范围外" not in builder_src:
        errors.append("P0-A：总览硬原则 2 与 M-1 范围口径仍冲突")
    sys.path.insert(0, str(ROOT))
    from app.release_gate import release_gate_status
    gate_data = json.loads(RELEASE_GATE.read_text(encoding="utf-8"))
    single_state = release_gate_status(gate_data)
    if (single_state["auth_scope"]["auth_mode"] != "single_service_account"
            or "M-1" in single_state["machine_blocker_ids"]
            or "M-2" in single_state["machine_blocker_ids"]
            or single_state["release_allowed"] is not False):
        errors.append("P0-A：单账号 M-1 未解除、残留 M-2 打包门禁或 release_allowed 非 false")
    os.environ["WMS_AUTH_MODE"] = "multi_account"
    try:
        multi_state = release_gate_status(gate_data)
    finally:
        os.environ.pop("WMS_AUTH_MODE", None)
    if "M-1" not in multi_state["machine_blocker_ids"] or multi_state["release_allowed"] is not False:
        errors.append("P0-A：切换多账号后 M-1 未恒 BLOCKED")
    guard_src = (ROOT.parent / "Web" / "src" / "utils" / "decisionGuard.ts").read_text(encoding="utf-8")
    if "approval_identity_trust=unverified_claimed_only" not in guard_src:
        errors.append("P0-A：前端 UI 未明示操作人身份自述不可验证")

    # P0-B：_physical_diagnostics docstring 与 blocking 真阻断一致
    wave_src = (ROOT / "app" / "algorithms" / "wave.py").read_text(encoding="utf-8")
    phys_doc = wave_src.split("def _physical_diagnostics(")[1].split('"""')[1]
    if "blocking=True" not in phys_doc or "不可审批执行" not in phys_doc:
        errors.append("P0-B：_physical_diagnostics docstring 仍与 blocking 真阻断漂移")

    # P0-C：多层立库未标定默认 fail_closed；warn 强制不可审批
    params_yaml = (ROOT / "config" / "algorithm_params.yaml").read_text(encoding="utf-8")
    if params_yaml.count("asrs_uncalibrated_policy: fail_closed") < 2:
        errors.append("P0-C：slotting/reslot 未标定默认策略不是 fail_closed")
    params_src = (ROOT / "app" / "algorithms" / "params.py").read_text(encoding="utf-8")
    if 'cfg.get("asrs_uncalibrated_policy", "fail_closed")' not in params_src or (
        '"suggestion_center_whitelisted": not blocking' not in params_src
    ):
        errors.append("P0-C：asrs_distance_guard 未锁死 fail_closed 默认与建议中心白名单")

    # P0-D：CALIBRATION_LIMITS 唯一真源与总览/核查结论/测试三方一致
    from app.simulation.engine import CALIBRATION_LIMITS
    limits_text = ", ".join(f"{k}={v:g}" for k, v in CALIBRATION_LIMITS.items())
    for path in (
        ROOT / "scripts" / "docgen" / "build_doc.py",
        ROOT / "docs" / "审查意见逐条核对结论.md",
    ):
        txt = path.read_text(encoding="utf-8") if path.is_file() else ""
        for k, v in CALIBRATION_LIMITS.items():
            if f"{k}={v:g}" not in txt and f"{v:g}" not in txt:
                errors.append(f"P0-D：{path.name} 未同步 CALIBRATION_LIMITS {limits_text}")
        for stale in ("≤100m", "600m/min", "≤120分", "≤120min"):
            if stale in txt:
                errors.append(f"P0-D：{path.name} 仍含旧标定上限 {stale}")

    # P0-E：站台排队建模边界与签名一致
    if "dock_capacity>0" not in builder_src or "simpy.Resource" not in builder_src:
        errors.append("P0-E：总览未披露 dock_capacity>0 有限容量排队建模")
    if "站台/出入库口按零排队、无穷容量接入点建模，仅堆垛机资源排队产生拥堵" in builder_src:
        errors.append("P0-E：总览仍写站台零排队绝对化边界")
    engine_src = (ROOT / "app" / "simulation" / "engine.py").read_text(encoding="utf-8")
    if 'dock_queue_model = "finite" if dock_capacity > 0 else "infinite"' not in engine_src:
        errors.append("P0-E：dock_capacity 与 dock_queue_model 交互未锁定（capacity 唯一决定建模）")

    # P0-F：总览自动抽取的源码主片段包含单仓缺口消费（非仅文字声明）
    if "_warehouse_shortage_details" not in overview or "warehouse_shortages" not in overview:
        errors.append("P0-F：总览多仓补货主片段未展示单仓缺口消费")

    # P0-G：区间来源字段完整可审计（含 effective_interval_mode 与全局 decision_usable=false）
    for token in ("interval_mode", "effective_interval_mode", "interval_source",
                  "interval_degraded", "sample_count", "global_decision_usable=false",
                  "区间来源（P0-G）"):
        if token not in breport:
            errors.append(f"P0-G：回测报告缺少区间来源字段 {token}")
    bt_json = ROOT / "docs" / "ai-fulltest" / "algorithm-backtest-2026-12-19.json"
    if bt_json.is_file():
        report_json = json.loads(bt_json.read_text(encoding="utf-8"))
        fd = report_json.get("sections", {}).get("forecast_demand", {})
        for token in ("interval_mode", "effective_interval_mode", "interval_source",
                      "interval_degraded", "train_sample_count", "global_decision_usable"):
            if token not in fd:
                errors.append(f"P0-G：回测 JSON forecast_demand 缺少 {token}")
        origin = report_json.get("interval_origin") or {}
        for token in ("interval_mode", "effective_interval_mode", "interval_source",
                      "interval_degraded", "sample_count"):
            if token not in origin:
                errors.append(f"P0-G：回测 JSON interval_origin 缺少 {token}")
        if report_json.get("global_decision_usable") is not False:
            errors.append("P0-G：回测 JSON 全局 decision_usable 必须为 false")

    # P0-H：CI grep 回测报告旧公式防漂移
    if "suggested_headcount = max(1, round" in breport:
        errors.append("P0-H：回测报告仍含 forecast_labor 旧 max(1) 公式")

    # P0-I：LLM 工具 schema、HTTP /twin/mapf、工具 handler 三层默认 false
    from app.tools.registry import ToolRegistry
    from app.tools.simulation_tools import register_simulation_tools
    mapf_props = (register_simulation_tools(ToolRegistry(), None).get("plan_mapf")
                  .parameters.get("properties") or {})
    if "allow_multilevel_projection" in mapf_props:
        errors.append("P0-I：plan_mapf LLM 工具 schema 仍暴露 allow_multilevel_projection")
    main_src = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    twin_request = main_src.split("class TwinMapfRequest(BaseModel):")[1].split("\n\n\n")[0]
    twin_handler = main_src.split("@app.post(\"/twin/mapf\")")[1].split("@app.post(")[0]
    if "allow_multilevel_projection" in twin_request or "allow_multilevel_projection" in twin_handler:
        errors.append("P0-I：HTTP /twin/mapf 端点或请求模型仍暴露 allow_multilevel_projection")
    if "allow_multilevel_projection: bool = False" not in st_src:
        errors.append("P0-I：工具 handler 默认开关不是 false")
    if "asrsBlockingNotice" not in guard_src:
        errors.append("P0-C：前端未对 ASRS blocking 做红色阻断展示")

    # P0-J：SAVINGS 合成降级非永久 + 人工复核/恢复入口
    review_cfg = yaml.safe_load((ROOT / "config" / "savings_demotion_review.yaml").read_text(encoding="utf-8")) or {}
    if review_cfg.get("synthetic_only_permanent") is not False or not (
        ROOT / "scripts" / "review_savings_demotion.py"
    ).is_file():
        errors.append("P0-J：SAVINGS 合成降级未锁定非永久或缺少人工复核/恢复入口")
    if "合成降级非永久结论" not in gsrc:
        errors.append("P0-J：前端决策护栏未披露合成降级非永久结论与恢复机制")
    review_src = (ROOT / "scripts" / "review_savings_demotion.py").read_text(encoding="utf-8")
    for token in ("business_signoff_ref", "real_backtest_report", "audit_log", "reviewed_at"):
        if token not in review_src:
            errors.append(f"P0-J：恢复入口缺少受控审计字段 {token}")
    for tool_src in (ROOT / "app" / "tools").glob("*.py"):
        if "review_savings_demotion" in tool_src.read_text(encoding="utf-8"):
            errors.append("P0-J：恢复入口不得注册为 LLM/工具自动调用")

    # 第 60 轮：总览源码片段必须与当前源码 AST 实时抽取逐字一致，杜绝缓存漂移
    import importlib.util as _ilu
    _ex_spec = _ilu.spec_from_file_location('_ci_extract_code', ROOT / 'scripts' / 'docgen' / 'extract_code.py')
    _ex = _ilu.module_from_spec(_ex_spec)
    _ex_spec.loader.exec_module(_ex)
    _snips = json.loads((ROOT / 'scripts' / 'docgen' / 'code_snippets.json').read_text(encoding='utf-8'))
    _prev_cwd = Path.cwd()
    os.chdir(ROOT)
    try:
        _live_texts = {
            _path: {_info['text'] for _info in _ex.extract_all(_path, set(_entries.keys())).values()}
            for _path, _entries in _snips.items()
        }
    finally:
        os.chdir(_prev_cwd)
    import re
    _blocks = re.findall(
        r'\*\*源码\*\*：`wms-ai-agent/([^`]+):\d+-\d+`[^\n]*\n\n```python\n(.*?)\n```',
        overview, re.S,
    )
    if not _blocks:
        errors.append("第60轮：总览未解析到任何源码片段")
    _trunc_mark = "\n> （下略，完整实现见源码文件）"
    for _path, _text in _blocks:
        if _text.endswith(_trunc_mark):
            _text = _text[:-len(_trunc_mark)]
        if _text not in _live_texts.get(_path, set()):
            errors.append(f"第60轮：总览源码片段 {_path} 与当前源码不一致（缓存漂移）")
    # 第 60 轮文案口径锁
    for token in (
        "默认均为 `asrs_uncalibrated_policy=fail_closed`",
        "`dock_capacity` 唯一决定是否建模",
        "HTTP `/twin/mapf` 请求模型均不暴露该参数",
        "不是参数化统计置信区间",
    ):
        if token not in overview:
            errors.append(f"第60轮：总览缺少口径锚点 {token}")
    if "残差 τ 分位数**统计区间**" in overview or "超过配置上限时给出 warning（供人工确认/拆分）" in overview:
        errors.append("第60轮：总览仍含旧统计区间/超限仅告警口径")
    # 第 61 轮：总览所有 python 块必须来自实时源码（杜绝手工摘要块）
    _all_py = re.findall(
        r'(?:\*\*源码\*\*：`wms-ai-agent/([^`]+):\d+-\d+`[^\n]*\n\n)?```python\n(.*?)\n```',
        overview, re.S,
    )
    if len(_all_py) != EXPECTED_OVERVIEW_PYTHON_BLOCKS:
        errors.append(
            f"第62轮：总览 python 块数 {len(_all_py)} 与锁定值 "
            f"{EXPECTED_OVERVIEW_PYTHON_BLOCKS} 不一致（禁止删块绕过逐字校验）"
        )
    for _path, _text in _all_py:
        if _text.endswith(_trunc_mark):
            _text = _text[:-len(_trunc_mark)]
        if not _path:
            errors.append(f"第61轮：总览存在无源码真源头的手工 python 块：{_text[:60]!r}")
        elif _text not in _live_texts.get(_path, set()):
            errors.append(f"第61轮：总览 python 块与实时源码不一致：{_path}")
    # 第 61 轮口径锚点
    for token in (
        "execution_requires_backend_idempotency=false",
        "已执行（仅审计留痕·未写库）",
        "未声明 `source/data_source` 返回 `unknown`",
        "按真实行区间自动抽取",
    ):
        if token not in overview:
            errors.append(f"第61轮：总览缺少口径锚点 {token}")

    # 第 62 轮：P0-2 对外风险固定表述（防止只看 idempotency.enabled=true 误判全端点幂等）
    review = (ROOT / "docs" / "审查意见逐条核对结论.md").read_text(encoding="utf-8")
    for doc_name, text in (("WMS-AI全能力总览.md", overview), ("审查意见逐条核对结论.md", review)):
        if P0_2_EXTERNAL_RISK_SENTENCE not in text:
            errors.append(f"第62轮：{doc_name} 缺少 P0-2 对外风险固定表述")

    # 第 62 轮：三份核心文档防回潮阈值（行数上限 + 旧轮次流水标题密度=0）
    for doc_name, limit in DOC_LINE_LIMITS.items():
        doc_path = ROOT / "docs" / doc_name
        lines = doc_path.read_text(encoding="utf-8").splitlines() if doc_path.is_file() else []
        if len(lines) > limit:
            errors.append(f"第62轮：{doc_name} 行数 {len(lines)} 超过上限 {limit}（禁止旧流水回潮）")
        round_headings = [ln for ln in lines if re.match(r"^#{1,4}\s*第\s*\d+\s*轮", ln)]
        if round_headings:
            errors.append(
                f"第62轮：{doc_name} 出现 {len(round_headings)} 条旧轮次流水标题（禁止回潮）"
            )

    # 第 64 轮：世界模型契约与源码常量双向锁定（分层边界、fail-closed 差异策略、反馈闭环现状）
    wm = yaml.safe_load((ROOT / "config" / "world_model_contract.yaml").read_text(encoding="utf-8"))
    if wm.get("contract_version") != "1.0.0":
        errors.append(
            "第64轮：world_model_contract.yaml::contract_version 须为 1.0.0"
            "（版本演进须显式 bump 并同步源码与总览 6.10）"
        )
    from app.twin.world_model import (  # noqa: E402
        ACCEPTED_REAL_SOURCES, DIVERGENCE_TYPES, LAYER_BOUNDARY, NON_REAL_SOURCES,
        world_model_status,
    )

    for key, val in LAYER_BOUNDARY.items():
        if (wm.get("layer_boundary") or {}).get(key) != val:
            errors.append(f"第64轮：world_model_contract.yaml::layer_boundary.{key} 与源码不一致")
    wm_div = wm.get("physical_digital_divergence") or {}
    expected_div = {
        "blocking": True,
        "suggestion_center_whitelisted": False,
        "auto_approve_allowed": False,
        "fail_closed": True,
        "write_to_wms_business_tables": False,
        "divergence_types": list(DIVERGENCE_TYPES),
        "accepted_real_sources": list(ACCEPTED_REAL_SOURCES),
        "non_real_sources": list(NON_REAL_SOURCES),
        "source_truth": world_model_status()["divergence_policy"]["source_truth"],
    }
    for key, val in expected_div.items():
        if wm_div.get(key) != val:
            errors.append(f"第64轮：world_model_contract.yaml::physical_digital_divergence.{key} 与源码不一致")
    overlap = set(ACCEPTED_REAL_SOURCES) & set(NON_REAL_SOURCES)
    if overlap:
        errors.append(f"第64轮：真实来源与非真实来源集合存在交集：{sorted(overlap)}")
    import ast  # noqa: E402
    _adapter_tree = ast.parse((ROOT / "app" / "twin" / "adapters.py").read_text(encoding="utf-8"))
    _adapter_real_sources: set[str] = set()
    for node in ast.walk(_adapter_tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "is_real" for t in node.targets
        ):
            cmp_node = node.value
            if (
                isinstance(cmp_node, ast.Compare)
                and cmp_node.ops
                and cmp_node.comparators
                and isinstance(cmp_node.comparators[0], ast.Set)
            ):
                try:
                    _adapter_real_sources = {
                        ast.literal_eval(elt) for elt in cmp_node.comparators[0].elts
                    }
                except (ValueError, SyntaxError, TypeError):
                    errors.append("第64轮：OpcUaSignalAdapter.read_status 的 is_real 集合含非字面量元素")
    if _adapter_real_sources != set(ACCEPTED_REAL_SOURCES):
        errors.append(
            "第64轮：app/twin/adapters.py::OpcUaSignalAdapter.read_status 的 is_real 集合"
            f"({sorted(_adapter_real_sources)}) 与 ACCEPTED_REAL_SOURCES"
            f"({sorted(ACCEPTED_REAL_SOURCES)}) 不一致"
        )
    wm_pred = wm.get("prediction_feedback_loop") or {}
    src_pred = world_model_status()["prediction_feedback_loop"]
    for key in (
        "simulation_engine", "calibration_limits_truth", "dock_capacity_truth",
        "simulation_purpose_truth", "history_truth",
        "real_execution_feedback", "auto_pipeline_built", "write_back_to_wms",
        "real_data_requirement",
    ):
        if wm_pred.get(key) != src_pred.get(key):
            errors.append(f"第64轮：world_model_contract.yaml::prediction_feedback_loop.{key} 与源码状态不一致")
    if wm_pred.get("calibrated") is not False or src_pred.get("calibrated") is not False:
        errors.append("第64轮：预测反馈闭环禁止声明 calibrated=true（未现场标定）")
    for token in wm.get("doc_anchors") or []:
        if token not in overview and token not in review:
            errors.append(f"第64轮：world_model_contract.yaml 口径锚点未落入核心文档：{token}")
    _REVIEW_WARNINGS.clear()
    errors.extend(_deep_review_checks(c, p, _REVIEW_WARNINGS))
    return errors


def _params_sha256(data: dict[str, Any]) -> str:
    import hashlib
    payload = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


# 回放报告代码归因哈希的显式覆盖范围（严格阻断）：算法核心 + 策略比较口径 +
# 生产工具包装层（参数注入/后处理），不包含回测脚本，避免脚本排版改动误判算法漂移。
ALGORITHM_CODE_HASH_SCOPE: tuple[str, ...] = (
    "app/algorithms/*.py",
    "app/analytics/objective.py",
    "app/tools/algorithm_tools.py",
)
# 回放脚本单独绑定：必填且报告须声明其生成时的脚本哈希；漂移时显式披露而非静默失效。
BACKTEST_SCRIPT_HASH_SCOPE: tuple[str, ...] = ("scripts/algorithm_backtest.py",)


def _scope_sha256(scope: tuple[str, ...]) -> str:
    """按显式文件集合计算规范化 SHA-256，用于回放报告代码归因。"""
    import hashlib
    files: list[Path] = []
    for pattern in scope:
        matched = sorted(ROOT.glob(pattern))
        if not matched:
            raise RuntimeError(f"代码归因哈希范围缺少文件：{pattern}")
        files.extend(matched)
    digest = hashlib.sha256()
    for path in sorted(set(files)):
        digest.update(path.relative_to(ROOT).as_posix().encode("utf-8"))
        digest.update(b"\x00")
        digest.update(path.read_bytes())
        digest.update(b"\x00")
    return digest.hexdigest()


def _algorithm_code_hash() -> str:
    """当前运行算法核心及包装层的规范化 SHA-256，用于回放报告代码归因（严格比对）。"""
    return _scope_sha256(ALGORITHM_CODE_HASH_SCOPE)


def _backtest_script_hash() -> str:
    """当前回放脚本全文规范化 SHA-256（格式/文案级漂移仅披露）。"""
    return _scope_sha256(BACKTEST_SCRIPT_HASH_SCOPE)


def _backtest_computation_ast_hash() -> str:
    """回测脚本计算逻辑 AST 归一化 SHA-256：剔除 Markdown 文案/docstring/排版。

    仅覆盖真实计算逻辑（指标公式、阈值、数据切分、报告字段结构）；
    Markdown 表格列宽、日志文案、注释等呈现层改动不改变该哈希，避免无害改动强制重跑现场回测。
    计算逻辑级漂移必须阻断 decision_usable=true。
    """
    import ast
    import hashlib

    path = ROOT / "scripts" / "algorithm_backtest.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    class _StripPresentation(ast.NodeTransformer):
        @staticmethod
        def _strip_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                return body[1:]
            return body

        def visit_Module(self, node: ast.Module) -> ast.Module:
            self.generic_visit(node)
            node.body = self._strip_docstring(node.body)
            return node

        def _visit_block(self, node: ast.AST) -> ast.AST:
            self.generic_visit(node)
            if hasattr(node, "body") and isinstance(node.body, list):
                node.body = self._strip_docstring(node.body)
            return node

        visit_FunctionDef = _visit_block
        visit_AsyncFunctionDef = _visit_block
        visit_ClassDef = _visit_block

        def visit_Expr(self, node: ast.Expr) -> ast.Expr:
            # 不整行剔除 lines.append(...)：仅归一化其中的字符串字面量/格式化模板，
            # 必须保留内嵌的计算调用（如 lines.append(f"WMAPE: {compute_wmape(rows):.2f}")），
            # 防止计算逻辑写在呈现语句内时被误判为无害格式漂移。
            call = node.value
            if (isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Attribute)
                    and call.func.attr == "append"
                    and isinstance(call.func.value, ast.Name)
                    and call.func.value.id == "lines"):
                _NormalizePresentationStrings().visit(call)
            return node

    class _NormalizePresentationStrings(ast.NodeTransformer):
        """把呈现层字符串字面量归一化为占位符，但保留所有 Call/数值/结构节点。"""

        def visit_Constant(self, node: ast.Constant) -> ast.Constant:
            if isinstance(node.value, str):
                node.value = ""
            return node

    cleaned = _StripPresentation().visit(tree)
    ast.fix_missing_locations(cleaned)
    return hashlib.sha256(ast.dump(cleaned, include_attributes=False).encode("utf-8")).hexdigest()


def validate_replay_report_schema(
    report: Any,
    schema: dict[str, Any],
    min_samples: int,
    *,
    expected_params_hash: str | None = None,
    expected_code_hash: str | None = None,
    expected_backtest_script_hash: str | None = None,
    expected_metrics_hash: str | None = None,
    warnings: list[str] | None = None,
) -> list[str]:
    """翻转 decision_usable 前的回放报告统计功效与代码归因门禁。"""
    errors: list[str] = []
    if not isinstance(report, dict):
        return ["回放报告不是合法 JSON 对象"]
    required = schema.get("required_fields") or []
    for field in required:
        if report.get(field) is None:
            errors.append(f"回放报告缺少必要统计字段：{field}")
    if "algorithm_params_hash" in required and expected_params_hash:
        if str(report.get("algorithm_params_hash") or "").strip().lower() != expected_params_hash.strip().lower():
            errors.append("回放报告 algorithm_params_hash 与当前算法参数契约不一致（旧参数报告不得归因当前代码）")
    if "algorithm_code_hash" in required and expected_code_hash:
        if str(report.get("algorithm_code_hash") or "").strip().lower() != expected_code_hash.strip().lower():
            errors.append("回放报告 algorithm_code_hash 与当前算法源码不一致（旧代码报告不得归因当前代码）")
    if "backtest_script_hash" in required and expected_backtest_script_hash:
        reported_script_hash = str(report.get("backtest_script_hash") or "").strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", reported_script_hash):
            errors.append("回放报告缺少合法 backtest_script_hash（无法追溯生成脚本版本）")
        elif reported_script_hash != expected_backtest_script_hash.strip().lower():
            warning = (
                "BACKTEST_SCRIPT_DRIFT: 报告由旧版回测脚本生成（仅格式/文案级漂移，"
                "计算逻辑哈希一致）；如涉及统计口径人工确认无变更方可沿用，否则须重新回放"
            )
            (warnings if warnings is not None else _REVIEW_WARNINGS).append(warning)
    if "backtest_metrics_hash" in required and expected_metrics_hash:
        reported_metrics_hash = str(report.get("backtest_metrics_hash") or "").strip().lower()
        if not re.fullmatch(r"[0-9a-f]{64}", reported_metrics_hash):
            errors.append("回放报告缺少合法 backtest_metrics_hash（无法追溯回测计算逻辑）")
        elif reported_metrics_hash != expected_metrics_hash.strip().lower():
            errors.append(
                "BACKTEST_METRICS_DRIFT: 回放脚本计算逻辑已变更（非格式/文案漂移），"
                "旧报告的统计口径不可归因当前代码，必须重新回放"
            )
    for field in schema.get("must_be_true") or []:
        if report.get(field) is not True:
            errors.append(f"回放报告 {field} 必须为 true")
    for field in schema.get("non_empty_fields") or []:
        value = report.get(field)
        if isinstance(value, (list, dict, str)) and not value:
            errors.append(f"回放报告 {field} 不得为空")
    for field, key in (("skus_covered", "min_skus_covered"), ("holdout_labels", "min_holdout_labels")):
        minimum = schema.get(key)
        if minimum is None:
            continue
        value = report.get(field)
        if not isinstance(value, (list, tuple, set, dict, str)):
            errors.append(f"回放报告 {field} 不是可计数的覆盖集合")
        elif len(value) < int(minimum):
            errors.append(f"回放报告 {field} 覆盖数={len(value)} < {key}={minimum}（统计功效不足）")
    try:
        sample_size = int(report.get("sample_size"))
    except (TypeError, ValueError):
        errors.append("回放报告 sample_size 不是合法整数")
    else:
        if sample_size < int(min_samples):
            errors.append(f"回放报告 sample_size={sample_size} < min_samples_per_metric={min_samples}")
    return errors


def _deep_review_checks(
    c: dict[str, Any], p: dict[str, Any], warnings: list[str] | None = None
) -> list[str]:
    """深度审查闭环：输入契约快照、decision_usable 现场证据 attestation、零日语义、逐字段 fail-closed。"""
    errors: list[str] = []
    # P1 输入契约快照：algorithm_params.yaml 规范化哈希锁定，任何语义漂移即阻断
    expected_hash = str(c.get("algorithm_params_hash") or "")
    if expected_hash != _params_sha256(p):
        errors.append(
            "algorithm_params_hash 漂移：algorithm_contract.yaml 与 algorithm_params.yaml 规范化 SHA-256 不一致"
        )
    tools_src = (ROOT / "app" / "tools" / "algorithm_tools.py").read_text(encoding="utf-8")
    if "verify_params_contract()" not in tools_src:
        errors.append("algorithm_tools.py 未挂输入契约快照校验 verify_params_contract()")

    # 1.1 decision_usable 从 false 翻转为 true 必须绑定 G-3/G-4 现场证据哈希与签字
    fc = c.get("forecast") or {}
    att = fc.get("decision_usable_attestation") or {}
    report_schema = att.get("replay_report_schema") or {}
    if not report_schema.get("required_fields") or not report_schema.get("min_samples_per_metric_ref"):
        errors.append("decision_usable_attestation 缺少 replay_report_schema 统计功效门禁定义")
    if bool(fc.get("global_decision_usable")):
        if not att.get("required_for_true"):
            errors.append("decision_usable=true 但缺少 decision_usable_attestation.required_for_true=true")
        att_path = ROOT / str(att.get("attestation_file") or "")
        if not att_path.is_file():
            errors.append(f"decision_usable=true 但现场证据 attestation 不存在：{att_path}")
        else:
            try:
                doc = json.loads(att_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                doc = {}
                errors.append("decision_usable attestation 不是合法 JSON")
            for field in att.get("required_fields") or []:
                if not doc.get(field):
                    errors.append(f"decision_usable attestation 缺少必需字段：{field}")
            gate_cfg = json.loads(RELEASE_GATE.read_text(encoding="utf-8"))
            gate_by_id = {str(g.get("id")): g for g in gate_cfg.get("gates") or []}
            bound = att.get("bound_gates") or []
            bound_doc = doc.get("gates") or {}
            for gid in bound:
                g = gate_by_id.get(gid) or {}
                if str(g.get("status") or "").upper() != "SIGNED" or not str(g.get("evidence_ref") or "").strip():
                    errors.append(f"decision_usable=true 但门禁 {gid} 未 SIGNED 或缺 evidence_ref")
                expected_sha = str((bound_doc.get(gid) or {}).get("evidence_sha256") or "")
                ref = str(g.get("evidence_ref") or "").strip()
                if not expected_sha or not ref or ref.startswith("controlled://"):
                    errors.append(f"decision_usable=true 但门禁 {gid} 无可复算的本地证据 SHA-256")
                else:
                    p_ref = Path(ref)
                    if not p_ref.is_absolute():
                        p_ref = (RELEASE_GATE.parent / p_ref).resolve()
                    if not p_ref.is_file() or _sha256_file(p_ref) != expected_sha:
                        errors.append(f"decision_usable=true 但门禁 {gid} 证据哈希与现场文件不一致")
            report_path = str(doc.get("replay_report") or "")
            p_report = Path(report_path)
            if not p_report.is_absolute():
                p_report = (ROOT / p_report).resolve()
            expected_report_sha = str(doc.get("replay_report_sha256") or "")
            if not expected_report_sha or not p_report.is_file() or _sha256_file(p_report) != expected_report_sha:
                errors.append("decision_usable=true 但回放报告哈希缺失或不匹配")
            elif report_schema:
                try:
                    replay = json.loads(p_report.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    errors.append("decision_usable=true 但回放报告不是合法 JSON")
                else:
                    min_samples = int((c.get("statistical_thresholds") or {}).get("min_samples_per_metric", 30))
                    for msg in validate_replay_report_schema(
                        replay, report_schema, min_samples,
                        expected_params_hash=str(c.get("algorithm_params_hash") or ""),
                        expected_code_hash=_algorithm_code_hash(),
                        expected_backtest_script_hash=_backtest_script_hash(),
                        expected_metrics_hash=_backtest_computation_ast_hash(),
                        warnings=warnings,
                    ):
                        errors.append(f"decision_usable=true 但回放报告统计功效不足（含代码归因）：{msg}")

    # 1.4 零日季节语义与下游补货解释
    zero = fc.get("zero_seasonal_semantics") or {}
    intel_src = (ROOT / "app" / "algorithms" / "intelligence.py").read_text(encoding="utf-8")
    if not all(k in zero for k in ("zero_day_meaning", "downstream_replenishment", "must_not")):
        errors.append("algorithm_contract.yaml 缺少完整 zero_seasonal_semantics 定义")
    if "zero_seasonal_semantics" not in intel_src or "seasonal_zero_phase" not in intel_src:
        errors.append("intelligence.py 未传递零日季节语义至下游补货")

    # 1.2 物理约束逐字段 fail-closed
    phys = (c.get("wave") or {}).get("physical_field_level_fail_closed") or {}
    wave_src = (ROOT / "app" / "algorithms" / "wave.py").read_text(encoding="utf-8")
    if not phys.get("enabled") or len(phys.get("fields") or []) != 4:
        errors.append("wave.physical_field_level_fail_closed 未锁定 4 个物理字段")
    for token in ("field_calibration", "uncalibrated_fields", "all_fields_calibrated"):
        if token not in wave_src:
            errors.append(f"wave.py 未实现逐字段 fail-closed 字段 {token}")
    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="仅校验，不写文件（默认）")
    args = ap.parse_args()
    _ = args.check
    errors = check()
    if errors:
        print("[algorithm-contract] FAIL:")
        for err in errors:
            print(f"  - {err}")
        return 1
    print(f"[algorithm-contract] PASS: {CONTRACT.name} 与参数、源码常量、总览口径锚点一致")
    for warning in deep_review_warnings():
        print(f"[algorithm-contract] WARN: {warning}")
    wm_ver = yaml.safe_load((ROOT / "config" / "world_model_contract.yaml").read_text(encoding="utf-8")).get("contract_version")
    print(
        f"[world-model-contract] PASS: world_model_contract.yaml({wm_ver}) 与 app/twin/world_model.py、"
        "OpcUaSignalAdapter.read_status::is_real(AST) 双向校验一致"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
