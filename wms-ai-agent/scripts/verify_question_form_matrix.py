"""全量矩阵验收：问答(29类实体) + 表单新增(28类) + 表单修改(27类)。

只调用 AI 服务的 /chat 与 /form/chat，不做真实写库，避免污染业务数据。
用途：交付第三方测评时复现"问答是否覆盖全菜单、表单是否支持新增和修改"。

用法：
    python scripts/verify_question_form_matrix.py [--base http://127.0.0.1:8100] [--section qa|create|update|all]
报告：docs/verification_report.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pymysql
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _env() -> dict[str, str]:
    out: dict[str, str] = {}
    path = ROOT / ".env"
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def post(url: str, payload: dict[str, Any], timeout: int = 180) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def db_conn():
    e = _env()
    return pymysql.connect(
        host=e.get("DB_HOST", "127.0.0.1"),
        port=int(e.get("DB_PORT", "3306")),
        user=e.get("DB_USER", "wms"),
        password=e.get("DB_PASSWORD", ""),
        database=e.get("DB_NAME", "admin_wms_biz"),
        charset="utf8mb4",
    )


def _lookup_phrase(field: dict[str, Any]) -> str:
    key = str(field.get("key") or "")
    if key.endswith("WarehouseId"):
        return "仓库1"
    return {
        "CategoryId": "物料分类电器",
        "SkuId": "物料sku1",
        "ContainerId": "容器1-1-1-1",
        "LocationId": "库位1-1-1-1",
        "DeviceId": "设备device1",
        "MerchantId": "往来单位腾讯",
        "SupplierId": "供应商腾讯",
        "ZoneId": "库区A01",
    }.get(key, str(field.get("label") or key) + "1")


def _field_phrase(field: dict[str, Any], index: int) -> str:
    key = str(field.get("key") or "")
    label = str(field.get("label") or key)
    kind = str(field.get("type") or "text")
    if field.get("lookup"):
        return _lookup_phrase(field)
    if kind == "detail_list":
        return "物料sku1 100个"
    if kind == "enum":
        options = field.get("options") or {}
        first = next(iter(options.values()), "1")
        return f"{label}为{first}"
    if kind == "number":
        return f"{label}100"
    if kind == "datetime":
        return f"{label}2026年12月10日10点00分00秒"
    if kind == "bool":
        return f"{label}是"
    if key in {"Code", "DeviceCode", "StrategyCode", "BizCode", "BatchNo"}:
        return f"{label}AI-T-{index:02d}"
    return f"{label}AI测试{index:02d}"


def create_message(form_key: str, form: dict[str, Any], index: int) -> str:
    parts = [
        _field_phrase(f, index)
        for f in form.get("fields") or []
        if f.get("required")
    ]
    return f"新建{form.get('title') or form_key}，" + "，".join(parts) + "。"


CODE_COLUMNS = (
    "code", "name", "device_code", "strategy_code", "biz_code", "batch_no",
    "title", "order_no", "wave_no", "sn_code",
)


def find_keyword(conn, table: str, id_field: str) -> str:
    with conn.cursor() as cur:
        cur.execute(f"SELECT * FROM `{table}` LIMIT 1")
        row = cur.fetchone()
        if not row:
            return ""
        cols = [d[0] for d in cur.description]
        data = dict(zip(cols, row))
    for col in CODE_COLUMNS:
        if col in data and data[col] not in (None, ""):
            return str(data[col])
    return str(data.get(id_field) or "")


def modify_field(form: dict[str, Any]) -> dict[str, Any]:
    fields = form.get("fields") or []
    for key in ("Name", "StrategyName", "RuleName", "Title", "Remark"):
        for f in fields:
            if f.get("key") == key:
                return f
    text_fields = [f for f in fields if f.get("type") == "text" and not f.get("required")]
    return text_fields[0] if text_fields else (fields[-1] if fields else {})


def modify_phrase(field: dict[str, Any]) -> str:
    kind = str(field.get("type") or "text")
    if kind == "number":
        return "改成50"
    if kind == "bool":
        return "改成是"
    return "改成AI测试修改"


def run_qa(base: str) -> list[dict[str, Any]]:
    catalog = yaml.safe_load((ROOT / "config/entity_catalog.yaml").read_text(encoding="utf-8"))
    forms = yaml.safe_load((ROOT / "config/form_definitions.yaml").read_text(encoding="utf-8"))["forms"]
    titles = {key: form.get("title", key) for key, form in forms.items()}
    results: list[dict[str, Any]] = []
    for entity, cfg in (catalog.get("entities") or {}).items():
        title = cfg.get("title") or titles.get(entity) or entity
        question = f"有哪些{title}"
        row: dict[str, Any] = {"entity": entity, "question": question}
        try:
            res = post(base + "/chat", {"message": question})
            calls = res.get("tool_calls") or []
            names = [c.get("name") for c in calls]
            tool_ok = "list_records" in names
            data_ok = False
            count = 0
            for c in calls:
                if c.get("name") == "list_records":
                    result = c.get("result") or {}
                    data_ok = bool(result.get("ok"))
                    count = int(result.get("count") or len(result.get("data") or []))
            answer = str(res.get("answer") or "")
            row.update({
                "tools": names,
                "count": count,
                "answer_head": answer[:160],
                "note": "空表，返回共0条（正确结果）" if count == 0 else "",
                # 空表不是失败：工具执行成功、回答为"共 0 条"即为正确行为
                "ok": tool_ok and data_ok and "没有工具" not in answer,
            })
        except Exception as exc:  # noqa: BLE001
            row.update({"ok": False, "error": str(exc)})
        results.append(row)
        print(f"[QA] {'PASS' if row.get('ok') else 'FAIL'} {entity:22s} {question}")
    return results


def run_create(base: str) -> list[dict[str, Any]]:
    forms = yaml.safe_load((ROOT / "config/form_definitions.yaml").read_text(encoding="utf-8"))["forms"]
    results: list[dict[str, Any]] = []
    for idx, (key, form) in enumerate(forms.items(), start=1):
        message = create_message(key, form, idx)
        row: dict[str, Any] = {"form_key": key, "message": message}
        try:
            res = post(base + "/form/chat", {"message": message, "form_key": key, "mode": "create"})
            missing = [m.get("label") or m.get("key") for m in res.get("missing") or []]
            row.update({
                "wms_api": res.get("wms_api"),
                "ready": bool(res.get("ready")),
                "missing": missing,
                "values": res.get("values") or {},
                "ok": bool(res.get("ready")) and not res.get("error"),
            })
        except Exception as exc:  # noqa: BLE001
            row.update({"ok": False, "error": str(exc)})
        results.append(row)
        print(f"[新建] {'PASS' if row.get('ok') else 'FAIL'} {key:22s} missing={row.get('missing')}")
    return results


def run_update(base: str) -> list[dict[str, Any]]:
    forms = yaml.safe_load((ROOT / "config/form_definitions.yaml").read_text(encoding="utf-8"))["forms"]
    catalog = yaml.safe_load((ROOT / "config/entity_catalog.yaml").read_text(encoding="utf-8"))["entities"]
    conn = db_conn()
    results: list[dict[str, Any]] = []
    try:
        for key, form in forms.items():
            if key == "inventory_sn":
                continue  # 系统生成码，明确不支持修改
            cfg = catalog.get(key) or {}
            table = cfg.get("table")
            if not table:
                results.append({"form_key": key, "ok": False, "error": "实体目录缺表配置"})
                print(f"[修改] FAIL {key:22s} 实体目录缺表配置")
                continue
            keyword = find_keyword(conn, str(table), str(cfg.get("id_field") or "id"))
            field = modify_field(form)
            label = str(field.get("label") or field.get("key") or "")
            message = f"修改{form.get('title') or key}{keyword}，{label}{modify_phrase(field)}。"
            row: dict[str, Any] = {"form_key": key, "keyword": keyword, "message": message}
            try:
                res = post(base + "/form/chat", {
                    "message": message, "form_key": key, "mode": "update", "keyword": keyword,
                })
                values = res.get("values") or {}
                row.update({
                    "wms_api": res.get("wms_api"),
                    "mode": res.get("mode"),
                    "ready": bool(res.get("ready")),
                    "has_id": values.get("Id") not in (None, ""),
                    "missing": [m.get("label") or m.get("key") for m in res.get("missing") or []],
                    "values": values,
                    "ok": bool(res.get("ready")) and values.get("Id") not in (None, "")
                          and str(res.get("mode")) == "update"
                          and str(res.get("wms_api") or "").endswith(".update")
                          and not res.get("error"),
                })
            except Exception as exc:  # noqa: BLE001
                row.update({"ok": False, "error": str(exc)})
            results.append(row)
            print(f"[修改] {'PASS' if row.get('ok') else 'FAIL'} {key:22s} keyword={keyword} missing={row.get('missing')}")
    finally:
        conn.close()
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8100")
    parser.add_argument("--section", default="all", choices=["qa", "create", "update", "all"])
    args = parser.parse_args()

    started = time.strftime("%Y-%m-%d %H:%M:%S")
    results: dict[str, Any] = {"started_at": started, "base": args.base}
    if args.section in ("qa", "all"):
        results["qa"] = run_qa(args.base)
    if args.section in ("create", "all"):
        results["create"] = run_create(args.base)
    if args.section in ("update", "all"):
        results["update"] = run_update(args.base)
    results["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")

    summary = {}
    for section, rows in results.items():
        if isinstance(rows, list):
            summary[section] = {
                "total": len(rows),
                "passed": sum(1 for r in rows if r.get("ok")),
                "failed": [r for r in rows if not r.get("ok")],
            }
    results["summary"] = summary

    report = ROOT / "docs/verification_report.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n===== 汇总 =====")
    for name, s in summary.items():
        print(f"{name}: {s['passed']}/{s['total']} PASS")
    print(f"报告: {report}")


if __name__ == "__main__":
    main()
