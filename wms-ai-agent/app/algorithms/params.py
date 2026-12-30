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

_TZ_WARNED = False
_TZ_WARN_LOCK = threading.Lock()

# 第 42 轮 P1-C：热路径旧版 distance_calibrated:false 升级告警一次性去重，
# 避免每次 suggest_locations/suggest_reslot 重复刷屏（启动配置校验仍每次全量输出）。
_UPGRADE_WARNED: set[tuple[str, str, str]] = set()
_UPGRADE_WARN_LOCK = threading.Lock()


def reset_legacy_upgrade_warning_cache() -> None:
    """仅供测试重置热路径一次性告警缓存。"""
    with _UPGRADE_WARN_LOCK:
        _UPGRADE_WARNED.clear()


def _warn_decision_timezone_once() -> None:
    """P0-7：日切时区未配置只告警一次，避免每次 decision_time 刷屏。"""
    global _TZ_WARNED
    with _TZ_WARN_LOCK:
        if not _TZ_WARNED:
            _TZ_WARNED = True
            _logger.warning(
                "WMS_DECISION_TIMEZONE 未配置：业务日切按本机时区，跨时区/夜班场景会漂移；"
                "现场必须显式注入（如 Asia/Shanghai）并在业务规则中定义日切点"
            )


_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_PATH = _PROJECT_ROOT / "config" / "algorithm_params.yaml"
_CONFIG_ENV = "WMS_ALGORITHM_PARAMS"

_DEFAULT_PARAMS: dict[str, Any] = {
    "wave": {
        "max_orders_per_wave": 5,
        "max_quantity_per_wave": 50,
        "max_volume_cm3_per_wave": 2000000,
        "max_weight_kg_per_wave": 500,
        # P1-1 立库物理约束诊断（默认关闭，不改 score 与分波结果）
        "physical": {
            "enabled": False,
            "stacker_minutes_per_stop": 0,
            "max_aisles_per_wave": 0,
            "max_stops_per_wave": 0,
            "max_wave_minutes": 0,
        },
    },
    "forecast": {
        "early_floor": 1.0,
        "trend_smoothing": 1.0,
        "trend_min": -0.9,
        "trend_max": 2.0,
        "confidence_low_pct": 0.8,
        "confidence_high_pct": 20.0,
        # P1-2：interval_mode=auto（默认）按样本量自动选择 residual/包络并披露降级。
        "interval_mode": "auto",
        "residual_tau_low": 0.1,
        "residual_tau_high": 0.9,
        "short_window_weight": 0.0,
        "short_window_days": 7,
        "seasonal_period_days": 7,
        "min_seasonal_samples": 14,
        "seasonal_blend": 0.4,
        # P0-2 间歇需求增强（默认关闭）：诊断 + 方法对比矩阵
        "intermittent_diagnostics": False,
        "intermittent_matrix": {
            "enabled": False,
            "min_history": 7,
            "croston_alpha": 0.2,
            "sba_alpha": 0.2,
            "tsb_alpha": 0.2,
            "tsb_beta": 0.05,
            "method_route": {
                "smooth": "mean", "erratic": "tsb", "intermittent": "sba", "lumpy": "tsb",
            },
        },
    },
    "labor": {
        "weight_per_order": 0.35,
        "weight_per_task": 0.5,
        "weight_per_pick_line": 0,
        "shift_hours": 8,
    },
    "replenishment": {
        "lead_time_days": 3,
        # P0-3 统计学安全库存（默认关闭）
        "safety_stock": {
            "enabled": False,
            "service_level": 0.95,
            "lead_time_p90_days": 0,
            "fallback_cv": 0.5,
            "order_cost": 0,
            "holding_rate": 0,
            "unit_price": 0,
            "moq": 0,
            "pack_size": 0,
        },
    },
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
        # 未标定格距时的兜底系数（评审 P1-4），默认保留原值 1.5/2 兼容既有验收。
        "uncalibrated_grid_minutes": 1.5,
        "uncalibrated_pick_minutes_per_stop": 2,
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
        # P2-8：样本≥30 默认开启滚动留出统计基线，输出 severity_basis。
        "statistical_baseline": {
            "enabled": True, "mode": "rolling", "min_samples": 30,
            "baseline_window": 30, "duration_pct": 0.95,
        },
    },
    "fulfillment": {
        # 真实 WmsOutboundOrderStatusEnum：0=已作废，9=已出库（正常终态，不能算异常）
        "cancel_statuses": [0],
        "order_abnormal_statuses": [5, 6, 8],
        "task_abnormal_statuses": [5, 6, 7, 8, 9],
        "abnormal_statuses": [5, 6, 8],
        "high_delay_hours": 24,
    },
    "maintenance": {
        "high_risk_interval_ratio": 1.2,
        "medium_risk_cycle_ratio": 0.8,
    },
}

