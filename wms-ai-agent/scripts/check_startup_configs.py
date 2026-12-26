#!/usr/bin/env python3
"""第 42 轮 P3-A：按 app/main.py 的真实启动参数复核 21 份配置一致性。

此前文档中的「errors=0, warnings=0」来自无参调用 validate_startup_configs()，
会跳过实体↔适配器表、意图护栏↔工具注册表等依赖启动上下文的检查；本脚本与
main.py lifespan 使用同一组参数，避免用「空参数口径」伪装成「启动口径」。
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters.sql_adapter import SqlAdapter  # noqa: E402
from app.config import load_adapter  # noqa: E402
from app.config_validation import validate_startup_configs  # noqa: E402
from app.tools.reconciliation_tools import register_reconciliation_tools  # noqa: E402
from app.tools.algorithm_tools import register_algorithm_tools  # noqa: E402
from app.tools.entity_tools import register_entity_tools  # noqa: E402
from app.tools.inventory_tools import build_inventory_tools  # noqa: E402
from app.tools.intelligence_tools import register_intelligence_tools  # noqa: E402
from app.tools.opcua_tools import register_opcua_tools  # noqa: E402
from app.tools.simulation_tools import register_simulation_tools  # noqa: E402
from app.tools import wms_backend_tools  # noqa: E402


def startup_result() -> dict:
    adapter_config = load_adapter()
    adapter = SqlAdapter(adapter_config)
    registry = register_intelligence_tools(
        register_algorithm_tools(build_inventory_tools(adapter), adapter), adapter
    )
    registry = register_entity_tools(registry, adapter.connection_kwargs)
    registry = wms_backend_tools.register_wms_backend_tools(registry)
    registry = register_opcua_tools(registry)
    registry = register_simulation_tools(registry, adapter)
    registry = register_reconciliation_tools(registry, adapter, store_getter=lambda: None)
    return validate_startup_configs(
        adapter_tables=(getattr(adapter_config, "tables", None) or {}),
        tool_names=registry.names(),
        guard_names={
            "has_hallucinated_number", "has_hallucinated_entity",
            "has_contradictory_status", "has_contradictory_order_status",
            "has_hallucinated_context", "has_hallucinated_binding",
            "has_hallucinated_warehouse_binding", "suspects_injection",
        },
    )


def main() -> int:
    result = startup_result()
    no_arg = validate_startup_configs()
    print(json.dumps({
        "startup_scope": {
            "checked_count": result["checked_count"],
            "errors": len(result["errors"]),
            "warnings": len(result["warnings"]),
            "warning_details": result["warnings"],
        },
        "no_arg_scope": {
            "checked_count": no_arg["checked_count"],
            "errors": len(no_arg["errors"]),
            "warnings": len(no_arg["warnings"]),
        },
        "ok": result["ok"],
    }, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
