"""SOP 有向无环图契约（路径一）：静态校验与只读覆盖性规划。

- 真源：config/sop_graphs.yaml；节点工具必须已在 ToolRegistry 注册，禁止虚构节点或工具。
- 只读：本模块只做图校验与规划，不执行工具、不调用 LLM、不写审计库、不扩大单账号权限。
- fail-closed：任何环、悬空边、未注册工具、必需节点不可达、声明缺失均判 valid=False。
"""
from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any, Iterable, Mapping

import yaml

_ROOT = Path(__file__).resolve().parents[2]
_GRAPH_PATH = _ROOT / "config" / "sop_graphs.yaml"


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
) -> dict[str, Any]:
    """静态证明一个 SOP 图可执行且覆盖全部必需节点；任一不变量破坏即 fail-closed。"""
    tools = set(registered_tools)
    kinds = set(gate_kinds or ("tool", "twin_gate", "audit_gate"))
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

    return {
        "id": gid,
        "valid": not errors,
        "errors": errors,
        "topological_order": order,
        "required_node_ids": required,
        "parallel_groups": parallel_groups,
        "node_count": len(nodes),
        "edge_count": len(edges),
    }


def plan_sop(graph: Mapping[str, Any], executed_nodes: Iterable[str]) -> dict[str, Any]:
    """只读覆盖性规划：给出已覆盖度、缺失必需节点与当前就绪节点（不执行任何动作）。"""
    nodes = _node_map(graph)
    executed = {str(x) for x in executed_nodes if str(x) in nodes}
    predecessors: dict[str, set[str]] = {nid: set() for nid in nodes}
    for edge in graph.get("edges") or []:
        src, dst = str(edge.get("from") or ""), str(edge.get("to") or "")
        if src in nodes and dst in nodes:
            predecessors[dst].add(src)
    ready = [nid for nid, preds in predecessors.items() if nid not in executed and preds <= executed]
    missing = [nid for nid in (graph.get("required_node_ids") or []) if nid not in executed]
    groups: dict[str, list[str]] = {}
    for nid, node in nodes.items():
        group = str(node.get("parallel_group") or "").strip()
        if group:
            groups.setdefault(group, []).append(nid)
    return {
        "sop_id": str(graph.get("id") or ""),
        "executed_nodes": sorted(executed),
        "coverage_complete": not missing,
        "missing_required_nodes": missing,
        "ready_nodes": sorted(ready),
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
    }


def validate_all_sop_graphs(
    registered_tools: Iterable[str],
    path: Path | None = None,
) -> dict[str, Any]:
    """启动时校验全部 SOP 图；任一失效即 valid=False（由调用方 fail-closed）。"""
    cfg, graphs = load_sop_graphs(path)
    results = [
        validate_sop_graph(graph, registered_tools, gate_kinds=cfg.get("gate_kinds"))
        for graph in graphs
    ]
    return {
        "version": cfg.get("version"),
        "valid": all(item["valid"] for item in results),
        "sops": results,
        "errors": [f"{item['id']}: {err}" for item in results for err in item["errors"]],
    }
