"""展示层值中文化回归测试。"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.agent.render import humanize_technical_values  # noqa: E402


def test_warehouse_code_to_name():
    executed = [{"result": {"data": [{"warehouse_code": "ck1", "warehouse_name": "仓库1"}]}}]
    text = "仓库代码 ck1，订单号 AI-ORD-001"
    out = humanize_technical_values(text, executed)
    assert "仓库1" in out
    assert "ck1" not in out
    assert "AI-ORD-001" in out  # 业务单号不动


def test_warning_prefix_stripped():
    text = "警告：location_unavailable: 拣货库位缺失或坐标不可用，已降级排序"
    out = humanize_technical_values(text, [])
    assert "location_unavailable" not in out
    assert "拣货库位缺失或坐标不可用" in out


def test_status_values_translated():
    text = "库位状态：location_unavailable，容量状态：available"
    out = humanize_technical_values(text, [])
    assert "库位坐标不可用" in out
    assert "可用" in out
    assert "location_unavailable" not in out
    assert "available" not in out


def test_numbers_untouched():
    text = "总体积 0.3330000000 立方厘米，总重量 149.20000000 千克"
    out = humanize_technical_values(text, [])
    assert out == text  # 数字逐字不动


def test_business_codes_untouched():
    text = "库位 1-1-2-1，单号 INV-REFRESH-20261207193221，物料 AI-BATTERY-01"
    out = humanize_technical_values(text, [])
    assert out == text


if __name__ == "__main__":
    passed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
            passed += 1
    print(f"===== {passed} PASS =====")
