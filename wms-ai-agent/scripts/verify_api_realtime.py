"""方案 A 真回写验证：SM2 登录 -> 库存快照 -> 审批 -> refreshTotal -> 快照对比 -> 清理。

可重复运行：脚本只删除自己创建的建议记录及其审计日志，不碰其他数据。
真实后端与 AI 服务必须已在运行；本脚本不启动任何服务。
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import httpx  # noqa: E402
import pymysql  # noqa: E402

from app.audit.config import ExecutionConfig, load_audit_schema  # noqa: E402
from app.audit.executor import ApiExecutor  # noqa: E402
from app.audit.service import ApprovalService  # noqa: E402
from app.audit.store import AuditStore  # noqa: E402
from app.config import BASE_DIR as APP_BASE, load_dotenv  # noqa: E402

REPORT_DIR = APP_BASE.parent / ".agent-runs" / "2026-12-07" / "task-007"
SM2_PUBLIC_KEY = (
    "0484C7466D950E120E5ECE5DD85D0C90EAA85081A3A2BD7C57AE6DC822EFCCBD66620C67B01"
    "03FC8DD280E36C3B282977B722AAEC3C56518EDCEBAFB72C5A05312"
)
SM2_JS = (
    "const {sm2}=require('sm-crypto-v2'); "
    f"console.log(sm2.doEncrypt('123456','{SM2_PUBLIC_KEY}',1))"
)
LOGIN_URL = "http://127.0.0.1:5005/api/sysAuth/login"
PAGE_URL = "http://127.0.0.1:5005/api/wmsInventory/page"


def log(step: str, value: Any) -> None:
    print(f"[{step}] {json.dumps(value, ensure_ascii=False, default=str, indent=2)}")


def sm2_password() -> str:
    proc = subprocess.run(
        ["node", "-e", SM2_JS],
        cwd=APP_BASE.parent / "Web",
        capture_output=True,
        text=True,
        check=True,
    )
    password = proc.stdout.strip()
    if not password:
        raise RuntimeError(f"SM2 加密无输出: {proc.stderr}")
    return password


def login() -> str:
    with httpx.Client(trust_env=False, timeout=30) as client:
        response = client.post(
            LOGIN_URL,
            json={
                "account": "superAdmin.NET",
                "password": sm2_password(),
                "codeId": 0,
                "code": "",
            },
        )
        body = response.json()
    if str(body.get("code")) != "200":
        raise RuntimeError(f"登录失败: code={body.get('code')} message={body.get('message')}")
    token = str((body.get("result") or {}).get("accessToken") or "")
    if not token:
        raise RuntimeError("登录未返回 accessToken")
    log("STEP1_LOGIN", {"http_status": response.status_code, "code": body["code"], "token_prefix": token[:24]})
    return token


def read_only_api_check(token: str) -> None:
    with httpx.Client(trust_env=False, timeout=30) as client:
        response = client.get(
            PAGE_URL,
            params={"Page": 1, "PageSize": 2},
            headers={"Authorization": f"Bearer {token}"},
        )
        body = response.json()
    result = body.get("result") or {}
    log(
        "STEP2_READONLY_API",
        {"http_status": response.status_code, "code": body.get("code"), "total": result.get("total")},
    )
    if str(body.get("code")) != "200" or result.get("total") is None:
        raise RuntimeError(f"只读接口校验失败: {body}")


def inventory_snapshot() -> dict[str, Any]:
    connection = pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=os.environ["DB_NAME"],
        charset="utf8mb4",
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, qty, update_time FROM wms_inventory ORDER BY id"
            )
            rows = [
                {"id": int(row[0]), "qty": str(row[1]), "update_time": str(row[2])}
                for row in cursor.fetchall()
            ]
            cursor.execute(
                "SELECT SUM(qty), MAX(update_time), COUNT(*) FROM wms_inventory"
            )
            total, last_update, count = cursor.fetchone()
        return {
            "captured_at": datetime.now().isoformat(timespec="seconds"),
            "row_count": int(count),
            "sum_qty": str(total),
            "max_update_time": str(last_update),
            "rows": rows,
        }
    finally:
        connection.close()


def audit_root_kwargs() -> dict[str, Any]:
    return {
        "host": os.environ["DB_HOST"],
        "port": int(os.environ["DB_PORT"]),
        "user": os.environ["DB_ROOT_USER"],
        "password": os.environ["DB_ROOT_PASSWORD"],
        "charset": "utf8mb4",
        "autocommit": True,
    }


def cleanup_suggestion(suggestion_id: int, database: str) -> None:
    connection = pymysql.connect(**{**audit_root_kwargs(), "database": database})
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM ai_approval_log WHERE suggestion_id = %s", (suggestion_id,)
            )
            logs = cursor.rowcount
            cursor.execute("DELETE FROM ai_suggestion WHERE id = %s", (suggestion_id,))
            rows = cursor.rowcount
        log("STEP8_CLEANUP", {"suggestion_id": suggestion_id, "logs_deleted": logs, "suggestions_deleted": rows})
    finally:
        connection.close()


def main() -> None:
    load_dotenv()
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    token = login()
    os.environ["WMS_API_TOKEN"] = token
    read_only_api_check(token)

    before = inventory_snapshot()
    (REPORT_DIR / "api-realtime-before.json").write_text(
        json.dumps(before, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    log(
        "STEP3_BEFORE_SNAPSHOT",
        {
            "row_count": before["row_count"],
            "sum_qty": before["sum_qty"],
            "max_update_time": before["max_update_time"],
            "backup": str(REPORT_DIR / "api-realtime-before.json"),
        },
    )

    schema = load_audit_schema()
    store = AuditStore(schema)
    config = ExecutionConfig.from_yaml(
        APP_BASE / "config" / "execution.api_realtime.yaml"
    )
    if config.mode != "api":
        raise RuntimeError("联调配置 mode 不是 api")
    service = ApprovalService(
        store=store,
        executor=ApiExecutor(config),
        execution_mode="api",
        adapter="admin_net_wms",
        agent_mode="native",
        statuses=schema.statuses,
    )
    suggestion_id = 0
    try:
        created = asyncio.run(
            service.create(
                suggestion_type="suggest_replenishment",
                input_params={"warehouseId": 0},
                content={"source": "api_realtime_verify", "note": "方案A幂等重算"},
            )
        )
        suggestion_id = int(created["id"])
        log(
            "STEP4_PENDING",
            {"id": suggestion_id, "suggestion_type": created["suggestion_type"], "status": created["status"]},
        )
        approved = asyncio.run(
            service.approve(
                suggestion_id, "api-realtime-verify", "方案A真回写验证"
            )
        )
        final, execution = approved["suggestion"], approved["execution"]
        log(
            "STEP5_EXECUTE",
            {
                "status": final["status"],
                "execution_result": execution,
                "execution_mode": final.get("execution_mode"),
            },
        )
        if execution["status"] != "executed" or execution["detail"].get("body_code") != 200:
            raise RuntimeError(f"执行未成功: {execution}")
        if "refreshTotal" not in execution["detail"].get("url", ""):
            raise RuntimeError(f"URL 不是真实接口: {execution['detail'].get('url')}")

        after = inventory_snapshot()
        (REPORT_DIR / "api-realtime-after.json").write_text(
            json.dumps(after, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )
        before_map = {row["id"]: row for row in before["rows"]}
        after_map = {row["id"]: row for row in after["rows"]}
        changed = [
            {"id": row_id, "before": before_map[row_id], "after": after_map[row_id]}
            for row_id in sorted(before_map)
            if row_id in after_map and before_map[row_id]["qty"] != after_map[row_id]["qty"]
        ]
        affected = int(execution["detail"].get("response_result") or 0)
        log(
            "STEP6_SNAPSHOT_COMPARE",
            {
                "api_affected_rows": affected,
                "before": {"sum_qty": before["sum_qty"], "max_update_time": before["max_update_time"], "row_count": before["row_count"]},
                "after": {"sum_qty": after["sum_qty"], "max_update_time": after["max_update_time"], "row_count": after["row_count"]},
                "changed_rows": changed,
                "conclusion": "幂等重算无数据变化" if affected == 0 else f"重算更新 {affected} 行",
            },
        )
        if affected > 0 and not changed:
            raise RuntimeError("API 报告有更新行，但库存快照无变化")
        if affected == 0 and changed:
            raise RuntimeError("API 报告 0 行更新，但库存快照有变化")

        logs = asyncio.run(service.log(suggestion_id))
        log(
            "STEP7_AUDIT",
            {
                "suggestion_id": suggestion_id,
                "status": final["status"],
                "execution_result_status": (final.get("execution_result") or {}).get("status"),
                "business_write": (final.get("execution_result") or {}).get("detail", {}).get("business_write"),
                "actions": [item["action"] for item in logs],
                "logs": logs,
            },
        )
        actions = [item["action"] for item in logs]
        if final["status"] != "executed" or not {"create", "approve", "execute"} <= set(actions):
            raise RuntimeError("审计状态机或日志不完整")

        record = {
            "suggestion_id": suggestion_id,
            "login": {"http_status": 200, "code": 200},
            "execution": execution,
            "final_suggestion": final,
            "before": before,
            "after": after,
            "changed_rows": changed,
            "audit_logs": logs,
        }
        (REPORT_DIR / "api-realtime-verification.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )
        print("RESULT=PASS")
    finally:
        if suggestion_id:
            cleanup_suggestion(suggestion_id, schema.database)


if __name__ == "__main__":
    main()
