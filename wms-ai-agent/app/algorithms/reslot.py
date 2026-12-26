from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from typing import Any

from ..domain.models import (
    DataQuality,
    Location,
    ReSlotResult,
    ReSlotSuggestion,
    Sku,
    StockMovement,
)
from .params import (
    asrs_distance_guard,
    asrs_layer_cost,
    asrs_layer_direction,
    asrs_worst_layer,
)

Anchor = tuple[float, float]


def input_quality_confidence(
    sample_days: int,
    movement_count: int,
    missing_weight_count: int = 0,
    has_available_locations: bool = True,
    sku_missing_weight_ratio: float | None = None,
) -> float:
    """输入数据质量置信度（0~1，经验分档，非推荐正确率）。

    仅由样本规模、缺重量比例与可用库位决定，随样本量单调变化；
    不随 ABC/层惩罚等策略参数扰动而变，避免把参数敏感性误读为推荐可信度。

    第 36 轮修复：suggest_reslot 的 missing_weight_count 是「缺重量 SKU 数」，
    旧版除以 movement_count（流水条数）造成分子分母量纲错配（100 条流水 5 个 SKU
    全缺重时置信度仍高达 0.98）。新增 sku_missing_weight_ratio 由调用方按 SKU 口径
    传入；未提供时保留旧行为以兼容既有调用与回归。
    """
    if not has_available_locations or movement_count <= 0:
        return 0.0
    day_factor = min(max(sample_days, 0) / 56.0, 1.0)       # 8 周满格
    volume_factor = min(movement_count / 100.0, 1.0)        # 100 条满格
    ratio = (
        min(1.0, max(0.0, float(sku_missing_weight_ratio)))
        if sku_missing_weight_ratio is not None
        else max(missing_weight_count, 0) / movement_count
    )
    weight_factor = 1.0 - 0.3 * ratio
    return round(max(0.0, min(1.0, (0.5 * day_factor + 0.5 * volume_factor) * weight_factor)), 2)


# 兼容旧导入名；语义已明确为「输入数据质量」，不是推荐正确率。
recommendation_confidence = input_quality_confidence


def _is_outbound(movement: StockMovement) -> bool:
    if movement.movement_type == "SALES_OUT":
        return True
    return movement.direction in {2, -1} and abs(movement.quantity) > 0


def _distance(
    point: tuple[float, float],
    anchor: Anchor,
    layer_no: int | None = None,
    distance_model: str = "flat",
    vertical_weight: float = 1.0,
    layer_height_units: float = 1.0,
    layer_cost: float | None = None,
) -> float:
    """平面欧氏（flat）或 AS/RS 水平+层高折算垂直代价（asrs_3d）。

    layer_cost 为 D-1 方向归一后的访问代价级数；未传时回退物理层号（兼容旧调用）。
    """
    horizontal = ((point[0] - anchor[0]) ** 2 + (point[1] - anchor[1]) ** 2) ** 0.5
    if distance_model != "asrs_3d" or layer_no is None:
        return horizontal
    cost = layer_cost if layer_cost is not None else float(layer_no)
    vertical = vertical_weight * layer_height_units * cost
    return (horizontal ** 2 + vertical ** 2) ** 0.5


def _weight_uncertainty_penalty(
    max_weight: Decimal | None,
    heavy_threshold: Decimal,
    penalty: float,
) -> float:
    """缺重量时按库位承重余量差异化惩罚：承重未知=满惩罚，上限越小惩罚越大。"""
    if max_weight is None:
        return penalty
    cap = float(max_weight)
    if cap <= 0 or heavy_threshold <= 0:
        return penalty
    return penalty * min(1.0, float(heavy_threshold) / cap)


