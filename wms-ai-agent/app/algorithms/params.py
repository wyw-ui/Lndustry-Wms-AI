""
from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
from datetime import datetime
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
        "early_floor": 1.0,
        "trend_smoothing": 1.0,
        "trend_min": -0.9,
        "trend_max": 2.0,
        "confidence_low_pct": 0.8,
        "confidence_high_pct": 20.0,
        "seasonal_period_days": 7,
        "min_seasonal_samples": 14,
        "seasonal_blend": 0.4,
    },
    "labor": {
        "weight_per_order": 0.35,
        "weight_per_task": 0.5,
        "weight_per_pick_line": 0,
        "shift_hours": 8,
    },
    "replenishment": {"lead_time_days": 3},
    "transfer": {
        "max_out_ratio": 0.3,
        "lead_time_days": 3,
        "in_transit_task_statuses": [1, 2, 3],
    },
    "slotting": {
        "affinity_bonus": 8.0,
        "hard_reject_overload": True,
        "coi_weight": 0.001,
        "available_location_statuses": ["AVAILABLE", "ENABLED", "1"],
        "unavailable_location_statuses": ["DISABLED", "LOCKED", "BLOCKED", "0"],
    },
    "reslot": {
        "heavy_weight_kg": 20,
        "layer_penalty": 2.0,
        "affinity_bonus": 3.0,
        "available_location_statuses": ["AVAILABLE", "ENABLED", "1"],
    },
    "pick_path": {
        "meters_per_grid": 0,
        "walk_speed_m_per_min": 60,
        "pick_minutes_per_stop": 2,
        "active_task_statuses": [1, 2, 3, 7],
        "congestion_weight_per_task": 0,
        "congestion_max_extra": 0.5,
        "idle_device_delay_minutes": 0,
    },
    "inbound": {"in_transit_statuses": [1, 2], "default_arrival_days": 3},
    "anomaly": {
        "task_abnormal_statuses": [5, 6, 7, 8, 9],
        "high_severity_statuses": [6, 7, 8, 9],
        "known_inbound_statuses": [0, 1, 2, 3, 4, 9],
        "cancelled_inbound_statuses": [0],
        "in_transit_statuses": [1, 2],
        "severity_abs_threshold": 10,
        "severity_ratio_threshold": 0.05,
        "severity_ratio_min_abs": 2,
    },
    "fulfillment": {
        # 真实 WmsOutboundOrderStatusEnum：0=已作废，9=已出库（正常终态）
        "cancel_statuses": [0],
        "abnormal_statuses": [5, 6, 9],
        "high_delay_hours": 24,
    },
    "maintenance": {
        "high_risk_interval_ratio": 1.2,
        "medium_risk_cycle_ratio": 0.8,
    },
}

ALGORITHM_VERSION = "2026-12-11.8"


def decision_time() -> datetime:
    """统一决策时刻：算法侧历史回放的唯一时间入口。

    默认返回本机时区的朴素 datetime（与既有 date 运算契约一致）。设置
    WMS_DECISION_TIMEZONE（如 Asia/Shanghai）后，按该时区取当前时间并去掉
    tzinfo，仍返回朴素 datetime，避免 aware/naive 混用导致算法比较崩溃。
    这样跨时区部署时"今天/日切"口径固定为配置时区，而不是随服务器时区漂移。
    """
    now = datetime.now()
    tz_name = os.environ.get("WMS_DECISION_TIMEZONE", "").strip()
    if not tz_name:
        return now
    try:
        from zoneinfo import ZoneInfo

        return now.astimezone(ZoneInfo(tz_name)).replace(tzinfo=None)
    except Exception as exc:  # noqa: BLE001
        _logger.warning("决策时区 %s 无效，沿用本机时区: %s", tz_name, exc)
        return now


def validate_algorithm_config(data: dict[str, Any]) -> list[str]:
    """配置自洽校验：返回告警列表，不阻断加载（历史配置仍可读）。"""
    warnings: list[str] = []
    forecast = data.get("forecast")
    if isinstance(forecast, dict):
        legacy = forecast.get("trend_smoothing")
        current = forecast.get("early_floor")
        if legacy is not None and current is not None and str(legacy) != str(current):
            warnings.append(
                f"forecast.early_floor={current} 与旧键 trend_smoothing={legacy} 同时存在且不同；"
                "当前实现优先 early_floor，请删除旧键避免歧义"
            )
    anomaly = data.get("anomaly")
    if isinstance(anomaly, dict):
        known = set(anomaly.get("known_inbound_statuses") or [])
        for key in ("cancelled_inbound_statuses", "in_transit_statuses"):
            subset = set(anomaly.get(key) or [])
            stray = subset - known
            if stray:
                warnings.append(
                    f"anomaly.{key}={sorted(subset)} 含未列入 known_inbound_statuses 的状态 {sorted(stray)}；"
                    "这些状态仍会被跳过，但建议补齐全集避免口径不一致"
                )
    fulfillment = data.get("fulfillment")
    if isinstance(fulfillment, dict):
        cancel = set(fulfillment.get("cancel_statuses") or [])
        abnormal = set(fulfillment.get("abnormal_statuses") or [])
        overlap = cancel & abnormal
        if overlap:
            warnings.append(
                f"fulfillment.cancel_statuses 与 abnormal_statuses 重叠 {sorted(overlap)}；"
                "作废单据应只算取消，不应同时算异常"
            )
    return warnings


def params_fingerprint() -> str:
    raw = json.dumps(
        load_algorithm_params(), sort_keys=True, ensure_ascii=False, default=str
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def algorithm_meta(**extra: Any) -> dict[str, Any]:
    return {
        "algorithm_version": ALGORITHM_VERSION,
        "params_hash": params_fingerprint(),
        **extra,
    }


def page_meta(total: int, returned: int, **extra: Any) -> dict[str, Any]:
    meta = algorithm_meta(**extra)
    meta.update(
        {
            "total_count": total,
            "returned_count": returned,
            "truncated": returned < total,
        }
    )
    return meta


def reason_code(total: int, *, no_data: bool = False, all_zero: bool = False) -> str | None:
    if no_data:
        return "no_data"
    if all_zero:
        return "all_zero"
    if total == 0:
        return "filtered"
    return None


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
    for warning in validate_algorithm_config(data):
        _logger.warning("算法参数配置告警: %s", warning)
    with _LOCK:
        _CACHE[key] = (stamp, merged)
    return merged


def section(name: str) -> dict[str, Any]:
    ""
    value = load_algorithm_params().get(name)
    return dict(value) if isinstance(value, dict) else {}
