"""用真实业务数据生成单据样本，验证 OCR 字段抽取与三单核对准确率。

边界（必须随报告一起看）：
- 字段值来自真实 MySQL 出入库单；金额与发票号是派生的测试值（真实库无金额字段）。
- 样本是打印体渲染图片，不是现场拍照/手写单据；准确率只证明 OCR+规则链路可用，
  不代表现场识别率。现场准确率必须用真实拍照单据重新标定。
"""
from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

import pymysql
import yaml
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

from app.ocr.engine import image_to_text, ocr_available  # noqa: E402
from app.ocr.extractor import extract_doc  # noqa: E402
from app.ocr.reconcile import reconcile_three_way  # noqa: E402

SAMPLE_DIR = BASE_DIR / ".agent-runs" / "ocr-samples"
REPORT_DIR = BASE_DIR.parent / "docs" / "ai-fulltest"
REPORT_JSON = REPORT_DIR / "ocr-real-sample-accuracy-2026-12-18.json"
REPORT_MD = REPORT_DIR / "ocr-real-sample-accuracy-2026-12-18.md"


def _db() -> pymysql.connections.Connection:
    env: dict[str, str] = {}
    for line in (BASE_DIR / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip()
    return pymysql.connect(
        host=env["DB_HOST"], port=int(env["DB_PORT"]), user=env["DB_USER"],
        password=env["DB_PASSWORD"], database=env["DB_NAME"], charset="utf8mb4",
    )


def _fetch_real_rows() -> tuple[dict, dict]:
    conn = _db()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """SELECT i.order_no, i.receive_time, d.recv_qty, s.code, s.name
               FROM wms_inbound_order i JOIN wms_inbound_order_detail d ON d.order_id = i.id
               LEFT JOIN wms_item_sku s ON s.id = d.sku_id
               WHERE i.is_delete = 0 AND d.recv_qty > 0 AND i.receive_time IS NOT NULL
               ORDER BY i.id DESC LIMIT 1"""
        )
        inbound = cursor.fetchone()
        cursor.execute(
            """SELECT o.order_no, o.ship_time, d.picked_qty, s.code, s.name
               FROM wms_outbound_order o JOIN wms_outbound_order_detail d ON d.order_id = o.id
               LEFT JOIN wms_item_sku s ON s.id = d.sku_id
               WHERE o.is_delete = 0 AND d.picked_qty > 0 AND o.ship_time IS NOT NULL
               ORDER BY o.id DESC LIMIT 1"""
        )
        outbound = cursor.fetchone()
    finally:
        conn.close()
    if not inbound or not outbound:
        raise RuntimeError("真实库没有可用于样本的入库单/出库单")
    fmt = lambda value: format(Decimal(str(value)).normalize(), "f")
    return (
        {
            "doc_no": inbound[0], "date": inbound[1].strftime("%Y-%m-%d"),
            "quantity": fmt(inbound[2]), "sku_code": inbound[3], "sku_name": inbound[4],
        },
        {
            "doc_no": outbound[0], "date": outbound[1].strftime("%Y-%m-%d"),
            "quantity": fmt(outbound[2]), "sku_code": outbound[3], "sku_name": outbound[4],
        },
    )


def _render(path: Path, title: str, fields: list[tuple[str, str]]) -> None:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 26)
    bold = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 32)
    img = Image.new("RGB", (900, 100 + 56 * len(fields)), "white")
    draw = ImageDraw.Draw(img)
    draw.text((40, 24), title, fill="black", font=bold)
    for index, (label, value) in enumerate(fields):
        draw.text((40, 86 + 56 * index), f"{label}：{value}", fill="black", font=font)
    img.save(path)


def _doc_lines(doc_type: str, data: dict, amount: str | None = None) -> list[tuple[str, str]]:
    labels = {
        "receipt": ("收货单", "单号", "日期", "物料编码", "物料名称", "实收数量"),
        "shipment": ("发货单", "单号", "日期", "物料编码", "物料名称", "发货数量"),
        "invoice": ("发票", "发票号码", "开票日期", "物料编码", "品名", "含税金额"),
    }
    title, no_label, date_label, code_label, name_label, last_label = labels[doc_type]
    last_value = amount if doc_type == "invoice" else data["quantity"]
    lines = [
        (no_label, data["doc_no"]), (date_label, data["date"]),
        (code_label, data["sku_code"]), (name_label, data["sku_name"]),
        (last_label, last_value),
    ]
    if doc_type == "shipment":
        lines.append(("含税金额", data.get("amount", "")))
    return lines


def _read(path: Path, doc_type: str) -> tuple[dict, dict]:
    ocr = image_to_text(str(path))
    if not ocr.get("ok"):
        raise RuntimeError(f"OCR 失败 {path.name}: {ocr.get('error')}")
    return ocr, extract_doc(doc_type, ocr["text"]).to_dict()


