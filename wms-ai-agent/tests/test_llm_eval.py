from __future__ import annotations

import importlib.util
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "llm_eval.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("llm_eval", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_adversarial_guard_cases_all_pass_without_llm() -> None:
    mod = _load_module()
    data = yaml.safe_load(mod.MATRIX.read_text(encoding="utf-8")) or {}
    cases = data.get("adversarial_cases") or []
    assert len(cases) >= 8
    hits, total, rows = mod.run_adversarial(cases)
    assert total == len(cases)
    assert hits == total, rows


def test_eval_matrix_has_separate_generalization_and_intent_sets() -> None:
    mod = _load_module()
    data = yaml.safe_load(mod.MATRIX.read_text(encoding="utf-8")) or {}
    assert len(data.get("generalization_cases") or []) >= 20
    assert len(data.get("intent_cases") or []) >= 10
    assert len(data.get("adversarial_cases") or []) >= 10
