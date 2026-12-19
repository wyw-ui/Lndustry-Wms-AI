from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "algorithm_backtest.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("algorithm_backtest", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_backtest_helpers_are_deterministic() -> None:
    mod = _load_module()
    assert mod.num("1.25") == 1.25
    assert mod.num(None, 7.0) == 7.0
    table = mod.md_table(["a", "b"], [[1, "x|y"]])
    assert table.splitlines()[0] == "| a | b |"
    assert "x\\|y" in table


def test_merge_params_only_touches_target_section() -> None:
    mod = _load_module()
    base = {"forecast": {"a": 1}, "replenishment": {"lead_time_days": 3}}
    merged = mod.merge_params(base, "forecast", {"a": 2})
    assert merged["forecast"]["a"] == 2
    assert merged["replenishment"]["lead_time_days"] == 3
    assert base["forecast"]["a"] == 1  # 原对象不被修改
