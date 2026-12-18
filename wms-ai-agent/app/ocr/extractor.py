"""单据字段抽取：从 OCR 文本行抽取结构化字段。

规则可配置（config/ocr_fields.yaml），不写死在某张单据格式上。
抽取结果是"候选值"，置信度低的字段必须人工复核，不自动放行。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

BASE_DIR = Path(__file__).resolve().parents[2]
_CONFIG_PATH = BASE_DIR / "config" / "ocr_fields.yaml"

_DEFAULT_PATTERNS: dict[str, list[str]] = {
    "doc_no": [r"(?:单号|单据编号|发票号码|No\.?|编号)\s*[:：]?\s*([A-Za-z0-9\-_]{4,40})"],
    "date": [r"(?:日期|制单日期|开票日期)\s*[:：]?\s*(\d{4}[-/年]\d{1,2}[-/月]\d{1,2})"],
    "sku_code": [r"(?:物料编码|物料号|SKU|商品编码)\s*[:：]?\s*([A-Za-z0-9\-_]{2,40})"],
    "sku_name": [r"(?:物料名称|品名|商品名称)\s*[:：]?\s*([\u4e00-\u9fa5A-Za-z0-9()（）\s]{2,40})"],
    "quantity": [r"(?:数量|实收数量|发货数量)\s*[:：]?\s*(\d+(?:\.\d+)?)"],
    "amount": [r"(?:金额|含税金额|价税合计)\s*[:：]?\s*[¥￥]?\s*(\d+(?:\.\d+)?)"],
}


@dataclass
class ExtractedField:
    value: str
    confidence: str  # high | medium | low
    source_line: str


@dataclass
class ExtractedDoc:
    doc_type: str
    fields: dict[str, ExtractedField] = field(default_factory=dict)
    raw_lines: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "doc_type": self.doc_type,
            "fields": {
                key: {"value": item.value, "confidence": item.confidence, "source_line": item.source_line}
                for key, item in self.fields.items()
            },
            "raw_lines": self.raw_lines,
        }


def _load_patterns() -> dict[str, list[str]]:
    if not _CONFIG_PATH.exists():
        return _DEFAULT_PATTERNS
    try:
        data = yaml.safe_load(_CONFIG_PATH.read_text(encoding="utf-8")) or {}
    except Exception:
        return _DEFAULT_PATTERNS
    patterns = data.get("patterns") if isinstance(data, dict) else None
    return patterns if isinstance(patterns, dict) and patterns else _DEFAULT_PATTERNS


def extract_doc(doc_type: str, ocr_text: str) -> ExtractedDoc:
    """从 OCR 文本抽取单据字段。doc_type: receipt(收货单)/shipment(发货单)/invoice(发票)。"""
    lines = [line.strip() for line in str(ocr_text or "").splitlines() if line.strip()]
    result = ExtractedDoc(doc_type=doc_type, raw_lines=lines)
    patterns = _load_patterns()
    for field_name, regexes in patterns.items():
        for regex in regexes:
            try:
                compiled = re.compile(regex)
            except re.error:
                continue
            for line in lines:
                match = compiled.search(line)
                if not match:
                    continue
                value = (match.group(1) if match.groups() else match.group(0)).strip()
                if not value:
                    continue
                confidence = "high" if regex in _DEFAULT_PATTERNS.get(field_name, []) else "medium"
                result.fields[field_name] = ExtractedField(
                    value=value, confidence=confidence, source_line=line
                )
                break
            if field_name in result.fields:
                break
    return result
