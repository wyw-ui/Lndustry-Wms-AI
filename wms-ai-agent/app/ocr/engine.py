"""OCR 引擎适配：RapidOCR 可选依赖，未安装时明确提示，绝不假装识别成功。"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

from .extractor import extract_doc
from .reconcile import reconcile_three_way


def ocr_available() -> bool:
    return importlib.util.find_spec("rapidocr") is not None


def image_to_text(image_path: str) -> dict[str, Any]:
    """用 RapidOCR 识别图片文字。未安装或图片无效时明确返回错误，不返回空字符串假装成功。"""
    if not ocr_available():
        return {
            "ok": False,
            "error": "未安装 RapidOCR，无法识别图片；请执行 pip install rapidocr onnxruntime，或改用 text 字段传入已识别的文本。",
        }
    path = Path(image_path)
    if not path.exists() or not path.is_file():
        return {"ok": False, "error": f"图片文件不存在：{image_path}"}
    try:
        from rapidocr import RapidOCR  # type: ignore

        engine = RapidOCR()
        output = engine(str(path))
        # RapidOCR 3.x 返回 RapidOCROutput 对象（.txts）；旧版返回 (result, elapse) 元组。
        txts = getattr(output, "txts", None)
        if txts is None and isinstance(output, (tuple, list)) and output:
            first = output[0]
            txts = [item[1] for item in (first or []) if len(item) >= 2]
        lines = [str(item).strip() for item in (txts or []) if str(item).strip()]
        return {"ok": True, "text": "\n".join(lines), "line_count": len(lines)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"OCR 识别失败：{exc}"}


def reconcile_documents(
    receipt: dict[str, Any],
    shipment: dict[str, Any],
    invoice: dict[str, Any],
    amount_tolerance_pct: float = 1.0,
) -> dict[str, Any]:
    """三单核对主入口。每单可传 text（已识别文本）或 image_path（需 OCR 引擎）。"""
    docs: dict[str, Any] = {}
    ocr_notes: list[str] = []
    for key, payload in (("receipt", receipt), ("shipment", shipment), ("invoice", invoice)):
        payload = payload or {}
        text = str(payload.get("text") or "")
        image_path = str(payload.get("image_path") or "")
        if not text and image_path:
            recognized = image_to_text(image_path)
            if not recognized.get("ok"):
                return {"ok": False, "error": f"{key} 图片识别失败：{recognized.get('error')}"}
            text = str(recognized["text"])
            ocr_notes.append(f"{key}: RapidOCR 识别 {recognized.get('line_count', 0)} 行")
        elif not text:
            return {"ok": False, "error": f"{key} 未提供 text 或 image_path"}
        docs[key] = extract_doc(key, text)

    result = reconcile_three_way(docs["receipt"], docs["shipment"], docs["invoice"], amount_tolerance_pct)
    result["ok"] = True
    result["ocr"] = {
        "engine": "RapidOCR" if ocr_available() else "未提供（本次使用已识别文本）",
        "notes": ocr_notes or ["本次输入为已识别文本，未调用 OCR 引擎"],
        "source_label": "测试文本" if not ocr_notes else "图片 OCR 识别",
    }
    return result
