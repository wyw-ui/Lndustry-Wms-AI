""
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

Anchor = tuple[float, float]


def _is_outbound(movement: StockMovement) -> bool:
    if movement.movement_type == "SALES_OUT":
        return True
    return movement.direction in {2, -1} and abs(movement.quantity) > 0


def _distance(point: tuple[float, float], anchor: Anchor) -> float:
    return ((point[0] - anchor[0]) ** 2 + (point[1] - anchor[1]) ** 2) ** 0.5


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
    ""
    cfg = params or {}
    heavy_threshold = Decimal(str(cfg.get("heavy_weight_kg", 20)))
    layer_penalty = float(cfg.get("layer_penalty", 2.0))
    affinity_bonus = float(cfg.get("affinity_bonus", 3.0))
    abc_a_ratio = float(cfg.get("abc_a_ratio", 0.2))
    abc_b_ratio = float(cfg.get("abc_b_ratio", 0.3))
    available_statuses = {
        str(value).upper()
        for value in cfg.get("available_location_statuses", ["AVAILABLE", "ENABLED", "1"])
    }
    movables = [movement for movement in movements if movement.occurred_at is not None]
    if not movables:
        return ReSlotResult(
            data_quality=DataQuality(
                confidence="low", warnings=["无可用流水样本，未生成调整建议"]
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
    for sku_id in ranked[: max(1, min(top_n, 50))]:
        sku = sku_by_id.get(sku_id)
        if sku is None:
            continue
        related_codes = {
            code
            for related_id in related.get(sku_id, set())
            if (code := (sku_locations or {}).get(related_id))
        }
        candidates: list[tuple[float, Location, float]] = []  # score, location, physical_distance
        if sku.weight is None:
            missing_weight_count += 1
        for location in available_locations:
            distance = _distance(coords[location.code], anchor)
            if sku.weight is None:
                # 缺重量不再当 0kg 通过承重校验，也不套用重品层惩罚。
                loc_layer_penalty = 0.0
            else:
                if location.max_weight is not None and sku.weight > location.max_weight:
                    continue
                loc_layer_penalty = 0.0
                if sku.weight > heavy_threshold and location.layer_no is not None:
                    loc_layer_penalty = layer_penalty * float(location.layer_no)
            loc_affinity_bonus = affinity_bonus if location.code in related_codes else 0.0
            score = distance + loc_layer_penalty - loc_affinity_bonus
            candidates.append((score, location, distance))
        if not candidates:
            continue
        candidates.sort(key=lambda item: (item[0], item[1].code))
        best_score, best_location, best_distance = candidates[0]

        current_code = current_location.get(sku_id, (None, None))[1]
        has_current = bool(current_code and current_code in coords)
        
        if has_current and current_code == best_location.code:
            no_change_count += 1
            continue
        if has_current:
            current_distance = _distance(coords[current_code], anchor)
            distance_gain = (
                min(100.0, max(0.0, (1.0 - best_distance / current_distance) * 100.0))
                if current_distance > 0 else 0.0
            )

            current_location_obj = location_by_code.get(current_code)
            current_layer_penalty = 0.0
            if (
                sku.weight is not None
                and sku.weight > heavy_threshold
                and current_location_obj is not None
                and current_location_obj.layer_no is not None
            ):
                current_layer_penalty = layer_penalty * float(current_location_obj.layer_no)
            current_affinity_bonus = affinity_bonus if current_code in related_codes else 0.0
            current_score = current_distance + current_layer_penalty - current_affinity_bonus
            score_gain = (
                min(100.0, max(0.0, (1.0 - best_score / current_score) * 100.0))
                if current_score > 0 else 0.0
            )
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
    if missing_weight_count:
        warnings.append(f"{missing_weight_count} 个物料缺重量，未做承重校验与重品层约束")
    if sample_days < 30 or len(movables) < 20:
        warnings.append(
            f"样本不足：跨度{sample_days}天 / {len(movables)}条流水，建议仅供人工复核"
        )
    if not available_locations:
        warnings.append("无可用库位坐标，未生成调整建议")

    return ReSlotResult(
        suggestions=suggestions,
        data_quality=DataQuality(
            sample_days=sample_days,
            movement_count=len(movables),
            confidence="high" if sample_days >= 30 and len(movables) >= 20 else "low",
            warnings=warnings,
            notes=notes,
        ),
        anchor_assumption=anchor_note,
    )
