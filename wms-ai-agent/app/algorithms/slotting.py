from __future__ import annotations

from decimal import Decimal
from typing import Any

from ..domain.models import Location, LocationOccupancy, Sku, SlotSuggestion
from .params import (
    asrs_distance_guard,
    asrs_layer_cost,
    asrs_layer_direction,
    asrs_worst_layer,
)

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
    # FEFO 有需求但未接入批次到期日时，此前只记风险不扣分，导致有保质期需求的物料
    # 与无此需求的物料排序完全相同，FEFO 语义被架空；此处使其真正反映到 score。
    if any("FEFO 未接入批次到期日" in risk for risk in risks):
        penalty += 8.0
    if any("其他物料占用" in risk for risk in risks):
        penalty += 15.0
    return penalty


def _has_soft_veto(risks: list[str]) -> bool:
    """超重/超容积/状态不可用/混放冲突：未硬否决时也必须排在所有安全候选之后，
    不能因为距离更近就反超干净库位。"""
    return any(
        risk.startswith("超") or "库位状态" in risk or "其他物料占用" in risk
        for risk in risks
    )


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
    cfg = params or {}
    categories = sku_categories or {}
    affinity = affinity_locations or {}
    frequency = order_frequency or {}
    fefo_layer_penalty = float(cfg.get("fefo_layer_penalty", 2.0))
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
    # P0-2：多层立库垂直代价必须标定，未标定不得静默按 1.0 计算。
    guard = asrs_distance_guard(cfg, locations)
    guard_warnings = guard.get("warnings") or []
    if guard["fail_closed"]:
        # P0-A（第 39 轮）：fail-closed 绝不能静默返回 []——与「确实没有可用库位」不可区分。
        # 调用方传入 rejected_out 时写入结构化诊断，便于工具层与确定性渲染披露原因。
        if rejected_out is not None:
            for warning in guard_warnings:
                rejected_out.append(
                    {
                        "reason": "asrs_distance_uncalibrated",
                        "fail_closed": True,
                        "detail": warning,
                    }
                )
            if not guard_warnings:
                rejected_out.append(
                    {"reason": "asrs_distance_uncalibrated", "fail_closed": True}
                )
        return []
    distance_model = guard["effective_distance_model"]
    vertical_weight = guard["vertical_weight"] or 0.0
    layer_height_units = guard["layer_height_units"] or 0.0
    vertical_calibrated = guard.get("calibrated") is True
    # N-3：asrs_3d 缺层号不得按 0 层（最优层）乐观近似；默认 fail_closed 排除候选。
    missing_layer_policy = str(cfg.get("asrs_missing_layer_policy", "fail_closed")).strip().lower()
    if missing_layer_policy not in {"fail_closed", "worst_case"}:
        missing_layer_policy = "fail_closed"
    # D-1：层号方向归一——max_known_layer 是物理最大层号，worst_layer 是访问代价最大方向极值。
    layer_direction = asrs_layer_direction(cfg)
    known_layers = [int(loc.layer_no) for loc in locations if loc.layer_no is not None]
    max_known_layer = max(known_layers) if known_layers else None
    worst_layer = asrs_worst_layer(cfg, locations)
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
            # 用 NULL 得分而非 -inf：无穷大进入 JSON 会序列化成非法字面量，
            # 排序时单独按「缺坐标」标记沉底，排名不代表距离优势。
            risks.append("坐标缺失，无法计算距离；按无穷距离排末位，不参与就近判定，按库位编码降级排序")
            distance: float | None = None
        else:
            distance = (
                (float(location.row_no) - anchor[0]) ** 2
                + (float(location.col_no) - anchor[1]) ** 2
            ) ** 0.5
            matched.append("NEAREST")
            if distance_model == "asrs_3d":
                if not vertical_calibrated:
                    # N-1：双保险——fail_closed 已拦截未标定多层，此处防显式绕过护栏。
                    risks.append("asrs_3d 垂直代价未标定（显式 distance_calibrated 未设），结果仅供参考")
                if location.layer_no is None:
                    if missing_layer_policy == "fail_closed":
                        if rejected_out is not None:
                            rejected_out.append(
                                {
                                    "location_code": location.code,
                                    "reason": "asrs_missing_layer",
                                    "fail_closed": True,
                                    "detail": (
                                        "asrs_3d 已标定但库位层号缺失，按保守口径不得作为候选；"
                                        "须现场补主数据"
                                    ),
                                }
                            )
                        continue
                    near_layer = worst_layer if worst_layer is not None else 1
                    risks.append(
                        f"层号缺失，AS/RS 垂直距离按访问代价更大方向的已知层号 {near_layer} "
                        f"保守近似（layer_direction={layer_direction}）；须现场补主数据"
                    )
                    effective_cost = asrs_layer_cost(cfg, near_layer, max_known_layer) or 0.0
                    vertical = vertical_weight * layer_height_units * effective_cost
                    distance = (distance ** 2 + vertical ** 2) ** 0.5
                else:
                    effective_cost = asrs_layer_cost(cfg, location.layer_no, max_known_layer) or 0.0
                    vertical = vertical_weight * layer_height_units * effective_cost
                    distance = (distance ** 2 + vertical ** 2) ** 0.5
                matched.append("ASRS_3D_DISTANCE")

        occupied_skus = occupied_by_location.get(location.id, set())
        other_skus = {sku_id for sku_id in occupied_skus if sku_id != sku.id}
        if other_skus:
            risks.append(
                f"库位已被其他物料占用（{len(other_skus)} 种），混放存在拣错/盘点风险"
            )
        elif sku.id in occupied_skus:
            matched.append("SAME_SKU_CONSOLIDATE")

        same_category = [
            sku_id
            for sku_id in occupied_skus
            if categories.get(sku_id) == sku.category_id and sku.category_id is not None
        ]
        if same_category:
            matched.append("CATEGORY_AFFINITY")

        related_here = [
            related_id
            for related_id in affinity.get(sku.id, set())
            if related_id in occupied_skus
        ]
        if related_here:
            matched.append("AFFINITY_RULE")

        fefo_layer_score_penalty = 0.0
        if fefo_enabled:
            # 当前输入没有批次到期日，不能把「条件满足」误标成已执行 FEFO 排序。
            # 但固定扣分对所有库位相同、不改变相对排序；按用户审查意见加一层"低层优先"
            # 启发式补偿：临期物料放在低层更易被先拣出，与重品优先下层的思路一致。
            # 这是可配置的降级策略，不是真实效期排序，须现场业务签字确认后启用。
            risks.append(
                "FEFO 未接入批次到期日，未按效期排序；"
                "已按启发式优先低层库位（便于临期物料先拣出），需现场确认"
            )
            if location.layer_no is not None:
                fefo_layer_score_penalty = fefo_layer_penalty * float(location.layer_no)
            matched.append("LOWER_LAYER_PRIORITY")
        else:
            risks.append("FEFO 不可用：缺少保质期或批次数据")

        coi_diagnostic: dict[str, Any] | None = None
        coi_distance_weight = 1.0
        coi_component = 0.0
        if is_coi:
            freq = frequency.get(sku.id, Decimal("0"))
            coi = volume / freq if (volume is not None and freq > 0) else volume
            coi_raw = float(coi or Decimal("0"))
            coi_component = coi_raw * coi_weight
            reference = float(cfg.get("coi_reference_cm3", 1_000_000) or 1_000_000)
            ratio = coi_raw / reference if (reference > 0 and coi_raw > 0) else 1.0
            # COI（每单立方量）必须真正影响排序：原来的 coi_component 对所有候选库位是
            # 同一常数，只改绝对值不改排序。这里按 COI 调整距离权重——高频小件（COI 低）
            # 距离权重放大，必须贴近拣货口；低频大件（COI 高）距离权重缩小，可外移让位。
            coi_distance_weight = max(0.25, min(4.0, 1.0 / max(ratio, 0.001)))
            # P1-1 诊断：若 COI 加权贡献远小于 affinity_bonus，则 COI 项被淹没、策略名不副实。
            negligible = bool(coi_component < abs(affinity_bonus) * 0.01)
            coi_diagnostic = {
                "coi": round(coi_raw, 4),
                "coi_component": round(coi_component, 4),
                "distance_weight": round(coi_distance_weight, 4),
                "affinity_bonus": affinity_bonus,
                "negligible": bool(negligible),
            }
            if distance is None:
                # 缺坐标库位无法按距离评价，得分置 None，排序沉底。
                score_value = None
            else:
                score_value = (
                    100.0
                    - distance * coi_distance_weight
                    - coi_component
                    + affinity_bonus * len(related_here)
                    - _risk_penalty(risks)
                    - fefo_layer_score_penalty
                )
            matched.append("COI")
            if negligible:
                # 打分之后再追加诊断提示，避免计入 _risk_penalty 改变排序。
                risks.append(
                    f"COI 加权贡献 {coi_component:.4f} 远小于 affinity_bonus {affinity_bonus:g}，"
                    "COI 项被淹没；需现场按量纲重新标定 coi_weight 后才能作为决策依据"
                )
        elif distance is None:
            score_value = None
        else:
            score_value = 100.0 - distance
            score_value += affinity_bonus * len(same_category)
            score_value += 5.0 * len(related_here)
            score_value -= _risk_penalty(risks)
            score_value -= fefo_layer_score_penalty

        results.append(
            SlotSuggestion(
                sku_code=sku.code,
                location_code=location.code,
                row_no=location.row_no,
                col_no=location.col_no,
                layer_no=location.layer_no,
                score=round(score_value, 2) if score_value is not None else None,
                matched_strategies=matched,
                risks=risks,
                coi_diagnostic=coi_diagnostic,
            )
        )

    # 安全候选（无超重/超容积/状态不可用/混放冲突）永远排在软否决候选之前；
    # 缺坐标库位得分为 None 沉底，同分按库位编码稳定排序。
    results.sort(
        key=lambda item: (
            1 if _has_soft_veto(item.risks) else 0,
            item.score is None,
            -(item.score if item.score is not None else 0.0),
            item.location_code,
        )
    )
    returned = results[: max(1, min(top_n, 50))]

    # 只要返回结果里混入缺坐标库位就必须提示：无坐标项 score=None 被排末位，
    # 其相对次序实际按 location_code 兜底，不能让用户误读为"距离优势"。
    # 不能只在"全部候选都缺坐标"时提示——部分缺失时 TOP N 同样可能混入无坐标库位。
    missing_rows = [
        row for row in returned
        if any("坐标缺失" in risk for risk in row.risks)
    ]
    if missing_rows:
        fallback_note = (
            f"其中 {len(missing_rows)} 个库位坐标缺失，无法按距离排序；"
            "按库位编码降级排序，排名不代表距离优势"
        )
        for row in returned:
            row.risks.append(fallback_note)
            if row in missing_rows and "LOCATION_CODE_FALLBACK" not in row.matched_strategies:
                row.matched_strategies.append("LOCATION_CODE_FALLBACK")
    # P0-2：未标定/多层平面参考等护栏提示必须随每条建议可见，防止被下游忽略。
    for row in returned:
        row.risks.extend(guard_warnings)
    return returned
