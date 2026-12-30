from __future__ import annotations

import logging
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from itertools import combinations
from pathlib import Path
from typing import Any

from ..domain.models import OutboundOrder, WaveSuggestion

logger = logging.getLogger(__name__)

LocationCoords = dict[str, tuple[float, float]]
# P1-1：生产策略仅保留四种经过验证的策略；SAVINGS 仅供显式距离优先诊断，
# SEED 仅保留算法层回测等价性诊断入口（生产工具层拒绝）。
PRODUCTION_WAVE_STRATEGIES: tuple[str, ...] = ("AUTO", "SKU", "CATEGORY", "PRIORITY")
DIAGNOSTIC_WAVE_STRATEGIES: tuple[str, ...] = ("SAVINGS", "SEED")
# 第 56 轮 P1-1：SAVINGS 与 SEED 同等待遇——自动降级为「仅诊断策略」，不参与默认推荐。
# 阈值真源在 config/algorithm_contract.yaml::wave.savings_demotion，
# 由 scripts/check_algorithm_contract.py 在 CI 中断言与此处常量一致。
SAVINGS_DEMOTION_THRESHOLD_PCT: float = 10.0
SAVINGS_DEMOTION_MIN_CONSECUTIVE_BATCHES: int = 2
SAVINGS_DEMOTION_STATUS: str = "diagnostic_only"