ALGORITHM_VERSION = "2026-12-11.8"


def asrs_distance_guard(cfg: dict[str, Any], locations: list[Any]) -> dict[str, Any]:
    """P0-2：AS/RS 多层库位距离模型的标定护栏（slotting / reslot 共用真源）。

    立库中「1 层高度 = 1 水平坐标单位」不成立。若检测到多层且垂直代价未标定，
    绝不静默按 vertical_weight=layer_height_units=1.0 计算：
      - 默认 asrs_uncalibrated_policy=fail_closed：直接拒绝生成建议（不是 0 候选）；
      - 若显式回退 warn：降级 flat 平面参考并标 data_source=uncalibrated，
        同时强制 blocking=true / suggestion_center_whitelisted=false /
        auto_approve_allowed=false，禁止进入建议中心或审批。
    标定口径：vertical_weight = (层高米 / 提升机速度 m/s) / (格距米 / 水平速度 m/s)，
    layer_height_units = 层高米 / 格距米；两者须由现场设备参数实测得出。
    """
    requested = str(cfg.get("distance_model", "flat")).strip().lower()
    if requested not in {"flat", "asrs_3d"}:
        requested = "flat"
    raw_vw = cfg.get("vertical_weight")
    raw_lh = cfg.get("layer_height_units")
    try:
        vertical_weight = float(raw_vw) if raw_vw is not None else None
    except (TypeError, ValueError):
        vertical_weight = None
    try:
        layer_height_units = float(raw_lh) if raw_lh is not None else None
    except (TypeError, ValueError):
        layer_height_units = None
    explicit = cfg.get("distance_calibrated")
    calibrated = (
        bool(explicit)
        if explicit is not None
        else (
            (vertical_weight is not None and abs(vertical_weight - 1.0) > 1e-9)
            or (layer_height_units is not None and abs(layer_height_units - 1.0) > 1e-9)
        )
    )
    layers = {
        int(loc.layer_no)
        for loc in locations
        if getattr(loc, "layer_no", None) is not None
    }
    multilayer = len(layers) >= 2 or any(layer > 1 for layer in layers)
    # 第 58 轮 P0-C：多层立库未标定默认 fail_closed；warn 仅作显式诊断回退且强制不可审批。
    policy = str(cfg.get("asrs_uncalibrated_policy", "fail_closed")).strip().lower()
    if policy not in {"warn", "fail_closed"}:
        policy = "fail_closed"

    warnings: list[str] = []
    notes: list[str] = []
    fail_closed = False
    blocking = False
    effective = "flat"
    data_source = "flat_single_layer"

    # 第 41 轮 E-3 / 第 42 轮 P1-C：运行时旧版显式关提示（覆盖 DB 注入/热加载绕过启动校验的路径）。
    # 热路径只发一次 WARNING（按系数与方向签名去重），后续仍通过 upgrade_warning 结构化字段可见，
    # 不重复进 warnings/logger，避免 collect_warnings 与日志被同一条升级提示淹没。
    upgrade_warning: str | None = None
    if explicit is False and (vertical_weight is not None or layer_height_units is not None):
        upgrade_warning = (
            "distance_calibrated=false 为第 39 轮及以前的旧版显式关写法，会屏蔽两项系数推断；"
            "从第 39 轮升级请删除该键或改 null；若现场真实系数恰为 1.0/1.0 请显式改 true"
        )
        signature = (
            str(vertical_weight), str(layer_height_units), asrs_layer_direction(cfg),
        )
        with _UPGRADE_WARN_LOCK:
            emit_once = signature not in _UPGRADE_WARNED
            if emit_once:
                _UPGRADE_WARNED.add(signature)
        if emit_once:
            warnings.append(upgrade_warning)
            _logger.warning(upgrade_warning)

    if multilayer and not calibrated:
        data_source = "uncalibrated"
        effective = "flat"
        warnings.append(
            "多层立库场景（检测到层号差异）但垂直代价未标定：不得静默以"
            " vertical_weight=layer_height_units=1.0 计算；已降级为平面参考，"
            "结果不得用于立库 ABC 分层/库位分配决策"
        )
        notes.append(
            "标定口径：vertical_weight=(层高米/提升机速度)/(格距米/水平速度)，"
            "layer_height_units=层高米/格距米；标定后配置 distance_model=asrs_3d 与两项系数"
        )
        if policy == "fail_closed":
            fail_closed = True
            blocking = True
            warnings.append(
                "asrs_uncalibrated_policy=fail_closed：已拒绝输出库位建议（不是 0 候选），请完成现场标定后重试"
            )
        else:
            blocking = True
            warnings.append(
                "asrs_uncalibrated_policy=warn：仅作平面诊断参考，不得用于立库 ABC 分层决策；"
                "已强制 blocking=true / suggestion_center_whitelisted=false / auto_approve_allowed=false，"
                "禁止进入建议中心或审批"
            )
    elif requested == "asrs_3d" and calibrated:
        effective = "asrs_3d"
        data_source = "calibrated_3d"
        notes.append(
            "距离模型=asrs_3d（vertical_weight="
            f"{vertical_weight if vertical_weight is not None else '缺失'}，"
            f"layer_height_units={layer_height_units if layer_height_units is not None else '缺失'}）；"
            "系数须现场标定验收"
        )
    elif multilayer and calibrated and requested == "flat":
        warnings.append(
            "多层立库已标定垂直代价系数，但 distance_model=flat："
            "高层访问代价未按 3D 计入，建议启用 asrs_3d"
        )
    elif requested == "asrs_3d" and not calibrated:
        data_source = "uncalibrated"
        warnings.append(
            "已请求 asrs_3d 但垂直代价未标定，已降级为 flat 平面参考；"
            "禁止以默认系数 1.0 作为立库垂直代价"
        )

    return {
        "multilayer": multilayer,
        "calibrated": calibrated,
        "data_source": data_source,
        "effective_distance_model": effective,
        "vertical_weight": vertical_weight,
        "layer_height_units": layer_height_units,
        "layer_direction": asrs_layer_direction(cfg),
        "upgrade_warning": upgrade_warning,
        "policy": policy,
        "fail_closed": fail_closed,
        "blocking": blocking,
        "suggestion_center_whitelisted": not blocking,
        # 仅表示允许进入人工审批队列，不是自动审批授权；requires_confirmation=true 恒定。
        "auto_approve_allowed": not blocking,
        "warnings": warnings,
        "notes": notes,
    }


