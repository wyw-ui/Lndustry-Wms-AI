"""库位分配建议（纯函数）。

策略：
- NEAREST 坐标距离 + 承重/容积匹配 + 同类聚集 + FEFO（有保质期且批次存在时才启用）
- COI（Cube-per-Order Index）：经典仓储"空间-频次"规则，COI 越低越靠近拣货点

一票否决（第一级评审修复）：
- 超重 / 超容积 / 库位状态不可用 → 直接 continue，不进入打分
- 被否决原因通过 rejected_out 输出给工具层，写入 meta.warnings 供测评核对
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from ..domain.models import Location, LocationOccupancy, Sku, SlotSuggestion

Anchor = tuple[float, float]


def _sku_volume(sku: Sku, quantity: int) -> Decimal | None:
    if sku.length is None or sku.width is None or sku.height is None:
        return None
    return sku.length * sku.width * sku.height * Decimal(quantity)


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
    # 新增：共现关联（SKU ID -> 关联库位编码集合），来自历史同单共现
    affinity_locations: dict[int, set[str]] | None = None,
    # 新增：COI 输入，SKU ID -> 日均出库次数
    order_frequency: dict[int, Decimal] | None = None,
    params: dict[str, Any] | None = None,
    rejected_out: list[dict[str, Any]] | None = None,
) -> list[SlotSuggestion]:
    """返回 Top-N 库位建议；不读取数据库、不写库。"""
    cfg = params or {}
    categories = sku_categories or {}
    affinity = affinity_locations or {}
    frequency = order_frequency or {}
    quantity = max(1, int(quantity or 1))
    volume = _sku_volume(sku, quantity)
    weight = (sku.weight or Decimal("0")) * quantity
    fefo_enabled = bool(has_batch and sku.shelf_life_days and sku.shelf_life_days > 0)
    hard_reject = bool(cfg.get("hard_reject_overload", True))
    affinity_bonus = float(cfg.get("affinity_bonus", 8.0))
    normalized_strategy = str(strategy or "AUTO").upper()
    is_coi = normalized_strategy == "COI"

    occupied_by_location: dict[int, set[int]] = {}
    for item in occupancy:
        occupied_by_location.setdefault(item.location_id, set()).add(item.sku_id)

    results: list[SlotSuggestion] = []
    for location in locations:
        risks: list[str] = []
        matched: list[str] = []

        # 一票否决 1：库位状态不可用
        if location.status and location.status.upper() not in {"AVAILABLE", "ENABLED", "1"}:
            if hard_reject:
                if rejected_out is not None:
                    rejected_out.append(
                        {"location_code": location.code, "reason": f"库位状态 {location.status} 非可用"}
                    )
                continue
            risks.append(f"库位状态 {location.status} 非可用")

        # 一票否决 2：超重
        if location.max_weight is not None and weight > location.max_weight:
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

        # 一票否决 3：超容积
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
            risks.append("SKU 尺寸缺失，未做容积校验")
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

        # 关联规则加分：历史同单共现 SKU 已存放在该库位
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
            # COI = 存储空间需求 / 订单频次；频次缺失时退回纯体积
            freq = frequency.get(sku.id, Decimal("0"))
            coi = volume / freq if (volume is not None and freq > 0) else volume
            # COI 越小越优，转成距离等价分（越小得分越高需要反向）
            coi_component = float(coi or Decimal("0")) / 1000.0
            score = 100.0 - min(distance, 80.0) - coi_component + affinity_bonus * len(related_here)
            matched.append("COI")
        else:
            score = 100.0 - min(distance, 80.0)
            score += affinity_bonus * len(same_category)
            score += 5.0 * len(related_here)
            score -= 12.0 * len([risk for risk in risks if risk.startswith("超")])
            if "库位状态" in "".join(risks):
                score -= 20.0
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
