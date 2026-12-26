"""P3-14 立库现场标定值落库与未标定降级口径。

- 标定 SOP/参数语义：config/calibration.yaml
- 运行时标定值：config/calibration_values.yaml（POST /calibration 写入，重启后生效）
- 物理上限真源：app/simulation/engine.py 的 CALIBRATION_LIMITS
"""
from __future__ import annotations

import math
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

import yaml

from .simulation.engine import CALIBRATION_LIMITS

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
SOP_PATH = CONFIG_DIR / "calibration.yaml"
VALUES_PATH = CONFIG_DIR / "calibration_values.yaml"


def _load(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _merge_calibration(
    db_values: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """合并 SOP、本地文件值与审计库真源（DB 优先，跨实例一致）。"""
    sop = _load(SOP_PATH)
    stored = _load(VALUES_PATH)
    local_values = stored.get("values") if isinstance(stored.get("values"), dict) else {}
    # P3-B：审计库是真源；DB 不可用时降级本地 YAML 并明确标注 data_source。
    values = dict(local_values)
    if db_values:
        values.update(db_values)
    source = "audit_db" if db_values else "local_yaml_only"
    parameters: dict[str, Any] = {}
    for key, spec in (sop.get("parameters") or {}).items():
        if not isinstance(spec, dict):
            continue
        value = values.get(key, spec.get("value"))
        parameters[key] = {
            **spec,
            "value": value,
            "source": (
                "site_calibration" if key in values else "default_or_uncalibrated"
            ),
            "calibrated": _is_calibrated(key, value),
        }
    return {
        "version": sop.get("version", 1),
        "data_source": source,
        "sop": sop.get("sop") or {},
        "degradation": sop.get("degradation") or {},
        "parameters": parameters,
        "calibrated_count": sum(1 for item in parameters.values() if item["calibrated"]),
        "saved_at": stored.get("saved_at"),
        "saved_by": stored.get("saved_by"),
    }


@lru_cache(maxsize=1)
def _cached_calibration() -> dict[str, Any]:
    return _merge_calibration(None)


def load_calibration(db_values: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """合并 SOP、默认值与现场落库值，输出每个参数的 calibrated 状态与降级口径。"""
    if db_values is None:
        return _cached_calibration()
    return _merge_calibration(db_values)


# 兼容既有调用方与测试：load_calibration.cache_clear()
load_calibration.cache_clear = _cached_calibration.cache_clear  # type: ignore[attr-defined]


def _is_calibrated(key: str, value: Any) -> bool:
    if value is None or isinstance(value, bool):
        return False
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    if not math.isfinite(number) or number <= 0:
        return False
    limit = CALIBRATION_LIMITS.get(key)
    if limit is not None and number > limit:
        return False
    return True


def validate_calibration_update(payload: Mapping[str, Any]) -> dict[str, float | int]:
    """校验现场标定值；拒绝非数值、<=0、超过物理合理上限的参数。"""
    sop = _load(SOP_PATH)
    allowed = set((sop.get("parameters") or {}).keys())
    cleaned: dict[str, float | int] = {}
    for key, value in (payload or {}).items():
        if key not in allowed:
            raise ValueError(f"未知标定参数 {key!r}；允许参数: {', '.join(sorted(allowed))}")
        if value is None or isinstance(value, bool):
            raise ValueError(f"标定参数 {key} 必须为数值，不能为空或布尔")
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"标定参数 {key} 非数值") from exc
        if not math.isfinite(number) or number <= 0:
            raise ValueError(f"标定参数 {key} 必须大于 0")
        limit = CALIBRATION_LIMITS.get(key)
        if limit is not None and number > limit:
            raise ValueError(f"标定参数 {key}={number:g} 超过物理合理上限 {limit:g}")
        cleaned[key] = int(number) if key in {"max_aisles_per_wave", "max_stops_per_wave", "dock_capacity"} else number
    if not cleaned:
        raise ValueError("未提供任何可写入的标定参数")
    return cleaned


def save_calibration_update(
    payload: Mapping[str, Any],
    actor: str = "site-engineer",
    store: Any = None,
    evidence: Any = None,
) -> dict[str, Any]:
    """落库现场标定值并刷新缓存；审计库可用时写 DB 真源，本地 YAML 仅离线兜底。"""
    cleaned = validate_calibration_update(payload)
    stored = _load(VALUES_PATH)
    values = stored.get("values") if isinstance(stored.get("values"), dict) else {}
    values.update(cleaned)
    doc = {
        "version": stored.get("version", 1),
        "saved_at": datetime.now().isoformat(timespec="seconds"),
        "saved_by": actor,
        "note": "由 POST /calibration 写入，测量依据与验收记录须在审计系统同步留痕",
        "values": values,
    }
    VALUES_PATH.write_text(
        yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    db_written = False
    if store is not None and hasattr(store, "put_calibration_values"):
        store.put_calibration_values(cleaned, actor, evidence)
        db_written = True
    _cached_calibration.cache_clear()
    load_calibration.cache_clear()
    db_values = None
    if db_written and hasattr(store, "get_calibration_values"):
        db_values = store.get_calibration_values()
    result = load_calibration(db_values)
    result["storage"] = "audit_db+local_yaml" if db_written else "local_yaml_only"
    return result
