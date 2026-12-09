"""P1 字段映射外置：换 WMS 只改 YAML，不改 Python；数字安全底线不回归。"""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path

import pytest
import yaml

from app.agent import render

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "field_labels.yaml"
RENDER_PATH = ROOT / "app" / "agent" / "render.py"


def _fallback_keys() -> set[str]:
    tree = ast.parse(RENDER_PATH.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            getattr(target, "id", None) == "_FIELD_LABELS" for target in node.targets
        ):
            return {key.value for key in node.value.keys}
    raise AssertionError("render.py 中未找到 _FIELD_LABELS deprecated fallback")


def _write_labels(path: Path, data: dict) -> None:
    path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )


def _bump_mtime(path: Path) -> None:
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))


def _call(field: dict, adapter: str | None = None) -> dict:
    result: dict = {"ok": True, "data": [field]}
    if adapter:
        result["adapter"] = adapter
    return {"name": "query_inventory", "result": result}


def test_config_covers_all_deprecated_fallback_fields():
    data = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    default = data["default"]
    fallback = _fallback_keys()
    assert len(default) >= len(fallback)
    assert fallback <= set(default), f"YAML 缺少字段: {sorted(fallback - set(default))}"
    assert isinstance(data.get("admin_net_wms"), dict)
    assert isinstance(data.get("example_other_wms"), dict)


def test_custom_label_without_python_change(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    config = tmp_path / "field_labels.yaml"
    _write_labels(config, {"default": {"ok": "执行结果", "custom_wms_field": "自定义标签"}})
    monkeypatch.setenv("FIELD_LABELS_CONFIG", str(config))
    monkeypatch.delenv("WMS_FIELD_LABELS_CONFIG", raising=False)
    monkeypatch.delenv("WMS_ADAPTER", raising=False)

    call = _call({"custom_wms_field": "ABC-1", "qty": "400.0000"})
    first = render.render_tool_readable(call)
    assert "自定义标签：ABC-1" in first
    assert "custom_wms_field" not in first  # 未知键才原样返回，已配置键不出现原键名
    assert "400.0000" in first  # 数字仍逐字照抄

    # 文件变化后按 mtime 自动重载，无需重启/改 Python
    _write_labels(config, {"default": {"ok": "执行结果", "custom_wms_field": "更新后的标签"}})
    _bump_mtime(config)
    second = render.render_tool_readable(call)
    assert "更新后的标签：ABC-1" in second
    assert "自定义标签" not in second


def test_adapter_override_beats_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    config = tmp_path / "field_labels.yaml"
    _write_labels(
        config,
        {
            "default": {"shared_field": "默认标签", "fallback_field": "默认保留"},
            "example_other_wms": {"shared_field": "适配器标签"},
        },
    )
    monkeypatch.setenv("FIELD_LABELS_CONFIG", str(config))
    monkeypatch.delenv("WMS_FIELD_LABELS_CONFIG", raising=False)
    monkeypatch.delenv("WMS_ADAPTER", raising=False)
    monkeypatch.delenv("ACTIVE_ADAPTER", raising=False)

    call = _call({"shared_field": "V", "fallback_field": "W"})
    default_text = render.render_tool_readable(call, adapter="no_such_adapter")
    assert "默认标签：V" in default_text
    assert "默认保留：W" in default_text

    overridden = render.render_tool_readable(call, adapter="example_other_wms")
    assert "适配器标签：V" in overridden
    assert "默认标签" not in overridden
    assert render._label("shared_field", "example_other_wms") == "适配器标签"

    # 从工具结果信封推断适配器
    inferred = render.render_tool_readable(_call({"shared_field": "V"}, "example_other_wms"))
    assert "适配器标签：V" in inferred


def test_missing_or_invalid_config_falls_back_to_deprecated_constant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    missing = tmp_path / "missing.yaml"
    monkeypatch.setenv("FIELD_LABELS_CONFIG", str(missing))
    monkeypatch.delenv("WMS_FIELD_LABELS_CONFIG", raising=False)
    assert render._label("sku_code") == render._FIELD_LABELS["sku_code"]
    assert render._label("brand_new_unknown_key") == "brand_new_unknown_key"

    broken = tmp_path / "broken.yaml"
    broken.write_text("default: [not, a, mapping]\n", encoding="utf-8")
    monkeypatch.setenv("FIELD_LABELS_CONFIG", str(broken))
    assert render._label("sku_code") == render._FIELD_LABELS["sku_code"]


def test_deterministic_rendering_number_safety_no_regression(
    monkeypatch: pytest.MonkeyPatch,
):
    for name in ("FIELD_LABELS_CONFIG", "WMS_FIELD_LABELS_CONFIG", "WMS_ADAPTER"):
        monkeypatch.delenv(name, raising=False)
    executed = [
        {
            "name": "query_inventory",
            "arguments": {"limit": 100},
            "result": {
                "ok": True,
                "count": 3,
                "data": [
                    {
                        "warehouse_name": "仓库1",
                        "sku_code": "AI-BATTERY-01",
                        "on_hand_qty": "400.0000",
                        "available_qty": "383.0000",
                    }
                ],
            },
        }
    ]
    answer = render.render_query_answer(executed)
    assert answer is not None
    assert "账面量 400.0000" in answer and "可用量 383.0000" in answer
    assert "共 3 条" in answer
    assert "393" not in answer and "862" not in answer
    assert render.extract_numbers(answer) <= render.extract_numbers(
        json.dumps(executed, ensure_ascii=False)
    )
    assert render.has_hallucinated_number(answer, executed) is False

    fallback = render.render_executed_fallback(executed)
    assert render.has_hallucinated_number(fallback, executed) is False
    assert render.extract_numbers(fallback) <= render.extract_numbers(
        json.dumps(executed, ensure_ascii=False)
    )
