"""SOP 有向无环图契约（路径一）：静态校验与只读覆盖性规划。

- 真源：config/sop_graphs.yaml；节点工具必须已在 ToolRegistry 注册，禁止虚构节点或工具。
- 只读：本模块只做图校验与规划，不执行工具、不调用 LLM、不写审计库、不扩大单账号权限。
- 语义开关：enforcement_mode=planning_reference_only，运行时不强制主 Agent 沿图执行；
  图是事前静态契约与事中覆盖性规划，不是 Eluna 式 graph-guided 执行骨架。
- fail-closed：任何环、悬空边、未注册工具、必需节点不可达、G3 数据流未闭合、
  G4 完成判据不可判定、声明缺失均判 valid=False。
"""
from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any, Iterable, Mapping

import yaml

_ROOT = Path(__file__).resolve().parents[2]
_GRAPH_PATH = _ROOT / "config" / "sop_graphs.yaml"
_ENFORCEMENT_MODE = "planning_reference_only"
_GRAPH_CONTRACT_SCOPE = "static_validation_and_read_only_planning"
_DEFAULT_PREDICATES = frozenset({
    "real_snapshot_with_timestamp",
    "real_movement_rows_non_empty",
    "forecast_interval_with_power_disclosure",
    "physical_constraints_checked_fail_closed",
    "human_approval_audit_recorded",
    "real_device_status_fail_closed",
    "physical_diagnostics_blocking_false",
    "twin_validation_not_blocked_with_disclosure",
})


def _declared_keys(node: Mapping[str, Any], field: str) -> set[str]:
    raw = node.get(field)
    if not isinstance(raw, list):
        return set()
    return {str(item).strip() for item in raw if str(item).strip()}


