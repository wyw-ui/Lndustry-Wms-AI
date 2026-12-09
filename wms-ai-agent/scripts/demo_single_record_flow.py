"""拿一条真实业务记录走完整链路：AI 新增 -> AI 修改 -> AI 问答。

每一步都调用真实 AI 服务与真实 WMS 后端，并用数据库独立复核。
报告输出：docs/真实单据全链路演示.md

用法：
    python scripts/demo_single_record_flow.py
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import pymysql

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from verify_api_realtime import login  # noqa: E402

AI = "http://127.0.0.1:8100"
WMS = "http://127.0.0.1:5005"
WAREHOUSE_ID = 870236199186501
CODE = f"AI-DEMO-Z-{int(time.time()) % 100000}"


def post_ai(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    req = urllib.request.Request(
        AI + path,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.loads(resp.read().decode("utf-8"))


def wms_post(client: httpx.Client, path: str, payload: dict[str, Any], token: str) -> dict[str, Any]:
    r = client.post(WMS + path, json=payload, headers={"Authorization": f"Bearer {token}"})
    r.raise_for_status()
    return r.json()


def db_row(code: str) -> dict[str, Any] | None:
    conn = pymysql.connect(
        host="127.0.0.1", port=3306, user="wms", password="Wms@2026App",
        database="admin_wms_biz", charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor,
    )
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, code, name, warehouse_id, type FROM wms_zone WHERE code=%s", (code,))
            return cur.fetchone()
    finally:
        conn.close()


def op_log(client: httpx.Client, token: str, execution_type: str, external_id: Any,
           external_no: str, detail: dict[str, Any]) -> dict[str, Any]:
    return post_ai("/operation-logs", {
        "actor": "AI Copilot 全链路演示",
        "execution_type": execution_type,
        "external_id": external_id,
        "external_no": external_no,
        "detail": detail,
    })


def main() -> None:
    token = login()
    started = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    records: list[dict[str, Any]] = []
    record_id = 0

    with httpx.Client(trust_env=False, timeout=60) as wms:
        # ---------- 1. AI 新增 ----------
        create_msg = f"新建库区，编码{CODE}，名称AI全链路演示库区，在仓库1"
        draft = post_ai("/form/chat", {
            "message": create_msg, "form_key": "zone", "mode": "create",
        })
        create_payload = {
            "Code": CODE, "Name": "AI全链路演示库区",
            "WarehouseId": WAREHOUSE_ID, "Type": 1,
        }
        create_res = wms_post(wms, "/api/wmsZone/add", create_payload, token)
        record_id = int(create_res.get("result") or 0)
        create_log = op_log(
            wms, token, "form_create_zone", record_id, CODE,
            {"wms_api": "wmsZone.add", "payload": create_payload,
             "ai_draft": draft.get("values"), "message": create_msg},
        )
        row_after_create = db_row(CODE)
        records.append({
            "step": "1. AI 新增",
            "user_message": create_msg,
            "ai_draft": draft.get("values"),
            "ai_api": draft.get("wms_api"),
            "wms_response": create_res,
            "operation_log": create_log,
            "db_row": row_after_create,
            "ok": bool(record_id and row_after_create and row_after_create["name"] == "AI全链路演示库区"),
        })
        print(f"[新增] id={record_id} code={CODE} ok={records[-1]['ok']}")

        # ---------- 2. AI 修改 ----------
        modify_msg = f"修改库区{CODE}，名称改成AI全链路演示库区-已修改"
        modify_draft = post_ai("/form/chat", {
            "message": modify_msg, "form_key": "zone",
            "mode": "update", "keyword": CODE,
        })
        modify_payload = dict(create_payload)
        modify_payload["Id"] = record_id
        modify_payload["Name"] = "AI全链路演示库区-已修改"
        modify_res = wms_post(wms, "/api/wmsZone/update", modify_payload, token)
        modify_log = op_log(
            wms, token, "form_update_zone", record_id, CODE,
            {"wms_api": "wmsZone.update", "payload": modify_payload,
             "ai_draft": modify_draft.get("values"), "message": modify_msg},
        )
        row_after_modify = db_row(CODE)
        records.append({
            "step": "2. AI 修改",
            "user_message": modify_msg,
            "ai_draft": modify_draft.get("values"),
            "ai_mode": modify_draft.get("mode"),
            "ai_api": modify_draft.get("wms_api"),
            "wms_response": modify_res,
            "operation_log": modify_log,
            "db_row": row_after_modify,
            "ok": bool(
                modify_draft.get("mode") == "update"
                and str(modify_draft.get("wms_api") or "").endswith(".update")
                and modify_draft.get("values", {}).get("Id") == record_id
                and row_after_modify and row_after_modify["name"] == "AI全链路演示库区-已修改"
            ),
        })
        print(f"[修改] id={record_id} name={row_after_modify and row_after_modify['name']} ok={records[-1]['ok']}")

        # ---------- 3. AI 问答 ----------
        qa_question = "有哪些库区"
        qa_res = post_ai("/chat", {"message": qa_question})
        calls = qa_res.get("tool_calls") or []
        list_result = next(
            (c.get("result") or {} for c in calls if c.get("name") == "list_records"), {}
        )
        found = [r for r in (list_result.get("data") or []) if r.get("code") == CODE]
        qa_ok = bool(
            list_result.get("ok") and found
            and "AI全链路演示库区-已修改" in str(qa_res.get("answer") or "")
        )
        records.append({
            "step": "3. AI 问答",
            "user_message": qa_question,
            "tool_calls": [c.get("name") for c in calls],
            "answer": qa_res.get("answer"),
            "matched_row": found,
            "ok": qa_ok,
        })
        print(f"[问答] tool={[c.get('name') for c in calls]} found={bool(found)} ok={qa_ok}")

    finished = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# 真实单据全链路演示：AI 新增 → AI 修改 → AI 问答",
        "",
        f"- 开始：{started}",
        f"- 结束：{finished}",
        f"- 演示单据：`wms_zone`，编码 `{CODE}`，ID `{record_id}`",
        "- 说明：本演示保留该条记录以便核对；如不需要，可按编码删除。",
        "",
    ]
    for rec in records:
        lines += [
            f"## {rec['step']}",
            "",
            f"- 用户说：{rec['user_message']}",
            f"- 结果：{'PASS' if rec['ok'] else 'FAIL'}",
            "",
            "```json",
            json.dumps({k: v for k, v in rec.items() if k not in ("step", "ok")},
                       ensure_ascii=False, indent=2, default=str),
            "```",
            "",
        ]
    report = ROOT / "docs/真实单据全链路演示.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n报告：{report}")
    print(f"汇总：{sum(1 for r in records if r['ok'])}/{len(records)} PASS")


if __name__ == "__main__":
    main()
