"""算法收益函数（唯一真源）。

背景：原回测显示 6 种波次策略、库位权重、重排阈值在当前样例上都"无差异"，
根因不是算法错，而是没有定义收益函数——只比波次数/件数这些结构指标，
自然谁都一样。本模块定义可量化的业务收益，作为参数 A/B 的判定依据。

所有指标都是纯函数，输入来自真实快照或仿真结果，不写库、不联网。
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any, Mapping

from ..domain.models import OutboundOrder


def _dec(value: Any) -> Decimal:
    if value in (None, ""):
        return Decimal("0")
    return Decimal(str(value))


def wave_normalized_kpis(
    waves: list[dict[str, Any]],
    orders: list[OutboundOrder],
    max_orders_per_wave: int = 5,
    exempt_order_ids: set[int] | None = None,
) -> dict[str, Any]:
    """跨批可比较的归一化波次 KPI，不依赖 uncovered_weight 等动态权重。

    score 仅用于批内策略排序；跨批结论必须看本函数输出的比例/比率类指标。
    当前无实际完成时间标签，overdue_risk 为「紧急单未靠前」代理，不是真实超时单数。
    """
    exempt_ids = {int(value) for value in (exempt_order_ids or set()) if value is not None}
    evaluated = [order for order in orders if order.id not in exempt_ids]
    order_count = max(1, len(evaluated))
    wave_orders: list[set[int]] = []
    wave_points = 0
    rows_missing_id = 0
    for wave in waves or []:
        ids: set[int] = set()
        rows = wave.get("orders") or wave.get("data") or []
        for row in rows:
            if isinstance(row, Mapping):
                oid = row.get("id") or row.get("order_id")
                if oid is not None:
                    ids.add(int(oid))
                else:
                    rows_missing_id += 1
        wave_orders.append(ids)
        wave_points += int(wave.get("stop_count") or wave.get("pick_location_count") or len(rows) or 0)
    if rows_missing_id:
        return {"comparable": False, "reason": "数据完整度不足，归一化 KPI 不可用"}
    order_waves: dict[int, int] = {}
    for ids in wave_orders:
        for oid in ids:
            order_waves[oid] = order_waves.get(oid, 0) + 1
    split_penalty = sum(count - 1 for count in order_waves.values() if count > 1)
    covered_ids = set(order_waves)
    uncovered = sum(1 for order in evaluated if order.id not in covered_ids)
    plan_sorted = sorted([order for order in evaluated if order.plan_time], key=lambda order: order.plan_time)
    urgent_count = max(1, len(plan_sorted) // 3)
    urgent_ids = {order.id for order in plan_sorted[:urgent_count]}
    wave_rank = {oid: index for index, ids in enumerate(wave_orders) for oid in ids}
    overdue_risk = sum(1 for oid in urgent_ids if wave_rank.get(oid, 99) > 0)
    urgent_denom = max(1, len(urgent_ids))
    wave_cap = max(1, int(max_orders_per_wave or 5))
    capacity_denom = max(1, len(wave_orders) * wave_cap)
    return {
        "comparable": True,
        "evaluated_order_count": len(evaluated),
        "total_walk_grid": wave_points,
        "walk_per_order": round(wave_points / order_count, 4),
        "overdue_risk_order_count": overdue_risk,
        "overdue_risk_rate": round(overdue_risk / urgent_denom, 4),
        "split_order_count": split_penalty,
        "split_rate": round(split_penalty / order_count, 4),
        "capacity_utilization_rate": round(len(covered_ids) / capacity_denom, 4),
        "urgent_front_rate": round(1 - overdue_risk / urgent_denom, 4),
        "uncovered_order_count": uncovered,
        "uncovered_rate": round(uncovered / order_count, 4),
        "note": (
            "跨批可比较，不依赖 uncovered_weight；score 仅作批内排序。"
            "当前无实际完成时间标签，overdue_risk 为紧急单未靠前代理，非真实超时单数。"
        ),
    }


def wave_objective(
    waves: list[dict[str, Any]],
    orders: list[OutboundOrder],
    max_orders_per_wave: int = 5,
    exempt_order_ids: set[int] | None = None,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """波次收益函数。

    返回：
      total_walk_grid = 各波拣货点数（以库位数近似行走停留点）；
      split_penalty = 同一订单被拆到多波的次数（拆单越多复核成本越高）；
      deadline_risk = 计划时间紧迫的订单未排在靠前波次的数量；
      score = 归一化综合分（越低越好）。

    params["uncovered_weight_mode"] 决定漏单基价口径（纯函数不读配置，由调用方注入）：
      - total_urgent（默认，选①精确）：漏单基价 = max(5, 3×本批紧急单数 + 1)。
        紧急单数 = max(1, len([带 plan_time 的订单]) // 3)，deadline_risk 的理论上限
        即紧急单数，故本批内"漏 1 单"严格贵于"所有紧急单未靠前"，漏单永远最贵。
        下限 5 语义：小批次（带 plan_time 订单 <3、紧急单 ≤1）时 3×1+1=4<5，权重落在
        5——这是"漏单的基本惩罚"，与 deadline 无关，不是"没算"；max_wave 模式权重恒为
        16、下限 5 从不触发（那里的下限只防极端配置）。
        weights.plan_time_order_count / weights.urgent_source 记录 max_urgent 的来源
        （computed=len//3 实际算出 / floor=无紧急单、下限保护兜底到 1），供事后追溯。
        权重随批次规模动态变化，跨批次 score 不可直接比较（对照 weights.max_urgent_count）。
      - max_wave（选②回退）：漏单基价 = max(5, 3×单波最大订单数 + 1)，默认 16。
        deadline_risk 为全局累计，紧急单 ≥6（对应总单量 ≥18，17 单及以下不触发）
        时未靠前惩罚 18 反超漏单 16——已知业务边界，仅作兼容回退。
    业务已在《算法假设与业务确认清单》第 30 项选定 total_urgent；回退只需改
    config 的 objective.uncovered_weight_mode（调用方显式传 params，config 是单一开关）。

    exempt_order_ids 是数据约束导致的豁免集（典型：订单自身超容量需人工拆单），
    这类订单不参与漏单/紧急度评价；只统计"eligible 但未进任何波次"的真漏单。
    """
    wave_orders: list[set[int]] = []
    wave_points = 0
    merge_count = 0
    # 数据完整度：wave_payload 每条订单行必须携带 id/order_id。缺 id 时拆单/漏单
    # 统计会退化为空集、给出虚假的"零惩罚"高分。显式统计缺 id 行数，用于 fail-closed。
    rows_total = 0
    rows_missing_id = 0
    for wave in waves or []:
        ids: set[int] = set()
        rows = wave.get("orders") or wave.get("data") or []
        for row in rows:
            if isinstance(row, Mapping):
                rows_total += 1
                oid = row.get("id") or row.get("order_id")
                if oid is not None:
                    ids.add(int(oid))
                else:
                    rows_missing_id += 1
        wave_orders.append(ids)
        wave_points += int(wave.get("stop_count") or wave.get("pick_location_count") or len(rows) or 0)
        basis = wave.get("clustering_basis") or []
        if any(str(item) in {"SKU_JACCARD", "CATEGORY_MERGE"} for item in basis):
            merge_count += 1

    # fail-closed：只要存在缺 id 的订单行，收益函数就显式不可用（score=None），
    # 杜绝"静默算 0"把劣质算法误判为优质。调用方 compare_objectives 会跳过 None。
    exempt_ids = {int(value) for value in (exempt_order_ids or set()) if value is not None}
    evaluated_orders = [order for order in orders if order.id not in exempt_ids]
    id_complete = rows_missing_id == 0
    data_completeness = {
        "rows_total": rows_total,
        "rows_missing_id": rows_missing_id,
        "id_complete": id_complete,
    }
    deadline_weight = Decimal("3")
    uncovered_urgent_weight = Decimal("3")
    # 与下方 urgent_ids / deadline_risk 共用同一排序结果，避免两次排序口径漂移。
    plan_sorted_preview = sorted(
        [order for order in evaluated_orders if order.plan_time],
        key=lambda order: order.plan_time,
    )
    plan_time_order_count = len(plan_sorted_preview)
    # max_urgent_count 来源可追溯：>=3 时由 len//3 实际算出（computed）；
    # <3 时 len//3=0，靠 max(1,0) 下限保护兜底到 1（floor）。两者都得 1 但语义不同。
    raw_urgent = plan_time_order_count // 3
    urgent_source = "computed" if raw_urgent >= 1 else "floor"
    max_urgent_count = max(1, raw_urgent)
    # 权重模式由调用方注入（纯函数不读 config）；未知值统一回退到 total_urgent。
    mode = str((params or {}).get("uncovered_weight_mode") or "total_urgent").strip().lower()
    if mode not in {"total_urgent", "max_wave"}:
        mode = "total_urgent"
    wave_cap = max(1, int(max_orders_per_wave or 5))
    if mode == "max_wave":
        # 选②：按单波上限（静态），保留已知跨波边界作为兼容回退。
        exposed_count = wave_cap
    else:
        # 选①精确：按本批实际紧急单数（动态），最小必要权重，漏单永远最贵。
        exposed_count = max_urgent_count
    uncovered_weight = max(
        Decimal("5"),
        deadline_weight * Decimal(exposed_count) + Decimal("1"),
    )
    # P1-3：大单量漏单一票否决（如 100 紧急单 → 权重 100+，其他维度被淹没）。
    # 默认不静默改权重语义；业务可在 config 设 objective.uncovered_weight_cap 上限，
    # 或按业务签字接受。超阈值时显式输出 large_batch_veto_risk 供 UI/报告披露。
    raw_uncovered_weight = uncovered_weight
    cap_value = (params or {}).get("uncovered_weight_cap")
    cap_applied = False
    if cap_value is not None and float(cap_value) > 0:
        cap_dec = Decimal(str(cap_value))
        if uncovered_weight > cap_dec:
            uncovered_weight = cap_dec
            cap_applied = True
    veto_threshold = Decimal(str((params or {}).get("large_batch_veto_threshold", 50)))
    large_batch_veto_risk = uncovered_weight >= veto_threshold
    weights = {
        "deadline_risk": float(deadline_weight),
        "uncovered": float(uncovered_weight),
        "uncovered_urgent": float(uncovered_urgent_weight),
        "max_orders_per_wave": wave_cap,
        "max_urgent_count": max_urgent_count,
        "uncovered_weight_mode": mode,
        "plan_time_order_count": plan_time_order_count,
        "urgent_source": urgent_source,
        "weight_floor_applied": uncovered_weight == Decimal("5"),
        "uncovered_weight_raw": float(raw_uncovered_weight),
        "uncovered_weight_cap": float(cap_value) if cap_value is not None else None,
        "uncovered_weight_cap_applied": cap_applied,
        "large_batch_veto_risk": large_batch_veto_risk,
    }
    # 跨波反超临界点（仅用于披露，不参与决策）：紧急单数×deadline_weight > uncovered_weight。
    # 用正整数 ceil 公式 (a+b-1)//b（Decimal 的 // 向零截断，-(-16//3) 会错得 5）。
    _uw, _dw = int(uncovered_weight), int(deadline_weight)
    break_even_urgent = (_uw + _dw - 1) // _dw
    trigger_total = break_even_urgent * 3
    if not id_complete:
        return {
            "total_walk_grid": wave_points,
            "split_penalty": None,
            "deadline_risk": None,
            "merge_penalty": None,
            "uncovered": None,
            "uncovered_urgent": None,
            "score": None,
            "comparable": False,
            "reason": (
                f"数据完整度不足：{rows_missing_id}/{rows_total} 条波次订单行缺 id/order_id，"
                "拆单/漏单统计不可用，拒绝给出收益分（须修复 wave_payload 携带 order.id 后重算）"
            ),
            "data_completeness": data_completeness,
            "weights": weights,
            "exempt_count": len(exempt_ids),
            "evaluated_order_count": len(evaluated_orders),
            "normalized_kpis": wave_normalized_kpis(waves, orders, max_orders_per_wave, exempt_order_ids),
        }

    order_waves: dict[int, int] = {}
    for ids in wave_orders:
        for oid in ids:
            order_waves[oid] = order_waves.get(oid, 0) + 1
    split_penalty = sum(count - 1 for count in order_waves.values() if count > 1)
    # 未覆盖订单必须重罚：漏单意味着订单根本没进任何波次，比多一个波次严重得多。
    # 此前收益函数只看 wave_points / 拆单 / 紧急度 / 波次数，漏单反而在"波次少"上得奖励，
    # 会出现"覆盖 5 单反而优于覆盖 6 单"的荒谬结论。
    #
    # 分级惩罚（防止"用漏单消除未靠前惩罚"）：
    #   此前 uncovered×5 与 deadline_risk×3 独立累加，两个层级关系都不成立：
    #     a) 漏 1 紧急单(5) 虽大于 1 单未靠前(3)，但小于 2 单未靠前(6)；
    #     b) 漏 1 普通单(5) 小于 2 紧急单未靠前(6)，算法宁可漏单。
    #   现在漏单基线随单波容量缩放且严格大于（默认 3×5+1=16），漏紧急单额外 ×3 (=19)，
    #   保证"漏 1 单"贵于"一整波订单全部未靠前"，业务上不丢单优先于排队靠后。
    covered_ids = set(order_waves)
    uncovered_orders = [order for order in evaluated_orders if order.id not in covered_ids]
    uncovered = len(uncovered_orders)

    plan_sorted = plan_sorted_preview
    urgent_ids = {order.id for order in plan_sorted[:max_urgent_count]}
    uncovered_urgent = sum(1 for order in uncovered_orders if order.id in urgent_ids)

    wave_rank: dict[int, int] = {}
    for index, ids in enumerate(wave_orders):
        for oid in ids:
            wave_rank[oid] = index
    deadline_risk = sum(
        1 for order in plan_sorted[:max_urgent_count]
        if wave_rank.get(order.id, 99) > 0
    )
    order_count = max(1, len(evaluated_orders))
    # 合并质量为负向收益：未能按 SKU/品类聚合的波次越多，人工拆单与复核成本越高。
    merge_penalty = max(0, len(wave_orders) - merge_count)
    score = (
        Decimal(wave_points) / Decimal(order_count)
        + Decimal(split_penalty) * Decimal("2")
        + Decimal(deadline_risk) * deadline_weight
        + Decimal(merge_penalty) * Decimal("1")
        + Decimal(uncovered) * uncovered_weight
        + Decimal(uncovered_urgent) * uncovered_urgent_weight
    )
    return {
        "total_walk_grid": wave_points,
        "split_penalty": split_penalty,
        "deadline_risk": deadline_risk,
        "merge_penalty": merge_penalty,
        "uncovered": uncovered,
        "uncovered_urgent": uncovered_urgent,
        "exempt_count": len(exempt_ids),
        "evaluated_order_count": len(evaluated_orders),
        "score": float(score.quantize(Decimal("0.01"))),
        "comparable": True,
        "data_completeness": data_completeness,
        "weights": weights,
        # 透传注入 params，使 _normalized_kpi_score 的 normalized_kpi_weights 真正生效
        "params": {"normalized_kpi_weights": (params or {}).get("normalized_kpi_weights")},
        "normalized_kpis": wave_normalized_kpis(waves, orders, max_orders_per_wave, exempt_order_ids),
        "unit_note": (
            "total_walk_grid 用同波 SKU 数近似拣货停留点数（需现场标定格距换算米）；"
            f"score = 停留点/订单数 + 2×拆单 + 3×紧急单未靠前 + 1×未聚合波次 "
            f"+ {uncovered_weight:g}×漏单 + 3×漏紧急单；"
            + (
                (
                    f"漏单基价 = max(5, 3×本批紧急单数={max_urgent_count}+1)"
                    f"={uncovered_weight:g}，严格大于本批所有紧急单未靠前"
                    f"（3×{max_urgent_count}）；本批 plan_time 订单 {plan_time_order_count} 单，"
                    f"max_urgent 来源 {urgent_source}；当前批次不存在跨波反超（漏单永远最贵）；"
                    + (
                        "小批次权重落在下限 5（漏单基本惩罚、与 deadline 无关）；"
                        if uncovered_weight == Decimal("5") else ""
                    )
                    + "权重按批次动态，跨批 score 不可直比"
                    "（UI/报告须同时展示 weights.max_urgent_count / uncovered_weight_mode / "
                    "weight_floor_applied）"
                )
                if mode == "total_urgent"
                else (
                    f"漏单基价 = max(5, 3×单波最大订单数={wave_cap}+1)"
                    f"={uncovered_weight:g}，严格大于整波订单全部未靠前（3×{wave_cap}）；"
                    f"边界：紧急单 ≥ceil({uncovered_weight:g}/{deadline_weight:g})"
                    f"={break_even_urgent}（总单量 ≥{trigger_total}）可反超——已知业务边界"
                )
            )
            + (
                f"；P1-3 大单量漏单一票否决风险：漏单权重 {uncovered_weight:g} ≥ {veto_threshold:g}，"
                "其他维度被淹没，须业务确认接受或配置 objective.uncovered_weight_cap 上限/分段"
                if large_batch_veto_risk else ""
            )
            + (
                f"；已按上限 {uncovered_weight:g} 截断原始基价 {raw_uncovered_weight:g}"
                if cap_applied else ""
            )
            + "；自身超容量豁免单不参与评价；越低越好"
        ),
    }


def slotting_objective(
    recommendations: list[dict[str, Any]],
    demand_by_sku: Mapping[int, Decimal] | None = None,
) -> dict[str, Any]:
    """库位推荐收益：热点 SKU 是否被推荐到近拣货口/低位。"""
    if not recommendations:
        return {"hot_near_count": 0, "score": None, "note": "无推荐结果"}
    demand = demand_by_sku or {}
    hot = sorted(
        [row for row in recommendations if isinstance(row, Mapping)],
        key=lambda row: _dec(demand.get(int(row.get("sku_id") or 0), 0)),
        reverse=True,
    )[: max(1, len(recommendations) // 3)]
    near = 0
    for row in hot:
        code = str(row.get("location_code") or "")
        # 库位编码如 1-1-1-2：行/列越小越靠近拣货口；无法解析时不记分。
        parts = code.split("-")
        if len(parts) >= 3:
            try:
                if int(parts[1]) <= 2 and int(parts[2]) <= 3:
                    near += 1
            except ValueError:
                pass
    return {
        "hot_near_count": near,
        "hot_total": len(hot),
        "score": round(near / max(1, len(hot)), 3),
        "note": "score 越高表示热点物料越集中在近拣货口低位；需现场用真实拣货距离校准",
    }


def reslot_objective(changes: list[dict[str, Any]]) -> dict[str, Any]:
    """货位重排收益：计划搬迁次数越少越好，重品落低层比例越高越好。"""
    if not changes:
        return {"move_count": 0, "heavy_low_ratio": None, "score": None}
    move_count = len(changes)
    heavy_total = 0
    heavy_low = 0
    for row in changes:
        if not isinstance(row, Mapping):
            continue
        weight = _dec(row.get("weight_kg") or 0)
        if weight <= 0:
            continue
        heavy_total += 1
        layer = str(row.get("target_layer") or row.get("layer_no") or "")
        try:
            if int(layer) <= 2:
                heavy_low += 1
        except ValueError:
            pass
    ratio = heavy_low / heavy_total if heavy_total else None
    score = float(Decimal(move_count) + Decimal("2") * Decimal(heavy_total - heavy_low))
    return {
        "move_count": move_count,
        "heavy_low_ratio": round(ratio, 3) if ratio is not None else None,
        "score": score,
        "unit_note": "score = 搬迁次数 + 2×重品未落低层数，越低越好",
    }


def _normalized_kpi_score(obj: Mapping[str, Any]) -> float | None:
    """把归一化 KPI 合成为单一可比值（越低越好），供跨批对比使用。

    权重来自调用方注入的 ``params.normalized_kpi_weights``（经 wave_objective 透传），
    缺省用等权；所有分量都是比例/比率类，不受动态 uncovered_weight 影响。
    """
    kpi = obj.get("normalized_kpis")
    if not isinstance(kpi, Mapping) or not kpi.get("comparable"):
        return None
    default_weights = {
        "walk_per_order": 1.0,
        "overdue_risk_rate": 3.0,
        "split_rate": 2.0,
        "uncovered_rate": 5.0,
    }
    weights = dict(default_weights)
    injected = (obj.get("params") or {}).get("normalized_kpi_weights") if isinstance(obj.get("params"), Mapping) else None
    if isinstance(injected, Mapping):
        for key, value in injected.items():
            if key in weights:
                weights[key] = float(value)
    total = 0.0
    used = 0
    for key, weight in weights.items():
        value = kpi.get(key)
        if value is None:
            continue
        try:
            total += float(value) * weight
            used += 1
        except (TypeError, ValueError):
            continue
    return total if used else None


def compare_objectives(baseline: Mapping[str, Any], candidate: Mapping[str, Any], metric: str = "score") -> dict[str, Any]:
    """A/B 对比：给出绝对改善与改善率，并对无收益标签的情况明确标注。

    跨批硬约束（评审 P0-2）：动态 score 的漏单基价随批次规模变化，跨批不可直接比较。
    当双方都带 weights 且"漏单权重口径"不同（max_urgent_count / uncovered_weight_mode
    不一致）时，拒绝用 score 做跨批对比，改用归一化 KPI 加权和；若归一化 KPI 不可用则
    显式 comparable=False，杜绝"用动态分数冒充跨批结论"。
    """
    base_weights = baseline.get("weights")
    cand_weights = candidate.get("weights")
    cross_batch = False
    cross_batch_reason = ""
    if isinstance(base_weights, Mapping) and isinstance(cand_weights, Mapping):
        base_key = (
            base_weights.get("max_urgent_count"),
            str(base_weights.get("uncovered_weight_mode") or ""),
            bool(base_weights.get("weight_floor_applied")),
        )
        cand_key = (
            cand_weights.get("max_urgent_count"),
            str(cand_weights.get("uncovered_weight_mode") or ""),
            bool(cand_weights.get("weight_floor_applied")),
        )
        if base_key != cand_key:
            cross_batch = True
            cross_batch_reason = (
                f"两批漏单权重口径不同（{base_key} vs {cand_key}），动态 score 跨批不可比"
            )
    if cross_batch and metric == "score":
        base_norm = _normalized_kpi_score(baseline)
        cand_norm = _normalized_kpi_score(candidate)
        if base_norm is None or cand_norm is None:
            return {
                "comparable": False,
                "reason": cross_batch_reason + "；且归一化 KPI 不可用，拒绝跨批伪对比",
                "cross_batch": True,
                "metric": "normalized_kpi",
            }
        improvement = base_norm - cand_norm
        rate = improvement / base_norm if base_norm else None
        return {
            "comparable": True,
            "metric": "normalized_kpi",
            "cross_batch": True,
            "cross_batch_reason": cross_batch_reason,
            "baseline": round(base_norm, 4),
            "candidate": round(cand_norm, 4),
            "improvement": round(improvement, 4),
            "improvement_pct": round(rate * 100, 1) if rate is not None else None,
            "verdict": (
                "候选更优（归一化 KPI 越低越好）" if improvement > 0
                else ("持平" if improvement == 0 else "基线更优")
            ),
            "note": "跨批对比已强制切换到归一化 KPI 加权和，未使用动态 score",
        }
    base = baseline.get(metric)
    cand = candidate.get(metric)
    if base is None or cand is None:
        return {"comparable": False, "reason": "收益函数指标为空，不做伪对比"}
    try:
        base_value = float(base)
        cand_value = float(cand)
    except (TypeError, ValueError):
        return {"comparable": False, "reason": "收益函数指标不可数值化"}
    improvement = base_value - cand_value
    rate = improvement / base_value if base_value else None
    return {
        "comparable": True,
        "metric": metric,
        "baseline": base_value,
        "candidate": cand_value,
        "improvement": round(improvement, 3),
        "improvement_pct": round(rate * 100, 1) if rate is not None else None,
        "verdict": (
            "候选更优（score 越低越好）" if improvement > 0
            else ("持平" if improvement == 0 else "基线更优")
        ),
    }


# 第 50 轮：AUTO 元策略候选集（不依赖额外数据，按同批收益函数在线选择）
AUTO_META_CANDIDATES: tuple[str, ...] = ("AUTO", "SKU", "PRIORITY")


def _wave_payload(waves: list[Any], orders: list[OutboundOrder]) -> list[dict[str, Any]]:
    """把 WaveSuggestion 列表转成 wave_objective 所需的纯字典载荷。"""
    ids = {order.order_no: order.id for order in orders}
    return [
        {
            "orders": [{"id": ids.get(no), "order_no": no} for no in wave.order_numbers],
            "stop_count": int(wave.sku_count),
            "clustering_basis": list(wave.clustering_basis or []),
        }
        for wave in waves
    ]


def compare_wave_strategies(
    orders: list[OutboundOrder],
    location_coords: dict[str, tuple[float, float]] | None = None,
    capacity: dict[str, Any] | None = None,
    max_orders_per_wave: int | None = None,
    local_search_iterations: int = 0,
    candidates: tuple[str, ...] = AUTO_META_CANDIDATES,
    uncovered_weight_mode: str = "total_urgent",
) -> dict[str, Any]:
    """同批订单多策略对照 + AUTO 元策略选择（纯函数，不写库）。

    背景：合成压测显示固定 AUTO 在 60/150/300/500 单四批均非最优（SKU 赢三批、
    PRIORITY 赢 500 单批）。AUTO 不应宣称「最优」，而应作为元策略在候选集里
    按同批收益函数在线选优；权重未业务标定时结果标 weight_calibrated=false，
    只用于「稳健默认 + 透明对照」，不宣称业务成本最优。

    第 51 轮 §3.3：CATEGORY 保留在生产下拉供手选，但不纳入 AUTO 元策略候选
    （合成压测 150/300 单显著劣化 42.6/80.75，须现场真实历史回测后再评估是否纳入）；
    返回值显式携带 candidates_evaluated 与 excluded_candidates，杜绝隐性排除。
    """
    from ..algorithms.params import load_algorithm_params
    from ..algorithms.wave import self_over_capacity_order_ids, suggest_waves

    obj_cfg = load_algorithm_params().get("objective") or {}
    obj_params = {
        "uncovered_weight_mode": uncovered_weight_mode,
        "uncovered_weight_cap": obj_cfg.get("uncovered_weight_cap"),
        "large_batch_veto_threshold": obj_cfg.get("large_batch_veto_threshold", 50.0),
    }
    cap = dict(capacity or {})
    effective_max = int(max_orders_per_wave or cap.get("max_orders") or 5)
    exempt = self_over_capacity_order_ids(orders, cap)
    scored: dict[str, dict[str, Any]] = {}
    for name in candidates:
        waves = suggest_waves(
            orders,
            location_coords=location_coords,
            max_orders_per_wave=max_orders_per_wave,
            strategy=name,
            capacity=capacity,
            local_search_iterations=local_search_iterations,
        )
        obj = wave_objective(
            _wave_payload(waves, orders),
            orders,
            max_orders_per_wave=effective_max,
            exempt_order_ids=exempt,
            params=obj_params,
        )
        scored[name] = {
            "strategy": name,
            "score": obj.get("score"),
            "waves": len(waves),
            "suggestions": waves,
            "normalized_kpis": obj.get("normalized_kpis"),
            "weights": obj.get("weights"),
        }
    comparable = all(
        isinstance(scored[name]["score"], (int, float)) for name in candidates
    ) and bool(candidates)
    candidates_evaluated = list(candidates)
    if not comparable:
        return {
            "comparable": False,
            "reason": "候选策略收益函数不可计算（订单缺 id 或数据不完整），保持 AUTO 基线",
            "selected_strategy": "AUTO",
            "suggestions": scored.get("AUTO", {}).get("suggestions", []),
            "candidate_scores": {k: v["score"] for k, v in scored.items()},
            "candidates_evaluated": candidates_evaluated,
            "weight_calibrated": False,
        }
    # 同分优先 AUTO（稳定性），避免无意义抖动
    best = min(candidates, key=lambda name: (float(scored[name]["score"]), name != "AUTO"))
    auto_score = float(scored["AUTO"]["score"]) if "AUTO" in scored else None
    best_score = float(scored[best]["score"])
    best_alternative = min(
        (name for name in candidates if name != "AUTO"),
        key=lambda name: (float(scored[name]["score"]), name),
        default=None,
    )
    alt_score = float(scored[best_alternative]["score"]) if best_alternative else None
    return {
        "comparable": True,
        "selected_strategy": best,
        "suggestions": scored[best]["suggestions"],
        "auto_score": auto_score,
        "best_score": best_score,
        "best_alternative": best_alternative,
        "best_alternative_score": alt_score,
        "auto_is_best": best == "AUTO",
        "auto_vs_best_alternative_delta_pct": (
            round((auto_score - best_score) / best_score * 100, 1)
            if auto_score is not None and best_score else None
        ),
        "candidate_scores": {name: scored[name]["score"] for name in candidates},
        "candidate_wave_counts": {name: scored[name]["waves"] for name in candidates},
        "candidates_evaluated": candidates_evaluated,
        # 第 51 轮 §3.3：CATEGORY 保留在生产手选下拉，但不纳入 AUTO 元策略候选；
        # 显式披露原因，避免「为什么 CATEGORY 没被评估」成为隐性决策。
        "excluded_candidates": (
            [{"strategy": "CATEGORY",
              "reason": "合成压测 150/300 单显著劣化（42.6/80.75），保留手选但排除出元策略在线选优；"
                        "须现场真实历史回测后再评估是否纳入",
              # 第 52 轮 §3.4：排除依据是合成数据，置信度低，必须显式标注暂定与复核条件
              "exclusion_basis": "synthetic_stress_test",
              "confidence": "low",
              "exclusion_provisional": True,
              "recheck_condition": "现场 ≥8 周真实历史回测后必须复核；若真实数据显示 CATEGORY 在目标场景最优，须加回 auto_meta_candidates"}]
            if "CATEGORY" not in candidates_evaluated else []
        ),
        "selection_basis": "同批订单 wave_objective 最低分（score 越低越好；同分优先 AUTO）",
        # 第 56 轮 P1-2/P1-3：UI/报告必须同时展示三项权重口径，并禁止跨批直接比 score
        "weights": {
            "max_urgent_count": (scored.get("AUTO") or {}).get("weights", {}).get("max_urgent_count"),
            "uncovered_weight_mode": (scored.get("AUTO") or {}).get("weights", {}).get("uncovered_weight_mode"),
            "weight_floor_applied": (scored.get("AUTO") or {}).get("weights", {}).get("weight_floor_applied"),
            "uncovered": (scored.get("AUTO") or {}).get("weights", {}).get("uncovered"),
            "large_batch_veto_risk": (scored.get("AUTO") or {}).get("weights", {}).get("large_batch_veto_risk", False),
        },
        "cross_batch_score_comparison_forbidden": True,
        "weight_calibrated": False,
        "note": "AUTO 是稳健默认/元策略，不是业务成本最优；权重尚未业务标定"
                "（weight_calibration.calibrated=false），对照结果仅供人工确认参考",
    }
