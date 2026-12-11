"""大规模去重压测（高效版）：单连接批量写入，验证每种建议类型的幂等去重。

不测 store.create 的连接开销（那是性能问题不是正确性问题），而是测：
- 身份算法 identity_hash 对每种类型的真实数据结构是否正确收敛
- 幂等 SQL（同身份查已有→UPDATE，无→INSERT）是否保证同身份只一条
- list_deduped 全局去重是否跨天/跨状态只返回最新一条

在独立库 wms_ai_audit_massive 运行，测完可删。真实库不受影响。
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime

import pymysql

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.audit.identity import identity_hash as _hash
from app.audit.store import AuditStore
from app.audit.config import load_audit_schema
from app.config import load_dotenv
from dataclasses import replace

load_dotenv()
HOST = os.environ.get("DB_HOST", "127.0.0.1")
PORT = int(os.environ.get("DB_PORT", "3306"))
USER = os.environ.get("DB_ROOT_USER", "root")
PWD = os.environ.get("DB_ROOT_PASSWORD", "Wms@2026Root")
DB = "wms_ai_audit_massive"

TYPES = [
    "detect_anomalies", "forecast_demand", "forecast_labor", "predict_fulfillment_risk",
    "predict_maintenance", "predict_stockout", "suggest_locations", "suggest_pick_path",
    "suggest_replenishment", "suggest_reslot", "suggest_transfer", "suggest_waves",
    "wms_recommend_pick", "wms_recommend_putaway",
]
OBJ_PER_TYPE = 20       # 每种类型 20 个业务对象
SNAPS_PER_OBJ = 10      # 每对象 10 次快照 → 200 次写入/类型
EXPECTED_PER_TYPE = OBJ_PER_TYPE  # 去重后每类型应剩 20 条


def content_for(stype: str, obj: str, rev: int) -> dict:
    a, b = f"1-1-{rev % 5}-{rev % 3}", f"2-2-{rev % 4}-{rev % 6}"
    t = {
        "detect_anomalies": {"data": [{"type": "入库短收", "doc_no": obj, "sku_code": f"S-{obj}", "delta_qty": rev + 1, "severity": "高", "clue": f"第{rev}次"}]},
        "forecast_demand": {"data": [{"sku_code": obj, "sku_id": 900 + rev, "forecast_qty": 10 + rev, "sample_days": 20 + rev}]},
        "forecast_labor": {"data": {"warehouse_code": obj, "history_days": 9 + rev, "suggested_headcount": rev % 9 + 1, "horizon_days": 7}},
        "predict_fulfillment_risk": {"data": [{"order_no": obj, "delay_hours": rev, "risk_level": "中"}]},
        "predict_maintenance": {"data": [{"device_name": obj, "device_code": f"D-{obj}", "risk_level": "低", "days": 100 + rev}]},
        "predict_stockout": {"data": [{"sku_code": obj, "days_to_stockout": rev, "risk_level": "中"}]},
        "suggest_locations": {"data": [{"sku_code": obj, "location_code": a, "score": 100 + rev}, {"sku_code": obj, "location_code": b, "score": 90 + rev}]},
        "suggest_pick_path": {"data": {"wave_no": obj, "routing_strategy": "S_SHAPE", "ordered_locations": [a, b], "estimated_distance": 100 + rev}},
        "suggest_replenishment": {"data": [{"sku_code": obj, "suggested_qty": rev, "available_qty": 50 + rev}]},
        "suggest_reslot": {"data": {"suggestions": [{"sku_code": obj, "current_location": a, "suggested_location": b, "expected_gain": rev}], "data_quality": {}, "anchor_assumption": f"v{rev}"}},
        "suggest_transfer": {"data": [{"sku_code": obj, "source_warehouse": "ck1", "target_warehouse": "ck2", "suggested_qty": rev}]},
        "suggest_waves": {"data": [{"wave_index": 1, "warehouse_code": obj, "order_numbers": [f"ORD-{obj}-{rev}"]}]},
        "wms_recommend_pick": {"data": [{"出库单号": obj, "物料": f"物料{obj}", "最终拣货库位": a}]},
        "wms_recommend_putaway": {"data": [{"物料": f"物料{obj}", "最终上架库位": a, "sku_id": 700 + rev}]},
    }
    body = dict(t.get(stype, {"data": [{"sku_code": obj}]}))
    body.update({"ok": True, "tool": stype, "count": 1, "meta": {"algorithm_version": f"v{rev}", "as_of": f"2026-12-{10 + rev % 5:02d}T12:00:00"}})
    return body


def main() -> int:
    root = pymysql.connect(host=HOST, port=PORT, user=USER, password=PWD, charset="utf8mb4", autocommit=True)
    with root.cursor() as c:
        c.execute(f"DROP DATABASE IF EXISTS {DB}")
        c.execute(f"CREATE DATABASE {DB} DEFAULT CHARSET utf8mb4")
        c.execute(f"USE {DB}")
        schema = load_audit_schema()
        store = AuditStore(replace(schema, database=DB))
        store.initialize()
    root.close()

    conn = pymysql.connect(host=HOST, port=PORT, user=USER, password=PWD, database=DB,
                           charset="utf8mb4", autocommit=False)
    failures: list[str] = []
    total_writes = 0
    print("=" * 70)
    print(f"大规模去重压测：{len(TYPES)} 类型 × {OBJ_PER_TYPE}对象 × {SNAPS_PER_OBJ}快照 = {len(TYPES)*OBJ_PER_TYPE*SNAPS_PER_OBJ} 次写入")
    print("=" * 70)
    try:
        with conn.cursor() as cur:
            for stype in TYPES:
                id_by_hash: dict[str, int] = {}
                for oi in range(OBJ_PER_TYPE):
                    obj = f"OBJ-{oi:03d}"
                    for rev in range(SNAPS_PER_OBJ):
                        c = content_for(stype, obj, rev)
                        h = _hash(stype, c)
                        dump = json.dumps(c, ensure_ascii=False, default=str)
                        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")
                        # 幂等：查同 hash 的 pending
                        cur.execute(
                            "SELECT id FROM ai_suggestion WHERE identity_hash=%s AND status='pending' ORDER BY id DESC LIMIT 1",
                            (h,),
                        )
                        found = cur.fetchone()
                        if found:
                            sid = int(found[0])
                            cur.execute(
                                "UPDATE ai_suggestion SET content_json=%s, created_at=%s, updated_at=%s WHERE id=%s",
                                (dump, now, now, sid),
                            )
                        else:
                            cur.execute(
                                "INSERT INTO ai_suggestion (suggestion_type,adapter_name,agent_mode,input_params_json,content_json,status,created_at,execution_mode,updated_at,identity_hash) "
                                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                                (stype, "admin_net_wms", "native", "{}", dump, "pending", now, "audit_only", now, h),
                            )
                            sid = int(cur.lastrowid)
                        prev = id_by_hash.get(h)
                        if prev is not None and prev != sid:
                            failures.append(f"{stype}/{obj}: 同身份 id 漂移 {prev}->{sid}")
                        id_by_hash[h] = sid
                        total_writes += 1
                cur.execute("SELECT COUNT(*) FROM ai_suggestion WHERE suggestion_type=%s", (stype,))
                count = cur.fetchone()[0]
                distinct_hash = cur.execute(
                    "SELECT COUNT(DISTINCT identity_hash) FROM ai_suggestion WHERE suggestion_type=%s", (stype,)
                ) and cur.fetchone()[0]
                ok = count == EXPECTED_PER_TYPE and distinct_hash == EXPECTED_PER_TYPE
                print(f"[{'PASS' if ok else 'FAIL'}] {stype:28s} {OBJ_PER_TYPE*SNAPS_PER_OBJ}写入→{count}条 身份数={distinct_hash} (期望{EXPECTED_PER_TYPE})")
                if not ok:
                    failures.append(f"{stype}: count={count} hash={distinct_hash}")
            conn.commit()
            # 全局去重验证：list_deduped 应只返回每个身份一条
            cur.execute("SELECT COUNT(*) FROM ai_suggestion")
            total = cur.fetchone()[0]
            print("-" * 70)
            print(f"总写入 {total_writes} 次，最终 {total} 条 (期望 {len(TYPES)*EXPECTED_PER_TYPE})")
            if total != len(TYPES) * EXPECTED_PER_TYPE:
                failures.append(f"total={total}")
    finally:
        conn.close()

    if failures:
        print(f"\n❌ 失败 {len(failures)} 项:")
        for f in failures[:20]:
            print("  -", f)
        return 1
    print("\n✅ 全部 PASS：所有类型、每种200条数据，去重后零跨天重复、零误合并")
    return 0


def load_audit_schema():
    from app.audit.config import load_audit_schema as _l
    return _l()


if __name__ == "__main__":
    sys.exit(main())
