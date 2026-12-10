""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.agent.render import humanize_datetime, humanize_technical_values, _render_stock_movements, _format_value  # noqa: E402


def test_warehouse_code_to_name():
    executed = [{"result": {"data": [{"warehouse_code": "ck1", "warehouse_name": "仓库1"}]}}]
    text = "仓库代码 ck1，订单号 AI-ORD-001"
    out = humanize_technical_values(text, executed)
    assert "仓库1" in out
    assert "ck1" not in out
    assert "AI-ORD-001" in out  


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
    assert out == text  


def test_business_codes_untouched():
    text = "库位 1-1-2-1，单号 INV-REFRESH-20261207193221，物料 AI-BATTERY-01"
    out = humanize_technical_values(text, [])
    assert out == text


def test_datetime_iso_with_seconds():
    text = "发生时间 2026-12-09T05:01:28，记录时间 2026-12-09 06:07:08"
    out = humanize_datetime(text)
    assert "2026年12月09日 05时01分28秒" in out
    assert "2026年12月09日 06时07分08秒" in out
    assert "T05" not in out


def test_datetime_iso_millis_and_timezone():
    text = "时间 2026-12-09T05:01:28.123456+08:00 与 2026/12/9T5:1:2Z"
    out = humanize_datetime(text)
    assert "2026年12月09日 05时01分28秒" in out
    assert "2026年12月09日 05时01分02秒" in out
    assert ".123456" not in out
    assert "+08:00" not in out


def test_datetime_date_only_no_fake_time():
    text = "窗口 2026-12-09，已完成"
    out = humanize_datetime(text)
    assert out == "窗口 2026年12月09日，已完成"


def test_direction_code_mapped_to_chinese():
    result = {"data": [{
        "sku_code": "AI-BATTERY-01", "sku_name": "AI模拟电池",
        "direction": 2, "quantity": "-20.0000",
        "biz_no": "INV-REFRESH-1", "occurred_at": "2026-12-07T19:32:22",
    }]}
    lines = _render_stock_movements(result, None)
    joined = "\n".join(lines)
    assert "流水类型：出库" in joined
    assert "方向 2" not in joined
    assert "2026年12月07日 19时32分22秒" in humanize_datetime(joined)


def test_datetime_business_codes_untouched():
    text = "单号 INV-REFRESH-20261207193221，物料 AI-BATTERY-01"
    assert humanize_datetime(text) == text


def test_maintenance_type_code_mapped_to_chinese():
    text = "维护类型 1；维护类型：3；维护类型4"
    out = humanize_technical_values(text, [])
    assert "维护类型 保养" in out
    assert "维护类型：点检" in out
    assert "维护类型校准" in out
    assert "维护类型 1" not in out


def test_tool_narration_phrases_are_removed():
    text = "根据 补货建议 工具的查询结果，当前没有生成建议"
    out = humanize_technical_values(text, [])
    assert "工具" not in out
    assert "根据 补货建议 结果" in out


def test_small_scientific_notation_is_expanded():
    from decimal import Decimal

    assert _format_value(Decimal("1.2E-6")) == "0.0000012"
    out = humanize_technical_values("误差 1.2E-6，总量 0E-8", [])
    assert "1.2E-6" not in out
    assert "0.0000012" in out
    assert "0E-8" not in out


def test_tool_name_leak_is_humanized():
    text = "根据 suggest_waves 工具的建议，生成了以下波次组合"
    out = humanize_technical_values(text, [])
    assert "suggest_waves" not in out
    assert "波次组合建议" in out
    assert "工具的建议" not in out


def test_decimal_zero_is_not_scientific_notation():
    from decimal import Decimal

    assert _format_value(Decimal("0E-8")) == "0"
    out = humanize_technical_values("总体积 0E-8 cm³，总重量 0.000E-8 kg", [])
    assert "0E-8" not in out
    assert "0.000E-8" not in out
    assert "总体积 0 cm³" in out


if __name__ == "__main__":
    passed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
            passed += 1
    print(f"===== {passed} PASS =====")