def main() -> None:
    if not ocr_available():
        raise RuntimeError("RapidOCR 未安装，无法执行真实样本评测")
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    inbound, outbound = _fetch_real_rows()
    amount = str((Decimal(inbound["quantity"]) * Decimal("12.5")).quantize(Decimal("0.01")))

    cases = [
        {
            "name": "一致场景（同一真实入库单数据）",
            "receipt": inbound,
            "shipment": incoming_as_shipment(inbound, amount),
            "invoice": {**inbound, "doc_no": f"FP-{inbound['doc_no']}", "amount": amount},
        },
        {
            "name": "差异拦截场景（收货单与真实出库单混用）",
            "receipt": inbound,
            "shipment": {**outbound, "amount": str((Decimal(outbound["quantity"]) * Decimal("9.9")).quantize(Decimal("0.01")))},
            "invoice": {**outbound, "doc_no": f"FP-{outbound['doc_no']}", "amount": str((Decimal(outbound["quantity"]) * Decimal("9.9")).quantize(Decimal("0.01")))},
        },
    ]

    results: list[dict] = []
    total = hit = 0
    for case_index, case in enumerate(cases):
        docs: dict[str, dict] = {}
        expected: dict[str, dict[str, str]] = {}
        for doc_type in ("receipt", "shipment", "invoice"):
            data = case[doc_type]
            path = SAMPLE_DIR / f"case{case_index + 1}_{doc_type}.png"
            titles = {"receipt": "收货单", "shipment": "发货单", "invoice": "发票"}
            _render(path, titles[doc_type], _doc_lines(doc_type, data, data.get("amount")))
            ocr, extracted = _read(path, doc_type)
            docs[doc_type] = {"image": path.name, "ocr": ocr, "extracted": extracted}
            want = {
                "doc_no": data["doc_no"], "date": data["date"],
                "sku_code": data["sku_code"], "sku_name": data["sku_name"],
            }
            if doc_type == "invoice":
                want["amount"] = data.get("amount", "")
            else:
                want["quantity"] = data["quantity"]
                if doc_type == "shipment":
                    want["amount"] = data.get("amount", "")
            expected[doc_type] = want
            for key, value in want.items():
                total += 1
                got = extracted["fields"].get(key, {}).get("value")
                if got == value:
                    hit += 1

        from app.ocr.extractor import ExtractedDoc, ExtractedField
        parsed = {}
        for doc_type, payload in docs.items():
            fields = {
                key: ExtractedField(value=item["value"], confidence=item["confidence"], source_line=item["source_line"])
                for key, item in payload["extracted"]["fields"].items()
            }
            parsed[doc_type] = ExtractedDoc(doc_type=doc_type, fields=fields, raw_lines=payload["extracted"]["raw_lines"])
        recon = reconcile_three_way(parsed["receipt"], parsed["shipment"], parsed["invoice"])
        results.append({
            "name": case["name"], "documents": docs, "expected": expected,
            "expected_amount_note": "金额与发票号为派生测试值（真实库无金额字段）",
            "reconcile": recon,
        })

    report = {
        "source": "真实 MySQL 出入库单字段 + 派生金额/发票号",
        "sample_type": "打印体渲染图片（不是现场拍照/手写单据）",
        "boundary": "字段准确率只验证 OCR+抽取规则链路；现场拍照识别率需用真实单据另行标定",
        "engine": "RapidOCR 3.x",
        "fields_total": total,
        "fields_hit": hit,
        "field_accuracy_pct": round(hit / total * 100, 2) if total else 0,
        "cases": results,
    }
    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# OCR 真实数据样本准确率报告", "",
        "- 数据来源：真实 MySQL 入库单/出库单字段；金额与发票号为派生测试值（真实库无金额字段）",
        "- 样本类型：按单据版式渲染的打印体图片，**不是现场拍照/手写单据**",
        "- 准确率口径：字段值完全一致算命中，只验证 OCR + 字段抽取规则链路",
        f"- 字段级准确率：{report['field_accuracy_pct']}%（{hit}/{total}）", "",
    ]
    for case in results:
        recon = case["reconcile"]
        lines += [
            f"## {case['name']}", "",
            f"- 三单核对结论：{recon['summary']['decision']}（拦截 {recon['summary']['blocking_count']} 项，需复核 {recon['summary']['warning_count']} 项）",
            "- 样本图片：" + "、".join(item["image"] for item in case["documents"].values()), "",
        ]
        for doc_type, payload in case["documents"].items():
            got = {key: item["value"] for key, item in payload["extracted"]["fields"].items()}
            lines.append(f"- {doc_type} 抽取：{json.dumps(got, ensure_ascii=False)}")
        lines.append("")
    lines += ["## 边界", "", "- 现场拍照、手写、褶皱、光照、印章遮挡等场景未覆盖，不得用本报告承诺现场准确率。", ""]
    REPORT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({
        "field_accuracy_pct": report["field_accuracy_pct"],
        "hit": hit, "total": total,
        "decisions": [item["reconcile"]["summary"]["decision"] for item in results],
        "report": str(REPORT_MD),
    }, ensure_ascii=False, indent=2))


def incoming_as_shipment(data: dict, amount: str) -> dict:
    """一致场景：用真实入库数据复制为发货/发票字段，金额派生。"""
    return {**data, "amount": amount}


if __name__ == "__main__":
    main()
