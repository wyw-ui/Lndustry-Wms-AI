"""OCR 图片识别集成测试：用明确标注的合成单据图片验证 RapidOCR 3.x 适配。

注意：这是合成图片，只证明 OCR 链路可用，不代表真实单据识别准确率。
真实准确率需在客户现场用真实单据样本标定。
"""
import pytest

from app.ocr.engine import image_to_text, ocr_available


pytestmark = pytest.mark.skipif(not ocr_available(), reason="未安装 RapidOCR")


def _make_image(path, lines: list[str]) -> None:
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 26)
    img = Image.new("RGB", (760, 60 + 50 * len(lines)), "white")
    draw = ImageDraw.Draw(img)
    for index, line in enumerate(lines):
        draw.text((24, 20 + 50 * index), line, fill="black", font=font)
    img.save(path)


def test_rapidocr_recognizes_synthetic_receipt(tmp_path):
    image = tmp_path / "synthetic_receipt.png"
    _make_image(str(image), ["收货单", "单号：RK-TEST-001", "物料编码：SKU-001", "数量：10"])

    result = image_to_text(str(image))
    assert result["ok"] is True
    assert result["line_count"] >= 4
    # 逐字核对：RapidOCR 3.x RapidOCROutput.txts 适配正确
    assert "RK-TEST-001" in result["text"]
    assert "SKU-001" in result["text"]


def test_missing_image_returns_error():
    result = image_to_text("/tmp/definitely-not-exists-ocr.png")
    assert result["ok"] is False
    assert "不存在" in result["error"]
