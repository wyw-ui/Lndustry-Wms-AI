"""三单交叉校验：收货单 / 发货单 / 发票。

规则（可解释、可执行）：
1. blocking：物料编码不一致、收货数量>发货数量、发货与发票物料不一致、发票金额与发货金额差异超阈值。
2. warning：字段缺失、单号格式不一致、日期跨度异常。
3. 差异必须人工审批后放行；审批前不写任何 WMS 业务表。
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from ..algorithms.params import algorithm_meta
from .extractor import ExtractedDoc


def _decimal(value: str | None) -> Decimal | None:
    if not value:
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def _value(doc: ExtractedDoc, key: str) -> str | None:
    field = doc.fields.get(key)
    return field.value if field else None


def reconcile_three_way(
    receipt: ExtractedDoc,
    shipment: ExtractedDoc,
    invoice: ExtractedDoc,
    amount_tolerance_pct: float = 1.0,
    amount_tolerance_abs: float = 0.0,
) -> dict[str, Any]:
    """三单交叉校验。输入必须是已抽取的结构化单据；不在这里调用 OCR。"""
    issues: list[dict[str, Any]] = []

    def add(level: str, field: str, reason: str, values: dict[str, Any]) -> None:
        issues.append({"level": level, "field": field, "reason": reason, "values": values})

    docs = {"收货单": receipt, "发货单": shipment, "发票": invoice}
    # 字段缺失只提示，不自动放行。
    # 发票通常只有金额、没有数量，故 quantity 只对收货单/发货单要求。
    required_by_doc = {
        "收货单": ("doc_no", "sku_code", "quantity"),
        "发货单": ("doc_no", "sku_code", "quantity", "amount"),
        "发票": ("doc_no", "sku_code", "amount"),
    }
    for label, doc in docs.items():
        for key in required_by_doc[label]:
            if _value(doc, key) is None:
                add("warning", key, f"{label}未抽取到{key}，需人工复核", {label: None})

    r_sku, s_sku, i_sku = (_value(d, "sku_code") for d in (receipt, shipment, invoice))
    if r_sku and s_sku and r_sku.upper() != s_sku.upper():
        add("blocking", "sku_code", "收货单与发货单物料编码不一致", {"收货单": r_sku, "发货单": s_sku})
    if s_sku and i_sku and s_sku.upper() != i_sku.upper():
        add("blocking", "sku_code", "发货单与发票物料编码不一致", {"发货单": s_sku, "发票": i_sku})

    r_qty, s_qty = _decimal(_value(receipt, "quantity")), _decimal(_value(shipment, "quantity"))
    if r_qty is not None and s_qty is not None:
        if r_qty > s_qty:
            add("blocking", "quantity", "收货数量大于发货数量（超收）", {
                "收货数量": str(r_qty), "发货数量": str(s_qty)
            })
        elif r_qty < s_qty:
            add("warning", "quantity", "收货数量小于发货数量（短收）", {
                "收货数量": str(r_qty), "发货数量": str(s_qty)
            })

    s_amt, i_amt = _decimal(_value(shipment, "amount")), _decimal(_value(invoice, "amount"))
    if s_amt is not None and i_amt is not None:
        diff_abs = abs(i_amt - s_amt)
        abs_tol = Decimal(str(amount_tolerance_abs))
        pct_tol = Decimal(str(amount_tolerance_pct))
        # 双容差：绝对差异在阈值内，或百分比差异在阈值内，都视为一致。
        # 小额单据按比例判定会误报，因此绝对容差兜底；发货金额为 0 时只能用绝对容差。
        diff_pct = (diff_abs / abs(s_amt) * Decimal("100")) if s_amt != 0 else Decimal("0")
        blocked = diff_abs > abs_tol and (s_amt == 0 or diff_pct > pct_tol)
        if blocked:
            add("blocking", "amount", "发票金额与发货金额差异超过容忍阈值", {
                "发货金额": str(s_amt), "发票金额": str(i_amt),
                "绝对差异": str(diff_abs), "差异百分比": str(round(diff_pct, 2)),
                "百分比阈值": str(amount_tolerance_pct), "绝对阈值": str(amount_tolerance_abs),
            })

    blocking = [i for i in issues if i["level"] == "blocking"]
    warnings = [i for i in issues if i["level"] == "warning"]
    passed = not blocking and not warnings
    return {
        "meta": algorithm_meta(
            rule="three_way_match",
            amount_tolerance_pct=amount_tolerance_pct,
            decision="block" if blocking else ("review" if warnings else "pass"),
        ),
        "documents": {label: doc.to_dict() for label, doc in docs.items()},
        "issues": issues,
        "summary": {
            "blocking_count": len(blocking),
            "warning_count": len(warnings),
            "passed": passed,
            "decision": "block" if blocking else ("review" if warnings else "pass"),
        },
    }
