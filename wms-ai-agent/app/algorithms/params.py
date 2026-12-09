""
from __future__ import annotations

import logging
import os
import threading
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

_logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_PATH = _PROJECT_ROOT / "config" / "algorithm_params.yaml"
_CONFIG_ENV = "WMS_ALGORITHM_PARAMS"

_DEFAULT_PARAMS: dict[str, Any] = {
    "wave": {
        "max_orders_per_wave": 5,
        "max_quantity_per_wave": 50,
        "max_volume_cm3_per_wave": 2000000,
        "max_weight_kg_per_wave": 500,
    },
    "forecast": {
        "trend_smoothing": 1.0,
        "trend_min": -0.9,
        "trend_max": 2.0,
        "confidence_low_pct": 0.8,
        "confidence_high_pct": 1.2,
    },
    "labor": {
        "weight_per_order": 0.35,
        "weight_per_task": 0.5,
        "weight_per_pick_line": 0.05,
        "shift_hours": 8,
    },
    "transfer": {"max_out_ratio": 0.3, "lead_time_days": 3},
    "slotting": {"affinity_bonus": 8.0, "hard_reject_overload": True},
    "reslot": {"heavy_weight_kg": 20, "layer_penalty": 2.0, "affinity_bonus": 3.0},
}

_CACHE: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}
_LOCK = threading.Lock()


def _config_path() -> Path:
    raw = os.environ.get(_CONFIG_ENV, "").strip()
    if raw:
        path = Path(raw).expanduser()
        return path if path.is_absolute() else _PROJECT_ROOT / path
    return _DEFAULT_PATH


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = {k: (dict(v) if isinstance(v, dict) else v) for k, v in base.items()}
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_algorithm_params(path: Path | None = None) -> dict[str, Any]:
    ""
    target = path or _config_path()
    key = str(target)
    try:
        stat = target.stat()
    except OSError:
        with _LOCK:
            _CACHE.pop(key, None)
        return {k: dict(v) if isinstance(v, dict) else v for k, v in _DEFAULT_PARAMS.items()}
    stamp = (stat.st_mtime_ns, stat.st_size)
    with _LOCK:
        cached = _CACHE.get(key)
        if cached is not None and cached[0] == stamp:
            return cached[1]
    try:
        raw = target.read_text(encoding="utf-8")
        data = yaml.safe_load(raw) if yaml is not None else None
    except Exception as exc:
        _logger.warning("算法参数配置加载失败，使用内置默认值: %s (%s)", target, exc)
        with _LOCK:
            _CACHE.pop(key, None)
        return {k: dict(v) if isinstance(v, dict) else v for k, v in _DEFAULT_PARAMS.items()}
    if not isinstance(data, dict):
        return {k: dict(v) if isinstance(v, dict) else v for k, v in _DEFAULT_PARAMS.items()}
    merged = _deep_merge(_DEFAULT_PARAMS, data)
    with _LOCK:
        _CACHE[key] = (stamp, merged)
    return merged


def section(name: str) -> dict[str, Any]:
    ""
    value = load_algorithm_params().get(name)
    return dict(value) if isinstance(value, dict) else {}
