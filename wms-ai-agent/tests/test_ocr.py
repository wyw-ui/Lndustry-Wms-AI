"""单据 OCR 核对测试：抽取规则、三单交叉校验、差异分级与拦截。不依赖 OCR 引擎。"""
from app.ocr.engine import reconcile_documents
from app.ocr.extractor import extract_doc
from app.ocr.reconcile import reconcile_three_way


def _receipt(qty="10", sku="SKU-001", no="RK-001") -> str:
    return f"收货单\n单号：{no}\n物料编码：{sku}\n物料名称：电机\n数量：{qty}\n日期：2026-12-18"


def _shipment(qty="10", sku="SKU-001", no="FH-001", amount="1000") -> str:
    return f"发货单\n单号：{no}\n物料编码：{sku}\n数量：{qty}\n金额：{amount}\n日期：2026-12-18"


def _invoice(sku="SKU-001", no="FP-001", amount="1000") -> str:
    return f"发票\n发票号码：{no}\n物料编码：{sku}\n价税合计：{amount}\n日期：2026-12-18"


def test_extract_fields_from_text():
    doc = extract_doc("receipt", _receipt())
    assert doc.fields["doc_no"].value == "RK-001"
    assert doc.fields["sku_code"].value == "SKU-001"
    assert doc.fields["quantity"].value == "10"
    assert doc.fields["sku_name"].value == "电机"


def test_three_way_pass_when_all_match():
    docs = (
        extract_doc("receipt", _receipt()),
        extract_doc("shipment", _shipment()),
        extract_doc("invoice", _invoice()),
    )
    result = reconcile_three_way(*docs)
    assert result["summary"]["passed"] is True
    assert result["summary"]["decision"] == "pass"
    assert result["summary"]["blocking_count"] == 0


def test_over_receipt_is_blocking():
    docs = (
        extract_doc("receipt", _receipt(qty="12")),
        extract_doc("shipment", _shipment(qty="10")),
        extract_doc("invoice", _invoice()),
    )
    result = reconcile_three_way(*docs)
    assert result["summary"]["blocking_count"] >= 1
    assert any("超收" in i["reason"] for i in result["issues"])
    assert result["summary"]["decision"] == "block"


def test_sku_mismatch_between_shipment_and_invoice_is_blocking():
    docs = (
        extract_doc("receipt", _receipt()),
        extract_doc("shipment", _shipment()),
        extract_doc("invoice", _invoice(sku="SKU-999")),
    )
    result = reconcile_three_way(*docs)
    assert any("发货单与发票物料编码不一致" in i["reason"] for i in result["issues"])


def test_amount_over_tolerance_is_blocking():
    docs = (
        extract_doc("receipt", _receipt()),
        extract_doc("shipment", _shipment(amount="1000")),
        extract_doc("invoice", _invoice(amount="1050")),
    )
    result = reconcile_three_way(*docs, amount_tolerance_pct=1.0)
    assert any("金额差异超过容忍阈值" in i["reason"] for i in result["issues"])


def test_reconcile_documents_uses_text_without_ocr_engine():
    result = reconcile_documents(
        {"text": _receipt()},
        {"text": _shipment()},
        {"text": _invoice()},
    )
    assert result["ok"] is True
    assert result["summary"]["passed"] is True
    assert "未提供" in result["ocr"]["source_label"] or "测试文本" in result["ocr"]["source_label"]


def test_missing_document_is_rejected():
    result = reconcile_documents({"text": _receipt()}, {}, {"text": _invoice()})
    assert result["ok"] is False
    assert "shipment" in result["error"]