def load_sop_graphs(path: Path | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """读取 SOP 图真源；文件缺失或格式非法时抛错，禁止静默降级为空图。"""
    target = path or _GRAPH_PATH
    cfg = yaml.safe_load(target.read_text(encoding="utf-8"))
    if not isinstance(cfg, dict) or not isinstance(cfg.get("sops"), list) or not cfg["sops"]:
        raise ValueError("SOP 图真源非法或为空")
    return cfg, cfg["sops"]


def _node_map(graph: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(node.get("id") or ""): dict(node) for node in graph.get("nodes") or []}


def validate_sop_graph(
    graph: Mapping[str, Any],
    registered_tools: Iterable[str],
    *,
    gate_kinds: Iterable[str] | None = None,
    predicate_kinds: Iterable[str] | None = None,
) -> dict[str, Any]:
    """静态证明一个 SOP 图可执行且覆盖全部必需节点；任一不变量破坏即 fail-closed。"""
    tools = set(registered_tools)
    kinds = set(gate_kinds or ("tool", "twin_gate", "audit_gate"))
    predicates = set(predicate_kinds) if predicate_kinds is not None else set(_DEFAULT_PREDICATES)
    errors: list[str] = []
    gid = str(graph.get("id") or "").strip()
    if not gid:
        errors.append("SOP 缺少 id")

    raw_nodes = graph.get("nodes") or []
    nodes = _node_map(graph)
    if len(nodes) != len(raw_nodes):
        errors.append("SOP 节点 id 重复或为空")
    required = [str(x) for x in (graph.get("required_node_ids") or [])]
    if not required or len(set(required)) != len(required):
        errors.append("SOP required_node_ids 为空或重复")
    for node_id in required:
        if node_id not in nodes:
            errors.append(f"必需节点 {node_id} 未在 nodes 中声明")

    for node_id, node in nodes.items():
        kind = str(node.get("kind") or "").strip()
        tool = str(node.get("tool") or "").strip()
        if kind not in kinds:
            errors.append(f"节点 {node_id} kind={kind!r} 不在允许集合 {sorted(kinds)}")
        if kind == "tool":
            if tool not in tools:
                errors.append(f"节点 {node_id} 绑定未注册工具 {tool!r}")
        elif tool:
            errors.append(f"非工具节点 {node_id} 不得绑定工具 {tool!r}")
        for field in ("preconditions", "pass_criteria", "failure_branch"):
            if not str(node.get(field) or "").strip():
                errors.append(f"节点 {node_id} 缺少 {field} 声明")
        predicate = str(node.get("pass_criteria_predicate") or "").strip()
        if predicate not in predicates:
            errors.append(
                f"G4 完成判据不可判定：节点 {node_id} predicate={predicate!r} "
                f"不在白名单 {sorted(predicates)}"
            )

    edges: list[tuple[str, str]] = []
    seen_edges: set[tuple[str, str]] = set()
    outgoing: dict[str, list[str]] = {nid: [] for nid in nodes}
    indegree: dict[str, int] = {nid: 0 for nid in nodes}
    for edge in graph.get("edges") or []:
        src = str(edge.get("from") or "").strip()
        dst = str(edge.get("to") or "").strip()
        if src not in nodes or dst not in nodes:
            errors.append(f"悬空边 {src}->{dst}")
            continue
        if src == dst:
            errors.append(f"自环边 {src}->{dst}")
            continue
        if (src, dst) in seen_edges:
            errors.append(f"重复边 {src}->{dst}")
            continue
        seen_edges.add((src, dst))
        edges.append((src, dst))
        outgoing[src].append(dst)
        indegree[dst] += 1

    # Kahn 拓扑排序：结果不足节点数即存在环
    queue = deque(sorted(nid for nid, deg in indegree.items() if deg == 0))
    order: list[str] = []
    while queue:
        current = queue.popleft()
        order.append(current)
        for nxt in outgoing[current]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)
    if len(order) != len(nodes):
        errors.append("SOP 图存在环，不是有向无环图")

    # 可达性：从入度 0 节点出发，覆盖全部必需节点
    reachable: set[str] = set()
    queue = deque(sorted(nid for nid, deg in indegree.items() if deg == 0))
    while queue:
        current = queue.popleft()
        if current in reachable:
            continue
        reachable.add(current)
        queue.extend(outgoing[current])
    for node_id in required:
        if node_id in nodes and node_id not in reachable:
            errors.append(f"必需节点 {node_id} 从任何入口均不可达")

    # 并行分组：同组节点之间不得存在祖先/后代依赖，否则不能并行
    ancestors: dict[str, set[str]] = {nid: set() for nid in nodes}
    for nid in order:
        for nxt in outgoing[nid]:
            ancestors[nxt].add(nid)
            ancestors[nxt].update(ancestors[nid])
    parallel_groups: dict[str, list[str]] = {}
    for node_id, node in nodes.items():
        group = str(node.get("parallel_group") or "").strip()
        if group:
            parallel_groups.setdefault(group, []).append(node_id)
    for group, members in parallel_groups.items():
        for i, left in enumerate(members):
            for right in members[i + 1:]:
                if right in ancestors[left] or left in ancestors[right]:
                    errors.append(f"并行组 {group} 内节点 {left}/{right} 存在依赖，无法并行")

    # G3 数据流闭合：inputs 必须来自严格祖先的 outputs，禁止未声明引用与同名产出歧义
    predecessors: dict[str, set[str]] = {nid: set() for nid in nodes}
    for src, dst in edges:
        predecessors[dst].add(src)
    produced_by: dict[str, str] = {}
    for nid, node in nodes.items():
        outputs = _declared_keys(node, "outputs")
        if not outputs:
            errors.append(f"G3 数据流未闭合：节点 {nid} 未声明 outputs")
        for key in outputs:
            if key in produced_by:
                errors.append(f"G3 数据流歧义：产出 {key!r} 同时由 {produced_by[key]} 与 {nid} 声明")
            else:
                produced_by[key] = nid
    for nid, node in nodes.items():
        if not isinstance(node.get("inputs"), list):
            errors.append(f"G3 数据流未闭合：节点 {nid} 缺少 inputs 声明")
        inputs = _declared_keys(node, "inputs")
        if predecessors[nid] and not inputs:
            errors.append(f"G3 数据流未闭合：非入口节点 {nid} 未声明 inputs")
        available = {
            key
            for ancestor in ancestors[nid]
            for key in _declared_keys(nodes[ancestor], "outputs")
        }
        for key in inputs:
            if key not in available:
                errors.append(
                    f"G3 数据流未闭合：节点 {nid} 的 input {key!r} 未由任何前置节点 outputs 提供"
                )

    # 命中规则静态校验：高置信度命中不得引用图外工具或空触发词
    match = graph.get("match") or {}
    triggers = [str(x).strip() for x in (match.get("explicit_triggers") or []) if str(x).strip()]
    intent_tools = [str(x).strip() for x in (match.get("intent_tools") or []) if str(x).strip()]
    graph_tools = {
        str(node.get("tool") or "").strip()
        for node in raw_nodes
        if str(node.get("kind") or "") == "tool"
    }
    if not triggers:
        errors.append("SOP 命中规则缺少 explicit_triggers")
    if not intent_tools or not set(intent_tools) <= graph_tools:
        errors.append(f"SOP 命中规则 intent_tools 非法或不在图内工具集合: {intent_tools}")

    return {
        "id": gid,
        "valid": not errors,
        "errors": errors,
        "topological_order": order,
        "required_node_ids": required,
        "parallel_groups": parallel_groups,
        "node_count": len(nodes),
        "edge_count": len(edges),
        "data_flow_closed": not any("G3" in err for err in errors),
        "pass_criteria_decidable": not any("G4" in err for err in errors),
        "match_rules": {"explicit_triggers": triggers, "intent_tools": sorted(set(intent_tools))},
        "enforcement_mode": _ENFORCEMENT_MODE,
        "runtime_enforced": False,
    }