def suggest_reslot(
    movements: list[StockMovement],
    skus: list[Sku],
    locations: list[Location],
    top_n: int = 5,
    anchor: Anchor = (0.0, 0.0),
    anchor_note: str = "拣货口锚点缺失，取仓库坐标原点(0,0)近似",
    sku_locations: dict[int, str] | None = None,
    sku_categories: dict[int, int | None] | None = None,
    params: dict[str, Any] | None = None,
) -> ReSlotResult:
    cfg = params or {}
    heavy_threshold = Decimal(str(cfg.get("heavy_weight_kg", 20)))
    layer_penalty = float(cfg.get("layer_penalty", 2.0))
    affinity_bonus = float(cfg.get("affinity_bonus", 3.0))
    abc_a_ratio = float(cfg.get("abc_a_ratio", 0.2))
    abc_b_ratio = float(cfg.get("abc_b_ratio", 0.3))
    # 缺重量时的承重不确定性惩罚：库位承重上限越小/未知，惩罚越大，
    # 使缺重量物料不再与"重量已知且轻"的物料同分，避免被推荐到承重余量极小的库位。
    missing_weight_penalty = max(0.0, float(cfg.get("missing_weight_penalty", 10.0)))
    # P0-2：多层立库垂直代价必须标定，未标定不得静默按 1.0 计算。
    guard = asrs_distance_guard(cfg, locations)
    guard_warnings = guard.get("warnings") or []
    guard_notes = guard.get("notes") or []
    distance_model = guard["effective_distance_model"]
    vertical_weight = guard["vertical_weight"] or 0.0
    layer_height_units = guard["layer_height_units"] or 0.0
    # N-3：asrs_3d 缺层号默认 fail_closed 排除候选，禁止按 0 层乐观近似。
    missing_layer_policy = str(cfg.get("asrs_missing_layer_policy", "fail_closed")).strip().lower()
    if missing_layer_policy not in {"fail_closed", "worst_case"}:
        missing_layer_policy = "fail_closed"
    # D-1：层号方向归一——max_known_layer 是物理最大层号，worst_layer 是访问代价最大方向极值。
    layer_direction = asrs_layer_direction(cfg)
    known_layers = [int(loc.layer_no) for loc in locations if loc.layer_no is not None]
    max_known_layer = max(known_layers) if known_layers else None
    worst_layer = asrs_worst_layer(cfg, locations)
    missing_layer_count = 0
    available_statuses = {
        str(value).upper()
        for value in cfg.get("available_location_statuses", ["AVAILABLE", "ENABLED", "1"])
    }
    movables = [movement for movement in movements if movement.occurred_at is not None]
    if guard["fail_closed"]:
        return ReSlotResult(
            data_quality=DataQuality(
                confidence="low", data_completeness="low",
                input_quality_confidence=0.0, recommendation_confidence=0.0,
                warnings=guard_warnings, notes=guard_notes,
            ),
            anchor_assumption=anchor_note,
        )
    if not movables:
        return ReSlotResult(
            data_quality=DataQuality(
                confidence="low", data_completeness="low",
                input_quality_confidence=0.0, recommendation_confidence=0.0,
                warnings=["无可用流水样本，未生成调整建议"],
            ),
            anchor_assumption=anchor_note,
        )

    times = [movement.occurred_at for movement in movables if movement.occurred_at]
    sample_days = (max(times) - min(times)).days + 1 if times else 0
    outbound = [movement for movement in movables if _is_outbound(movement)]

    heat_count: dict[int, int] = defaultdict(int)
    heat_qty: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))
    current_location: dict[int, tuple[datetime, str]] = {}
    cooccurrence: dict[str, set[int]] = defaultdict(set)
    for movement in outbound:
        heat_count[movement.sku_id] += 1
        heat_qty[movement.sku_id] += abs(movement.quantity)
        code = movement.location_code
        if code and code not in {"0", ""} and movement.occurred_at:
            previous = current_location.get(movement.sku_id)
            if previous is None or movement.occurred_at >= previous[0]:
                current_location[movement.sku_id] = (movement.occurred_at, code)
        if movement.biz_no:
            cooccurrence[movement.biz_no].add(movement.sku_id)

    related: dict[int, set[int]] = defaultdict(set)
    for sku_ids in cooccurrence.values():
        if len(sku_ids) < 2:
            continue
        for sku_id in sku_ids:
            related[sku_id].update(sku_ids - {sku_id})

    sku_by_id = {sku.id: sku for sku in skus}
    ranked = sorted(
        heat_count,
        key=lambda sku_id: (heat_qty[sku_id], heat_count[sku_id]),
        reverse=True,
    )
    total = len(ranked)
    a_count = max(1, int(total * abc_a_ratio)) if total else 0
    b_count = max(1, int(total * abc_b_ratio)) if total else 0
    abc: dict[int, str] = {}
    for index, sku_id in enumerate(ranked):
        abc[sku_id] = "A" if index < a_count else ("B" if index < a_count + b_count else "C")

    coords: dict[str, tuple[float, float]] = {}
    available_locations: list[Location] = []
    location_by_code: dict[str, Location] = {}
    for location in locations:
        if location.row_no is None or location.col_no is None:
            continue
        coords[location.code] = (float(location.row_no), float(location.col_no))
        location_by_code[location.code] = location
        if not location.status or str(location.status).upper() in available_statuses:
            available_locations.append(location)

    suggestions: list[ReSlotSuggestion] = []
    no_change_count = 0
    missing_weight_count = 0
    min_score_gain = max(0.0, float(cfg.get("min_score_gain", 0.0)))
    allow_occupied_target = bool(cfg.get("allow_occupied_target", False))
    # 真实占用（库位→物料）：由工具层从 location_occupancy 注入。候选目标必须是空库位
    # 或该物料自己的当前库位，不能把别的物料所在库位当作可搬入目标。
    occupied_by: dict[str, set[int]] = defaultdict(set)
    for occupant_sku_id, code in (sku_locations or {}).items():
        if code:
            occupied_by[code].add(int(occupant_sku_id))
    occupancy_known = bool(occupied_by)
    skipped_occupied = 0
    reserved_targets: set[str] = set()
    skipped_reserved = 0
    analyzed_skus = 0
    for sku_id in ranked[: max(1, min(top_n, 50))]:
        sku = sku_by_id.get(sku_id)
        if sku is None:
            continue
        analyzed_skus += 1
        related_codes = {
            code
            for related_id in related.get(sku_id, set())
            if (code := (sku_locations or {}).get(related_id))
        }
        candidates: list[tuple[float, Location, float]] = []  # score, location, physical_distance
        if sku.weight is None:
            missing_weight_count += 1
        for location in available_locations:
            if (
                not allow_occupied_target
                and location.code in reserved_targets
            ):
                # 第 36 轮：已推荐给前序高热度物料的目标不得再推荐给后续物料，
                # 否则缺占用信息时所有 SKU 会撞到同一个最近空库位。
                skipped_reserved += 1
                continue
            if (
                occupancy_known
                and not allow_occupied_target
                and location.code in occupied_by
                and occupied_by[location.code] != {sku_id}
            ):
                skipped_occupied += 1
                continue
            effective_layer = location.layer_no
            if distance_model == "asrs_3d" and location.layer_no is None:
                missing_layer_count += 1
                if missing_layer_policy == "fail_closed":
                    continue
                effective_layer = worst_layer if worst_layer is not None else 1
            effective_cost = asrs_layer_cost(cfg, effective_layer, max_known_layer)
            distance = _distance(
                coords[location.code], anchor, effective_layer,
                distance_model, vertical_weight, layer_height_units,
                layer_cost=effective_cost,
            )
            loc_layer_penalty = 0.0
            loc_weight_uncertainty_penalty = 0.0
            if sku.weight is None:
                # 缺重量不做硬否决，但必须按承重余量差异化降权（与 slotting 口径一致）。
                loc_weight_uncertainty_penalty = _weight_uncertainty_penalty(
                    location.max_weight, heavy_threshold, missing_weight_penalty
                )
            else:
                if location.max_weight is not None and sku.weight > location.max_weight:
                    continue
                if sku.weight > heavy_threshold and effective_cost is not None:
                    loc_layer_penalty = layer_penalty * effective_cost
            loc_affinity_bonus = affinity_bonus if location.code in related_codes else 0.0
            score = (
                distance + loc_layer_penalty
                + loc_weight_uncertainty_penalty - loc_affinity_bonus
            )
            candidates.append((score, location, distance))
        if not candidates:
            continue
        candidates.sort(key=lambda item: (item[0], item[1].code))
        best_score, best_location, best_distance = candidates[0]

        # 当前库位以真实占用为准（sku_locations 来自 location_occupancy），
        # 流水上的 location_code 只是最后出库记录，可能已过时。
        current_code = (sku_locations or {}).get(sku_id) or current_location.get(
            sku_id, (None, None)
        )[1]
        has_current = bool(current_code and current_code in coords)

        if has_current and current_code == best_location.code:
            no_change_count += 1
            continue
        if has_current:
            current_location_obj = location_by_code.get(current_code)
            current_layer_cost = asrs_layer_cost(
                cfg,
                current_location_obj.layer_no if current_location_obj else None,
                max_known_layer,
            )
            current_distance = _distance(
                coords[current_code], anchor,
                current_location_obj.layer_no if current_location_obj else None,
                distance_model, vertical_weight, layer_height_units,
                layer_cost=current_layer_cost,
            )
            distance_gain = (
                min(100.0, max(0.0, (1.0 - best_distance / current_distance) * 100.0))
                if current_distance > 0 else 0.0
            )

            current_layer_penalty = 0.0
            if (
                sku.weight is not None
                and sku.weight > heavy_threshold
                and current_location_obj is not None
                and current_location_obj.layer_no is not None
            ):
                current_layer_penalty = layer_penalty * (current_layer_cost or 0.0)
            current_affinity_bonus = affinity_bonus if current_code in related_codes else 0.0
            current_weight_penalty = (
                _weight_uncertainty_penalty(
                    current_location_obj.max_weight if current_location_obj else None,
                    heavy_threshold, missing_weight_penalty,
                )
                if sku.weight is None else 0.0
            )
            current_score = (
                current_distance + current_layer_penalty
                + current_weight_penalty - current_affinity_bonus
            )
            # 负分场景（关联奖励把 score 压到 0 以下）用相对改善量 |当前| 作分母，
            # 不能用 (1 - best/current) 的旧公式：current<=0 时旧公式恒为 0 或反向。
            if abs(current_score) > 1e-9:
                score_gain = min(
                    100.0, max(0.0, (current_score - best_score) / abs(current_score) * 100.0)
                )
            else:
                score_gain = 100.0 if best_score < current_score else 0.0
            current_is_available = any(
                loc.code == current_code for loc in available_locations
            )
            # 当前库位仍可用时，没有实质增益（得分与距离均未改善）就不生成搬移建议；
            # 当前库位已不可用（锁定/停用）则必须搬出，不受增益门槛限制。
            if (
                current_is_available
                and (current_score - best_score) <= min_score_gain
                and best_distance >= current_distance
            ):
                no_change_count += 1
                continue
            distance_text = (
                f"物理距离缩短约 {distance_gain:.1f}%"
                if distance_gain > 0
                else "当前库位物理距离更优或持平，但综合评分可被重品/关联规则改善"
            )
            expected_gain = (
                f"{distance_text}；"
                f"综合得分提升约 {score_gain:.1f}%（同口径含层惩罚与关联奖励）"
            )
        else:
            expected_gain = "尚未分配库位，无法计算收益"

        reasons = [
            f"{abc[sku_id]}类热度（出库{heat_count[sku_id]}次 / {heat_qty[sku_id]}件）",
            "靠近拣货锚点",
        ]
        related_count = len(related.get(sku_id, set()))
        if related_count:
            reasons.append(f"与{related_count}个物料同单共现，建议相邻存放")
        if sku.weight is not None and sku.weight > heavy_threshold:
            reasons.append("重品优先下层")

        # 仅对真正生成的搬移建议做互斥：no_change 的 SKU 留在原地，
        # 不应把其当前库位误登记为「新占用」而错误排除其他 SKU 的建议。
        reserved_targets.add(best_location.code)
        suggestions.append(
            ReSlotSuggestion(
                sku_code=sku.code,
                current_location=current_code or "未分配",
                suggested_location=best_location.code,
                reason="；".join(reasons),
                expected_gain=expected_gain,
            )
        )

    warnings: list[str] = []
    notes: list[str] = []
    if no_change_count:
        notes.append(f"{no_change_count} 个物料已在最优库位，未生成无效搬移建议")
    if skipped_occupied:
        notes.append(
            f"{skipped_occupied} 个目标库位因已被其他物料占用被排除（allow_occupied_target=false）"
        )
    if skipped_reserved:
        notes.append(
            f"{skipped_reserved} 个候选目标库位因已分配给前序高热度物料被排除（避免多个建议撞同一库位）"
        )
    if not occupancy_known:
        warnings.append(
            "未提供库位真实占用（location_occupancy），候选冲突仅按本次建议互斥去重；"
            "上线决策前须补全占用数据复核"
        )
    if missing_weight_count:
        warnings.append(
            f"{missing_weight_count} 个物料缺重量，未做承重硬校验；"
            f"已按库位承重余量差异化降权（上限越小/未知惩罚越大），建议补全重量后复核"
        )
    if sample_days < 30 or len(movables) < 20:
        warnings.append(
            f"样本不足：跨度{sample_days}天 / {len(movables)}条流水，建议仅供人工复核"
        )
    if not available_locations:
        warnings.append("无可用库位坐标，未生成调整建议")
    warnings.extend(guard_warnings)
    notes.extend(guard_notes)
    notes.append(f"距离模型={distance_model}；data_source={guard['data_source']}")
    if distance_model == "asrs_3d" and missing_layer_count:
        warnings.append(
            f"{missing_layer_count} 个候选库位缺层号，"
            + (
                "已按 asrs_missing_layer_policy=fail_closed 排除，不得作为重排目标；须现场补主数据后重算"
                if missing_layer_policy == "fail_closed"
                else (
                    f"按访问代价更大方向的已知层号 {worst_layer if worst_layer is not None else 1} "
                    f"保守近似（layer_direction={layer_direction}）；须现场补主数据后复核"
                )
            )
        )

    completeness = "high" if sample_days >= 30 and len(movables) >= 20 else "low"
    quality_score = input_quality_confidence(
        sample_days, len(movables), missing_weight_count, bool(available_locations),
        sku_missing_weight_ratio=missing_weight_count / max(1, analyzed_skus),
    )
    if not suggestions:
        warnings.append(
            "P1-G：本次 0 条建议且输入数据质量置信度="
            f"{quality_score:.2f}；该分数不是推荐正确率，0 建议+高分只表示输入数据完整但样本不足/"
            "无满足规则的建议，须现场逐条验收，不得解读为「无建议可靠」"
        )
    return ReSlotResult(
        suggestions=suggestions,
        data_quality=DataQuality(
            sample_days=sample_days,
            movement_count=len(movables),
            confidence=completeness,  # deprecated：兼容旧字段，等同 data_completeness
            data_completeness=completeness,
            input_quality_confidence=quality_score,
            recommendation_confidence=quality_score,  # deprecated：兼容旧报表，禁止解读为推荐正确率
            warnings=warnings,
            notes=notes,
        ),
        anchor_assumption=anchor_note,
    )
