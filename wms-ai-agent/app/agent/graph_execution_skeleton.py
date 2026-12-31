"""图引导多 Agent 执行骨架契约（第100轮，第101/102轮加固，默认关闭，数据通路→执行通路预备）。

回应「ep1_context_channel 与 domain_router 是最后两块只读数据通路，执行通路尚未点亮」：
- 把「主 Agent 只消费可达子图摘要 + 独立节点委托并行子 Agent + 只返回结构化结论 +
  会话指纹归因」的运行时骨架，以**默认关闭的确定性计划契约**形式补齐；
- 双闸门：`WMS_GRAPH_EXECUTION_SKELETON` + 配置 `graph_execution_skeleton.enabled`；
  默认 `off` 返回 None，非法模式 fail-closed；
- `plan_only` 仅基于真实 SOP 可达子图输出 DAG 拓扑并行分层与子 Agent 调度契约；
  `message_injection_contract` 仅额外给出未来消息构造草案；
- **绝不派发子 Agent、绝不执行工具、绝不改变发给 LLM 的 messages、绝不裁剪工具结果**；
- `runtime_enforced=false`、`ep1_orchestrator_integrated=false`、
  `parallel_subagents_dispatched=0`，真正点亮须 U1~U5 + EP1/EP2 + 架构评审。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from typing import Any, Mapping, Sequence

from .context_projection import project_progressive_context
from .sop_graph import load_sop_graphs, plan_sop
from .subagent_attribution import (
    build_subagent_fingerprint,
    verify_parent_fingerprint_against_source,
)

ENV_VAR = "WMS_GRAPH_EXECUTION_SKELETON"
VALID_MODES = frozenset({"off", "plan_only", "message_injection_contract"})
DEFAULT_CONFIG: dict[str, Any] = {"graph_execution_skeleton": {"enabled": False}}
MAX_PARALLEL_AGENTS = 4
_PARENT_FINGERPRINT_RE = re.compile(r"^[0-9a-f]{64}$")
# 摘要层强制保留的安全字段，禁止「美化」掉 blocking / fail_closed / 证据来源等硬约束。
SAFETY_SUMMARY_FIELDS = (
    "blocking", "fail_closed", "data_source", "evidence_hash",
    "unavailable_policy", "auto_approval_allowed", "requires_confirmation",
)
STRUCTURED_RESULT_FIELDS = (
    "ok", "node_id", "tool", "evidence_ref", "summary", "violations", "concluded_at",
    "branch_id", "parent_session_fingerprint_sha256", "blocking", "fail_closed",
    "data_source", "evidence_hash",
)
# 第102轮第一道锁：未来真正回收并行子 Agent 结构化结论时的硬性必填字段；
# 缺失任一字段即拒绝回收并披露，决不静默进入主 Agent 上下文或审计归因链。
REQUIRED_RESULT_RECOVERY_FIELDS = (
    "branch_id", "parent_session_fingerprint_sha256", "blocking", "fail_closed", "evidence_hash",
)
_BRANCH_ID_RE = re.compile(r"^[0-9a-f]{16}$")
_EVIDENCE_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def _branch_id(sop_id: str, parent_fingerprint: str, layer_index: int, node_id: str) -> str:
    """确定性分支 ID；与父会话指纹和节点绑定，杜绝并发审计归因交错。"""
    payload = json.dumps(
        {"sop_id": sop_id, "parent": parent_fingerprint, "layer": layer_index, "node_id": node_id},
        sort_keys=True, ensure_ascii=False, separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _load_config(config: Mapping[str, Any] | None) -> Mapping[str, Any]:
    if config is not None:
        return config
    try:
        from ..config.loader import load_config  # noqa: PLC0415

        loaded = load_config("agent_quality_eval.yaml")
        return loaded if isinstance(loaded, Mapping) else DEFAULT_CONFIG
    except Exception:  # noqa: BLE001 - 配置不可读时保守默认关闭
        return DEFAULT_CONFIG


def _executed_node_ids(graph: Mapping[str, Any], executed: Sequence[Mapping[str, Any]]) -> list[str]:
    """按真实节点 tool 声明映射已执行调用到 SOP 节点 id，禁止虚构节点。"""
    tool_to_nodes: dict[str, list[str]] = {}
    for node in graph.get("nodes") or []:
        nid, tool = str(node.get("id") or ""), str(node.get("tool") or "")
        if nid and tool:
            tool_to_nodes.setdefault(tool, []).append(nid)
    done: list[str] = []
    for call in executed:
        name = str(call.get("tool") or "")
        for nid in tool_to_nodes.get(name, []):
            if nid not in done:
                done.append(nid)
    return done


def _topological_layers(
    graph: Mapping[str, Any],
    executed_node_ids: Sequence[str],
    reachable: Sequence[str],
) -> tuple[list[dict[str, Any]] | None, str | None]:
    """在可达子图上做确定性拓扑分层；同层节点间保证无依赖边，才允许未来并行委托。"""
    reachable_set = set(reachable)
    done = set(executed_node_ids) & reachable_set
    remaining = reachable_set - done
    predecessors: dict[str, set[str]] = {nid: set() for nid in reachable_set}
    for edge in graph.get("edges") or []:
        src, dst = str(edge.get("from") or ""), str(edge.get("to") or "")
        if src in reachable_set and dst in reachable_set and src not in done:
            predecessors[dst].add(src)
    layers: list[dict[str, Any]] = []
    while remaining:
        ready = sorted(nid for nid in remaining if predecessors[nid] <= done)
        if not ready:
            return None, "cycle_or_unreachable_dependency"
        inner = sorted({(u, v) for u in ready for v in ready if u in predecessors[v]})
        if inner:
            return None, "layer_integrity_violation"
        nodes = {str(n.get("id") or ""): dict(n) for n in (graph.get("nodes") or [])}
        groups = sorted({str(nodes[nid].get("parallel_group") or "") for nid in ready} - {""})
        layers.append({
            "layer_index": len(layers),
            "parallelizable_nodes": ready,
            "parallel_group_declarations": groups,
            "intra_layer_dependency_count": 0,
            "unmet_predecessors": {nid: sorted(predecessors[nid] - done) for nid in ready},
        })
        done.update(ready)
        remaining.difference_update(ready)
    return layers, None


def graph_execution_skeleton(
    executed: Sequence[Mapping[str, Any]] | None = None,
    tool_results: Mapping[str, Any] | None = None,
    *,
    mode: str | None = None,
    env: Mapping[str, str] | None = None,
    config: Mapping[str, Any] | None = None,
    graph: Mapping[str, Any] | None = None,
    session_id: str | None = None,
    parent_fingerprint_sha256: str | None = None,
) -> dict[str, Any] | None:
    """返回默认关闭的图引导多 Agent 执行骨架契约；默认 off 时返回 None（零行为变化）。"""
    env_map = os.environ if env is None else env
    requested = mode if mode is not None else str(env_map.get(ENV_VAR, "off"))
    out: dict[str, Any] = {
        "method": "graph_guided_multi_agent_execution_skeleton_contract",
        "evidence_layer": "L1",
        "env_var": ENV_VAR,
        "requested_mode": requested,
        "effective_mode": "off",
        "channel_status": "disabled_by_default",
        "orchestrator_messages_unchanged": True,
        "orchestrator_context_consumed": False,
        "ep1_orchestrator_integrated": False,
        "runtime_enforced": False,
        "parallel_subagents_dispatched": 0,
        "tools_executed_by_skeleton": 0,
        "structured_result_schema": list(STRUCTURED_RESULT_FIELDS),
        "required_result_recovery_fields": list(REQUIRED_RESULT_RECOVERY_FIELDS),
        "subagent_result_recovery_schema_enforced": False,
        "safety_summary_fields": list(SAFETY_SUMMARY_FIELDS),
        "parallel_degree_cap": MAX_PARALLEL_AGENTS,
        "subagent_recursion_forbidden": True,
        "spawn_subagent_allowed": False,
        "out_of_graph_tool_call_forbidden": True,
        "tool_execution_guard_required": True,
        "sql_readonly_whitelist_required": True,
        "audit_write_idempotent_outbox_required": True,
        "single_account_shared": True,
        "required_node_skip_blocked": False,
        "subgraph_completion_claim_allowed": False,
        "auto_approval_allowed": False,
        "decision_usable": False,
        "release_allowed": False,
        "upgrade_ready": False,
        "evidence_chain_eligible": False,
        "requires_confirmation": True,
        "site_unlock_prerequisites": [
            "U1~U5 影子样本（≥2 周、≥50 真实命中、人工复核误拦率 ≤5%、业务专家签字、G-4/G-5 至少一签、人工跳过路径审计）",
            "EP1 编排器运行时渐进披露集成与 EP2 上下文截断风险现场评审",
            "并行子 Agent 持久化代码执行、实时数据访问与结构化结论回收的架构评审",
            "子 Agent 结构化结论回收契约校验（branch_id / 父指纹 / blocking / fail_closed / evidence_hash）通过",
            "父指纹来源与审计流 SHA-256 同口径核验（64 位小写）",
        ],
    }
    if requested == "off":
        return None
    if requested not in VALID_MODES:
        return {**out, "channel_status": "invalid_mode_fail_closed"}
    cfg = _load_config(config)
    skeleton_cfg = cfg.get("graph_execution_skeleton") or {}
    if not bool(skeleton_cfg.get("enabled", False)):
        return {**out, "channel_status": "blocked_by_config_gate"}
    try:
        requested_cap = int(skeleton_cfg.get("max_parallel_agents", MAX_PARALLEL_AGENTS))
    except (TypeError, ValueError):
        return {**out, "channel_status": "invalid_parallel_degree_cap_fail_closed"}
    cap = max(1, min(MAX_PARALLEL_AGENTS, requested_cap))
    out["parallel_degree_cap"] = cap
    out["parallel_degree_cap_clamped"] = cap != requested_cap
    if parent_fingerprint_sha256 and not _PARENT_FINGERPRINT_RE.fullmatch(str(parent_fingerprint_sha256)):
        return {**out, "channel_status": "branch_fingerprint_invalid_fail_closed"}
    try:
        selected_graph = graph
        if selected_graph is None:
            _cfg, sops = load_sop_graphs()
            if not sops:
                return {**out, "channel_status": "unavailable_sop_graph"}
            selected_graph = sops[0]
        done_ids = _executed_node_ids(selected_graph, list(executed or []))
        plan = plan_sop(selected_graph, done_ids)
        reachable = list(plan.get("reachable_subgraph", {}).get("node_ids") or [])
        if not reachable and not plan.get("coverage_complete"):
            return {
                **out,
                "channel_status": "dag_layer_integrity_fail_closed",
                "reason": "empty_reachable_with_missing_required_nodes",
            }
        layers, layer_error = _topological_layers(selected_graph, done_ids, reachable)
        if layer_error is not None:
            return {**out, "channel_status": "dag_layer_integrity_fail_closed", "reason": layer_error}
        # 必需节点被跳过 / UNAVAILABLE / blocking 时硬阻断，禁止「子图跑完即成功」。
        required_ids = {str(x) for x in (selected_graph.get("required_node_ids") or [])}
        tool_to_nodes: dict[str, list[str]] = {}
        for node in selected_graph.get("nodes") or []:
            nid, tool = str(node.get("id") or ""), str(node.get("tool") or "")
            if nid and tool:
                tool_to_nodes.setdefault(tool, []).append(nid)
        skipped_required: list[str] = []
        for call in executed or []:
            if not (bool(call.get("skipped")) or bool(call.get("fail_closed")) or bool(call.get("blocking"))
                    or str(call.get("status") or "").upper() in ("UNAVAILABLE", "BLOCKED", "SKIPPED")):
                continue
            for nid in tool_to_nodes.get(str(call.get("tool") or ""), []):
                if nid in required_ids and nid not in skipped_required:
                    skipped_required.append(nid)
        if skipped_required:
            return {
                **out,
                "channel_status": "required_node_skip_blocked",
                "required_node_skip_blocked": True,
                "skipped_required_nodes": skipped_required,
                "missing_required_nodes": list(plan.get("missing_required_nodes") or []),
            }
        nodes = {str(n.get("id") or ""): dict(n) for n in (selected_graph.get("nodes") or [])}
        dispatch_plan: list[dict[str, Any]] = []
        for layer in layers or []:
            if len(layer["parallelizable_nodes"]) > cap:
                return {
                    **out,
                    "channel_status": "parallel_degree_cap_exceeded",
                    "layer_index": layer["layer_index"],
                    "parallelizable_nodes": layer["parallelizable_nodes"],
                    "reason": "LAYER_WIDE_EXCEEDS_PARALLEL_DEGREE_CAP",
                }
            contracts: list[dict[str, Any]] = []
            for nid in layer["parallelizable_nodes"]:
                node = nodes[nid]
                tool = str(node.get("tool") or "")
                parent = str(parent_fingerprint_sha256 or "")
                anchor = (
                    build_subagent_fingerprint(
                        str(session_id or ""), parent, nid, tool
                    )
                    if session_id and parent
                    else {"status": "attribution_unbound", "requires_parent_fingerprint_sha256": True}
                )
                contracts.append({
                    "node_id": nid,
                    "tool": tool,
                    "allowed_tools": [tool] if tool else [],
                    "out_of_graph_tool_call_forbidden": True,
                    "spawn_subagent_allowed": False,
                    "recursive_generation_forbidden": True,
                    "branch_id": _branch_id(str(plan.get("sop_id") or ""), parent, layer["layer_index"], nid),
                    "parent_session_fingerprint_sha256": parent or None,
                    "kind": str(node.get("kind") or ""),
                    "parallel_group": str(node.get("parallel_group") or ""),
                    "declared_inputs": sorted(str(x) for x in (node.get("inputs") or [])),
                    "declared_outputs": sorted(str(x) for x in (node.get("outputs") or [])),
                    "pass_criteria_predicate": str(node.get("pass_criteria_predicate") or ""),
                    "safety_summary_fields": list(SAFETY_SUMMARY_FIELDS),
                    "tool_execution_guard_required": True,
                    "sql_readonly_whitelist_required": True,
                    "subagent_fingerprint_anchor": anchor,
                    "structured_result_required": True,
                })
            dispatch_plan.append({**layer, "node_contracts": contracts})
    except Exception as exc:  # noqa: BLE001 - 骨架故障一律 fail-closed
        return {**out, "channel_status": "planning_error", "error": str(exc)}
    result: dict[str, Any] = {
        **out,
        "effective_mode": requested,
        "channel_status": "skeleton_contract_ready_l1_only",
        "sop_id": str(plan.get("sop_id") or ""),
        "sop_graph_selection": "default_first_graph_l1_probe" if graph is None else "caller_provided_graph",
        "executed_nodes": list(plan.get("executed_nodes") or []),
        "reachable_subgraph": plan.get("reachable_subgraph") or {},
        "missing_required_nodes": list(plan.get("missing_required_nodes") or []),
        "required_nodes_incomplete": not bool(plan.get("coverage_complete")),
        "subgraph_completion_claim_allowed": bool(plan.get("coverage_complete")),
        "parallel_execution_layers": dispatch_plan,
        "disclosure": (
            "图引导多 Agent 执行骨架只读计划：仅输出可达子图的 DAG 并行分层、子 Agent 调度契约与"
            "结构化结论 schema；本轮绝不派发子 Agent、绝不执行工具、绝不改变发给 LLM 的 messages。"
        ),
    }
    if requested == "message_injection_contract":
        projection = project_progressive_context(
            selected_graph, done_ids, dict(tool_results or {})
        )
        result["proposed_message_injection_contract"] = {
            "included_node_ids": projection.get("included_node_ids"),
            "summary_char_budget": projection.get("summary_char_budget"),
            "full_tool_results_in_context": False,
            "applied_to_live_messages": False,
            "note": "未来 EP1 运行时集成的上下文构造草案；当前编排器 messages 保持不变",
        }
        result["projection_diagnostic"] = projection
    return result


def validate_subagent_result_recovery(
    conclusions: Sequence[Mapping[str, Any]] | None,
    skeleton_contract: Mapping[str, Any] | None,
    *,
    parent_fingerprint_source: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """第102轮第一道锁：未来并行子 Agent 结构化结论的回收契约校验（不派发、不执行、不点亮）。

    任何结论缺失 branch_id / parent_session_fingerprint_sha256 / blocking /
    fail_closed / evidence_hash 之一，或分支未授权、父指纹与调度契约不一致、
    安全标志非布尔、证据哈希非 64 位小写 SHA-256，一律拒绝回收并披露原因。
    """
    base: dict[str, Any] = {
        "method": "subagent_structured_result_recovery_contract",
        "evidence_layer": "L1",
        "recovery_status": "disabled_by_default",
        "accepted_conclusions": [],
        "rejected": [],
        "required_fields": list(REQUIRED_RESULT_RECOVERY_FIELDS),
        "contract_branch_count": 0,
        "accepted_branch_count": 0,
        "rejected_branch_count": 0,
        "parent_fingerprint_origin_verified": None,
        "blocking_accepted_count": 0,
        "fail_closed_accepted_count": 0,
        "orchestrator_messages_unchanged": True,
        "orchestrator_context_consumed": False,
        "parallel_subagents_dispatched": 0,
        "tools_executed_by_skeleton": 0,
        "runtime_enforced": False,
        "subagent_result_recovery_schema_enforced": False,
        "subgraph_completion_claim_allowed": False,
        "auto_approval_allowed": False,
        "human_approval_required": True,
        "decision_usable": False,
        "release_allowed": False,
        "upgrade_ready": False,
        "evidence_chain_eligible": False,
        "requires_confirmation": True,
        "single_account_shared": True,
        "disclosure": (
            "子 Agent 结构化结论回收契约：仅校验结论字段与分支/父指纹绑定，"
            "绝不派发子 Agent、绝不执行工具、绝不把结论写入主 Agent 上下文或现场门禁。"
        ),
    }
    if not isinstance(conclusions, (list, tuple)):
        return {**base, "recovery_status": "invalid_conclusions_fail_closed"}
    if skeleton_contract is None or not isinstance(skeleton_contract, Mapping):
        return {**base, "recovery_status": "no_contract_fail_closed"}
    if skeleton_contract.get("channel_status") != "skeleton_contract_ready_l1_only":
        return {
            **base,
            "recovery_status": "invalid_contract_fail_closed",
            "contract_status": skeleton_contract.get("channel_status"),
        }
    expected_by_branch: dict[str, dict[str, Any]] = {}
    parents: set[str] = set()
    for layer in skeleton_contract.get("parallel_execution_layers") or []:
        for contract in (layer or {}).get("node_contracts") or []:
            bid = str((contract or {}).get("branch_id") or "")
            parent = str((contract or {}).get("parent_session_fingerprint_sha256") or "")
            if bid and parent and bid not in expected_by_branch:
                expected_by_branch[bid] = dict(contract)
                parents.add(parent)
    base["contract_branch_count"] = len(expected_by_branch)
    if not expected_by_branch or len(parents) != 1:
        return {
            **base,
            "recovery_status": "attribution_unbound_fail_closed",
            "reason": "MISSING_OR_AMBIGUOUS_PARENT_FINGERPRINT",
        }
    expected_parent = next(iter(parents))
    if parent_fingerprint_source is not None:
        origin = verify_parent_fingerprint_against_source(expected_parent, parent_fingerprint_source)
        if not origin["parent_fingerprint_origin_verified"]:
            return {
                **base,
                "recovery_status": "parent_fingerprint_origin_rejected",
                "parent_fingerprint_origin_verified": False,
            }
        base["parent_fingerprint_origin_verified"] = True

    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, conclusion in enumerate(conclusions):
        if not isinstance(conclusion, Mapping):
            rejected.append({"index": idx, "reason": "conclusion_not_mapping_rejected"})
            continue
        branch = conclusion.get("branch_id")
        missing = [k for k in REQUIRED_RESULT_RECOVERY_FIELDS if k not in conclusion]
        if missing:
            rejected.append({
                "index": idx,
                "branch_id": branch,
                "reason": "result_recovery_rejected",
                "missing_required_fields": missing,
            })
            continue
        bid = str(branch)
        if not _BRANCH_ID_RE.fullmatch(bid) or bid not in expected_by_branch:
            rejected.append({"index": idx, "branch_id": bid, "reason": "unauthorized_branch_rejected"})
            continue
        if bid in seen:
            rejected.append({"index": idx, "branch_id": bid, "reason": "duplicate_branch_rejected"})
            continue
        seen.add(bid)
        contract = expected_by_branch[bid]
        parent = conclusion["parent_session_fingerprint_sha256"]
        expected_node_parent = str(contract.get("parent_session_fingerprint_sha256") or "")
        if (not isinstance(parent, str) or not _PARENT_FINGERPRINT_RE.fullmatch(parent)
                or not hmac.compare_digest(parent, expected_parent)
                or not hmac.compare_digest(parent, expected_node_parent)):
            rejected.append({"index": idx, "branch_id": bid, "reason": "parent_fingerprint_mismatch_rejected"})
            continue
        # 禁止字符串 "false"/0 绕过安全标志：必须严格布尔类型。
        if type(conclusion["blocking"]) is not bool or type(conclusion["fail_closed"]) is not bool:
            rejected.append({"index": idx, "branch_id": bid, "reason": "safety_flag_type_invalid_rejected"})
            continue
        evidence_hash = conclusion["evidence_hash"]
        if not isinstance(evidence_hash, str) or not _EVIDENCE_HASH_RE.fullmatch(evidence_hash):
            rejected.append({"index": idx, "branch_id": bid, "reason": "evidence_hash_invalid_rejected"})
            continue
        if "node_id" in conclusion and str(conclusion["node_id"]) != str(contract.get("node_id") or ""):
            rejected.append({"index": idx, "branch_id": bid, "reason": "node_id_mismatch_rejected"})
            continue
        anchor = contract.get("subagent_fingerprint_anchor") or {}
        expected_sub = anchor.get("subagent_session_fingerprint")
        if "subagent_session_fingerprint" in conclusion and expected_sub:
            got_sub = conclusion["subagent_session_fingerprint"]
            if not isinstance(got_sub, str) or not hmac.compare_digest(got_sub, str(expected_sub)):
                rejected.append({"index": idx, "branch_id": bid, "reason": "subagent_fingerprint_mismatch_rejected"})
                continue
        accepted.append(dict(conclusion))

    if accepted and not rejected:
        status = "all_accepted_l1_only"
    elif not conclusions:
        status = "no_conclusions_fail_closed"
    else:
        status = "partial_or_full_rejected_fail_closed"
    return {
        **base,
        "recovery_status": status,
        "accepted_conclusions": accepted,
        "rejected": rejected,
        "accepted_branch_count": len(accepted),
        "rejected_branch_count": len(rejected),
        "blocking_accepted_count": sum(1 for c in accepted if c["blocking"]),
        "fail_closed_accepted_count": sum(1 for c in accepted if c["fail_closed"]),
    }
