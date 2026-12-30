from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.audit.config import load_audit_schema, load_execution_config  # noqa: E402
from app.audit.store import AuditStore  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="路径 A 事务性发件箱中继：至少一次投递业务库 pending outbox 到审计库"
    )
    parser.add_argument("--limit", type=int, default=None, help="单批最大投递条数（1~500）")
    args = parser.parse_args()

    schema = load_audit_schema()
    execution_config = load_execution_config()
    store = AuditStore(schema)
    result = store.drain_rollback_outbox(execution_config, limit=args.limit)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
