"""EP1 可验证消息构造器（第101轮，默认关闭，不放量全量工具结果、不丢安全字段）。

把第100轮的 message_injection_contract 只读草案推进为可验证构造器：
- 双闸门 `WMS_EP1_MESSAGE_BUILDER` + 配置 `ep1_message_builder.enabled=false`；
  默认 off 返回原 messages 不变与 `applied=false`；
- 仅注入可达子图每节点摘要 + 结构化安全字段，绝不注入全量工具结果；
- 安全字段硬保留：`blocking` / `fail_closed` / `data_source` / `evidence_hash` /
  `unavailable_policy` / `auto_approval_allowed` / `requires_confirmation`；
  任一有结果的可达节点缺少必需安全字段即 fail-closed；
- 自动执行必需节点跳过阻断、全量工具结果泄露字节级检测与审批语义守卫；
- 未接入编排器，`runtime_enforced=false`、`orchestrator_integrated=false`，
  真正启用仍须 U1~U5 + EP1/EP2 + 架构评审。
"""
from __future__ import annotations

import json
import os
from typing import Any, Mapping, Sequence

from .context_projection import SAFETY_SUMMARY_FIELDS, project_progressive_context
from .graph_execution_skeleton import graph_execution_skeleton
from .sop_graph import load_sop_graphs

ENV_VAR = "WMS_EP1_MESSAGE_BUILDER"
VALID_MODES = frozenset({"off", "verified_construct"})
DEFAULT_CONFIG: dict[str, Any] = {"ep1_message_builder": {"enabled": False}}
REQUIRED_SAFETY_FIELDS = ("blocking", "fail_closed", "data_source", "evidence_hash")


def _load_config(config: Mapping[str, Any] | None) -> Mapping[str, Any]:
    if config is not None:
        return config
    try:
        from ..config.loader import load_config  # noqa: PLC0415

        loaded = load_config("agent_quality_eval.yaml")
        return loaded if isinstance(loaded, Mapping) else DEFAULT_CONFIG
    except Exception:  # noqa: BLE001 - 配置不可读时保守默认关闭
        return DEFAULT_CONFIG


