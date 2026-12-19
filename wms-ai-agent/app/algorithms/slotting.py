""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from ..domain.models import Location, LocationOccupancy, Sku, SlotSuggestion

Anchor = tuple[float, float]


def _sku_volume(sku: Sku, quantity: int) -> Decimal | None:
    if sku.length is None or sku.width is None or sku.height is None:
        return None
    return sku.length * sku.width * sku.height * Decimal(quantity)


def _risk_penalty(risks: list[str]) -> float:
    """未硬否决时，风险必须对所有策略一致扣分，不能只在 AUTO 分支生效。"""
    penalty = 12.0 * len([risk for risk in risks if risk.startswith("超")])
    if any("库位状态" in risk for risk in risks):
        penalty += 20.0
    if any("重量缺失" in risk or "承重上限缺失" in risk or "尺寸缺失" in risk for risk in risks):
        penalty += 6.0
    return penalty


def suggest_locations(
    sku: Sku,
    locations: list[Location],
    occupancy: list[LocationOccupancy],
    quantity: int = 1,
    strategy: str = "AUTO",
    top_n: int = 5,
    anchor: Anchor = (0.0, 0.0),
    has_batch: bool = False,
    sku_categories: dict[int, int | None] | None = None,
    
    affinity_locations: dict[int, set[str]] | None = None,
    
    order_frequency: dict[int, Decimal] | None = None,
    params: dict[str, Any] | None = None,
    rejected_out: list[dict[str, Any]] | None = None,
) -> list[SlotSuggestion]:
    ""
    cfg = params or {}
    categories = sku_categories or {}
    affinity = affinity_locations or {}
    frequency = order_frequency or {}
    quantity = max(1, int(quantity or 1))
    volume = _sku_volume(sku, quantity)
    weight = sku.weight * quantity if sku.weight is not None else None
    fefo_enabled = bool(has_batch and sku.shelf_life_days and sku.shelf_life_days > 0)
    hard_reject = bool(cfg.get("hard_reject_overload", True))
    available_statuses = {
        str(value).upper()
        for value in cfg.get("available_location_statuses", ["AVAILABLE", "ENABLED", "1"])
    }
    affinity_bonus = float(cfg.get("affinity_bonus", 8.0))
    coi_weight = float(cfg.get("coi_weight", 0.001))
    normalized_strategy = str(strategy or "AUTO").upper()
    is_coi = normalized_strategy == "COI"

    occupied_by_location: dict[int, set[int]] = {}
    for item in occupancy:
        occupied_by_location.setdefault(item.location_id, set()).add(item.sku_id)

    results: list[SlotSuggestion] = []
    for location in locations:
        risks: list[str] = []
        matched: list[str] = []

        
        if location.status and str(location.status).upper() not in available_statuses:
            if hard_reject:
                if rejected_out is not None:
                    rejected_out.append(
                        {"location_code": location.code, "reason": f"库位状态 {location.status} 非可用"}
                    )
                continue
            risks.append(f"库位状态 {location.status} 非可用")

        
        if weight is None:
            # 不能把缺失重量当成 0kg 并标成承重合格；至少必须留下风险提示。
            risks.append("物料重量缺失，未做承重校验")
        elif location.max_weight is not None and weight > location.max_weight:
            if hard_reject:
                if rejected_out is not None:
                    rejected_out.append(
                        {
                            "location_code": location.code,
                            "reason": f"超重：货物 {weight}kg > 库位上限 {location.max_weight}kg",
                        }
                    )
                continue
            risks.append(f"超重：{weight} > {location.max_weight}")
        elif location.max_weight is not None:
            matched.append("WEIGHT_FIT")
        else:
            risks.append("承重上限缺失，未做重量校验")

        
        if volume is not None and location.max_volume is not None and volume > location.max_volume:
            if hard_reject:
                if rejected_out is not None:
                    rejected_out.append(
                        {
                            "location_code": location.code,
                            "reason": f"超容积：货物 {volume}cm³ > 库位上限 {location.max_volume}cm³",
                        }
                    )
                continue
            risks.append(f"超容积：{volume} > {location.max_volume}")
        elif volume is None:
            risks.append("物料尺寸缺失，未做容积校验")
        elif location.max_volume is not None:
            matched.append("VOLUME_FIT")
        else:
            risks.append("库位容积缺失，未做容积校验")

        if location.row_no is None or location.col_no is None:
            risks.append("坐标缺失，无法计算距离")
            distance = 999.0
        else:
            distance = (
                (float(location.row_no) - anchor[0]) ** 2
                + (float(location.col_no) - anchor[1]) ** 2
            ) ** 0.5
            matched.append("NEAREST")

        same_category = [
            sku_id
            for sku_id in occupied_by_location.get(location.id, set())
            if categories.get(sku_id) == sku.category_id and sku.category_id is not None
        ]
        if same_category:
            matched.append("CATEGORY_AFFINITY")

        
        related_here = [
            related_id
            for related_id in affinity.get(sku.id, set())
            if related_id in occupied_by_location.get(location.id, set())
        ]
        if related_here:
            matched.append("AFFINITY_RULE")

        if fefo_enabled:
            matched.append("FEFO")
        else:
            risks.append("FEFO 不可用：缺少保质期或批次数据")

        if is_coi:
            
            freq = frequency.get(sku.id, Decimal("0"))
            coi = volume / freq if (volume is not None and freq > 0) else volume
            
            coi_component = float(coi or Decimal("0")) * coi_weight
            score = (
                100.0
                - min(distance, 80.0)
                - coi_component
                + affinity_bonus * len(related_here)
                - _risk_penalty(risks)
            )
            matched.append("COI")
        else:
            score = 100.0 - min(distance, 80.0)
            score += affinity_bonus * len(same_category)
            score += 5.0 * len(related_here)
            score -= _risk_penalty(risks)
            if normalized_strategy in {"NEAREST", "WEIGHT", "VOLUME", "CATEGORY"}:
                score += 5.0

        results.append(
            SlotSuggestion(
                sku_code=sku.code,
                location_code=location.code,
                row_no=location.row_no,
                col_no=location.col_no,
                layer_no=location.layer_no,
                score=round(score, 2),
                matched_strategies=matched,
                risks=risks,
            )
        )

    results.sort(key=lambda item: (-item.score, item.location_code))
    return results[: max(1, min(top_n, 50))]
