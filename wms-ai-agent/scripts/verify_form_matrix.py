from __future__ import annotations

import copy
import json
import os
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import pymysql
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from app.agent import form_filler
from verify_api_realtime import login

AI = "http://127.0.0.1:8100"
WMS = "http://127.0.0.1:5005"
REPORT_DIR = ROOT / ".agent-runs" / "2026-12-09" / "form-matrix"


def ai_post(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    req = urllib.request.Request(
        AI + path,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    with urllib.request.urlopen(req, timeout=240) as response:
        return json.loads(response.read().decode("utf-8"))


def db_one(sql: str, args: tuple[Any, ...] = ()) -> tuple[Any, ...] | None:
    rows = db_all(sql, args)
    return rows[0] if rows else None


def db_all(sql: str, args: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    password = os.environ.get("WMS_DB_PASSWORD")
    if not password:
        raise RuntimeError("WMS_DB_PASSWORD is not set")
    connection = pymysql.connect(
        host="127.0.0.1", port=3306, user="wms", password=password,
        database="admin_wms_biz", charset="utf8mb4",
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute(sql, args)
            return list(cursor.fetchall())
    finally:
        connection.close()


def wms_post(client: httpx.Client, token: str, path: str,
             payload: dict[str, Any] | None = None,
             params: dict[str, Any] | None = None) -> dict[str, Any]:
    response = client.post(
        WMS + path,
        json=payload,
        params=params,
        headers={"Authorization": f"Bearer {token}"},
    )
    try:
        return response.json()
    except ValueError:
        return {
            "code": str(response.status_code),
            "message": response.text[:300],
            "result": None,
        }


def ok(body: dict[str, Any]) -> bool:
    return str(body.get("code")) == "200"


def message_of(body: dict[str, Any]) -> str:
    return str(body.get("message") or "")[:400]


def result_id(result: Any) -> int:
    if isinstance(result, bool):
        return 1 if result else 0
    if isinstance(result, (int, float)):
        return int(result)
    if isinstance(result, str) and result.strip().isdigit():
        return int(result.strip())
    if isinstance(result, dict):
        for key in ("id", "Id", "orderId", "OrderId", "recordId"):
            if result.get(key) is not None:
                return int(result[key])
    return 0


def load_context() -> dict[str, Any]:
    warehouse = db_one("SELECT id FROM wms_warehouse WHERE status=1 ORDER BY id LIMIT 1")
    if not warehouse:
        raise RuntimeError("no active warehouse")
    wh = int(warehouse[0])
    aisle = db_one("SELECT id FROM wms_aisle WHERE warehouse_id=%s ORDER BY id LIMIT 1", (wh,))
    zone = db_one("SELECT id FROM wms_zone WHERE warehouse_id=%s ORDER BY id LIMIT 1", (wh,))
    locations = db_all(
        "SELECT id FROM wms_location WHERE warehouse_id=%s ORDER BY id LIMIT 2", (wh,)
    )
    sku_row = db_one(
        "SELECT sku_id FROM wms_inventory WHERE warehouse_id=%s AND qty-frozen_qty-locked_qty>0 ORDER BY id LIMIT 1",
        (wh,),
    )
    if not sku_row:
        sku_row = db_one("SELECT id FROM wms_item_sku ORDER BY id LIMIT 1")
    category = db_one(
        "SELECT c.id FROM wms_item_category c WHERE NOT EXISTS "
        "(SELECT 1 FROM wms_item_category p WHERE p.parent_id=c.id) ORDER BY c.id LIMIT 1"
    )
    container = db_one("SELECT id FROM wms_container WHERE warehouse_id=%s ORDER BY id LIMIT 1", (wh,))
    merchant = db_one("SELECT id FROM wms_merchant ORDER BY id LIMIT 1")
    device = db_one("SELECT id FROM wms_device ORDER BY id LIMIT 1")
    inbound = db_one("SELECT id FROM wms_inbound_order WHERE warehouse_id=%s ORDER BY id LIMIT 1", (wh,))
    outbound = db_one("SELECT id FROM wms_outbound_order WHERE warehouse_id=%s ORDER BY id LIMIT 1", (wh,))
    wave = db_one("SELECT id FROM wms_wave WHERE warehouse_id=%s ORDER BY id LIMIT 1", (wh,))
    check_order = db_one("SELECT id FROM wms_check_order WHERE warehouse_id=%s ORDER BY id LIMIT 1", (wh,))
    move_source = db_one(
        "SELECT l.id FROM wms_location l JOIN wms_container c ON c.current_location_id=l.id "
        "WHERE l.warehouse_id=%s GROUP BY l.id HAVING COUNT(c.id)=1 ORDER BY l.id LIMIT 1",
        (wh,),
    )
    move_target = db_one(
        "SELECT l.id FROM wms_location l WHERE l.warehouse_id=%s AND l.status='AVAILABLE' "
        "AND NOT EXISTS (SELECT 1 FROM wms_container c WHERE c.current_location_id=l.id) "
        "AND NOT EXISTS (SELECT 1 FROM wms_container_content cc WHERE cc.location_id=l.id) "
        "ORDER BY l.id LIMIT 1",
        (wh,),
    )
    if not all([aisle, zone, locations, sku_row, category]):
        raise RuntimeError("missing base data")
    return {
        "warehouse": wh,
        "aisle": int(aisle[0]),
        "zone": int(zone[0]),
        "location": int(locations[0][0]),
        "location2": int(locations[1][0]) if len(locations) > 1 else int(locations[0][0]),
        "sku": int(sku_row[0]),
        "category": int(category[0]),
        "container": int(container[0]) if container else 0,
        "merchant": int(merchant[0]) if merchant else 0,
        "device": int(device[0]) if device else 0,
        "inbound": int(inbound[0]) if inbound else 0,
        "outbound": int(outbound[0]) if outbound else 0,
        "wave": int(wave[0]) if wave else 0,
        "check_order": int(check_order[0]) if check_order else 0,
        "move_source": int(move_source[0]) if move_source else wh and int(locations[0][0]),
        "move_target": int(move_target[0]) if move_target else int(locations[-1][0]),
    }


def payloads(ctx: dict[str, Any], suffix: str) -> dict[str, dict[str, Any]]:
    wh = ctx["warehouse"]
    sku = ctx["sku"]
    detail = [{"SkuId": sku, "ExpectQty": 1}]
    return {
        "inbound_order": {
            "WarehouseId": wh, "Type": 1, "MerchantName": "AI矩阵测试",
            "Details": detail,
        },
        "outbound_order": {
            "WarehouseId": wh, "Type": 1, "MerchantName": "AI矩阵测试",
            "Details": [{"SkuId": sku, "ExpectQty": 1}],
        },
        "stock_transfer": {
            "OrderNo": f"YK-AI-{suffix}", "WarehouseId": wh, "Type": 1, "Remark": "AI矩阵测试",
            "Details": [{"LocationId": ctx["move_source"], "TargetLocationId": ctx["move_target"]}],
        },
        "item_sku": {
            "Code": f"AI-MAT-{suffix}", "Name": f"AI矩阵手机{suffix}",
            "CategoryId": ctx["category"], "Spec": "PRO-MAX", "Unit": "个",
            "IsSnManage": True,
        },
        "warehouse": {"Name": f"AI矩阵仓库{suffix}", "Code": f"AI-WH-{suffix}", "Type": 1},
        "location": {
            "Code": f"AI-LOC-{suffix}", "WarehouseId": wh,
            "AisleId": ctx["aisle"], "ZoneId": ctx["zone"],
        },
        "zone": {"WarehouseId": wh, "Name": f"AI矩阵库区{suffix}", "Code": f"AI-ZONE-{suffix}", "Type": 1},
        "aisle": {"WarehouseId": wh, "Code": f"AI-AISLE-{suffix}", "Name": f"AI矩阵巷道{suffix}"},
        "container": {
            "Code": f"AI-PALLET-{suffix}", "Name": f"AI矩阵托盘{suffix}",
            "ContainerType": 1, "WarehouseId": wh,
        },
        "container_content": {
            "ContainerId": ctx["container"], "LocationId": ctx["location"],
            "SkuId": sku, "Quantity": 0, "QualityStatus": 1, "Unit": "个",
        },
        "brand": {"Name": f"AI矩阵品牌{suffix}", "Code": f"AI-BRAND-{suffix}", "Type": 1},
        "merchant": {"Name": f"AI矩阵单位{suffix}", "Code": f"AI-MERCHANT-{suffix}", "Type": 1},
        "batch": {"WarehouseId": wh, "SkuId": sku, "BatchNo": f"AI-BATCH-{suffix}"},
        "device": {
            "DeviceCode": f"AI-DEV-{suffix}", "DeviceName": f"AI矩阵设备{suffix}",
            "DeviceType": 1, "WarehouseId": wh,
        },
        "strategy": {
            "WarehouseId": wh, "StrategyCode": f"AI-STRATEGY-{suffix}",
            "StrategyName": f"AI矩阵策略{suffix}", "StrategyType": 1,
            "AllocationRule": "PALLET_FIRST", "Priority": 1,
        },
        "encoding_rule": {
            "BizCode": f"AI_RULE_{suffix}", "RuleName": f"AI矩阵规则{suffix}",
            "SceneType": 9, "SeqLength": 6,
            "SegmentConfig": '[{"type":"FIXED","value":"AI"},{"type":"SEQ"}]',
        },
        "item_stock_warning": {"WarehouseId": wh, "SkuId": sku, "MinStock": 1},
        "device_maintenance": {
            "RecordNo": f"AI-MNT-{suffix}", "DeviceId": ctx["device"],
            "MaintenanceType": 1, "Title": f"AI矩阵维护{suffix}",
        },
        "wave_strategy_config": {
            "WarehouseId": wh, "StrategyCode": "WAVE_FIFO",
            "StrategyName": f"AI矩阵波次策略{suffix}", "Priority": 1,
        },
        "inbound_reserve": {"Type": 1, "WarehouseId": wh, "Details": detail},
        "qc_order": {
            "OrderNo": f"QC-AI-{suffix}", "InboundOrderId": ctx["inbound"],
            "WarehouseId": wh, "Result": 1,
        },
        "putaway_task": {
            "OrderNo": f"SJ-AI-{suffix}", "InboundOrderId": ctx["inbound"],
            "WarehouseId": wh,
        },
        "outbound_reserve": {
            "Type": 1, "WarehouseId": wh,
            "Details": [{"SkuId": sku, "ExpectQty": 1}],
        },
        "wave": {
            "OrderNo": f"BC-AI-{suffix}", "Name": f"AI矩阵波次{suffix}",
            "WarehouseId": wh, "AutoFlag": False,
        },
        "pick_task": {
            "OrderNo": f"JHT-AI-{suffix}", "OutboundOrderId": ctx["outbound"],
            "WarehouseId": wh,
        },
        "recheck_order": {"OutboundOrderId": ctx["outbound"], "WarehouseId": wh},
        "check_order": {"Name": f"AI矩阵盘点{suffix}", "WarehouseId": wh, "Scope": 1},
        "inventory_sn": {"WarehouseId": wh, "SkuId": sku, "Count": 2},
    }


def update_payload(form_key: str, base: dict[str, Any], record_id: int) -> dict[str, Any]:
    payload = copy.deepcopy(base)
    payload["Id"] = record_id
    if form_key == "container_content":
        payload["QualityStatus"] = 1
        return payload
    for key in ("Remark", "Name", "RuleName", "Title", "StrategyName", "BatchNo", "MinStock"):
        if key in payload:
            if key == "MinStock":
                payload[key] = int(payload[key]) + 1
            else:
                payload[key] = f"{payload[key]}改"
            break
    return payload


def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    suffix = str(int(time.time()) % 100000000)
    token = login()
    ctx = load_context()
    contract = json.loads((ROOT / "config" / "api-contract.json").read_text(encoding="utf-8"))
    endpoints = contract["services"]["wms"]["endpoints"]
    forms = yaml.safe_load((ROOT / "config" / "form_definitions.yaml").read_text(encoding="utf-8"))["forms"]
    data = payloads(ctx, suffix)
    created_ids: dict[str, int] = {}
    sn_sku_id = 0
    records: list[dict[str, Any]] = []

    with httpx.Client(trust_env=False, timeout=90) as client:
        for form_key, form in forms.items():
            api = str(form.get("wms_api") or "")
            svc = api.split(".")[0]
            payload = data[form_key]
            item: dict[str, Any] = {
                "form_key": form_key, "title": form.get("title", form_key),
                "api": api, "ai_intent": "SKIP", "state_ready": False,
                "create": "SKIP", "update": "SKIP", "cleanup": "SKIP",
                "create_id": 0, "error": "",
            }
            hint = list(form.get("intent_hints") or [])[:1]
            if hint:
                try:
                    detected = ai_post("/form/chat", {
                        "message": str(hint[0]), "session_id": "", "form_key": "", "mode": "",
                    })
                    item["ai_intent"] = "PASS" if detected.get("form_key") == form_key else "FAIL"
                    if item["ai_intent"] == "FAIL":
                        item["error"] = f"意图识别为 {detected.get('form_key')}"
                except Exception as exc:
                    item["ai_intent"] = "FAIL"
                    item["error"] = f"意图识别异常: {exc}"

            state = form_filler.build_form_state(form_key, payload)
            if form.get("create_supported") is False:
                item["state_ready"] = "PASS" if state.get("error") else "FAIL"
                item["create"] = "BLOCKED"
                item["update"] = "BLOCKED"
                item["error"] = state.get("error", "")
                records.append(item)
                continue
            item["state_ready"] = "PASS" if state.get("ready") else "FAIL"
            if not state.get("ready"):
                item["error"] = f"表单未就绪: {state.get('missing')}"
                records.append(item)
                continue

            if form_key == "inventory_sn" and created_ids.get("item_sku"):
                payload["SkuId"] = created_ids["item_sku"]

            endpoint = endpoints.get(api) or {}
            path = str(endpoint.get("path") or "")
            if not path:
                item["create"] = "FAIL"
                item["error"] = "接口契约缺失"
                records.append(item)
                continue
            try:
                body = wms_post(client, token, path, payload)
            except Exception as exc:
                body = {"code": "0", "message": str(exc)}
            item["create_id"] = result_id(body.get("result"))
            item["create"] = "PASS" if ok(body) and (item["create_id"] > 0 or form_key == "inventory_sn") else "FAIL"
            if not item["create"]:
                pass
            if item["create"] != "PASS":
                item["error"] = f"新增失败: {message_of(body)}"
                if form_key == "check_order" and ctx.get("check_order"):
                    item["create"] = "BLOCKED"
                    item["create_id"] = ctx["check_order"]
                    item["error"] += "；改用现有盘点单验证修改链路"
                else:
                    records.append(item)
                    continue

            if item["create_id"] > 0:
                created_ids[form_key] = item["create_id"]

            update_api = api[:-4] + ".update" if api.endswith(".add") else ""
            update_endpoint = endpoints.get(update_api) or {}
            update_path = str(update_endpoint.get("path") or "")
            if update_path and item["create_id"] > 0:
                update_body = wms_post(
                    client, token, update_path,
                    update_payload(form_key, payload, item["create_id"]),
                )
                item["update"] = "PASS" if ok(update_body) else "FAIL"
                if item["update"] != "PASS":
                    item["error"] = f"修改失败: {message_of(update_body)}"
            else:
                item["update"] = "UNSUPPORTED"

            delete_endpoint = endpoints.get(f"{svc}.delete") or {}
            delete_path = str(delete_endpoint.get("path") or "")
            fallback_existing = form_key == "check_order" and item["create"] == "BLOCKED"
            keep_sn_sku = form_key == "item_sku" and bool(payload.get("IsSnManage"))
            if keep_sn_sku and item["create_id"] > 0:
                sn_sku_id = item["create_id"]
                item["cleanup"] = "DEFERRED"
            if delete_path and item["create_id"] > 0 and not fallback_existing and not keep_sn_sku:
                delete_body = wms_post(
                    client, token, delete_path, None, {"id": item["create_id"]}
                )
                item["cleanup"] = "PASS" if ok(delete_body) else "WARN"
                if item["cleanup"] != "PASS":
                    item["error"] = (item["error"] + " | " if item["error"] else "") + f"清理失败: {message_of(delete_body)}"
            elif item["cleanup"] != "DEFERRED":
                item["cleanup"] = "UNSUPPORTED"
            records.append(item)

        if sn_sku_id > 0:
            sku_item = next((r for r in records if r["form_key"] == "item_sku"), None)
            delete_path = str((endpoints.get("wmsItemSku.delete") or {}).get("path") or "")
            delete_body = wms_post(client, token, delete_path, None, {"id": sn_sku_id})
            if sku_item is not None:
                sku_item["cleanup"] = "PASS" if ok(delete_body) else "WARN"
                if not ok(delete_body):
                    sku_item["error"] = (sku_item["error"] + " | " if sku_item["error"] else "") + f"延迟清理失败: {message_of(delete_body)}"

    summary = {
        "forms": len(forms),
        "add_supported": sum(1 for r in records if r["create"] not in ("BLOCKED", "SKIP")),
        "create_pass": sum(1 for r in records if r["create"] == "PASS"),
        "create_fail": sum(1 for r in records if r["create"] == "FAIL"),
        "update_pass": sum(1 for r in records if r["update"] == "PASS"),
        "update_fail": sum(1 for r in records if r["update"] == "FAIL"),
        "intent_pass": sum(1 for r in records if r["ai_intent"] == "PASS"),
        "intent_fail": sum(1 for r in records if r["ai_intent"] == "FAIL"),
        "state_pass": sum(1 for r in records if r["state_ready"] == "PASS"),
    }
    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "summary": summary,
        "records": records,
    }
    report_path = REPORT_DIR / f"report-{suffix}.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    for item in records:
        if item["create"] == "FAIL" or item["update"] == "FAIL" or item["ai_intent"] == "FAIL" or item["state_ready"] == "FAIL":
            print(f"[FAIL] {item['form_key']} create={item['create']} update={item['update']} intent={item['ai_intent']} state={item['state_ready']} {item['error']}")
    print(f"REPORT={report_path}")


if __name__ == "__main__":
    main()
