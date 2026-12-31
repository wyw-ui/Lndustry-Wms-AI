"""EP1 可达子图摘要的编排器可选消费数据通路（第99轮，默认关闭）。

回应「context_projection 仍是只读披露、图引导执行未运行时生效」的结构性上限：
- 提供编排器可消费的渐进披露摘要数据通路，默认 off，零行为变化；
- 双闸门：环境变量 `WMS_EP1_CONTEXT_CHANNEL=consume_summary` + 配置
  `ep1_context_channel.enabled=true` 才进入消费模式；非法模式 fail-closed；
- 消费模式仅生成并回传结构化投影诊断，**绝不改变发给 LLM 的 messages、
  绝不裁剪工具结果、绝不启用运行时强制**；
- `ep1_orchestrator_integrated=false`、`runtime_enforced=false`、
  `production_adoption_allowed=false` 保持不变：真正 EP1 运行时集成仍需
  U1~U5 影子样本（≥2 周、≥50 命中、误拦率 ≤5%、业务专家签字）与 EP2 截断风险评审。
"""
from __future__ import annotations

import os
from typing import Any, Mapping, Sequence

from .context_projection import project_progressive_context
from .sop_graph import load_sop_graphs

ENV_VAR = "WMS_EP1_CONTEXT_CHANNEL"
VALID_MODES = frozenset({"off", "observe_only", "consume_summary"})
DEFAULT_CONFIG: dict[str, Any] = {"ep1_context_channel": {"enabled": False}}


def _load_config(config: Mapping[str, Any] | None) -> Mapping[str, Any]:
    if config is not None:
        return config
    try:
        from ...config.loader import load_config  # noqa: PLC0415

        loaded = load_config("agent_quality_eval.yaml")
        return loaded if isinstance(loaded, Mapping) else DEFAULT_CONFIG
    except Exception:  # noqa: BLE001 - 配置不可读时保守默认关闭
        return DEFAULT_CONFIG


def _executed_node_ids(graph: Mapping[str, Any], executed: Sequence[Mapping[str, Any]]) -> list[str]:
    """按真实节点 tool 声明映射已执行工具到 SOP 节点 id，禁止虚构节点。"""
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


def ep1_context_channel(
    executed: Sequence[Mapping[str, Any]] | None = None,
    *,
    mode: str | None = None,
    env: Mapping[str, str] | None = None,
    config: Mapping[str, Any] | None = None,
    graph: Mapping[str, Any] | None = None,
) -> dict[str, Any] | None:
    """返回编排器可选消费的 EP1 数据通路诊断；默认 off 时返回 None（零行为变化）。"""
    env_map = os.environ if env is None else env
    requested = mode if mode is not None else str(env_map.get(ENV_VAR, "off"))
    out: dict[str, Any] = {
        "method": "ep1_progressive_context_optional_data_channel",
        "evidence_layer": "L1",
        "env_var": ENV_VAR,
        "requested_mode": requested,
        "effective_mode": "off",
        "channel_status": "disabled_by_default",
        "orchestrator_messages_unchanged": True,
        "orchestrator_context_consumed": False,
        "ep1_orchestrator_integrated": False,
        "runtime_enforced": False,
        "production_adoption_allowed": False,
        "auto_approval_allowed": False,
        "decision_usable": False,
        "release_allowed": False,
        "upgrade_ready": False,
        "evidence_chain_eligible": False,
        "requires_confirmation": True,
        "site_unlock_prerequisites": [
            "U1~U5 影子样本（≥2 周、≥50 真实命中、人工复核误拦率 ≤5%、业务专家签字）",
            "EP1 编排器运行时强制集成与 EP2 上下文截断风险现场评审",
        ],
    }
    if requested == "off":
        return None
    if requested not in VALID_MODES:
        return {**out, "channel_status": "invalid_mode_fail_closed"}
    cfg = _load_config(config)
    ep1_cfg = cfg.get("ep1_context_channel") or {}
    if requested == "consume_summary" and not bool(ep1_cfg.get("enabled", False)):
        return {**out, "channel_status": "blocked_by_config_gate"}
    effective = "consume_summary" if requested == "consume_summary" else "observe_only"
    try:
        selected_graph = graph
        if selected_graph is None:
            _cfg, sops = load_sop_graphs()
            if not sops:
                return {**out, "channel_status": "unavailable_sop_graph"}
            selected_graph = sops[0]
        projection = project_progressive_context(
            selected_graph, _executed_node_ids(selected_graph, list(executed or [])),
            {str(c.get("id") or c.get("tool") or idx): c.get("result")
             for idx, c in enumerate(executed or [])},
        )
    except Exception as exc:  # noqa: BLE001 - 数据通路故障一律 fail-closed
        return {**out, "channel_status": "projection_error", "error": str(exc)}
    return {
        **out,
        "effective_mode": effective,
        "channel_status": "optional_channel_ready_l1_only",
        "sop_graph_selection": "default_first_graph_l1_probe" if graph is None else "caller_provided_graph",
        "projection": projection,
        "disclosure": (
            "EP1 可选数据通路：生成可达子图与每节点摘要投影供编排器未来消费；"
            "本轮绝不改变发给 LLM 的 messages、不裁剪工具结果、不启用运行时强制。"
        ),
    }
