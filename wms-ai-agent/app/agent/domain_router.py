"""中央编排 + 专用 Agent 域路由只读 schema（第97轮，L1 机制预备）。

回应「NVIDIA MAIW 中央仓库运营助手 + 专用 Agent」的架构代差：
- 在现有单 Agent + 工具注册表之上给出域路由数据结构，不重写编排器；
- 每条域绑定真实已注册工具的只读子集与子 Agent 会话指纹归因输入字段；
- 确定性关键词分派，不调用 LLM、不执行工具、不创建子 Agent；
- 与 subagent_attribution.py 共用审计流指纹口径（单账号共享，非身份授权）；
- 只读披露：orchestrator_behavior_unchanged=true、runtime_enforced=false、
  auto_approval_allowed=false、decision_usable=false、release_allowed=false。
"""
from __future__ import annotations

import re
from typing import Any, Sequence

from .subagent_attribution import (
    AUDIT_FINGERPRINT_SOURCE,
    PARENT_FINGERPRINT_INPUT_FIELDS,
    _SCHEMA_VERSION,
)

DOMAIN_TOOL_SUBSETS: dict[str, tuple[str, ...]] = {
    "device_asset": ("opcua_device_status", "opcua_browse_nodes"),
    "collaborative_ops": (
        "query_inventory", "inventory_summary", "stock_movements",
        "suggest_waves", "optimize_wave_assignment", "suggest_pick_path",
        "suggest_locations", "suggest_reslot",
        "wms_recommend_putaway", "wms_recommend_pick",
    ),
    "safety_compliance": (
        "check_blind_input", "check_recheck", "trace_reconcile", "rollback_checklist",
    ),
    "predictive_analytics": (
        "forecast_demand", "stockout_risk", "replenishment_suggestion",
        "transfer_suggestion", "calibrate_forecast_interval",
        "run_simulation", "plan_mapf", "solve_jobasrp",
    ),
    "document_processing": ("list_records",),
}

DOMAIN_KEYWORDS: dict[str, tuple[str, ...]] = {
    "device_asset": ("opcua", "设备", "PLC", "节点", "传感器", "信号"),
    "collaborative_ops": ("库存", "波次", "上架", "拣货", "库位", "调拨", "出库", "入库", "盘点"),
    "safety_compliance": ("审批", "回滚", "对账", "复核", "盲收", "合规", "风险"),
    "predictive_analytics": ("预测", "缺货", "补货", "仿真", "区间", "保形", "mapf", "jobasrp"),
    "document_processing": ("记录", "台账", "清单", "留痕", "单据"),
}


def validate_domain_tool_subsets(registry: Any) -> dict[str, Any]:
    """用真实工具注册表校验所有域工具子集，禁止虚构工具名。"""
    known = set(registry.names()) if hasattr(registry, "names") else set()
    unknown = sorted({
        tool for tools in DOMAIN_TOOL_SUBSETS.values() for tool in tools
        if tool not in known
    })
    return {
        "schema_version": _SCHEMA_VERSION,
        "registry_tool_count": len(known),
        "domain_count": len(DOMAIN_TOOL_SUBSETS),
        "all_tools_registered": not unknown,
        "unknown_tools": unknown,
        "attribution_only": True,
        "runtime_enforced": False,
        "decision_usable": False,
        "release_allowed": False,
    }


def route_domain_request(
    request_text: str,
    *,
    parent_fingerprint_sha256: str | None = None,
    allowed_domains: Sequence[str] | None = None,
) -> dict[str, Any]:
    """只读确定性域路由：输出候选专用 Agent 域、工具子集与归因锚点输入。"""
    text = str(request_text or "").strip()
    allowed = set(allowed_domains) if allowed_domains is not None else set(DOMAIN_TOOL_SUBSETS)
    scores: dict[str, int] = {}
    for domain, keywords in DOMAIN_KEYWORDS.items():
        if domain not in allowed:
            continue
        hits = 0
        for kw in keywords:
            token = kw.lower()
            hits += len(re.findall(re.escape(token), text.lower()))
        if hits:
            scores[domain] = hits
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    selected = ordered[0][0] if ordered else None
    ambiguous = len(ordered) > 1 and ordered[0][1] == ordered[1][1]
    if ambiguous:
        selected = None
    if not allowed:
        route_status = "no_allowed_domains"
    elif ambiguous:
        route_status = "ambiguous"
    elif selected is None:
        route_status = "unmatched"
    else:
        route_status = "routed"
    unmatched = route_status in ("unmatched", "ambiguous", "no_allowed_domains")
    tools = list(DOMAIN_TOOL_SUBSETS[selected]) if selected else []
    return {
        "schema_version": _SCHEMA_VERSION,
        "evidence_layer": "L1",
        "selected_domain": selected,
        "route_status": route_status,
        "unmatched": unmatched,
        "default_domain_fallback": False,
        "candidate_domains": [{"domain": d, "keyword_hits": s} for d, s in ordered],
        "ambiguous": ambiguous,
        "dedicated_agent_tool_subset": tools,
        "subagent_fingerprint_attribution": {
            "parent_fingerprint_sha256": parent_fingerprint_sha256,
            "audit_fingerprint_source": AUDIT_FINGERPRINT_SOURCE,
            "source_fingerprint_input_fields": list(PARENT_FINGERPRINT_INPUT_FIELDS),
            "attribution_only": True,
            "identity_authorization": False,
        },
        "central_orchestrator_unchanged": True,
        "orchestrator_behavior_unchanged": True,
        "subagent_execution_enabled": False,
        "runtime_enforced": False,
        "single_account_shared": True,
        "auto_approval_allowed": False,
        "decision_usable": False,
        "release_allowed": False,
        "upgrade_ready": False,
        "evidence_chain_eligible": False,
        "requires_confirmation": True,
        "disclosure": (
            "只读域路由 schema：仅展示中央编排+专用子 Agent 的域划分与工具子集；"
            "未命中或歧义时显式返回 unmatched/ambiguous 且 selected_domain=null、工具子集为空，"
            "绝不静默回退到默认域；不派发子 Agent、不执行工具、不改变现有编排器与审批语义。"
        ),
    }