def plan_sop(graph: Mapping[str, Any], executed_nodes: Iterable[str]) -> dict[str, Any]:
    """只读覆盖性规划：给出已覆盖度、缺失必需节点、就绪节点与可达子图摘要（不执行任何动作）。"""
    nodes = _node_map(graph)
    executed = {str(x) for x in executed_nodes if str(x) in nodes}
    predecessors: dict[str, set[str]] = {nid: set() for nid in nodes}
    successors: dict[str, set[str]] = {nid: set() for nid in nodes}
    edges: list[tuple[str, str]] = []
    for edge in graph.get("edges") or []:
        src, dst = str(edge.get("from") or ""), str(edge.get("to") or "")
        if src in nodes and dst in nodes:
            predecessors[dst].add(src)
            successors[src].add(dst)
            edges.append((src, dst))
    ready = sorted(nid for nid, preds in predecessors.items() if nid not in executed and preds <= executed)
    missing = [nid for nid in (graph.get("required_node_ids") or []) if nid not in executed]
    groups: dict[str, list[str]] = {}
    for nid, node in nodes.items():
        group = str(node.get("parallel_group") or "").strip()
        if group:
            groups.setdefault(group, []).append(nid)

    # 渐进披露只读 schema：仅暴露当前可达子图与节点摘要，不加载全量工具结果、不改编排器。
    reachable: set[str] = set()
    queue = deque(ready)
    while queue:
        current = queue.popleft()
        if current in reachable:
            continue
        reachable.add(current)
        queue.extend(sorted(successors[current] - reachable))
    subgraph_edges = [{"from": src, "to": dst} for src, dst in edges if src in reachable and dst in reachable]
    max_chars = 120
    node_summaries = {
        nid: {
            "id": nid,
            "kind": str(nodes[nid].get("kind") or ""),
            "tool": str(nodes[nid].get("tool") or ""),
            "parallel_group": str(nodes[nid].get("parallel_group") or ""),
            "pass_criteria_predicate": str(nodes[nid].get("pass_criteria_predicate") or ""),
            "inputs": sorted(_declared_keys(nodes[nid], "inputs")),
            "outputs": sorted(_declared_keys(nodes[nid], "outputs")),
            "preconditions_excerpt": str(nodes[nid].get("preconditions") or "")[:max_chars],
            "pass_criteria_excerpt": str(nodes[nid].get("pass_criteria") or "")[:max_chars],
        }
        for nid in sorted(reachable)
    }
    return {
        "sop_id": str(graph.get("id") or ""),
        "executed_nodes": sorted(executed),
        "coverage_complete": not missing,
        "missing_required_nodes": missing,
        "ready_nodes": ready,
        "unmet_predecessors": {
            nid: sorted(preds - executed)
            for nid, preds in predecessors.items()
            if nid not in executed and preds - executed
        },
        "parallel_ready_groups": {
            group: sorted(nid for nid in members if nid in ready)
            for group, members in groups.items()
            if any(nid in ready for nid in members)
        },
        "reachable_subgraph": {
            "node_ids": sorted(reachable),
            "edges": subgraph_edges,
            "node_count": len(reachable),
            "edge_count": len(subgraph_edges),
        },
        "node_summaries": node_summaries,
        "progressive_disclosure": {
            "schema_only": True,
            "enabled": False,
            "orchestrator_behavior_unchanged": True,
            "runtime_enforced": False,
            "max_summary_chars": max_chars,
            "context_growth_policy": "one_node_summary_per_node_no_full_tool_results",
        },
        "enforcement_mode": _ENFORCEMENT_MODE,
        "runtime_enforced": False,
        "graph_contract_scope": _GRAPH_CONTRACT_SCOPE,
        "disclosure": (
            "SOP 图仅做事前静态校验与只读覆盖性规划，运行时不强制主 Agent 沿图执行；"
            "可达子图与节点摘要为渐进披露只读 schema，不改变编排器上下文和执行顺序；"
            "不替代人工审批，也不改变发布门禁。"
        ),
    }


def validate_all_sop_graphs(
    registered_tools: Iterable[str],
    path: Path | None = None,
) -> dict[str, Any]:
    """启动时校验全部 SOP 图；任一失效即 valid=False（由调用方 fail-closed）。"""
    cfg, graphs = load_sop_graphs(path)
    results = [
        validate_sop_graph(
            graph, registered_tools,
            gate_kinds=cfg.get("gate_kinds"),
            predicate_kinds=cfg.get("pass_criteria_predicates"),
        )
        for graph in graphs
    ]
    return {
        "version": cfg.get("version"),
        "valid": all(item["valid"] for item in results),
        "sops": results,
        "errors": [f"{item['id']}: {err}" for item in results for err in item["errors"]],
        "enforcement_mode": _ENFORCEMENT_MODE,
        "runtime_enforced": False,
        "graph_contract_scope": _GRAPH_CONTRACT_SCOPE,
        "static_gates": ["G1_dependency_acyclic", "G2_tool_exists", "G3_data_flow_closed", "G4_pass_criteria_decidable"],
    }
