from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DDL_PATH = ROOT.parent / "release" / "WMS-AI-AllInOne" / "database" / "extra" / "wms_ai_rollback_outbox.sql"


def main() -> int:
    errors: list[str] = []
    cfg = yaml.safe_load((ROOT / "config" / "execution.yaml").read_text(encoding="utf-8")) or {}
    outbox_cfg = ((cfg.get("sql") or {}).get("rollback_outbox") or {})
    table = str(outbox_cfg.get("table") or "")
    if "enabled" in outbox_cfg:
        errors.append("rollback_outbox 不得提供 enabled 关闭开关（fail-closed）")
    if not table:
        errors.append("config/execution.yaml 缺少 sql.rollback_outbox.table")

    module_src = (ROOT / "app" / "audit" / "rollback_outbox.py").read_text(encoding="utf-8")
    const_match = re.search(r'^OUTBOX_TABLE\s*=\s*"([^"]+)"', module_src, re.M)
    if not const_match or const_match.group(1) != table:
        errors.append("OUTBOX_TABLE 与 config/execution.yaml 表名不一致")

    if not DDL_PATH.is_file():
        errors.append(f"缺少业务库 DDL 脚本: {DDL_PATH}")
    else:
        ddl = DDL_PATH.read_text(encoding="utf-8")
        if not re.search(rf"CREATE TABLE IF NOT EXISTS `{re.escape(table)}`", ddl):
            errors.append("DDL 表名与配置不一致或非幂等")
        for token in ("uk_suggestion_action", "`suggestion_id`", "`action`", "`payload_json`",
                      "`status`", "`attempts`", "`last_error`", "`created_at`", "`delivered_at`"):
            if token not in ddl:
                errors.append(f"DDL 缺少必需元素: {token}")

    store_src = (ROOT / "app" / "audit" / "store.py").read_text(encoding="utf-8")
    tree = ast.parse(store_src)
    rollback_fn = next(
        (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "rollback"),
        None,
    )
    if rollback_fn is None:
        errors.append("AuditStore.rollback 不存在")
    else:
        calls = [
            n.func.attr if isinstance(n.func, ast.Attribute) else n.func.id
            for n in ast.walk(rollback_fn)
            if isinstance(n, ast.Call) and isinstance(n.func, (ast.Attribute, ast.Name))
        ]
        if "claim_rollback" not in calls:
            errors.append("rollback 未调用 claim_rollback 写入业务库幂等占位")
        if "_deliver_rollback" not in calls:
            errors.append("rollback 未通过 _deliver_rollback 投递审计库")
        if "drain_rollback_outbox" not in store_src:
            errors.append("缺少 drain_rollback_outbox 中继入口")
        if 'business_kwargs["autocommit"] = False' not in store_src:
            errors.append("业务库连接未显式关闭 autocommit")
        # 顺序硬断言：claim_rollback 必须先于 business.commit()
        src_lines = store_src.splitlines()[rollback_fn.lineno - 1: rollback_fn.end_lineno]
        claim_line = next((i for i, s in enumerate(src_lines) if "claim_rollback(" in s), -1)
        commit_line = next((i for i, s in enumerate(src_lines) if "business.commit()" in s), -1)
        deliver_line = next((i for i, s in enumerate(src_lines) if "self._deliver_rollback(" in s), -1)
        if not (0 <= claim_line < commit_line < deliver_line):
            errors.append("rollback 顺序违反路径 A：必须 claim_rollback → business.commit → _deliver_rollback")

    relay = ROOT / "scripts" / "drain_rollback_outbox.py"
    if not relay.is_file() or "drain_rollback_outbox(" not in relay.read_text(encoding="utf-8"):
        errors.append("缺少独立中继 CLI scripts/drain_rollback_outbox.py")

    test_file = ROOT / "tests" / "test_round90_rollback_outbox.py"
    if not test_file.is_file():
        errors.append("缺少崩溃注入真值表 tests/test_round90_rollback_outbox.py")
    else:
        test_src = test_file.read_text(encoding="utf-8")
        for name in ("crash_after_business_commit", "crash_before_business_commit", "audit_delivery_failure"):
            if name not in test_src:
                errors.append(f"崩溃注入真值表缺少场景: {name}")

    if errors:
        for error in errors:
            print(f"[rollback-outbox] FAIL: {error}")
        return 1
    print("[rollback-outbox] PASS (路径A：业务库本地幂等占位+快照回写 / outbox至少一次投递 / 无关闭开关)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
