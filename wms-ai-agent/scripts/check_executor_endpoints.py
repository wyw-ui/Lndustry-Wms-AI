"""P1-8 CI 门禁：新增执行器端点必须登记黑名单/白名单分类。

用法：python scripts/check_executor_endpoints.py
退出码 0=通过；1=发现未分类或高危端点。启动配置校验复用同一函数。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.audit.executor import (  # noqa: E402
    ALLOWED_EXECUTION_CONTRACT_REFS,
    FORBIDDEN_EXECUTION_CONTRACT_REFS,
    check_endpoint_classification,
)


def _walk_refs(node: Any) -> list[str]:
    refs: list[str] = []
    if isinstance(node, dict):
        if "contract_ref" in node:
            refs.append(str(node["contract_ref"]))
        for value in node.values():
            refs.extend(_walk_refs(value))
    elif isinstance(node, list):
        for item in node:
            refs.extend(_walk_refs(item))
    return refs


def check_executor_endpoints(config_dir: Path | None = None) -> dict[str, Any]:
    root = config_dir or (ROOT / "config")
    errors = check_endpoint_classification(root)
    checked: list[str] = []
    for path in sorted(root.glob("execution*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for ref in dict.fromkeys(_walk_refs(data)):
            checked.append(f"{path.name}:{ref}")
    return {
        "ok": not errors,
        "checked_count": len(checked),
        "checked": checked,
        "allowed_write_refs": sorted(ALLOWED_EXECUTION_CONTRACT_REFS),
        "forbidden_refs": sorted(FORBIDDEN_EXECUTION_CONTRACT_REFS),
        "errors": errors,
    }


if __name__ == "__main__":
    outcome = check_executor_endpoints()
    print(json.dumps(outcome, ensure_ascii=False, indent=2))
    raise SystemExit(0 if outcome["ok"] else 1)