def _tool_to_node_ids(graph: Mapping[str, Any]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for node in graph.get("nodes") or []:
        nid, tool = str(node.get("id") or ""), str(node.get("tool") or "")
        if nid and tool:
            out.setdefault(tool, []).append(nid)
    return out


def _result_for_node(
    node_id: str,
    tool: str,
    executed: Sequence[Mapping[str, Any]],
    tool_results: Mapping[str, Any],
    graph: Mapping[str, Any],
) -> tuple[Any, bool]:
    """按调用 id / tool / 序号定位节点对应工具结果；返回 (值, 是否找到)。"""
    if node_id not in _tool_to_node_ids(graph).get(tool, []):
        return None, False
    for idx, call in enumerate(executed):
        if str(call.get("tool") or "") != tool:
            continue
        # 仅当该 tool 在当前图中唯一映射到 node_id 时绑定，避免多节点共用工具导致错配。
        keys = (str(call.get("id") or ""), tool, str(idx))
        for key in keys:
            if key in tool_results:
                return tool_results[key], True
    return None, False


def _extract_safety_fields(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        return {}
    return {k: value[k] for k in SAFETY_SUMMARY_FIELDS if k in value}


def _non_safety_literals(tool_results: Mapping[str, Any]) -> list[str]:
    """收集非安全字段的文本值，用于全量工具结果泄露的字节级检测。"""
    literals: list[str] = []
    for value in tool_results.values():
        if isinstance(value, Mapping):
            for k, v in value.items():
                if k in SAFETY_SUMMARY_FIELDS:
                    continue
                text = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)
                if len(text) >= 12:
                    literals.append(text)
        elif isinstance(value, str) and len(value) >= 12:
            literals.append(value)
    return literals


def build_ep1_verified_messages(
    messages: Sequence[Mapping[str, Any]],
    executed: Sequence[Mapping[str, Any]] | None = None,
    tool_results: Mapping[str, Any] | None = None,
    *,
    mode: str | None = None,
    env: Mapping[str, str] | None = None,
    config: Mapping[str, Any] | None = None,
    graph: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """返回可验证的 EP1 消息构造结果；默认 off 时原 messages 不变且 applied=False。"""
    env_map = os.environ if env is None else env
    requested = mode if mode is not None else str(env_map.get(ENV_VAR, "off"))
    base: dict[str, Any] = {
        "method": "ep1_verified_message_constructor",
        "evidence_layer": "L1",
        "env_var": ENV_VAR,
        "requested_mode": requested,
        "effective_mode": "off",
        "verification_status": "disabled_by_default",
        "applied": False,
        "orchestrator_messages_unchanged": True,
        "orchestrator_integrated": False,
        "runtime_enforced": False,
        "full_tool_results_in_context": False,
        "safety_fields_preserved": list(REQUIRED_SAFETY_FIELDS),
        "auto_approval_allowed": False,
        "human_approval_required": True,
        "decision_usable": False,
        "release_allowed": False,
        "upgrade_ready": False,
        "evidence_chain_eligible": False,
        "requires_confirmation": True,
        "messages": list(messages),
    }
    if requested == "off":
        return base
    if requested not in VALID_MODES:
        return {**base, "verification_status": "invalid_mode_fail_closed"}
    cfg = _load_config(config)
    builder_cfg = cfg.get("ep1_message_builder") or {}
    if not bool(builder_cfg.get("enabled", False)):
        return {**base, "verification_status": "blocked_by_config_gate"}
    if not isinstance(messages, list) and not isinstance(messages, tuple):
        return {**base, "verification_status": "invalid_messages_fail_closed"}
    calls = list(executed or [])
    results = dict(tool_results or {})
    try:
        selected_graph = graph
        if selected_graph is None:
            _cfg, sops = load_sop_graphs()
            if not sops:
                return {**base, "verification_status": "unavailable_sop_graph"}
            selected_graph = sops[0]
        skeleton = graph_execution_skeleton(
            calls, mode="plan_only", config=config, graph=selected_graph
        )
        if skeleton is None or skeleton.get("channel_status") != "skeleton_contract_ready_l1_only":
            return {
                **base,
                "verification_status": "skeleton_contract_fail_closed",
                "skeleton_status": None if skeleton is None else skeleton.get("channel_status"),
            }
        done_ids = list(skeleton.get("executed_nodes") or [])
        projection = project_progressive_context(selected_graph, done_ids, results)
        included = list(projection.get("included_node_ids") or [])
        items = list(projection.get("context_items") or [])
        nodes = {str(n.get("id") or ""): dict(n) for n in (selected_graph.get("nodes") or [])}
        # 可达子图被预算截断时不得宣称覆盖完整，保持 fail-closed。
        if projection.get("excluded_node_ids"):
            return {
                **base,
                "verification_status": "reachable_nodes_excluded_by_budget_fail_closed",
                "excluded_node_ids": projection.get("excluded_node_ids"),
            }
        # 已执行节点的结构化安全结论必须显式保留，缺 blocking/fail_closed/data_source/evidence_hash 即阻断。
        executed_safety_blocks: list[dict[str, Any]] = []
        for nid in done_ids:
            tool = str(nodes.get(nid, {}).get("tool") or "")
            val, found = _result_for_node(nid, tool, calls, results, selected_graph)
            safety = _extract_safety_fields(val) if found else {}
            missing = [k for k in REQUIRED_SAFETY_FIELDS if k not in safety]
            if found and missing:
                return {
                    **base,
                    "verification_status": "safety_field_missing_fail_closed",
                    "node_id": nid,
                    "missing_safety_fields": missing,
                }
            executed_safety_blocks.append({"node_id": nid, "safety_fields": safety})
        node_blocks: list[dict[str, Any]] = []
        for item in items:
            nid = str(item.get("node_id") or "")
            tool = str(nodes.get(nid, {}).get("tool") or "")
            val, found = _result_for_node(nid, tool, calls, results, selected_graph)
            safety = _extract_safety_fields(val) if found else {}
            missing = [k for k in REQUIRED_SAFETY_FIELDS if k not in safety]
            if found and missing:
                return {
                    **base,
                    "verification_status": "safety_field_missing_fail_closed",
                    "node_id": nid,
                    "missing_safety_fields": missing,
                }
            node_blocks.append({
                "node_id": nid,
                "status": item.get("status"),
                "summary": item.get("summary"),
                "safety_fields": safety,
            })
        injection = {
            "ep1_context_contract": {
                "sop_id": str(selected_graph.get("id") or ""),
                "included_node_ids": included,
                "full_tool_results_in_context": False,
                "human_approval_required": True,
                "auto_approval_allowed": False,
                "required_nodes_incomplete": skeleton.get("required_nodes_incomplete"),
                "subgraph_completion_claim_allowed": skeleton.get("subgraph_completion_claim_allowed"),
            },
            "node_summaries": node_blocks,
            "executed_node_safety": executed_safety_blocks,
        }
        payload = json.dumps(injection, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        leaked = [lit for lit in _non_safety_literals(results) if lit in payload]
        if leaked:
            return {
                **base,
                "verification_status": "full_tool_result_leak_fail_closed",
                "leaked_literal_count": len(leaked),
            }
        verified_messages = list(messages) + [{"role": "system", "content": payload}]
    except Exception as exc:  # noqa: BLE001 - 构造器故障一律 fail-closed
        return {**base, "verification_status": "construction_error", "error": str(exc)}
    return {
        **base,
        "effective_mode": requested,
        "verification_status": "verified_contract_ready_l1_only",
        "applied": True,
        "orchestrator_messages_unchanged": False,
        "full_tool_results_in_context": False,
        "included_node_ids": included,
        "safety_field_count": sum(len(b["safety_fields"]) for b in executed_safety_blocks)
        + sum(len(b["safety_fields"]) for b in node_blocks),
        "messages": verified_messages,
        "disclosure": (
            "EP1 可验证消息构造器：仅注入可达子图每节点摘要与结构化安全字段；"
            "通过安全字段完整性与全量结果零泄露校验；默认关闭且未接入编排器。"
        ),
    }
