"""写工具/写端点副作用分级契约门禁（第 55 轮 P0-2）。

交叉断言：
- config/write_tool_contract.yaml 必填字段与枚举完整；
- 与 app/audit/executor.py 的 ALLOWED_EXECUTION_CONTRACT_REFS / FORBIDDEN_EXECUTION_REASONS 一致；
- 与 config/api-contract.json::executionMappings 与 config/execution*.yaml 一致；
- refreshTotal 禁止自动重试、禁止出现在执行映射；
- AI 侧 27 个工具全部 read_only=True，写操作占位全部 enabled=false。
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path
from typing import Any

import yaml

AGENT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AGENT_ROOT))

from app.audit.executor import (  # noqa: E402
    ALLOWED_EXECUTION_CONTRACT_REFS,
    FORBIDDEN_EXECUTION_REASONS,
)

CONTRACT_FILE = AGENT_ROOT / "config" / "write_tool_contract.yaml"
API_CONTRACT = AGENT_ROOT / "config" / "api-contract.json"
EXECUTION_YAML = AGENT_ROOT / "config" / "execution.yaml"
EXECUTION_REALTIME_YAML = AGENT_ROOT / "config" / "execution.api_realtime.yaml"
TOOLS_DIR = AGENT_ROOT / "app" / "tools"


def _refs_in_execution_yaml(path: Path) -> set[str]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    refs: set[str] = set()
    api = data.get("api") or {}
    for ep in (api.get("endpoints") or {}).values():
        if isinstance(ep, dict) and ep.get("contract_ref"):
            refs.add(str(ep["contract_ref"]))
    return refs


def _static_tool_readonly_check() -> list[str]:
    """AST 静态断言：工具定义不得声明 read_only=False，写操作占位不得 enabled=True。"""
    failures: list[str] = []
    for path in sorted(TOOLS_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id == "ToolDefinition":
                    for kw in node.keywords:
                        if kw.arg == "read_only" and isinstance(kw.value, ast.Constant) and kw.value.value is False:
                            failures.append(f"{path.name}:{node.lineno} 声明了 read_only=False 的 AI 工具")
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "WRITE_TOOL_STUBS" and isinstance(node.value, ast.Dict):
                        for key, value in zip(node.value.keys, node.value.values):
                            label = getattr(key, "value", "?")
                            if isinstance(value, ast.Dict):
                                for k, v in zip(value.keys, value.values):
                                    if getattr(k, "value", "") == "enabled" and isinstance(v, ast.Constant) and v.value is True:
                                        failures.append(f"{path.name}: 写工具占位 {label} enabled=true")
    return failures


def check() -> list[str]:
    spec = yaml.safe_load(CONTRACT_FILE.read_text(encoding="utf-8")) or {}
    api_contract = json.loads(API_CONTRACT.read_text(encoding="utf-8"))
    endpoints = spec.get("endpoints") or {}
    required = list(spec.get("required_fields") or [])
    levels = set((spec.get("side_effect_levels") or {}).keys())
    failures: list[str] = []

    if not required or not levels:
        failures.append("write_tool_contract.yaml 缺少 required_fields 或 side_effect_levels")
    if spec.get("all_ai_tools_read_only") is not True:
        failures.append("all_ai_tools_read_only 必须为 true")

    for name, row in endpoints.items():
        if not isinstance(row, dict):
            failures.append(f"端点 {name} 声明不是映射")
            continue
        missing = [f for f in required if f not in row or row[f] is None]
        if missing:
            failures.append(f"端点 {name} 缺少必填字段：{missing}")
        if row.get("side_effect_level") not in levels:
            failures.append(f"端点 {name} 的 side_effect_level 非法：{row.get('side_effect_level')}")
        if row.get("forbidden_for_ai") is True and not row.get("forbidden_reason"):
            failures.append(f"端点 {name} 标记 forbidden_for_ai 但缺少 forbidden_reason")
        if row.get("timezone") != "WMS_DECISION_TIMEZONE":
            failures.append(f"端点 {name} 必须声明 timezone=WMS_DECISION_TIMEZONE")
        if set(row.get("scope_required") or []) != {"warehouse_codes", "user_id", "roles"}:
            failures.append(f"端点 {name} 的 scope_required 必须包含 warehouse_codes/user_id/roles")

    allowed = set(ALLOWED_EXECUTION_CONTRACT_REFS)
    forbidden = set(FORBIDDEN_EXECUTION_REASONS)
    declared_allowed = {k for k, v in endpoints.items() if v.get("forbidden_for_ai") is False}
    declared_forbidden = {k for k, v in endpoints.items() if v.get("forbidden_for_ai") is True}
    if declared_allowed != allowed:
        failures.append(f"允许执行端点集合漂移：契约={sorted(declared_allowed)} 执行器={sorted(allowed)}")
    if declared_forbidden != forbidden:
        failures.append(f"禁止执行端点集合漂移：契约={sorted(declared_forbidden)} 执行器={sorted(forbidden)}")
    for name, reason in FORBIDDEN_EXECUTION_REASONS.items():
        row = endpoints.get(name) or {}
        if row.get("forbidden_reason") != reason:
            failures.append(f"禁止端点 {name} 的 forbidden_reason 与 executor 真源不一致")

    mappings = (api_contract.get("executionMappings") or {})
    for suggestion_type, mapping in mappings.items():
        target = mapping.get("wmsEndpoint")
        if target not in endpoints:
            failures.append(f"执行映射 {suggestion_type} 的目标 {target} 未在写工具契约登记")
        else:
            row = endpoints[target]
            if row.get("forbidden_for_ai"):
                failures.append(f"执行映射 {suggestion_type} 指向禁止端点 {target}")
            if not mapping.get("businessWrite") or not mapping.get("idempotency"):
                failures.append(f"执行映射 {suggestion_type} 缺少 businessWrite 或 idempotency 口径")

    for label, path in (("execution.yaml", EXECUTION_YAML), ("execution.api_realtime.yaml", EXECUTION_REALTIME_YAML)):
        for ref in _refs_in_execution_yaml(path):
            if ref not in endpoints:
                failures.append(f"{label} 引用了未登记写契约的端点 {ref}")
            elif endpoints[ref].get("forbidden_for_ai"):
                failures.append(f"{label} 引用了禁止端点 {ref}")

    refresh = endpoints.get("wmsInventory.refreshTotal") or {}
    if (
        refresh.get("side_effect_level") != "non_idempotent_overwrite"
        or refresh.get("idempotent") is not False
        or refresh.get("retry_policy") != "never_auto_retry"
        or refresh.get("forbidden_for_ai") is not True
    ):
        failures.append("refreshTotal 必须标注 non_idempotent_overwrite/idempotent=false/never_auto_retry/forbidden_for_ai=true")

    exec_cfg = yaml.safe_load(EXECUTION_YAML.read_text(encoding="utf-8")) or {}
    idem_refs = set(((exec_cfg.get("api") or {}).get("idempotency") or {}).get("apply_contract_refs") or [])
    if "wmsAiExecution.create" not in idem_refs:
        failures.append("wmsAiExecution.create 必须纳入 execution.yaml.api.idempotency.apply_contract_refs")

    failures.extend(_static_tool_readonly_check())
    return failures


def main() -> int:
    failures = check()
    if failures:
        for item in failures:
            print(f"[write-tool-contract] FAIL: {item}", file=sys.stderr)
        return 1
    print(
        f"[write-tool-contract] PASS: {len((yaml.safe_load(CONTRACT_FILE.read_text(encoding='utf-8')) or {}).get('endpoints') or {})} "
        f"个写端点分级完整（允许 {len(ALLOWED_EXECUTION_CONTRACT_REFS)} / 禁止 {len(FORBIDDEN_EXECUTION_REASONS)}）；"
        "refreshTotal 禁自动重试；AI 工具全只读"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