def evaluate_savings_demotion(
    worse_pct_by_size: dict[str, float | None],
    threshold_pct: float = SAVINGS_DEMOTION_THRESHOLD_PCT,
    min_consecutive_batches: int = SAVINGS_DEMOTION_MIN_CONSECUTIVE_BATCHES,
) -> dict[str, Any]:
    """按「SAVINGS 劣于 AUTO 的百分比」判定是否自动降级为仅诊断策略。

    worse_pct_by_size 的键为样本规模（如 "150"），值为 (savings_score - auto_score)
    / auto_score * 100（正数代表 SAVINGS 更差）。只有**连续** ≥ min_consecutive_batches
    个批次超过 threshold_pct 才降级，单次波动不误判。纯函数，不读配置、不写库。
    """
    sizes = sorted(worse_pct_by_size, key=lambda k: int(k) if str(k).isdigit() else -1)
    consecutive = 0
    max_consecutive = 0
    worse_batches: list[str] = []
    for size in sizes:
        pct = worse_pct_by_size[size]
        if pct is not None and float(pct) > threshold_pct:
            consecutive += 1
            max_consecutive = max(max_consecutive, consecutive)
            worse_batches.append(str(size))
        else:
            consecutive = 0
    demoted = max_consecutive >= min_consecutive_batches
    # 第 58 轮 P0-J：合成降级非永久结论，review/restore 入口与审计真源 config/savings_demotion_review.yaml
    review_cfg_path = Path(__file__).resolve().parents[2] / "config" / "savings_demotion_review.yaml"
    try:
        import yaml
        review_cfg = yaml.safe_load(review_cfg_path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001 - YAML 损坏/解析异常时保守回退空配置，不影响健康接口
        review_cfg = {}
    if not isinstance(review_cfg, dict):
        review_cfg = {}
    restored = review_cfg.get("status") == "restored_for_real_backtest"
    return {
        "strategy": "SAVINGS",
        "threshold_pct": threshold_pct,
        "min_consecutive_batches": min_consecutive_batches,
        "max_consecutive_batches_over_threshold": max_consecutive,
        "batches_over_threshold": worse_batches,
        "max_worse_pct": max(
            (float(v) for v in worse_pct_by_size.values() if v is not None), default=None
        ),
        "demoted": demoted and not restored,
        "status": (
            "restored_for_real_backtest" if restored
            else (SAVINGS_DEMOTION_STATUS if demoted else "under_evaluation")
        ),
        "recommended_for_default": False,
        "basis": "synthetic_stress_test",
        "calibrated": False,
        "business_signoff_required": True,
        "review_required": True,
        "review_status": review_cfg.get("status") or "pending_manual_review",
        "synthetic_only_permanent": bool(review_cfg.get("synthetic_only_permanent", False)),
        "restore_entry": review_cfg.get("restore_entry") or (
            "python scripts/review_savings_demotion.py --action restore"
        ),
        "audit_log": review_cfg.get("audit_log"),
        "note": (
            "SAVINGS 连续多批劣于 AUTO 超过阈值，已自动降级为仅诊断策略，"
            "不参与默认推荐；合成降级非永久结论，须业务签字 + 真实回测后经人工复核入口恢复"
            if demoted and not restored else
            "已通过人工复核与真实回测恢复评估，但业务签字前仍默认隐藏、不参与默认推荐"
            if restored else
            "尚未满足连续多批超阈值降级条件，但仍与 SEED 同等待遇：不参与默认推荐，须显式诊断请求"
        ),
    }
# qty, volume_cm3, weight_kg, has_volume_data, has_weight_data
Metrics = tuple[Decimal, Decimal, Decimal, bool, bool]

DEFAULT_CAPACITY: dict[str, Any] = {
    "max_orders": 5,
    "max_quantity": Decimal("50"),
    "max_volume_cm3": Decimal("2000000"),
    "max_weight_kg": Decimal("500"),
    # SEED 最小局部搜索轮数：0=允许完全关闭（仅显式要求时），默认保证最小轮数
    "seed_min_local_search": 10,
    # SEED 局部搜索接受换入的最小相似度增益：默认极小正数，只接受严格改进。
    # 实测允许平局换座会在等价解之间来回震荡（20 次换座、结构 0 变化），无意义；
    # 设为 0 允许平局探索，设为负数允许小幅劣化换入
    "seed_ls_gain_tolerance": 1e-9,
}
# 整数型容量键（不走 Decimal 归一化）
_INT_CAPACITY_KEYS = {"max_orders", "seed_min_local_search"}
# 配置文件（algorithm_params.yaml / params.py 的 wave 段）使用 *_per_wave 键名，
# 算法内部用短键；两者必须都识别，否则现场配置会被静默忽略。
_CAPACITY_KEY_ALIASES = {
    "max_orders_per_wave": "max_orders",
    "max_quantity_per_wave": "max_quantity",
    "max_volume_cm3_per_wave": "max_volume_cm3",
    "max_weight_kg_per_wave": "max_weight_kg",
}


def _dec(value: Any) -> Decimal:
    return Decimal(str(value)) if value is not None else Decimal("0")


def _normalize_capacity(capacity: dict[str, Any] | None) -> dict[str, Any]:
    merged = dict(DEFAULT_CAPACITY)
    for raw_key, value in (capacity or {}).items():
        key = _CAPACITY_KEY_ALIASES.get(raw_key, raw_key)
        if value is None or key not in merged:
            continue
        if key == "max_orders":
            merged[key] = max(1, min(int(value), 50))
        elif key == "seed_min_local_search":
            merged[key] = max(0, min(int(value), 100))
        elif key == "seed_ls_gain_tolerance":
            merged[key] = float(value)
        else:
            merged[key] = _dec(value)
    return merged


def _skus(order: OutboundOrder) -> set[int]:
    return {line.sku_id for line in order.lines if line.sku_id}


def _categories(order: OutboundOrder) -> set[int]:
    return {
        line.category_id
        for line in order.lines
        if line.category_id is not None
    }


def _jaccard(left: set[int], right: set[int]) -> float:
    if not left and not right:
        return 0.0
    return len(left & right) / len(left | right)


def _priority_key(order: OutboundOrder) -> tuple[int, datetime]:
    return (
        order.priority if order.priority is not None else 99,
        order.plan_time or datetime.max,
    )


def _priority_label(priority: int | None) -> str:
    return {1: "高", 2: "中", 3: "低"}.get(priority or 0, f"P{priority}")


def _valid_location_codes(order: OutboundOrder) -> list[str]:
    return [
        line.location_code
        for line in order.lines
        if line.location_code and line.location_code not in {"0", ""}
    ]


def _distance(code: str, coords: LocationCoords, anchor: tuple[float, float]) -> float | None:
    point = coords.get(code)
    if point is None:
        return None
    return ((point[0] - anchor[0]) ** 2 + (point[1] - anchor[1]) ** 2) ** 0.5


def _physical_diagnostics(
    cluster: list[OutboundOrder],
    coords: LocationCoords,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """P1-1（可选增强）：波次立库物理约束诊断，不改 score 与分波结果。

    用真实库位坐标(row,col)估算：
    - 巷道数（不同 row 的拣货点数）与跨巷道分布；
    - 拣货点总数 × 单点堆垛机节拍 = 单波预计占用分钟；
    - 料箱/托盘类型一致性（从 order line 的 location_code 无法判类型，仅在配置给出时提示）。
    第 58 轮 P0-B 口径更正（与 blocking 真阻断一致）：物理约束超限或未标定时
    不再「仅给 warning 放行」——返回 `blocking=True`、
    `suggestion_center_whitelisted=False`、`fail_closed=True`（未标定），
    主链路将该波次排除出建议中心白名单且 `auto_approve_allowed=false`，
    不可审批执行，须现场标定/人工拆分后重算。
    data_source 保持 simulation/uncalibrated：单点节拍是配置假设，不是真实 PLC 遥测。
    """
    per_stop_min = float(cfg.get("stacker_minutes_per_stop", 0) or 0)
    max_aisles = int(cfg.get("max_aisles_per_wave", 0) or 0)
    max_stops = int(cfg.get("max_stops_per_wave", 0) or 0)
    max_wave_minutes = float(cfg.get("max_wave_minutes", 0) or 0)
    # 第 36 轮：巷道轴与 suggest_pick_path 统一走 aisle_axis 配置。
    # 历史默认不一致（本函数用 row、拣货路径用 col），未显式配置时必须披露，
    # 现场按主数据唯一确定后同时配置两处，避免跨巷道诊断与路径走向相反。
    raw_axis = str(cfg.get("aisle_axis", "")).strip().lower()
    aisle_axis = raw_axis if raw_axis in {"row", "col"} else "row"
    axis_index = 0 if aisle_axis == "row" else 1
    axis_note = (
        f"巷道按 {aisle_axis} 坐标判定"
        if raw_axis in {"row", "col"}
        else "巷道默认按 row 坐标判定，而拣货路径默认按 col 分组；两处默认轴不一致，"
             "须按现场主数据显式配置 aisle_axis 统一"
    )
    stop_codes = [
        code for order in cluster for code in _valid_location_codes(order) if code in coords
    ]
    unique_codes = set(stop_codes)
    aisles = {int(coords[code][axis_index]) for code in unique_codes}
    aisle_distribution: dict[str, int] = {}
    for code in unique_codes:
        aisle = str(int(coords[code][axis_index]))
        aisle_distribution[aisle] = aisle_distribution.get(aisle, 0) + 1
    stop_count = len(unique_codes)
    estimated_minutes = stop_count * per_stop_min if per_stop_min > 0 else None
    warnings: list[str] = []
    if max_aisles > 0 and len(aisles) > max_aisles:
        warnings.append(
            f"波次跨 {len(aisles)} 个巷道，超过配置上限 {max_aisles}；"
            f"堆垛机跨巷道切换成本高，建议人工确认或拆分"
        )
    if max_stops > 0 and stop_count > max_stops:
        warnings.append(
            f"波次拣货点 {stop_count} 个，超过站台容量上限 {max_stops}；建议拆分避免站台拥堵"
        )
    if max_wave_minutes > 0 and estimated_minutes is not None and estimated_minutes > max_wave_minutes:
        warnings.append(
            f"按单点节拍 {per_stop_min:g} 分钟估算，本波需 {estimated_minutes:.1f} 分钟，"
            f"超过堆垛机单波上限 {max_wave_minutes:g} 分钟（仿真假设，非真实遥测）"
        )
    if not stop_codes:
        warnings.append("波次无可映射库位坐标，物理约束未计算（不得据 empty 判定拥堵低）")
    if raw_axis not in {"row", "col"}:
        warnings.append(axis_note)
    # P0-3 / 深度审查 1.2：逐字段 fail-closed——已标定且非零的字段独立启用并参与计算，
    # 未标定字段单独阻断并披露，不再因单个未标定字段连坐浪费已标定的节拍数据。
    field_values = {
        "stacker_minutes_per_stop": per_stop_min,
        "max_aisles_per_wave": max_aisles,
        "max_stops_per_wave": max_stops,
        "max_wave_minutes": max_wave_minutes,
    }
    field_calibration = {
        key: {
            "value": value if value > 0 else None,
            "calibrated": value > 0,
            "enabled": value > 0,
        }
        for key, value in field_values.items()
    }
    uncalibrated_fields = [key for key, value in field_values.items() if value <= 0]
    explicit_cal = cfg.get("physical_calibrated")
    calibrated = (
        bool(explicit_cal)
        if explicit_cal is not None
        else (per_stop_min > 0 and (max_aisles > 0 or max_stops > 0 or max_wave_minutes > 0))
    )
    require_calibration = bool(cfg.get("require_calibration", True))
    uncalibrated_fail_closed = bool(uncalibrated_fields) and require_calibration
    if uncalibrated_fields:
        warnings.append(
            "立库物理约束存在未标定字段（值为 0）："
            + "、".join(uncalibrated_fields)
            + "；已标定字段照常参与估算，未标定字段逐项 fail-closed（blocking=true），"
            "不得用假设值放行建议，须现场标定后重算或人工拆分"
        )
    blocking = bool(warnings) or uncalibrated_fail_closed
    return {
        "data_source": "simulation" if calibrated else "uncalibrated",
        "calibrated": calibrated,
        "all_fields_calibrated": not uncalibrated_fields,
        "field_calibration": field_calibration,
        "uncalibrated_fields": uncalibrated_fields,
        "fail_closed": uncalibrated_fail_closed,
        "blocking": blocking,
        "suggestion": "需人工拆分" if blocking else "可按人工确认流程执行",
        "suggestion_center_whitelisted": not blocking,
        "aisle_axis": aisle_axis,
        "aisle_count": len(aisles),
        "aisle_distribution": dict(sorted(aisle_distribution.items(), key=lambda item: int(item[0]))),
        "pick_stop_count": stop_count,
        "stacker_minutes_per_stop": per_stop_min or None,
        "estimated_wave_minutes": round(estimated_minutes, 1) if estimated_minutes is not None else None,
        "limits": {
            "max_aisles_per_wave": max_aisles or None,
            "max_stops_per_wave": max_stops or None,
            "max_wave_minutes": max_wave_minutes or None,
        },
        "warnings": warnings,
        "note": (
            "单点节拍/巷道上限为配置假设（仿真），非真实 PLC 遥测；现场须用设备节拍标定。"
            + axis_note
        ),
    }


def _order_centroid(
    order: OutboundOrder, coords: LocationCoords
) -> tuple[float, float] | None:
    points = [
        coords[code]
        for code in _valid_location_codes(order)
        if code in coords
    ]
    if not points:
        return None
    count = len(points)
    return (
        sum(point[0] for point in points) / count,
        sum(point[1] for point in points) / count,
    )


def _order_distance(left: OutboundOrder, right: OutboundOrder, coords: LocationCoords) -> float | None:
    left_point = _order_centroid(left, coords)
    right_point = _order_centroid(right, coords)
    if left_point is None or right_point is None:
        return None
    return ((left_point[0] - right_point[0]) ** 2 + (left_point[1] - right_point[1]) ** 2) ** 0.5


def _metrics(order: OutboundOrder) -> Metrics:
    qty = sum((line.quantity for line in order.lines), Decimal("0"))
    volume = sum((line.volume_cm3 for line in order.lines), Decimal("0"))
    weight = sum((line.weight_kg for line in order.lines), Decimal("0"))
    has_volume = any(line.volume_cm3 > 0 for line in order.lines)
    has_weight = any(line.weight_kg > 0 for line in order.lines)
    return qty, volume, weight, has_volume, has_weight


def _capacity_ok(
    cluster_metrics: list[Metrics],
    candidate: Metrics,
    cap: dict[str, Any],
    check_volume: bool,
    check_weight: bool,
) -> tuple[bool, str | None]:
    cur_qty = sum((m[0] for m in cluster_metrics), Decimal("0"))
    cur_vol = sum((m[1] for m in cluster_metrics), Decimal("0"))
    cur_wt = sum((m[2] for m in cluster_metrics), Decimal("0"))
    if cur_qty + candidate[0] > cap["max_quantity"]:
        return False, "超单波件数上限"
    if check_volume and cur_vol + candidate[1] > cap["max_volume_cm3"]:
        return False, "超单波体积上限"
    if check_weight and cur_wt + candidate[2] > cap["max_weight_kg"]:
        return False, "超单波重量上限"
    return True, None


def _hard_metrics(orders: list[OutboundOrder]) -> tuple[bool, bool, list[str]]:
    has_volume = any(_metrics(o)[3] for o in orders)
    has_weight = any(_metrics(o)[4] for o in orders)
    warnings: list[str] = []
    if not has_volume:
        warnings.append("容量数据缺失：物料长宽高未维护，未做体积硬校验")
    if not has_weight:
        warnings.append("容量数据缺失：物料重量未维护，未做重量硬校验")
    return has_volume, has_weight, warnings


def _self_over_capacity_reason(
    order: OutboundOrder,
    cap: dict[str, Any],
    check_volume: bool,
    check_weight: bool,
) -> str | None:
    qty, volume, weight, _, _ = _metrics(order)
    issues: list[str] = []
    if qty > cap["max_quantity"]:
        issues.append(f"件数 {qty} 超过单波上限 {cap['max_quantity']}")
    if check_volume and volume > cap["max_volume_cm3"]:
        issues.append(f"体积 {volume} 超过单波上限 {cap['max_volume_cm3']}")
    if check_weight and weight > cap["max_weight_kg"]:
        issues.append(f"重量 {weight} 超过单波上限 {cap['max_weight_kg']}")
    return "；".join(issues) or None


def self_over_capacity_order_ids(
    orders: list[OutboundOrder],
    capacity: dict[str, Any] | None = None,
) -> set[int]:
    """自身超容量、必须人工拆单的订单 id（数据约束，不是算法漏单）。

    供收益函数作为豁免集使用；与 suggest_waves 入口使用的是同一判断口径。
    注意：豁免集是 set[int]，id=None 的订单无法加入——这类订单若未进任何波次，
    会被 wave_objective 计为真漏单并扣分。发现时输出 warning 以便定位数据问题。
    """
    cap = _normalize_capacity(capacity)
    has_volume, has_weight, _ = _hard_metrics(orders)
    missing_id = sum(1 for order in orders if order.id is None)
    if missing_id:
        logger.warning(
            "self_over_capacity_order_ids: %d/%d 张订单 id 缺失，无法加入超容量豁免集；"
            "这些订单若未进任何波次会被收益函数按漏单扣分，请修复订单 id 后重算",
            missing_id,
            len(orders),
        )
    return {
        order.id
        for order in orders
        if order.id is not None
        and _self_over_capacity_reason(order, cap, has_volume, has_weight)
    }


def _similarity(seed: OutboundOrder, candidate: OutboundOrder, strategy: str) -> float:
    overlap = _jaccard(_skus(seed), _skus(candidate))
    categories = _jaccard(_categories(seed), _categories(candidate))
    priority_bonus = 0.2 if seed.priority == candidate.priority else 0.0
    if strategy == "SKU":
        return overlap
    if strategy == "CATEGORY":
        return categories
    if strategy == "PRIORITY":
        return priority_bonus
    return 0.5 * overlap + 0.3 * categories + priority_bonus


def _record_skip(
    skipped_out: list[dict[str, Any]] | None,
    order_no: str,
    reason: str,
) -> None:
    """记录跳单原因，避免贪心多轮扫描时重复写同一业务键。"""
    if skipped_out is None:
        return
    row = {"order_no": order_no, "reason": reason}
    if row not in skipped_out:
        skipped_out.append(row)


def _greedy_batches(
    orders: list[OutboundOrder],
    cap: dict[str, Any],
    strategy: str,
    check_volume: bool,
    check_weight: bool,
    skipped_out: list[dict[str, Any]] | None,
) -> list[list[OutboundOrder]]:
    remaining = sorted(orders, key=_priority_key)
    batches: list[list[OutboundOrder]] = []
    while remaining:
        seed = remaining.pop(0)
        cluster = [seed]
        cluster_metrics = [_metrics(seed)]
        
        seed_metrics = cluster_metrics[0]
        if seed_metrics[0] > cap["max_quantity"] or (
            check_volume and seed_metrics[1] > cap["max_volume_cm3"]
        ) or (check_weight and seed_metrics[2] > cap["max_weight_kg"]):
            # 二次防御：入口 suggest_waves 已按同一口径过滤自身超容量订单，
            # 正常不可达此处；若可达则必须 continue，不能记 skip 后仍把该单塞进 cluster。
            _record_skip(skipped_out, seed.order_no, "单订单自身超容量上限，需人工拆单")
            continue
        while len(cluster) < cap["max_orders"] and remaining:
            scored: list[tuple[float, int, OutboundOrder]] = []
            for index, candidate in enumerate(remaining):
                ok, reason = _capacity_ok(
                    cluster_metrics, _metrics(candidate), cap, check_volume, check_weight
                )
                if not ok:
                    _record_skip(skipped_out, candidate.order_no, reason or "超容量上限")
                    continue
                scored.append((_similarity(seed, candidate, strategy), index, candidate))
            if not scored:
                break
            scored.sort(key=lambda item: (-item[0], _priority_key(item[2]), item[1]))
            _, chosen_index, chosen = scored[0]
            cluster.append(chosen)
            cluster_metrics.append(_metrics(chosen))
            remaining.pop(chosen_index)
        batches.append(cluster)
    return batches


def _global_anchor(coords: LocationCoords) -> tuple[float, float]:
    if not coords:
        return (0.0, 0.0)
    return (
        min(p[0] for p in coords.values()),
        min(p[1] for p in coords.values()),
    )


def _order_anchor_distance(order: OutboundOrder, coords: LocationCoords) -> float:
    if not coords:
        return 0.0
    centroid = _order_centroid(order, coords)
    if centroid is None:
        return 1e9
    anchor = _global_anchor(coords)
    return ((centroid[0] - anchor[0]) ** 2 + (centroid[1] - anchor[1]) ** 2) ** 0.5


def _savings_batches(
    orders: list[OutboundOrder],
    coords: LocationCoords,
    cap: dict[str, Any],
    check_volume: bool,
    check_weight: bool,
    skipped_out: list[dict[str, Any]] | None,
) -> list[list[OutboundOrder]]:
    remaining = sorted(orders, key=_priority_key)
    d = {o.order_no: _order_anchor_distance(o, coords) for o in remaining}
    pairs: list[tuple[float, int, int]] = []
    for i, j in combinations(range(len(remaining)), 2):
        left, right = remaining[i], remaining[j]
        pair_distance = _order_distance(left, right, coords)
        if pair_distance is None:
            # 无库位坐标时保留按优先级/计划时间的原始顺序，不伪造 Clarke-Wright 节省值。
            saving = 0.0
        else:
            # Clarke-Wright: 合并前两趟往返 = 2*d(i)+2*d(j)，合并后一趟 = d(i)+d(i,j)+d(j)。
            saving = d[left.order_no] + d[right.order_no] - pair_distance
        pairs.append((saving, i, j))
    pairs.sort(key=lambda item: (-item[0], item[1], item[2]))

    parent = list(range(len(remaining)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for _saving, i, j in pairs:
        ri, rj = find(i), find(j)
        if ri == rj:
            continue
        left_members = [k for k in range(len(remaining)) if find(k) == ri]
        right_members = [k for k in range(len(remaining)) if find(k) == rj]
        if len(left_members) + len(right_members) > cap["max_orders"]:
            continue
        left_metrics = [_metrics(remaining[k]) for k in left_members]
        right_metrics = [_metrics(remaining[k]) for k in right_members]
        ok, reason = True, None
        for m in right_metrics:
            ok, reason = _capacity_ok(left_metrics, m, cap, check_volume, check_weight)
            if not ok:
                break
            left_metrics.append(m)
        if not ok:
            _record_skip(skipped_out, remaining[j].order_no, reason or "超容量上限")
            continue
        parent[rj] = ri

    groups: dict[int, list[int]] = defaultdict(list)
    for index in range(len(remaining)):
        groups[find(index)].append(index)
    return [[remaining[i] for i in sorted(indices)] for indices in groups.values()]


def _seed_batches(
    orders: list[OutboundOrder],
    cap: dict[str, Any],
    check_volume: bool,
    check_weight: bool,
    local_search_iterations: int,
    skipped_out: list[dict[str, Any]] | None,
    ls_stats: dict[str, int] | None = None,
) -> list[list[OutboundOrder]]:
    # seed 排序键（根因修复）：必须与 AUTO 的 _greedy_batches 完全一致，保证
    # "SEED 与 AUTO 的差异只来自局部搜索"，而不是来自 seed 选取偏置。
    # 历史两版偏置：
    #   1) 有库位数/件量排在业务优先级之前 → 大单先成 seed；
    #   2) 改为业务优先级优先后仍保留 -件量/-有库位数 tiebreaker →
    #      当 priority 相同且 plan_time 均为 None 时，tiebreaker 接管，
    #      实测 6 单样例中 30 件大单仍顶替首单成为 seed，分波由 5+1 变为
    #      "大单+4小单 / 1小单"，LS 零换座时 SEED 仍与 AUTO 不等价（1.50 vs 1.33）。
    # 现直接复用 _priority_key（稳定排序保留输入顺序），不再引入任何额外 tiebreaker。
    remaining = sorted(orders, key=_priority_key)
    batches: list[list[OutboundOrder]] = []
    while remaining:
        seed = remaining.pop(0)
        cluster = [seed]
        metrics = [_metrics(seed)]
        while len(cluster) < cap["max_orders"] and remaining:
            scored = [
                (_similarity(seed, candidate, "AUTO"), index, candidate)
                for index, candidate in enumerate(remaining)
                if _capacity_ok(metrics, _metrics(candidate), cap, check_volume, check_weight)[0]
            ]
            if not scored:
                break
            scored.sort(key=lambda item: (-item[0], _priority_key(item[2]), item[1]))
            chosen = scored[0][2]
            cluster.append(chosen)
            metrics.append(_metrics(chosen))
            remaining.remove(chosen)

        
        # best_gain 用 -inf 起步：即使所有候选增益为负也能选出"相对最佳候选"；
        # 真正决定是否换座的是下面的 best_gain >= gain_tolerance 门槛。
        # gain_tolerance 默认 1e-9（严格正增益），所以：
        #   - 全为负增益 → 候选被筛出但不得换座，LS 不后退；
        #   - 平局(0) → 默认不换座，避免等价解之间来回震荡（实测曾 20 次换座但结构 0 变化）；
        #   - 显式配置 tolerance<=0 时允许平局/小幅劣化换入，须现场评估。
        #
        # 零换座必须可解释，避免"LS 没用"的误读。按原因分四类计数（写入 ls_stats，
        # 最终由 clustering_basis 的 SHIFT_LS_DIAG 透出）：
        #   skip_single       = cluster 仅 1 单，range(1, len(cluster)) 为空，根本没有 out 可换；
        #   skip_empty        = cluster 有成员但 remaining 已空，没有 in 可换；
        #   blocked_capacity  = 有候选但全部超容量（best_idx=-1 且容量可行数为 0）；
        #   blocked_similarity= 有容量可行候选，但相似度增益均 < 阈值（贪心已按相似度最优）。
        # 单订单簇必须先判 skip_single：5+1 分布的第 2 簇即使 remaining 已空，
        # 真正原因是"簇太小、LS 循环没进"，不能笼统归为 remaining 空。
        gain_tolerance = float(cap.get("seed_ls_gain_tolerance", 1e-9))
        executed_rounds = 0
        swap_count = 0
        if len(cluster) <= 1:
            if ls_stats is not None:
                ls_stats["skip_single"] = ls_stats.get("skip_single", 0) + 1
        elif not remaining:
            if ls_stats is not None:
                ls_stats["skip_empty"] = ls_stats.get("skip_empty", 0) + 1
        else:
            for _ in range(max(0, min(local_search_iterations, 100))):
                executed_rounds += 1
                improved = False
                for out_idx in range(1, len(cluster)):
                    outgoing = cluster[out_idx]
                    trial_metrics = metrics[:out_idx] + metrics[out_idx + 1 :]
                    best_gain = float("-inf")
                    best_idx = -1
                    capacity_feasible = 0
                    capacity_rejected = 0
                    for in_idx, incoming in enumerate(remaining):
                        ok, _ = _capacity_ok(
                            trial_metrics, _metrics(incoming), cap, check_volume, check_weight
                        )
                        if not ok:
                            capacity_rejected += 1
                            continue
                        capacity_feasible += 1
                        gain = _similarity(seed, incoming, "AUTO") - _similarity(
                            seed, outgoing, "AUTO"
                        )
                        if gain > best_gain:
                            best_gain, best_idx = gain, in_idx
                    if best_idx >= 0 and best_gain >= gain_tolerance:
                        incoming = remaining.pop(best_idx)
                        cluster[out_idx] = incoming
                        # 被换出的订单必须回到待分波池；此前直接覆盖 cluster[out_idx] 会
                        # 静默丢弃 outgoing，导致 LS 一旦真正换座就漏单（SEED 覆盖 5/6 单）。
                        remaining.append(outgoing)
                        metrics = trial_metrics + [_metrics(incoming)]
                        improved = True
                        swap_count += 1
                        break
                    # 本 out_idx 未换座：按阻断原因计数（每次尝试各记一次，便于区分主因）。
                    if ls_stats is not None:
                        if capacity_feasible == 0:
                            ls_stats["blocked_capacity"] = (
                                ls_stats.get("blocked_capacity", 0) + 1
                            )
                        else:
                            ls_stats["blocked_similarity"] = (
                                ls_stats.get("blocked_similarity", 0) + 1
                            )
                if not improved:
                    break
        if ls_stats is not None:
            ls_stats["rounds"] = ls_stats.get("rounds", 0) + executed_rounds
            ls_stats["swaps"] = ls_stats.get("swaps", 0) + swap_count
        batches.append(cluster)
    return batches


def _finalize_wave(
    cluster: list[OutboundOrder],
    wave_index: int,
    warehouse_code: str,
    coords: LocationCoords,
    basis: list[str],
    warnings: list[str],
    capacity_status: str,
    physical_diagnostics: dict[str, Any] | None = None,
) -> WaveSuggestion:
    all_codes = [code for order in cluster for code in _valid_location_codes(order)]
    known = [code for code in all_codes if code in coords]
    location_status = "location_unavailable"
    ordered = sorted(cluster, key=_priority_key)
    if len(known) >= 2:
        anchor = (
            min(coords[code][0] for code in known),
            min(coords[code][1] for code in known),
        )
        ordered.sort(
            key=lambda order: min(
                (
                    distance
                    for code in _valid_location_codes(order)
                    if (distance := _distance(code, coords, anchor)) is not None
                ),
                default=1e9,
            )
        )
        basis.append("LOCATION_NEAREST")
        location_status = "available"
    else:
        warnings.append(
            "location_unavailable: 拣货库位缺失或坐标不可用，已按优先级/计划时间降级排序"
        )

    pair_scores = [
        _jaccard(_skus(left), _skus(right))
        for index, left in enumerate(cluster)
        for right in cluster[index + 1 :]
    ]
    if any(score > 0 for score in pair_scores):
        basis.insert(0, "SKU_JACCARD")
    category_scores = [
        _jaccard(_categories(left), _categories(right))
        for index, left in enumerate(cluster)
        for right in cluster[index + 1 :]
    ]
    if any(score > 0 for score in category_scores):
        basis.insert(0, "CATEGORY_MERGE")

    priority_distribution: dict[str, int] = {}
    for order in cluster:
        label = _priority_label(order.priority)
        priority_distribution[label] = priority_distribution.get(label, 0) + 1

    metrics = [_metrics(order) for order in cluster]
    return WaveSuggestion(
        wave_index=wave_index,
        warehouse_code=warehouse_code,
        order_numbers=[order.order_no for order in ordered],
        sku_count=len(_skus_from(cluster)),
        total_quantity=sum((m[0] for m in metrics), Decimal("0")),
        total_volume_cm3=sum((m[1] for m in metrics), Decimal("0")),
        total_weight_kg=sum((m[2] for m in metrics), Decimal("0")),
        clustering_basis=basis,
        priority_distribution=priority_distribution,
        location_status=location_status,
        capacity_status=capacity_status,
        warnings=warnings,
        requires_confirmation=True,
        physical_diagnostics=physical_diagnostics,
    )


def suggest_waves(
    orders: list[OutboundOrder],
    location_coords: LocationCoords | None = None,
    max_orders_per_wave: int | None = None,
    strategy: str = "AUTO",
    capacity: dict[str, Any] | None = None,
    local_search_iterations: int = 0,
    skipped_out: list[dict[str, Any]] | None = None,
) -> list[WaveSuggestion]:
    coords = location_coords or {}
    cap = _normalize_capacity(capacity)
    # P1-1（可选增强）/ P0-3：物理约束诊断默认无则不计算，保持既有基线；
    # 立库适配器声明 warehouse_type=asrs|asrs_3d|multilayer 时默认启用（硬物理约束不可选）。
    if isinstance(capacity, dict):
        warehouse_type = str(capacity.get("warehouse_type", "")).strip().lower()
        asrs_scene = warehouse_type in {"asrs", "asrs_3d", "multilayer", "multi_layer"}
        raw_physical = capacity.get("physical")
        physical_cfg = dict(raw_physical) if isinstance(raw_physical, dict) else {}
        if asrs_scene and "enabled" not in physical_cfg:
            physical_cfg["enabled"] = True
        if not physical_cfg:
            physical_cfg = None
    else:
        physical_cfg = None
    # 仅在显式传入时覆盖容量配置；默认值不再反向覆盖 capacity/配置文件的 max_orders
    if max_orders_per_wave is not None:
        cap["max_orders"] = max(1, min(int(max_orders_per_wave), 50))
    grouped: dict[str, list[OutboundOrder]] = {}
    for order in orders:
        grouped.setdefault(order.warehouse_code or "UNKNOWN", []).append(order)

    suggestions: list[WaveSuggestion] = []
    seed_ls_by_wh: dict[str, int] = {}
    seed_ls_swaps_by_wh: dict[str, int] = {}
    seed_ls_diag_by_wh: dict[str, dict[str, int]] = {}
    # P1-1：生产策略仅保留经过验证的四种；SAVINGS 仅供显式距离优先诊断，
    # SEED 仅保留算法层回测等价性诊断入口（生产工具层拒绝）。
    valid_strategies = {"AUTO", "SKU", "CATEGORY", "PRIORITY", "SAVINGS", "SEED"}
    raw_strategy = str(strategy or "AUTO").upper()
    normalized_strategy = raw_strategy if raw_strategy in valid_strategies else "AUTO"

    for warehouse_code in sorted(grouped):
        warehouse_orders = grouped[warehouse_code]
        has_volume, has_weight, data_warnings = _hard_metrics(warehouse_orders)
        if normalized_strategy == "SEED":
            data_warnings.append(
                "SEED 策略已废弃：seed 排序键与 AUTO 完全一致，当前实现只有 SHIFT 局部搜索"
                "可能带来差异；请改用 AUTO（保留 SEED 仅为兼容旧调用与回测诊断）"
            )
        if normalized_strategy == "SAVINGS":
            data_warnings.append(
                "SAVINGS 已自动降级为仅诊断策略（实验/仅诊断，与 SEED 同等待遇，不参与默认推荐）："
                f"合成大样本连续超过 {SAVINGS_DEMOTION_THRESHOLD_PCT:g}% 劣化阈值"
                f"（连续 ≥{SAVINGS_DEMOTION_MIN_CONSECUTIVE_BATCHES} 批），"
                "仅优化物理距离、牺牲 SKU/品类聚合；请改用 AUTO，或由业务签字确认"
                "「节约步行优先、允许拆单/延迟」专属场景后再显式调用"
            )
        capacity_status = (
            "available" if has_volume and has_weight
            else ("partial_data" if has_volume or has_weight else "no_data")
        )

        eligible_orders: list[OutboundOrder] = []
        for order in warehouse_orders:
            over_reason = _self_over_capacity_reason(order, cap, has_volume, has_weight)
            if over_reason:
                _record_skip(
                    skipped_out,
                    order.order_no,
                    f"订单自身超出单波容量：{over_reason}，需人工拆单",
                )
                continue
            eligible_orders.append(order)
        if len(eligible_orders) < len(warehouse_orders):
            data_warnings.append(
                f"{len(warehouse_orders) - len(eligible_orders)} 张订单超出单波容量，已排除，需人工拆单"
            )
        if not eligible_orders:
            continue

        if normalized_strategy == "SAVINGS":
            batches = _savings_batches(
                eligible_orders, coords, cap, has_volume, has_weight, skipped_out
            )
        elif normalized_strategy == "SEED":
            # SEED 若 local_search_iterations=0，会退化为"带 seed 偏置但无局部搜索"的贪心，
            # 与 AUTO 的唯一差别是 seed 选取口径，无法修正偏置。保证至少执行最小轮数，
            # 使 SEED 名副其实；可用 seed_min_local_search 配置覆盖（上限仍由 _seed_batches 限制 100）。
            min_ls = max(0, int(cap.get("seed_min_local_search", 10) or 0))
            effective_ls = max(int(local_search_iterations or 0), min_ls)
            seed_ls_by_wh[warehouse_code] = effective_ls
            ls_stats: dict[str, int] = {
                "rounds": 0, "swaps": 0, "skip_empty": 0, "skip_single": 0,
                "blocked_capacity": 0, "blocked_similarity": 0,
            }
            batches = _seed_batches(
                eligible_orders,
                cap,
                has_volume,
                has_weight,
                effective_ls,
                skipped_out,
                ls_stats=ls_stats,
            )
            seed_ls_swaps_by_wh[warehouse_code] = ls_stats["swaps"]
            seed_ls_diag_by_wh[warehouse_code] = ls_stats
        else:
            batches = _greedy_batches(
                eligible_orders, cap, normalized_strategy, has_volume, has_weight, skipped_out
            )

        for wave_index, cluster in enumerate(batches, start=1):
            basis = ["PRIORITY_AND_PLAN_TIME"]
            if normalized_strategy == "SAVINGS":
                basis.insert(0, "CLARKE_WRIGHT_SAVINGS")
            elif normalized_strategy == "SEED":
                basis.insert(0, "SEED_AND_SHIFT_LOCAL_SEARCH")
                basis.append(f"SHIFT_LS_ROUNDS={seed_ls_by_wh.get(warehouse_code, 0)}")
                basis.append(f"SHIFT_LS_SWAPS={seed_ls_swaps_by_wh.get(warehouse_code, 0)}")
                diag = seed_ls_diag_by_wh.get(warehouse_code) or {}
                basis.append(
                    "SHIFT_LS_DIAG="
                    f"empty{diag.get('skip_empty', 0)}/"
                    f"single{diag.get('skip_single', 0)}/"
                    f"cap{diag.get('blocked_capacity', 0)}/"
                    f"sim{diag.get('blocked_similarity', 0)}"
                )
            elif normalized_strategy != "AUTO":
                basis.insert(0, normalized_strategy)
            warnings = list(data_warnings)
            physical_diag: dict[str, Any] | None = None
            if isinstance(physical_cfg, dict) and bool(physical_cfg.get("enabled", False)):
                physical_diag = _physical_diagnostics(cluster, coords, physical_cfg)
                warnings.extend(physical_diag["warnings"])
                if physical_diag["warnings"]:
                    basis.append("PHYSICAL_CONSTRAINT_WARN")
                physical_diag["warnings"] = list(physical_diag["warnings"])
            suggestions.append(
                _finalize_wave(
                    cluster, wave_index, warehouse_code, coords, basis, warnings,
                    capacity_status, physical_diag,
                )
            )

    if raw_strategy not in valid_strategies:
        for suggestion in suggestions:
            suggestion.warnings.append(f"未知策略 {strategy}，已按 AUTO 处理")
    if skipped_out is not None:
        # skipped_out 的语义必须是"最终未进入任何波次的订单"。贪心/合并过程中
        # 暂不满足当前簇容量的候选会被即时记 skip，但后续可能作为别的簇成员被正常分波；
        # 收尾时按实际已分波订单号反查剔除，避免用户看到"明明在波次 X 里，为何又列在 skipped"。
        placed_order_nos: set[str] = set()
        for suggestion in suggestions:
            placed_order_nos.update(suggestion.order_numbers)
        seen: set[tuple[Any, Any]] = set()
        unique_skipped: list[dict[str, Any]] = []
        for row in skipped_out:
            if row.get("order_no") in placed_order_nos:
                continue
            key = (row.get("order_no"), row.get("reason"))
            if key in seen:
                continue
            seen.add(key)
            unique_skipped.append(row)
        skipped_out[:] = unique_skipped
    return suggestions


def _skus_from(orders: list[OutboundOrder]) -> set[int]:
    result: set[int] = set()
    for order in orders:
        result.update(_skus(order))
    return result