def asrs_layer_direction(cfg: dict[str, Any]) -> str:
    """D-1：层号方向约定。higher_is_farther=层号越大访问代价越大（默认）；
    lower_is_farther=反向编号（层号越小越高、访问代价越大，某些 AS/RS 存在）。
    未知值安全回落到 higher_is_farther，禁止静默按错误方向做保守近似。
    """
    direction = str((cfg or {}).get("layer_direction") or "higher_is_farther").strip().lower()
    return direction if direction in {"higher_is_farther", "lower_is_farther"} else "higher_is_farther"


def asrs_worst_layer(cfg: dict[str, Any], locations: list[Any]) -> int | None:
    """D-1：按「访问代价更大」的方向取已知层号极值，而非机械取 max。

    higher_is_farther → max(layers)；lower_is_farther → min(layers)。
    用于 asrs_missing_layer_policy=worst_case 的缺层号保守近似。
    """
    layers = [
        int(loc.layer_no)
        for loc in locations
        if getattr(loc, "layer_no", None) is not None
    ]
    if not layers:
        return None
    return max(layers) if asrs_layer_direction(cfg) == "higher_is_farther" else min(layers)


def asrs_layer_cost(
    cfg: dict[str, Any], layer_no: int | None, max_known_layer: int | None = None,
) -> float | None:
    """D-1：把物理层号归一为「离代价最低层的级数」，供 asrs_3d 垂直代价与重货层惩罚共用。

    - higher_is_farther：归一值 = layer_no（与既有公式完全兼容）；
    - lower_is_farther：归一值 = max_known_layer - layer_no（地面层代价 0，最高层代价最大）。
    这样反向编号立库的已知层号距离与缺层号 worst_case 方向一致，不会把最高层误判成地面层。
    """
    if layer_no is None:
        return None
    if asrs_layer_direction(cfg) == "lower_is_farther":
        top = max_known_layer if max_known_layer is not None else layer_no
        return float(max(0, top - int(layer_no)))
    return float(layer_no)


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
        # P0-7：业务日切时区未定义时只告警一次（不崩溃，兼容本地/离线演示），
        # 现场必须以 WMS_DECISION_TIMEZONE 显式注入，否则"今天/日切"随服务器时区漂移。
        _warn_decision_timezone_once()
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
    # 第 41 轮 E-3：第 39 轮→第 40 轮三态升级路径提示。
    # 旧配置显式 distance_calibrated: false 会屏蔽系数推断，使 asrs_3d 永远 fail_closed；
    # 不自动改写用户配置（显式优先语义不能破坏），但启动时必须给出可操作的升级告警。
    for section in ("slotting", "reslot"):
        cfg = data.get(section)
        if isinstance(cfg, dict) and cfg.get("distance_calibrated") is False:
            warnings.append(
                f"{section}.distance_calibrated=false 是第 39 轮及以前的旧版显式关写法；"
                "升级第 40 轮三态后它会屏蔽 vertical_weight/layer_height_units≠1.0 的推断，"
                "导致多层立库 asrs_3d 永远 fail_closed。请删除该键或改为 null（启用推断）；"
                "若现场真实系数恰好为 1.0/1.0，请显式改为 true。"
                f"（当前 vertical_weight={cfg.get('vertical_weight')}, "
                f"layer_height_units={cfg.get('layer_height_units')}）"
            )
    return warnings


def params_fingerprint() -> str:
    raw = json.dumps(
        load_algorithm_params(), sort_keys=True, ensure_ascii=False, default=str
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def weight_calibration_state() -> dict[str, Any]:
    """第 49 轮：权重来源与校准状态，随算法 meta 输出，防止把经验值当现场标定值。"""
    section = load_algorithm_params().get("weight_calibration") or {}
    return {
        "calibrated": bool(section.get("calibrated", False)),
        "source": str(section.get("source") or "expert_guess"),
        "signoff_required": bool(section.get("signoff_required", True)),
        "display_text": str(
            section.get("display_text") or "权重未校准（业务经验值，须现场真实成本标定与业务签字）"
        ),
        "signed_by": section.get("signed_by"),
        "signed_at": section.get("signed_at"),
        "evidence_ref": section.get("evidence_ref"),
    }


def algorithm_meta(**extra: Any) -> dict[str, Any]:
    return {
        "algorithm_version": ALGORITHM_VERSION,
        "params_hash": params_fingerprint(),
        "weight_calibration": weight_calibration_state(),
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
    value = load_algorithm_params().get(name)
    return dict(value) if isinstance(value, dict) else {}
