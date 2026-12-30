from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from math import hypot
from typing import Any

from ..domain.models import (
    CheckResult,
    Device,
    FulfillmentOrder,
    InboundReceipt,
    InventoryItem,
    Location,
    MaintenanceRecord,
    StockMovement,
    StockWarning,
    TaskRecord,
)


def _dec(value: Any) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value))


def _dict_key(value: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    """Stable identity for a finding, independent of dict insertion order."""
    return tuple(sorted((str(key), str(item)) for key, item in value.items()))


def _is_outbound(movement: StockMovement) -> bool:
    return movement.movement_type == "SALES_OUT" or (
        movement.direction in {2, -1} and abs(movement.quantity) > 0
    )


def _date(value: datetime | None) -> Any:
    return value.date() if value else None


def _seasonal_factors(
    season_sample_days: list[Any],
    filled: dict[Any, Decimal],
    first_day: Any,
    season_period: int,
    normalize: bool = False,
) -> tuple[dict[int, Decimal] | None, list[int]]:
    """按相位基准计算季节因子（有记录零日保留 0，无记录槽按中性 1.0）。

    normalize=True 时把因子归一到均值 1，用于去季节趋势重构后的总量守恒；
    默认 False 保持 legacy 已验收口径不变。
    """
    if season_period <= 1 or not season_sample_days:
        return None, []
    season_total = sum((filled[day] for day in season_sample_days), Decimal("0"))
    season_avg = season_total / Decimal(len(season_sample_days))
    if season_avg <= 0:
        return None, []
    season_by_slot: dict[int, list[Decimal]] = defaultdict(list)
    for day in season_sample_days:
        # 以窗口首日为相位基准，支持 7 天以外的季节周期。
        season_by_slot[(day - first_day).days % season_period].append(filled[day])
    factors: dict[int, Decimal] = {}
    missing_slots: list[int] = []
    for slot in range(season_period):
        bucket = season_by_slot.get(slot, [])
        if bucket:
            bucket_avg = sum(bucket, Decimal("0")) / Decimal(len(bucket))
            factor = bucket_avg / season_avg
            # 有记录且明确为零的槽位必须保留 0，不能按中性 1.0 高估。
            factors[slot] = (
                Decimal("0") if factor == 0
                else max(Decimal("0.2"), min(factor, Decimal("3.0")))
            )
        else:
            factors[slot] = Decimal("1")
            missing_slots.append(slot)
    if normalize:
        mean_factor = sum(factors.values(), Decimal("0")) / Decimal(season_period)
        if mean_factor <= 0:
            return None, missing_slots
        factors = {slot: value / mean_factor for slot, value in factors.items()}
    return factors, missing_slots


def forecast_demand(
    movements: list[StockMovement],
    sku_code: str | None = None,
    days: int = 7,
    params: dict[str, Any] | None = None,
    as_of: datetime | None = None,
) -> list[dict[str, Any]]:
    cfg = params or {}
    early_floor = _dec(cfg.get("early_floor", cfg.get("trend_smoothing", 1.0)))
    trend_min = _dec(cfg.get("trend_min", -0.9))
    trend_max = _dec(cfg.get("trend_max", 2.0))
    low_pct = _dec(cfg.get("confidence_low_pct", 0.8))
    high_pct = _dec(cfg.get("confidence_high_pct", 20.0))
    season_period = max(1, int(cfg.get("seasonal_period_days", 7) or 7))
    min_season_samples = max(2, int(cfg.get("min_seasonal_samples", 14) or 14))
    seasonal_blend = _dec(cfg.get("seasonal_blend", 0.4))
    seasonal_blend = max(Decimal("0"), min(seasonal_blend, Decimal("1")))
    # P1-2：interval_mode 默认 auto——有足量历史样本（≥min_season_samples）时自动用
    # 训练期滚动留出残差 τ 经验分位数区间（非参数化统计置信区间）；样本不足时才降级固定包络并明确披露。
    # 显式 envelope/residual 可覆盖自动选择；short_window_weight>0 令短窗斜率参与趋势。
    interval_mode = str(cfg.get("interval_mode", "auto")).strip().lower()
    if interval_mode not in {"auto", "residual", "envelope"}:
        interval_mode = "auto"
    residual_tau_low = float(cfg.get("residual_tau_low", 0.1) or 0.1)
    residual_tau_high = float(cfg.get("residual_tau_high", 0.9) or 0.9)
    short_window_weight = float(cfg.get("short_window_weight", 0) or 0)
    short_window_days = max(1, int(cfg.get("short_window_days", 7) or 7))
    horizon = max(1, min(int(days if days is not None else 7), 90))
    cutoff = as_of.date() if as_of else None
    wanted = str(sku_code).strip() if sku_code is not None else ""
    # 编码/名称精确匹配优先，避免 SKU-1 把 SKU-10 的流水也算进来；
    # 只有精确匹配不到时才退化为包含匹配（允许按名称片段搜索）。
    exact_ids: set[int] = set()
    if wanted:
        exact_ids = {
            movement.sku_id
            for movement in movements
            if _is_outbound(movement)
            and movement.occurred_at
            and (cutoff is None or movement.occurred_at.date() <= cutoff)
            and (
                (movement.sku_code or "").strip() == wanted
                or (movement.sku_name or "").strip() == wanted
            )
        }
    # P2-10 / D-3：包含匹配须有明确边界——全词/前缀匹配（后缀默认关闭），
    # 且命中候选数 ≤ max_contains_matches（默认收紧为 2），否则输出 match_mode=ambiguous
    # 要求用户澄清，避免 SKU-1 误并 SKU-10/SKU-11 或 AB 误命中「物料-AB」。
    max_contains_matches = max(1, int(cfg.get("max_contains_matches", 2) or 2))
    # 第 42 轮 P2-C：家族前缀（用户搜的是编码前缀，如 AB-001~AB-010）属于正常检索，
    # 不按「歧义」打断；仅当全部命中均为编码前缀且 ≤ max_family_prefix_matches 时放行。
    max_family_prefix_matches = max(1, int(cfg.get("max_family_prefix_matches", 5) or 5))
    match_suffix = bool(cfg.get("name_match_suffix", False))
    # 第 42 轮 P2-D：匹配优先级明示（精确命中时直接屏蔽包含匹配，不会并入 SKU-10 等前缀 SKU）
    match_priority = "精确 > 编码全词/前缀 > 名称全词/词首 > (可选)后缀；中间子串不匹配"
    contains_ids: set[int] = set()
    prefix_hit_ids: set[int] = set()
    family_prefix_mode = False
    if wanted and not exact_ids:
        token = wanted.lower()
        for movement in movements:
            if not _is_outbound(movement) or not movement.occurred_at:
                continue
            if cutoff is not None and movement.occurred_at.date() > cutoff:
                continue
            code = (movement.sku_code or "").strip().lower()
            name = (movement.sku_name or "").strip().lower()
            prefix_hit = code.startswith(token) and (
                len(code) == len(token) or not code[len(token)].isalnum()
            )
            # N-5 / D-3：全词/前缀匹配；后缀匹配按 name_match_suffix 显式开启（默认 false），
            # 因目标客户物料命名规范默认「编码在前」，开启后缀会误命中「物料-AB」等命名。
            # 中英文物料名按分隔符切词（无分隔符的中文名整体视作一个 token）。
            name_tokens = [part for part in re.split(r"[\s,，;；/|]+", name) if part]
            word_hit = bool(token) and (
                token in name_tokens
                or any(
                    part.startswith(token) or (match_suffix and part.endswith(token))
                    for part in name_tokens
                )
            )
            if prefix_hit:
                prefix_hit_ids.add(movement.sku_id)
            if prefix_hit or word_hit:
                contains_ids.add(movement.sku_id)
        if len(contains_ids) > max_contains_matches:
            candidate_codes = sorted({
                movement.sku_code or movement.sku_name or str(movement.sku_id)
                for movement in movements
                if movement.sku_id in contains_ids
            })
            prefix_codes = sorted({
                movement.sku_code or movement.sku_name or str(movement.sku_id)
                for movement in movements
                if movement.sku_id in prefix_hit_ids
            })
            other_codes = sorted(set(candidate_codes) - set(prefix_codes))
            # 全为编码前缀且在家族上限内 → 允许返回多条家族预测，不打断用户
            if len(prefix_hit_ids) == len(contains_ids) and len(contains_ids) <= max_family_prefix_matches:
                family_prefix_mode = True
            else:
                return [{
                    "sku_code": wanted,
                    "match_mode": "ambiguous",
                    "matched_codes": candidate_codes[:20],
                    "candidates": candidate_codes[:20],
                    "prefix_hit_codes": prefix_codes[:20],
                    "other_hit_codes": other_codes[:20],
                    "name_match_suffix": match_suffix,
                    "match_priority": match_priority,
                    "max_contains_matches": max_contains_matches,
                    "max_family_prefix_matches": max_family_prefix_matches,
                    "degraded": True,
                    "forecast_qty": None,
                    "confidence": "low",
                    "decision_usable": False,
                    "unpredicted": True,
                    "method": (
                        f"包含匹配命中 {len(contains_ids)} 个物料（非纯家族前缀或超过上限 "
                        f"{max_contains_matches}/{max_family_prefix_matches}）："
                        f"{'、'.join(candidate_codes[:5])}；匹配优先级：{match_priority}；"
                        "未生成预测；如需精确匹配请补全编码后重试"
                    ),
                }]
    grouped: dict[int, dict[Any, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    codes: dict[int, str] = {}
    for movement in movements:
        if not _is_outbound(movement) or not movement.occurred_at:
            continue
        day = _date(movement.occurred_at)
        if cutoff is not None and day is not None and day > cutoff:
            continue
        if wanted:
            if exact_ids:
                if movement.sku_id not in exact_ids:
                    continue
            elif movement.sku_id not in contains_ids:
                continue
        code = movement.sku_code or movement.sku_name or str(movement.sku_id)
        # 同一物料编码/名称变化时只保留一条序列，不能被拆成两个预测结果。
        codes.setdefault(movement.sku_id, code)
        grouped[movement.sku_id][day] += abs(movement.quantity)

    results: list[dict[str, Any]] = []
    for sku_id, daily in grouped.items():
        code = codes[sku_id]
        dates = sorted(day for day in daily if day is not None)
        if not dates:
            continue
        first_day = dates[0]
        last_day = dates[-1]
        # 窗口必须覆盖到决策日 cutoff：最后出库之后的零出库日同样是历史，
        # 否则已停售/断货的 SKU 会被"窗口停在最后出库日"系统性高估日均需求。
        if cutoff is not None and cutoff > last_day:
            last_day = cutoff
        span_days = (last_day - first_day).days + 1
        filled: dict[Any, Decimal] = {}
        for offset in range(span_days):
            day = first_day + timedelta(days=offset)
            filled[day] = daily.get(day, Decimal("0"))
        full_dates = sorted(filled)
        values = [filled[day] for day in full_dates]
        historical = sum(values, Decimal("0"))
        average = historical / Decimal(len(values))
        trend = Decimal("0")
        method_core = "样本不足，按最近日均静态外推"
        seasonality_diagnostics: dict[str, Any] | None = None
        zero_seasonal_slots: list[int] = []

        active_days = [day for day in dates if daily[day] > 0]
        # 有记录日期（含显式零出库）才作为季节样本；补零但无记录的日期视为「无记录」。
        recorded_days = set(dates)
        season_sample_days = [day for day in full_dates if day in recorded_days]
        trend_mode = str(cfg.get("trend_mode", "legacy")).strip().lower()
        # A8（可选增强，默认 legacy 保持已验收口径）：去季节趋势。
        # 周期序列在前后半段切分不对齐完整周期时，相位构成不同会伪造趋势；
        # 去季节模式先按整周期对齐切分，在归一化季节因子上去趋势再乘回季节，总量守恒。
        factors: dict[int, Decimal] | None = None
        seasonal_missing_slots: list[int] = []
        deseasonalized = False
        if trend_mode == "deseasonalized" and len(season_sample_days) >= min_season_samples and season_period > 1:
            factors, seasonal_missing_slots = _seasonal_factors(
                season_sample_days, filled, first_day, season_period, normalize=True
            )
            if factors is not None and max(factors.values()) > 0:
                deseasonalized = True
            else:
                seasonality_diagnostics = {
                    "mode": trend_mode,
                    "fallback": True,
                    "reason": "季节因子全零或样本不足，已回退 legacy 趋势口径",
                }
                factors = None
        elif trend_mode == "deseasonalized":
            seasonality_diagnostics = {
                "mode": trend_mode,
                "fallback": True,
                "reason": f"有记录样本日 {len(season_sample_days)} < {min_season_samples} 或周期 {season_period}<=1，已回退 legacy 趋势口径",
            }

        trend_values = [v for v in values]
        aligned_split: int | None = None
        cycle_aligned = False
        if deseasonalized and factors is not None:
            # 因子归一到均值 1，原始日均 average 即去季节水平；
            # 因子为 0 的槽（有记录且恒为零出库）以 average 填补，避免 0/0 失真。
            level = average
            trend_values = [
                value / factor if factor > 0 else level
                for day, value in zip(full_dates, values)
                for factor in (factors[(day - first_day).days % season_period],)
            ]
            full_cycles = len(values) // season_period
            split = (full_cycles // 2) * season_period
            cycle_aligned = full_cycles >= 2 and split >= season_period and (len(values) - split) >= season_period
            aligned_split = split if cycle_aligned else max(1, min(len(values) // 2, len(values) - 1))
        else:
            aligned_split = max(1, min(len(values) // 2, len(values) - 1)) if len(values) >= 2 else None

        if len(values) >= 2 and aligned_split is not None:
            split = aligned_split
            early = sum(trend_values[:split], Decimal("0")) / Decimal(split)
            recent = sum(trend_values[split:], Decimal("0")) / Decimal(len(trend_values) - split)
            denominator = max(early, early_floor)
            trend = (recent - early) / denominator if denominator > 0 else Decimal("0")
            trend = max(trend_min, min(trend, trend_max))
            if deseasonalized:
                method_core = (
                    f"去季节趋势（{season_period}日周期、归一化季节因子、"
                    f"{'整周期对齐切分' if cycle_aligned else '周期不足降级为半窗切分'}）："
                    f"前后半段均值 + 平滑趋势（分母 max(early, early_floor={early_floor})，"
                    f"钳制 [{trend_min},{trend_max}]）"
                )
                if early <= early_floor:
                    method_core += f"；去季节基线过低，趋势已钳制到 {trend_max}"
            else:
                method_core = (
                    "按完整日期窗口补零 + 前后半段移动平均 + 平滑趋势"
                    f"（分母 max(early, early_floor={early_floor})，钳制 [{trend_min},{trend_max}]）"
                )
                if early <= early_floor:
                    method_core += f"；历史基线过低，趋势已钳制到 {trend_max}，可能低估新品爆发"

        # P0-1 短窗斜率：最近 N 天 vs 前一窗 N 天，与长窗趋势加权，提升对近期爆发的响应。
        if short_window_weight > 0 and len(values) >= short_window_days * 2 + 1:
            prev_window = trend_values[-2 * short_window_days:-short_window_days]
            recent_window = trend_values[-short_window_days:]
            prev_avg = sum(prev_window, Decimal("0")) / Decimal(len(prev_window))
            recent_avg = sum(recent_window, Decimal("0")) / Decimal(len(recent_window))
            short_den = max(prev_avg, early_floor)
            short_trend = (recent_avg - prev_avg) / short_den if short_den > 0 else Decimal("0")
            short_trend = max(trend_min, min(short_trend, trend_max))
            weight = Decimal(str(max(0.0, min(1.0, short_window_weight))))
            trend = trend * (Decimal("1") - weight) + short_trend * weight
            method_core += f"；短窗斜率({short_window_days}天)权重{weight:g}参与趋势"

        if deseasonalized and factors is not None:
            deseason_avg = sum(trend_values, Decimal("0")) / Decimal(len(trend_values))
            base_daily = deseason_avg * (Decimal("1") + trend)
            forecast = Decimal("0")
            future_day = last_day + timedelta(days=1)
            for _ in range(horizon):
                forecast += base_daily * factors[(future_day - first_day).days % season_period]
                future_day += timedelta(days=1)
            method_core += (
                f" + 归一化{season_period}日季节因子重构（历史{len(season_sample_days)}个有记录样本日，"
                f"预测总量守恒；{len(seasonal_missing_slots)}个无记录槽按中性系数处理）"
            )
            # legacy 趋势对照，供现场回测时直观看出「伪趋势」幅度。
            legacy_split = max(1, min(len(values) // 2, len(values) - 1))
            legacy_early = sum(values[:legacy_split], Decimal("0")) / Decimal(legacy_split)
            legacy_recent = sum(values[legacy_split:], Decimal("0")) / Decimal(len(values) - legacy_split)
            legacy_den = max(legacy_early, early_floor)
            legacy_trend = (legacy_recent - legacy_early) / legacy_den if legacy_den > 0 else Decimal("0")
            legacy_trend = max(trend_min, min(legacy_trend, trend_max))
            seasonality_diagnostics = {
                "mode": trend_mode,
                "fallback": False,
                "season_period": season_period,
                "cycle_aligned": cycle_aligned,
                "aligned_split": split,
                "deseasonalized_avg_daily_demand": str(deseason_avg.quantize(Decimal("0.01"))),
                "trend_deseasonalized_pct": str((trend * 100).quantize(Decimal("0.1"))),
                "trend_legacy_pct": str((legacy_trend * 100).quantize(Decimal("0.1"))),
                "factor_min": str(min(factors.values()).quantize(Decimal("0.01"))),
                "factor_max": str(max(factors.values()).quantize(Decimal("0.01"))),
                "sample_days": len(season_sample_days),
                "note": "去季节趋势按整周期对齐并在归一化季节因子上重构，总量守恒；须现场≥8周真实历史回测后再决定是否作为主口径。",
            }
        else:
            blended = average * (Decimal("1") + trend)
            forecast = blended * Decimal(horizon)
            if len(season_sample_days) >= min_season_samples and season_period > 1:
                raw_factors, seasonal_missing_slots = _seasonal_factors(
                    season_sample_days, filled, first_day, season_period, normalize=False
                )
                if raw_factors is not None:
                    zero_seasonal_slots = sorted(
                        slot for slot, factor in raw_factors.items() if factor == 0
                    )
                    seasonal_total = Decimal("0")
                    future_day = last_day + timedelta(days=1)
                    for _ in range(horizon):
                        seasonal_total += blended * raw_factors[(future_day - first_day).days % season_period]
                        future_day += timedelta(days=1)
                    forecast = forecast * (Decimal("1") - seasonal_blend) + seasonal_total * seasonal_blend
                    method_core += (
                        f" + {season_period}日季节基线（{len(season_sample_days)}个有记录样本日，"
                        f"其中{len(active_days)}个有出库，混合权重 {seasonal_blend}"
                    )
                    if seasonal_missing_slots:
                        method_core += f"，{len(seasonal_missing_slots)}个无记录槽按中性系数1.0处理"
                    method_core += "）"

        # P0-1 残差分位数区间：用训练期滚动留出残差（实际/前序均值）的 τ 分位数
        # 作为区间倍率，替代固定 [low_pct, high_pct] 包络；仅 interval_mode=residual 时启用。
        sample_sufficient = len(values) >= min_season_samples
        effective_interval_mode = (
            ("residual" if sample_sufficient else "envelope")
            if interval_mode == "auto" else interval_mode
        )
        interval_source = "经验包络"
        interval_degraded = effective_interval_mode == "envelope" and interval_mode != "envelope"
        if effective_interval_mode == "residual" and len(values) >= 8:
            ratios: list[float] = []
            for index in range(3, len(values)):
                history = values[:index]
                base = float(sum(history, Decimal("0")) / Decimal(len(history)))
                if base > 0:
                    ratios.append(float(values[index]) / base)
            if len(ratios) >= 5:
                ratios.sort()
                def _quantile(tau: float) -> float:
                    pos = max(0, min(len(ratios) - 1, int(round(tau * (len(ratios) - 1)))))
                    return ratios[pos]
                low_pct = _dec(str(max(0.0, _quantile(residual_tau_low))))
                high_pct = _dec(str(max(float(low_pct), _quantile(residual_tau_high))))
                interval_source = (
                    f"滚动留出残差经验分位数(τ={residual_tau_low:g}/{residual_tau_high:g})"
                )
        low = forecast * low_pct
        high = forecast * high_pct
        # 第 91 轮 D5：倍率回显必须反映最终生效的 low_pct/high_pct，
        # 残差分位数模式下不能继续回显配置里已被覆盖的经验包络倍率。
        method_core += (
            f"；区间倍率 [{low_pct},{high_pct}]"
            f"；区间来源={interval_source}"
            + (
                "（基于训练期残差分位数，仍需现场留出回测标定）"
                if interval_source != "经验包络"
                else "（下界保守、上界仅作极端波动参考），不是预测精度或置信区间"
            )
            + ("；样本不足，区间为启发式包络" if interval_degraded else "")
        )
        # P0-2（可选增强，默认关闭）：间歇需求分档诊断。仅当 cfg.intermittent_diagnostics
        # 开启时计算，输出分档/ADI/CV²/零出库占比，供工具层方法对比矩阵与路由选方法；
        # 不改变 forecast_qty 主口径，保持已验收基线不变。
        intermittent_info: dict[str, Any] | None = None
        if bool(cfg.get("intermittent_diagnostics", False)):
            try:
                from .intermittent import classify_demand

                intermittent_info = classify_demand([float(v) for v in values])
            except Exception:  # noqa: BLE001 - 诊断失败不影响主预测
                intermittent_info = None
        results.append(
            {
                "sku_id": sku_id,
                "sku_code": code,
                "sample_days": span_days,
                "active_sample_days": len(active_days),
                "intermittent_diagnostics": intermittent_info,
                "seasonality_diagnostics": seasonality_diagnostics,
                "seasonal_missing_slots": seasonal_missing_slots,
                "zero_seasonal_slots": zero_seasonal_slots,
                "zero_seasonal_semantics": (
                    "零日因子=相位性无需求（季节性低谷），不代表当前库存充足；"
                    "下游补货仍须按 min_stock / ROP+EOQ 安全库存保底"
                ),
                "historical_out_qty": str(historical),
                "avg_daily_demand": str(average.quantize(Decimal("0.01"))),
                "trend_pct": str((trend * 100).quantize(Decimal("0.1"))),
                "horizon_days": horizon,
                # P0-7：时间窗口回显，供用户核对日切口径（避免"今天"被算到"昨天"）。
                "window_start": first_day.isoformat() if first_day else None,
                "window_end": last_day.isoformat() if last_day else None,
                "as_of": str(cutoff) if cutoff else None,
                "interval_mode": interval_mode,
                "effective_interval_mode": effective_interval_mode,
                "interval_source": interval_source,
                "interval_degraded": interval_degraded,
                "sample_count": len(values),
                "match_mode": (
                    "exact" if exact_ids
                    else ("family_prefix" if family_prefix_mode else ("contains" if wanted else "all"))
                ),
                "match_priority": match_priority if wanted else None,
                "matched_codes": sorted(codes.values()) if wanted and not exact_ids else None,
                "forecast_qty": str(forecast.quantize(Decimal("0.01"))),
                "confidence_low": str(low.quantize(Decimal("0.01"))),
                "confidence_high": str(high.quantize(Decimal("0.01"))),
                # 决策可用性由质量评估（evaluate_forecast_quality/apply_degradation）定稿；
                # 算法层单独调用时不宣称可用，避免文本降级约束无法被机器消费。
                "confidence": "unknown",
                "decision_usable": None,
                "unpredicted": False,
                "method": method_core,
                "method_display": (
                    "依据历史出库量、近期趋势和周季节波动估算；"
                    + (
                        f"区间={interval_source}（基于训练期残差分位数，仍需现场留出回测标定）"
                        if interval_source != "经验包络"
                        else "区间为经验包络（下界保守、上界仅作极端波动参考），不是预测精度或置信区间"
                    )
                    + ("；样本不足，区间为启发式包络" if interval_degraded else "")
                    + (
                        f"；家族前缀命中 {len(codes)} 个同前缀物料，如需精确匹配请补全编码"
                        if family_prefix_mode else ""
                    )
                    + "；仅供人工复核。"
                ),
            }
        )
    results.sort(key=lambda item: Decimal(item["forecast_qty"]), reverse=True)
    return results


def _in_transit_summary(
    receipts: list[InboundReceipt] | None,
    params: dict[str, Any] | None,
    as_of: datetime | None = None,
) -> dict[int, dict[str, Any]]:
    """汇总在途入库，返回 {sku_id: {qty, arrival_days, buckets, docs, estimated_count}}。

    显式契约：`arrival_days` 恒为非 None 整数天数，允许负数（负数=已逾期未到）。
    `buckets` 按到货日分组，每项含 qty / arrival_days / estimated_count / docs。
    当单据无预约到货日（expect_time is None）时回填 `default_arrival_days`（默认 3，最小 0），
    并置 `estimated_count += 1`，doc 中标注「按默认到货天数估算」。
    `arrival_days` 仅为最早到货日展示字段，下游必须用 `_counted_transit_in_window`
    按 buckets 分桶扣减，不能把整批在途都当成最早到货日可用。
    **逾期口径**：预约到货日早于决策日的在途单，arrival_days 保留负天数（如 -1），
    记入 `overdue_qty` / `overdue_docs`；下游 `_counted_transit_in_window` 仅计入
    `0 <= arrival_days <= cutoff`，逾期在途一律不计入可用库存（逾期未到随时可能到货，
    也可能会继续延迟，不能当成"今天可用"），并在结果 note 中单独预警。
    若未来允许「不估算」路径（如 default=0 表示未知），必须同步改下游保守分支。
    """
    cfg = params or {}
    raw_statuses = cfg.get("in_transit_statuses", [1, 2])
    transit_statuses = {int(value) for value in raw_statuses if str(value).strip() != ""}
    default_days = max(0, int(cfg.get("default_arrival_days", 3) or 3))
    today = (as_of or datetime.now()).date()
    result: dict[int, dict[str, Any]] = {}
    for receipt in receipts or []:
        if receipt.order_status is None or receipt.order_status not in transit_statuses:
            continue
        qty = max(Decimal("0"), receipt.expect_qty - receipt.recv_qty)
        if qty <= 0:
            continue
        estimated = receipt.expect_time is None
        # 逾期不清零：保留真实天数差，负数表示"已逾期 N 天未到"。
        arrival_days = (
            (receipt.expect_time.date() - today).days
            if receipt.expect_time
            else default_days
        )
        row = result.setdefault(
            receipt.sku_id,
            {
                "qty": Decimal("0"),
                "arrival_days": arrival_days,
                "overdue_qty": Decimal("0"),
                "overdue_docs": [],
                "buckets": {},
                "docs": [],
                "estimated_count": 0,
            },
        )
        bucket = row["buckets"].setdefault(
            arrival_days,
            {"qty": Decimal("0"), "estimated_count": 0, "docs": []},
        )
        row["qty"] += qty
        # 兼容字段：保留最早到货日供展示（含负数逾期），下游按 buckets 分桶扣减。
        row["arrival_days"] = min(row["arrival_days"], arrival_days)
        bucket["qty"] += qty
        if estimated:
            row["estimated_count"] += 1
            bucket["estimated_count"] += 1
        day_text = f"逾期{-arrival_days}天未到" if arrival_days < 0 else f"{arrival_days}天"
        doc = (
            f"{receipt.order_no}：{qty.quantize(Decimal('0.01'))}件/{day_text}"
            + ("（按默认到货天数估算）" if estimated else "")
        )
        row["docs"].append(doc)
        bucket["docs"].append(doc)
        if arrival_days < 0:
            row["overdue_qty"] += qty
            row["overdue_docs"].append(doc)
    for row in result.values():
        row["buckets"] = [
            {
                "qty": bucket["qty"],
                "arrival_days": days,
                "estimated_count": bucket["estimated_count"],
                "docs": bucket["docs"],
            }
            for days, bucket in sorted(row["buckets"].items())
        ]
    return result


def _counted_transit_in_window(
    info: dict[str, Any] | None,
    cutoff_days: Decimal,
) -> tuple[Decimal, list[dict[str, Any]]]:
    """按到货日分桶扣减在途；只计入 0 <= 到货天数 <= cutoff_days 的数量。

    逾期在途（arrival_days < 0）一律不计入可用库存：它已过预约到货日仍未到，
    不代表今天可用，且继续延迟的风险最高；改由调用方读取 info["overdue_qty"]
    单独预警，不能静默清零为"今天到货"。
    """
    if not info:
        return Decimal("0"), []
    counted = Decimal("0")
    applied: list[dict[str, Any]] = []
    for bucket in info.get("buckets") or []:
        days = int(bucket["arrival_days"])
        # 下界 0 是关键：负数=逾期未到，不能进可用库存；cutoff 可能为 0 或非负。
        if 0 <= days <= cutoff_days:
            counted += bucket["qty"]
            applied.append(bucket)
    return counted, applied


def _in_transit_by_warehouse(
    receipts: list[InboundReceipt] | None,
    params: dict[str, Any] | None,
    as_of: datetime | None = None,
) -> dict[tuple[int, str], dict[str, Any]]:
    cfg = params or {}
    raw_statuses = cfg.get("in_transit_statuses", [1, 2])
    transit_statuses = {int(value) for value in raw_statuses if str(value).strip() != ""}
    default_days = max(0, int(cfg.get("default_arrival_days", 3) or 3))
    today = (as_of or datetime.now()).date()
    result: dict[tuple[int, str], dict[str, Any]] = {}
    for receipt in receipts or []:
        if receipt.order_status is None or receipt.order_status not in transit_statuses:
            continue
        qty = max(Decimal("0"), receipt.expect_qty - receipt.recv_qty)
        if qty <= 0:
            continue
        arrival_days = (
            max(0, (receipt.expect_time.date() - today).days)
            if receipt.expect_time
            else default_days
        )
        key = (receipt.sku_id, receipt.warehouse_code or "UNKNOWN")
        row = result.setdefault(
            key,
            {"qty": Decimal("0"), "arrival_days": arrival_days, "docs": [], "buckets": {}},
        )
        row["qty"] += qty
        row["arrival_days"] = min(row["arrival_days"], arrival_days)
        row["docs"].append(f"{receipt.order_no}：{qty.quantize(Decimal('0.01'))}件/{arrival_days}天")
        bucket = row["buckets"].setdefault(arrival_days, {"qty": Decimal("0")})
        bucket["qty"] += qty
    for row in result.values():
        row["buckets"] = [
            {"qty": bucket["qty"], "arrival_days": days}
            for days, bucket in sorted(row["buckets"].items())
        ]
    return result


def _warehouse_shortage_details(
    sku_id: int,
    inventory: list[InventoryItem],
    warnings: list[StockWarning],
) -> list[tuple[str, Decimal]]:
    """跨仓单仓缺口：返回 [(描述, 缺口量)]，只统计有该仓预警阈值的仓。

    全局按 SKU 聚合会掩盖「总量够、但某仓低于安全库存」的情况（客户验收会质疑）。
    """
    stock_by_wh: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    warehouses: set[str] = set()
    for item in inventory:
        if item.sku_id != sku_id:
            continue
        wh = item.warehouse_code or "UNKNOWN"
        warehouses.add(wh)
        stock_by_wh[wh] += item.available_qty
    if len(warehouses) < 2:
        return []
    min_by_wh: dict[str, Decimal] = {}
    for warning in warnings:
        if warning.sku_id == sku_id and warning.warehouse_code:
            current = min_by_wh.get(warning.warehouse_code)
            if current is None or warning.min_stock > current:
                min_by_wh[warning.warehouse_code] = warning.min_stock
    details: list[tuple[str, Decimal]] = []
    for wh in sorted(warehouses):
        threshold = min_by_wh.get(wh)
        if threshold is not None and threshold > 0 and stock_by_wh[wh] < threshold:
            gap = threshold - stock_by_wh[wh]
            details.append((
                f"{wh} 仓可用 {stock_by_wh[wh].quantize(Decimal('0.01'))}"
                f" 低于该仓安全库存 {threshold.quantize(Decimal('0.01'))}，缺口 {gap.quantize(Decimal('0.01'))}",
                gap,
            ))
    return details


def _warehouse_shortages(
    sku_id: int,
    inventory: list[InventoryItem],
    warnings: list[StockWarning],
) -> list[str]:
    """跨仓单仓缺口描述列表（供披露与 warnings 用）。"""
    return [text for text, _gap in _warehouse_shortage_details(sku_id, inventory, warnings)]


def predict_stockout(
    forecasts: list[dict[str, Any]],
    inventory: list[InventoryItem],
    warnings: list[StockWarning],
    horizon_days: int = 14,
    receipts: list[InboundReceipt] | None = None,
    params: dict[str, Any] | None = None,
    as_of: datetime | None = None,
) -> list[dict[str, Any]]:
    horizon_days = max(1, int(horizon_days if horizon_days is not None else 14))
    cfg = params or {}
    risk_high_days = Decimal(str(cfg.get("risk_high_days", 7)))
    risk_medium_days = Decimal(str(cfg.get("risk_medium_days", 14)))
    warning_by_sku: dict[int, list[StockWarning]] = defaultdict(list)
    for warning in warnings:
        warning_by_sku[warning.sku_id].append(warning)
    stock_by_sku: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))
    for item in inventory:
        stock_by_sku[item.sku_id] += item.available_qty
    transit = _in_transit_summary(receipts, params, as_of=as_of)
    results: list[dict[str, Any]] = []
    for forecast in forecasts:
        sku_id = int(forecast["sku_id"])
        daily = _dec(forecast["avg_daily_demand"])
        available = stock_by_sku.get(sku_id, Decimal("0"))
        on_hand_days = available / daily if daily > 0 else Decimal(horizon_days * 2)
        info = transit.get(sku_id)
        in_transit_qty = info["qty"] if info else Decimal("0")
        arrival_days = info["arrival_days"] if info else None
        arrival_text = (
            "未知" if arrival_days is None
            else (f"已逾期{-arrival_days}天未到" if arrival_days < 0 else f"{arrival_days}天")
        )
        overdue_qty = (info or {}).get("overdue_qty") or Decimal("0")
        overdue_text = (
            f"其中 {overdue_qty.quantize(Decimal('0.01'))} 件已逾期未到，不计入可用库存、单独预警；"
            if overdue_qty > 0 else ""
        )
        estimated_count = int((info or {}).get("estimated_count") or 0)
        default_days_text = max(0, int(cfg.get("default_arrival_days", 3) or 3))
        # 保守分支：arrival_days 为 None 表示到货时间未知，不计入可用库存。
        # 正常路径下 _in_transit_summary 契约保证非 None（estimated 时回填 default_days）。
        # 多笔在途按到货日分桶，只计入 0 <= 到货天数 <= 可售天数 的部分；逾期负数桶由
        # _counted_transit_in_window 排除，不再用最早到货日代表整批。
        arrival_known = arrival_days is not None
        counted_transit, applied_buckets = _counted_transit_in_window(info, on_hand_days)
        # 窗口内估算单数只从实际被计入的桶统计；全局 estimated_count 仅进 warnings，
        # 避免把"窗口外的估算单"误说成"窗口内到货那笔是估算的"。
        applied_estimated = sum(int(bucket.get("estimated_count") or 0) for bucket in applied_buckets)
        estimate_note = (
            f"（窗口内到货中含 {applied_estimated} 单无预约到货日，按默认 {default_days_text} 天估算）"
            if applied_estimated else ""
        )
        if daily > 0 and info and arrival_known and counted_transit > 0:
            days_left = (available + counted_transit) / daily
            effective_available = available + counted_transit
            bucket_text = "、".join(
                f"{bucket['qty'].quantize(Decimal('0.01'))}件/{bucket['arrival_days']}天"
                for bucket in applied_buckets
            )
            transit_note = (
                f"在途 {in_transit_qty.quantize(Decimal('0.01'))} 件中，"
                f"仅 {counted_transit.quantize(Decimal('0.01'))} 件在可售期内到货（{bucket_text}），"
                f"已计入可用库存；{overdue_text}{estimate_note}"
            )
        else:
            days_left = on_hand_days
            effective_available = available
            if info:
                reason = (
                    "到货时间未知，保守不计入可用库存"
                    if not arrival_known
                    else f"可售期内无到货（最早到货 {arrival_text}），短期风险未解除"
                )
                transit_note = (
                    f"在途 {in_transit_qty.quantize(Decimal('0.01'))} 件，最早到货：{arrival_text}，"
                    f"{reason}；{overdue_text}{estimate_note}"
                )
            else:
                transit_note = "无在途入库单据"

        threshold = warning_by_sku.get(sku_id) or []
        min_stock = min((row.min_stock for row in threshold), default=Decimal("0"))
        shortages = _warehouse_shortages(sku_id, inventory, warnings)
        if shortages:
            risk = "高"
        else:
            risk = (
                "高" if days_left < risk_high_days or effective_available < min_stock
                else ("中" if days_left < risk_medium_days else "低")
            )
        shortage_note = (
            "；单仓缺口：" + "；".join(shortages) + "（全局聚合可能掩盖单仓不足）"
            if shortages else ""
        )
        result_row = {
            "sku_code": forecast["sku_code"],
            "available_qty": str(available.quantize(Decimal("0.01"))),
            "in_transit_qty": str(in_transit_qty.quantize(Decimal("0.01"))),
            "effective_available_qty": str(effective_available.quantize(Decimal("0.01"))),
            "in_transit_arrival_days": arrival_days,
            "in_transit_buckets": [
                {
                    "arrival_days": bucket["arrival_days"],
                    "qty": str(bucket["qty"].quantize(Decimal("0.01"))),
                    "estimated_count": bucket["estimated_count"],
                }
                for bucket in ((info or {}).get("buckets") or [])
            ],
            "risk_thresholds_days": {
                "high": str(risk_high_days),
                "medium": str(risk_medium_days),
            },
            "avg_daily_demand": str(daily),
            "days_to_stockout": str(days_left.quantize(Decimal("0.1"))),
            "horizon_days": horizon_days,
            "risk_level": risk,
            "threshold_min_stock": str(min_stock),
            "in_transit_overdue_qty": str(overdue_qty.quantize(Decimal("0.01"))),
            "in_transit_note": transit_note,
            "warehouse_shortages": shortages,
            "reason": (
                f"现货可支撑 {on_hand_days.quantize(Decimal('0.1'))} 天；"
                f"{transit_note}；综合可支撑 {days_left.quantize(Decimal('0.1'))} 天；预警阈值 {min_stock}"
                f"{shortage_note}"
            ),
        }
        if overdue_qty > 0:
            result_row.setdefault("warnings", []).append(
                f"SKU {forecast['sku_code']} 有 {overdue_qty.quantize(Decimal('0.01'))} 件在途已逾期未到，"
                f"未计入可用库存，存在继续延迟风险，须催货核实到货日"
            )
        if estimated_count > 0:
            result_row.setdefault("warnings", []).append(
                f"SKU {forecast['sku_code']} 有 {estimated_count} 单在途无预约到货日，"
                f"按默认到货天数估算，实际到货时间以采购确认为准"
            )
        if (forecast or {}).get("zero_seasonal_slots"):
            result_row["seasonal_zero_phase"] = True
            result_row.setdefault("warnings", []).append(
                f"SKU {forecast['sku_code']} 季节因子含零日相位（历史该相位通常无需求）；"
                "零预测不等于当前库存充足，补货仍须按 min_stock / ROP+EOQ 安全库存保底"
            )
        if shortages:
            result_row.setdefault("warnings", []).extend(
                f"SKU {forecast['sku_code']} {item}" for item in shortages
            )
        results.append(result_row)
    results.sort(key=lambda item: Decimal(item["days_to_stockout"]))
    return results


def suggest_replenishment(
    forecasts: list[dict[str, Any]],
    inventory: list[InventoryItem],
    warnings: list[StockWarning],
    lead_time_days: int = 3,
    horizon_days: int = 14,
    receipts: list[InboundReceipt] | None = None,
    params: dict[str, Any] | None = None,
    as_of: datetime | None = None,
) -> list[dict[str, Any]]:
    horizon_days = max(1, int(horizon_days if horizon_days is not None else 14))
    lead_time_days = max(0, int(lead_time_days if lead_time_days is not None else 0))
    stock_by_sku: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))
    for item in inventory:
        stock_by_sku[item.sku_id] += item.available_qty
    warning_by_sku: dict[int, StockWarning] = {}
    warning_by_sku_warehouse: dict[tuple[int, str], StockWarning] = {}
    for warning in warnings:
        warning_by_sku.setdefault(warning.sku_id, warning)
        if warning.warehouse_code:
            warning_by_sku_warehouse.setdefault(
                (warning.sku_id, warning.warehouse_code), warning
            )
    warehouses_by_sku: dict[int, set[str]] = defaultdict(set)
    for item in inventory:
        if item.warehouse_code:
            warehouses_by_sku[item.sku_id].add(item.warehouse_code)
    transit = _in_transit_summary(receipts, params, as_of=as_of)
    cover_days = Decimal(horizon_days + max(0, lead_time_days))
    results: list[dict[str, Any]] = []
    for forecast in forecasts:
        sku_id = int(forecast["sku_id"])
        daily = _dec(forecast["avg_daily_demand"])
        available = stock_by_sku.get(sku_id, Decimal("0"))
        info = transit.get(sku_id)
        in_transit_qty = info["qty"] if info else Decimal("0")
        arrival_days = info["arrival_days"] if info else None
        arrival_text = (
            "未知" if arrival_days is None
            else (f"已逾期{-arrival_days}天未到" if arrival_days < 0 else f"{arrival_days}天")
        )
        overdue_qty = (info or {}).get("overdue_qty") or Decimal("0")
        overdue_text = (
            f"其中 {overdue_qty.quantize(Decimal('0.01'))} 件已逾期未到，未计入可用库存、单独预警；"
            if overdue_qty > 0 else ""
        )
        # 与 predict_stockout 口径统一：arrival_days is None 表示到货时间未知，保守不计入在途。
        # 正常路径下 _in_transit_summary 契约保证非 None（estimated 时回填 default_days），
        # 此处防御上游「不估算」路径，避免 `None or cover_days` 把未知到货当成立即到货（宁少补货的反向风险）。
        arrival_known = arrival_days is not None
        counted_transit, applied_buckets = _counted_transit_in_window(info, cover_days)
        if not arrival_known:
            counted_transit = Decimal("0")
            applied_buckets = []
        applied_estimated = sum(int(bucket.get("estimated_count") or 0) for bucket in applied_buckets)
        default_days_text = max(0, int((params or {}).get("default_arrival_days", 3) or 3))
        estimate_note = (
            f"（窗口内到货中含 {applied_estimated} 单无预约到货日，按默认 {default_days_text} 天估算）"
            if applied_estimated else ""
        )
        effective_available = available + counted_transit
        mapped_warehouses = warehouses_by_sku.get(sku_id) or set()
        single_warehouse = next(iter(mapped_warehouses)) if len(mapped_warehouses) == 1 else None
        warning = (
            warning_by_sku_warehouse.get((sku_id, single_warehouse))
            if single_warehouse
            else None
        ) or warning_by_sku.get(sku_id)
        warning_scope = single_warehouse or (
            warning.warehouse_code if warning and warning.warehouse_code else "全部仓"
        )
        min_stock = warning.min_stock if warning else Decimal("0")
        # 补货目标量 = max(安全库存阈值, 日均×(预测周期+提前期))：min_stock 必须真正进入补货量，
        # 不能只用于 trigger 文案（否则日均=0/极低且库存低于 min_stock 时永不补货）。
        target = max(min_stock, daily * cover_days)
        suggested = max(Decimal("0"), target - effective_available)
        # P0-3（可选增强，默认关闭）：统计学安全库存 SS = z × σ_d × √LT，
        # 再订货点 ROP = d̄×LT + SS；补货量 = max(0, ROP + EOQ - 可用 - 在途窗口内)。
        # 只在 cfg.safety_stock.enabled=true 时叠加，不覆盖既有 max(min_stock, daily×LT) 基线。
        safety_stock_info: dict[str, Any] | None = None
        ss_cfg = (params or {}).get("safety_stock") if isinstance(params, dict) else None
        if isinstance(ss_cfg, dict) and bool(ss_cfg.get("enabled", False)) and daily > 0:
            try:
                import math

                service_level = float(ss_cfg.get("service_level", 0.95) or 0.95)
                service_level = min(max(service_level, 0.5), 0.999)
                # 正态分位数 z：用 statistics.NormalDist（标准库，无额外依赖）
                from statistics import NormalDist

                # P1-7：z 值显式配置优先，默认由 service_level 推导（95%→1.645）。
                explicit_z = ss_cfg.get("z")
                try:
                    z = float(explicit_z) if explicit_z not in (None, "") else NormalDist().inv_cdf(service_level)
                except (TypeError, ValueError):
                    z = NormalDist().inv_cdf(service_level)
                z = min(max(z, 0.0), 6.0)
                z_source = "显式配置 z" if explicit_z not in (None, "") else f"service_level={service_level:g} 正态分位数"
                lt_days = max(1, int(lead_time_days or 1))
                sigma_map = ss_cfg.get("demand_stddev_by_sku")
                raw_sigma: Any = None
                if isinstance(sigma_map, dict):
                    code_key = str(forecast.get("sku_code") or "")
                    if code_key in sigma_map:
                        raw_sigma = sigma_map[code_key]
                    elif str(sku_id) in sigma_map:
                        raw_sigma = sigma_map[str(sku_id)]
                sigma_from_sku = raw_sigma is not None
                if raw_sigma is None:
                    raw_sigma = ss_cfg.get("demand_stddev", 0)
                sigma_d = _dec(raw_sigma)
                lt_p90 = float(ss_cfg.get("lead_time_p90_days", 0) or 0)
                explicit_sigma_lt = ss_cfg.get("lead_time_stddev_days")
                if sigma_d <= 0:
                    # 无历史 σ_d 时按日均的波动系数推算并明确披露来源，不伪称真实方差。
                    cv = float(ss_cfg.get("fallback_cv", 0.5) or 0.5)
                    sigma_d = daily * _dec(str(cv))
                    sigma_source = f"行业默认波动系数 CV={cv:g}×日均（无历史方差，须现场标定）"
                elif sigma_from_sku:
                    sigma_source = "历史出库日需求标准差（按 SKU 分别注入）"
                else:
                    sigma_source = "历史出库日需求标准差（工具层注入）"
                # 基础项：需求波动 SS = z × σ_d × √LT
                base_ss = _dec(str(z)) * sigma_d * _dec(str(math.sqrt(lt_days)))
                # P1-7 提前期波动项：z × d̄ × σ_LT。
                # σ_LT 来源优先级：显式历史标准差（plan_time→actual_time 分布）>
                # P90−均值近似 > 缺省 0（必须披露低估风险）。
                lt_var_term = Decimal("0")
                sigma_lt = Decimal("0")
                sigma_lt_source = "无数据，按 0 处理（可能系统性低估安全库存）"
                if explicit_sigma_lt not in (None, "") and _dec(explicit_sigma_lt) > 0:
                    sigma_lt = _dec(explicit_sigma_lt)
                    sigma_lt_source = "历史入库单 plan_time→actual_time 提前期标准差（现场注入）"
                elif lt_p90 > lt_days:
                    # N-4：正态下 P90−均值≈1.2816σ，直接当 σ 会高估约 28%；
                    # 长尾交期分布仍须现场按历史到货分布标定 σ_LT。
                    sigma_lt = _dec(str((lt_p90 - lt_days) / 1.2816))
                    sigma_lt_source = (
                        f"P90({lt_p90:g})−均值({lt_days}) 按正态 1.2816 折算"
                        "（须现场按历史到货分布标定）"
                    )
                if sigma_lt > 0:
                    lt_var_term = _dec(str(z)) * daily * sigma_lt
                total_ss = base_ss + lt_var_term
                reorder_point = daily * Decimal(lt_days) + total_ss
                # EOQ：sqrt(2×年需求×订货成本 / 单位持有成本率×单价)，缺省时 EOQ=0 不加成
                eoq = Decimal("0")
                order_cost = float(ss_cfg.get("order_cost", 0) or 0)
                holding_rate = float(ss_cfg.get("holding_rate", 0) or 0)
                unit_price = float(ss_cfg.get("unit_price", 0) or 0)
                if order_cost > 0 and holding_rate > 0 and unit_price > 0:
                    annual_demand = daily * Decimal("365")
                    holding_cost = holding_rate * unit_price
                    if holding_cost > 0:
                        eoq = _dec(str(math.sqrt(
                            2 * float(annual_demand) * order_cost / holding_cost
                        )))
                # MOQ / 包装单位：包装单位向上取整，MOQ 是下限而非取整步长
                moq = _dec(ss_cfg.get("moq", 0))
                pack = _dec(ss_cfg.get("pack_size", 0))
                # A9（可选增强，默认 RS 保持已验收口径）：显式区分补货策略。
                # - RS（订货上限 / Order-Up-To）：S = max(min_stock, ROP + EOQ)，Q = max(0, S - 库存位置)；
                # - sQ（再订货点 + 固定批量）：库存位置 ≤ s=ROP 时触发，每批 Q = EOQ 或显式 order_quantity，
                #   按包装向上取整且不低于 MOQ；不得把 ROP 再计入批量，否则重复计算提前期需求。
                policy = str(ss_cfg.get("policy", "RS")).strip().upper()
                fixed_qty = _dec(ss_cfg.get("order_quantity", 0))
                policy_note: str | None = None
                order_up_to_level: Decimal | None = None
                reorder_triggered: bool | None = None
                single_batch_sufficient: bool | None = None
                batches_needed: int | None = None
                if policy == "SQ":
                    policy = "sQ"
                if policy == "sQ" and (fixed_qty <= 0 and eoq <= 0):
                    policy = "RS"
                    policy_note = (
                        "(s,Q) 策略需提供 EOQ 或 order_quantity 作为固定批量；缺失已回退 (R,S) 订货上限口径"
                    )
                elif policy not in {"RS", "sQ"}:
                    policy = "RS"
                    policy_note = f"未知补货策略 {ss_cfg.get('policy')!r}，已回退 (R,S) 订货上限口径"

                if policy == "sQ":
                    # 显式 order_quantity 优先于推导的 EOQ，避免现场指定固定批量被覆盖。
                    batch_qty = fixed_qty if fixed_qty > 0 else eoq
                    if pack > 0:
                        batch_qty = (
                            batch_qty / pack
                        ).to_integral_value(rounding="ROUND_CEILING") * pack
                    if moq > 0 and batch_qty < moq:
                        batch_qty = moq
                    reorder_triggered = effective_available <= reorder_point
                    if reorder_triggered:
                        stat_suggested = batch_qty
                        gap = reorder_point - effective_available
                        single_batch_sufficient = batch_qty >= gap
                        batches_needed = (
                            int((gap / batch_qty).to_integral_value(rounding="ROUND_CEILING"))
                            if batch_qty > 0 else None
                        )
                        if not single_batch_sufficient:
                            policy_note = (
                                f"单批 {batch_qty} 件不足以把库存位置拉回 ROP {reorder_point:.1f} 件"
                                f"（需约 {batches_needed} 批）；(s,Q) 按标准每次只订一批，"
                                "剩余缺口须后续批次或人工确认，不与 (R,S) 上限混用"
                            )
                    else:
                        stat_suggested = Decimal("0")
                        single_batch_sufficient = True
                        batches_needed = 0
                        policy_note = "库存位置高于 ROP，未触发 (s,Q) 再订货"
                    formula = (
                        "SS=z×σ_d×√LT + z×d̄×σ_LT; s=ROP=d̄×LT+SS; "
                        "库存位置≤s 时触发，Q=ceil_pack(max(EOQ,order_quantity)) 且≥MOQ"
                    )
                else:
                    stat_target = max(min_stock, reorder_point + eoq)
                    order_up_to_level = stat_target
                    stat_suggested = max(Decimal("0"), stat_target - effective_available)
                    if stat_suggested > 0:
                        if pack > 0:
                            stat_suggested = (
                                stat_suggested / pack
                            ).to_integral_value(rounding="ROUND_CEILING") * pack
                        if moq > 0 and stat_suggested < moq:
                            stat_suggested = moq
                    formula = "SS=z×σ_d×√LT + z×d̄×σ_LT; ROP=d̄×LT+SS; S=max(min_stock,ROP+EOQ); Q=max(0,S-可用-在途)"

                # 采用统计学建议覆盖原建议（仅在显式开启时），并记录完整口径供审计。
                suggested = stat_suggested
                safety_stock_info = {
                    "enabled": True,
                    "policy": policy,
                    "policy_note": policy_note,
                    "service_level": service_level,
                    "z": round(z, 4),
                    "lead_time_days": lt_days,
                    "demand_stddev": str(sigma_d.quantize(Decimal("0.01"))),
                    "sigma_source": sigma_source,
                    "lead_time_stddev_days": str(sigma_lt.quantize(Decimal("0.01"))),
                    "sigma_lt_source": sigma_lt_source,
                    "z_source": z_source,
                    "warnings": (
                        [f"提前期标准差 σ_LT 缺失（{sigma_lt_source}）；"
                         "须采集历史入库单 plan_time→actual_time 分布并配置 lead_time_stddev_days"]
                        if sigma_lt <= 0 else []
                    ),
                    "safety_stock": str(total_ss.quantize(Decimal("0.01"))),
                    "safety_stock_demand_term": str(base_ss.quantize(Decimal("0.01"))),
                    "safety_stock_leadtime_term": str(lt_var_term.quantize(Decimal("0.01"))),
                    "reorder_point": str(reorder_point.quantize(Decimal("0.01"))),
                    "order_up_to_level": str(order_up_to_level.quantize(Decimal("0.01")))
                    if order_up_to_level is not None else None,
                    "reorder_triggered": reorder_triggered,
                    "single_batch_sufficient": single_batch_sufficient,
                    "batches_needed": batches_needed,
                    "eoq": str(eoq.quantize(Decimal("0.01"))),
                    "order_quantity": str(fixed_qty),
                    "moq": str(moq),
                    "pack_size": str(pack),
                    "formula": formula,
                }
            except Exception as exc:  # noqa: BLE001 - 统计学增强失败回退原口径并披露
                safety_stock_info = {"enabled": True, "error": f"安全库存计算失败，已回退原口径: {exc}"}
        if min_stock > 0 and effective_available <= min_stock:
            if suggested <= 0:
                trigger = "低于安全库存但无预测消耗"
            elif daily <= 0:
                trigger = "低于安全库存，补足至预警阈值"
            else:
                trigger = "预测缺口 + 低于预警阈值"
        elif suggested > 0:
            trigger = "预测缺口"
        else:
            trigger = "库存充足"
        if safety_stock_info and safety_stock_info.get("policy") == "sQ":
            # (s,Q) 下订货触发条件只看库存位置是否≤ROP，不再用 (R,S) 的「预测缺口」措辞，
            # 避免业务把两种策略混为一谈。
            trigger = (
                "达到再订货点，按(s,Q)固定批量订货" if suggested > 0
                else "库存位置高于再订货点，未触发(s,Q)订货"
            )
        estimated_count = int((info or {}).get("estimated_count") or 0)
        if counted_transit > 0:
            bucket_text = "、".join(
                f"{bucket['qty'].quantize(Decimal('0.01'))}件/{bucket['arrival_days']}天"
                for bucket in applied_buckets
            )
            transit_note = (
                f"在途 {in_transit_qty.quantize(Decimal('0.01'))} 件中，"
                f"仅 {counted_transit.quantize(Decimal('0.01'))} 件在补货窗口内到货（{bucket_text}），"
                f"已扣减；{overdue_text}{estimate_note}"
            )
        elif in_transit_qty > 0:
            transit_note = (
                f"在途 {in_transit_qty.quantize(Decimal('0.01'))} 件到货晚于补货窗口或已逾期未到，"
                f"未扣减；{overdue_text}{estimate_note}"
            )
        else:
            transit_note = "无在途入库单据"
        shortage_details = _warehouse_shortage_details(sku_id, inventory, warnings)
        shortages = [text for text, _gap in shortage_details]
        if shortages and single_warehouse is None:
            # 跨仓全局聚合掩盖单仓缺口：trigger 升级。
            # 口径开关 cross_warehouse_shortage_policy:
            #   max_gap（默认，兼容既有验收）= 补货量抬到最大单仓缺口，保守但可能过量；
            #   net_gap = 补货量按「总缺口 - 可调拨富余」的净缺口，要求先调拨后补货。
            # 现场确认「先调拨后补货」流程后改为 net_gap，可避免总库存过剩。
            trigger = "单仓缺口（全局聚合掩盖）"
            max_gap = max((gap for _text, gap in shortage_details), default=Decimal("0"))
            policy_cfg = params or {}
            policy = str(
                policy_cfg.get("cross_warehouse_shortage_policy")
                or (policy_cfg.get("replenishment") or {}).get("cross_warehouse_shortage_policy")
                or "max_gap"
            ).strip().lower()
            if policy == "net_gap":
                # 净缺口 = 单仓缺口 + 全局预测缺口，但不重复计算；以两者较大者为准，
                # 同时把单仓缺口交给 suggest_transfer，不再抬高全局补货量。
                suggested = max(suggested, Decimal("0"))
            else:
                suggested = max(suggested, max_gap)
        shortage_note = (
            "；单仓缺口：" + "；".join(shortages) if shortages else ""
        )
        result_row = {
            "sku_code": forecast["sku_code"],
            "suggested_qty": str(suggested.quantize(Decimal("0.01"))),
            "available_qty": str(available.quantize(Decimal("0.01"))),
            "effective_available_qty": str(effective_available.quantize(Decimal("0.01"))),
            "in_transit_qty": str(in_transit_qty.quantize(Decimal("0.01"))),
            "in_transit_arrival_days": arrival_days,
            "in_transit_overdue_qty": str(overdue_qty.quantize(Decimal("0.01"))),
            "in_transit_buckets": [
                {
                    "arrival_days": bucket["arrival_days"],
                    "qty": str(bucket["qty"].quantize(Decimal("0.01"))),
                    "estimated_count": bucket["estimated_count"],
                }
                for bucket in ((info or {}).get("buckets") or [])
            ],
            "in_transit_note": transit_note + shortage_note,
            "forecast_window_qty": str(target.quantize(Decimal("0.01"))),
            "lead_time_days": lead_time_days,
            "trigger": trigger,
            "threshold_min_stock": str(min_stock),
            "warning_note": "" if warning else "无预警阈值记录，安全库存按0处理",
            "warehouse_code": warning_scope,
            "warehouse_shortages": shortages,
        }
        if safety_stock_info is not None:
            result_row["safety_stock"] = safety_stock_info
        if shortages and single_warehouse is None:
            # 立库多仓正确策略是「先调拨，后补货」：直接抬全局补货量会加剧总库存过剩，
            # 且补来的货未必落到缺货仓。此处给出可调拨引导（不改补货量主口径，保守可回退）。
            policy_note = (
                "当前补货量按净需求口径，单仓缺口需先通过 suggest_transfer 调拨补足"
                if policy == "net_gap"
                else "当前补货量已按最大单仓缺口抬升，可能高于真实总需求"
            )
            # P1-2：给出按缺口降序的缺口仓优先级（先补缺口最大的仓），并建议从高富余仓调出。
            # 这是纯引导信息，不改补货量主口径（保持 max_gap/net_gap 既有验收）。
            ranked = sorted(shortage_details, key=lambda pair: pair[1], reverse=True)
            rank_text = "；".join(f"{idx}.{text}" for idx, (text, _g) in enumerate(ranked[:5], 1))
            result_row["transfer_priority"] = [text for text, _g in ranked]
            result_row["transfer_hint"] = (
                "检测到跨仓失衡，建议先执行跨仓调拨（suggest_transfer）将富余仓库存调至缺口仓，"
                f"再根据调拨后缺口决定补货量；缺口仓优先级（按缺口量降序）：{rank_text}；"
                f"优先从高富余仓调出；{policy_note}"
            )
            result_row["shortage_policy"] = policy
            result_row.setdefault("warnings", []).append(result_row["transfer_hint"])
        if overdue_qty > 0:
            result_row.setdefault("warnings", []).append(
                f"SKU {forecast['sku_code']} 有 {overdue_qty.quantize(Decimal('0.01'))} 件在途已逾期未到，"
                f"未计入可用库存，存在继续延迟风险，须催货核实到货日"
            )
        if estimated_count > 0:
            result_row.setdefault("warnings", []).append(
                f"SKU {forecast['sku_code']} 有 {estimated_count} 单在途无预约到货日，"
                f"按默认到货天数估算，实际到货时间以采购确认为准"
            )
        if (forecast or {}).get("zero_seasonal_slots"):
            result_row["seasonal_zero_phase"] = True
            result_row.setdefault("warnings", []).append(
                f"SKU {forecast['sku_code']} 季节因子含零日相位（历史该相位通常无需求）；"
                "零预测不等于当前库存充足，补货仍须按 min_stock / ROP+EOQ 安全库存保底"
            )
        if shortages:
            result_row.setdefault("warnings", []).extend(
                f"SKU {forecast['sku_code']} {item}" for item in shortages
            )
        results.append(result_row)
    results.sort(key=lambda item: Decimal(item["suggested_qty"]), reverse=True)
    return results


def suggest_transfer(
    inventory: list[InventoryItem],
    tasks: list[TaskRecord],
    warnings: list[StockWarning],
    sku_code: str | None = None,
    forecasts: list[dict[str, Any]] | None = None,
    params: dict[str, Any] | None = None,
    receipts: list[InboundReceipt] | None = None,
    as_of: datetime | None = None,
) -> list[dict[str, Any]]:
    cfg = params or {}
    inbound_cfg = cfg.get("inbound") if isinstance(cfg.get("inbound"), dict) else cfg
    transit = _in_transit_by_warehouse(receipts, inbound_cfg, as_of=as_of)
    max_out_ratio = _dec(cfg.get("max_out_ratio", 0.3))
    raw_lead_time = cfg.get("lead_time_days", 3)
    try:
        lead_time_days = max(1, int(raw_lead_time))
    except (TypeError, ValueError):
        lead_time_days = 3
    stock: dict[tuple[int, str], Decimal] = defaultdict(lambda: Decimal("0"))
    names: dict[int, str] = {}
    for item in inventory:
        if sku_code and sku_code not in f"{item.sku_code or ''} {item.sku_name or ''}":
            continue
        stock[(item.sku_id, item.warehouse_code or "UNKNOWN")] += item.available_qty
        names[item.sku_id] = item.sku_code or item.sku_name or str(item.sku_id)
    # 第 36 轮：与 suggest_replenishment 统一「同 SKU 多条预警取首条」口径，
    # 避免字典推导后值覆盖导致两处阈值选取相反。
    warning_by_sku: dict[int, StockWarning] = {}
    warning_by_sku_warehouse: dict[tuple[int, str], StockWarning] = {}
    for warning in warnings:
        warning_by_sku.setdefault(warning.sku_id, warning)
        if warning.warehouse_code:
            warning_by_sku_warehouse.setdefault(
                (warning.sku_id, warning.warehouse_code), warning
            )
    forecast_by_sku: dict[int, Decimal] = {}
    forecast_by_sku_warehouse: dict[tuple[int, str], Decimal] = {}
    for forecast_row in forecasts or []:
        if forecast_row.get("sku_id") is None:
            continue
        sku = int(forecast_row["sku_id"])
        daily = _dec(forecast_row.get("avg_daily_demand"))
        warehouse = forecast_row.get("warehouse_code")
        if warehouse:
            forecast_by_sku_warehouse[(sku, str(warehouse))] = daily
        else:
            forecast_by_sku.setdefault(sku, daily)
    raw_task_statuses = cfg.get("in_transit_task_statuses", [1, 2, 3])
    in_transit_task_statuses = {
        int(value) for value in raw_task_statuses if str(value).strip() != ""
    }
    in_transit = [
        task
        for task in tasks
        if task.status in in_transit_task_statuses and task.target_warehouse_id
    ]
    results: list[dict[str, Any]] = []
    sku_ids = sorted({sku_id for sku_id, _warehouse in stock})
    for sku_id in sku_ids:
        by_warehouse = [
            (warehouse, value)
            for (sku, warehouse), value in stock.items()
            if sku == sku_id
        ]
        if len(by_warehouse) < 2:
            continue
        threshold = warning_by_sku.get(sku_id)
        fallback_min_stock = threshold.min_stock if threshold else Decimal("0")

        def build_row(warehouse: str, value: Decimal) -> tuple[Any, ...]:
            warehouse_warning = warning_by_sku_warehouse.get(
                (sku_id, warehouse), threshold
            )
            min_stock = warehouse_warning.min_stock if warehouse_warning else fallback_min_stock
            daily = forecast_by_sku_warehouse.get(
                (sku_id, warehouse),
                forecast_by_sku.get(sku_id, Decimal("0")),
            )
            required = max(min_stock, daily * Decimal(lead_time_days))
            return warehouse, value, value - required, min_stock, daily, required

        surplus_rows = [build_row(warehouse, value) for warehouse, value in by_warehouse]
        surplus_rows.sort(key=lambda row: row[2], reverse=True)
        source_row = surplus_rows[0]
        target_row = surplus_rows[-1]
        source_warehouse, source_qty, source_surplus, source_min_stock, source_daily, _source_required = source_row
        target_warehouse, target_qty, target_surplus, min_stock, daily, required = target_row
        if source_warehouse == target_warehouse or source_surplus <= 0 or target_surplus >= 0:
            continue

        transit_info = transit.get((sku_id, target_warehouse))
        target_in_transit = transit_info["qty"] if transit_info else Decimal("0")
        transit_arrival = transit_info["arrival_days"] if transit_info else None
        # 与 suggest_replenishment 同口径：按到货日分桶只计入 0 <= 到货天数 <= 提前期 的在途量，
        # 不能用「最早到货日」代表整批在途，也不能把逾期未到当作已到可用。
        if transit_info and transit_info.get("buckets"):
            counted_target_transit, _applied = _counted_transit_in_window(transit_info, lead_time_days)
        elif transit_info is not None and transit_arrival is not None:
            counted_target_transit = (
                target_in_transit if 0 <= int(transit_arrival) <= lead_time_days else Decimal("0")
            )
        else:
            counted_target_transit = Decimal("0")
        target_gap = max(Decimal("0"), -target_surplus - counted_target_transit)
        if target_gap <= 0:
            continue
        # P2-7：按源仓调出后保留 ≥ 安全覆盖天数动态算可调出上限，max_out_ratio 仅作硬顶。
        min_cover_days = float(cfg.get("source_min_cover_days", lead_time_days * 1.5) or lead_time_days * 1.5)
        dynamic_cap = (
            max(Decimal("0"), source_qty - source_daily * _dec(str(min_cover_days)))
            if source_daily > 0 else max(Decimal("0"), source_surplus)
        )
        source_cap = min(
            max(Decimal("0"), source_surplus),
            max(Decimal("0"), source_qty - source_min_stock),
            dynamic_cap,
            max(Decimal("0"), source_qty * max_out_ratio),
        )
        cap_basis = (
            f"min(富余{source_surplus.quantize(Decimal('0.01'))}, "
            f"高于安全库存{source_min_stock}, "
            f"保留{min_cover_days:g}天覆盖后的动态上限{dynamic_cap.quantize(Decimal('0.01'))}, "
            f"硬顶{max_out_ratio:g}×可用)"
        )
        qty = min(source_cap, target_gap)
        residual_gap = max(Decimal("0"), target_gap - qty)
        source_cover_after = (
            float((source_qty - qty) / source_daily) if source_daily > 0 else None
        )
        if qty <= 0:
            continue
        related_tasks = [
            task.task_no for task in in_transit if task.target_warehouse_id is not None
        ][:3]
        results.append(
            {
                "sku_code": names.get(sku_id, str(sku_id)),
                "source_warehouse": source_warehouse,
                "target_warehouse": target_warehouse,
                "source_available": str(source_qty.quantize(Decimal("0.01"))),
                "target_available": str(target_qty.quantize(Decimal("0.01"))),
                "source_surplus": str(source_surplus.quantize(Decimal("0.01"))),
                "target_gap": str(target_gap.quantize(Decimal("0.01"))),
                "target_in_transit_qty": str(target_in_transit.quantize(Decimal("0.01"))),
                "target_in_transit_arrival_days": transit_arrival,
                "required_qty": str(required.quantize(Decimal("0.01"))),
                "suggested_qty": str(qty.quantize(Decimal("0.01"))),
                "threshold_min_stock": str(min_stock),
                "lead_time_days": lead_time_days,
                "reason": f"{source_warehouse} 可用 {source_qty.quantize(Decimal('0.01'))}，富余 {source_surplus.quantize(Decimal('0.01'))}；"
                f"{target_warehouse} 可用 {target_qty.quantize(Decimal('0.01'))}，原始缺口 {(-target_surplus).quantize(Decimal('0.01'))}，"
                f"同物料在途入库 {counted_target_transit.quantize(Decimal('0.01'))}，实际缺口 {target_gap.quantize(Decimal('0.01'))}；"
                f"需求口径 max(日均{daily}×提前期{lead_time_days}天, 安全库存{min_stock})={required.quantize(Decimal('0.01'))}，"
                f"建议调拨 {qty.quantize(Decimal('0.01'))}",
                "source_cap_basis": cap_basis,
                "source_cover_days_after": round(source_cover_after, 2) if source_cover_after is not None else None,
                "post_transfer_replenishment_gap": str(residual_gap.quantize(Decimal("0.01"))),
                "two_stage_note": (
                    "两阶段求解：先按源仓覆盖天数约束调拨，剩余缺口由补货算法按目标仓独立计算；"
                    "不再把补货量统一抬到覆盖最大单仓缺口"
                    if residual_gap > 0 else "本次调拨已覆盖目标仓缺口，无需追加补货"
                ),
                "in_transit_basis": (
                    f"同物料在途入库已扣减 {counted_target_transit.quantize(Decimal('0.01'))}，"
                    f"预计到货 {transit_arrival} 天；当前数据模型无任务物料字段，"
                    f"以下为全局在途任务前3条，与当前物料无关，仅供参考：{', '.join(related_tasks) or '无'}"
                ),
            }
        )
    results.sort(key=lambda item: Decimal(item["suggested_qty"]), reverse=True)
    return results


def forecast_labor(
    orders: list[FulfillmentOrder],
    tasks: list[TaskRecord],
    warehouse_code: str | None = None,
    days: int = 7,
    params: dict[str, Any] | None = None,
    as_of: datetime | None = None,
) -> dict[str, Any]:
    cfg = params or {}
    w_order = float(cfg.get("weight_per_order", 0.35))
    w_task = float(cfg.get("weight_per_task", 0.5))
    w_line = float(cfg.get("weight_per_pick_line", 0))
    shift_hours = float(cfg.get("shift_hours", 8))
    horizon = max(1, min(int(days if days is not None else 7), 90))
    cutoff = as_of.date() if as_of else None
    filtered_orders = [
        order for order in orders
        if (not warehouse_code or order.warehouse_code == warehouse_code)
        and (cutoff is None or not order.created_at or order.created_at.date() <= cutoff)
    ]
    filtered_tasks = [
        task for task in tasks
        if (not warehouse_code or task.warehouse_code == warehouse_code)
        and (cutoff is None or not task.created_at or task.created_at.date() <= cutoff)
    ]
    order_dates = [order.created_at.date() for order in filtered_orders if order.created_at]
    task_dates = [task.created_at.date() for task in filtered_tasks if task.created_at]
    all_dates = order_dates + task_dates
    span = max(1, (max(all_dates) - min(all_dates)).days + 1) if all_dates else 1
    order_span = max(1, (max(order_dates) - min(order_dates)).days + 1) if order_dates else 0
    task_span = max(1, (max(task_dates) - min(task_dates)).days + 1) if task_dates else 0
    # 订单与任务各自除以自己的历史跨度，避免日期范围差异大时日均值被并集稀释。
    daily_orders = len(filtered_orders) / order_span if order_span else 0.0
    daily_tasks = len(filtered_tasks) / task_span if task_span else 0.0
    daily_lines = (
        sum(abs(getattr(task, "pick_line_count", 0) or 0) for task in filtered_tasks) / task_span
        if w_line > 0 and task_span
        else 0.0
    )
    # P2-5：效率波动系数（新员工/疲劳/班次差异的可选现场标定因子；默认 1.0 保持基线）
    efficiency_factor = float(cfg.get("efficiency_factor", 1.0) or 1.0)
    if efficiency_factor <= 0:
        efficiency_factor = 1.0
    labor_hours = (daily_orders * w_order + daily_tasks * w_task + daily_lines * w_line) / efficiency_factor
    return {
        "warehouse_code": warehouse_code or "全部仓",
        "history_days": span,
        "order_history_days": order_span,
        "task_history_days": task_span,
        "avg_orders_per_day": round(daily_orders, 2),
        "avg_tasks_per_day": round(daily_tasks, 2),
        "avg_pick_lines_per_day": round(daily_lines, 2),
        "forecast_orders": round(daily_orders * horizon, 2),
        "forecast_tasks": round(daily_tasks * horizon, 2),
        "forecast_labor_hours": round(labor_hours * horizon, 2),
        # 第 49 轮：历史工作量不足时不再输出 suggested_headcount=0（易被误读为"不需要人"），
        # 改为 null + data_status=insufficient_data，机器与 UI 均可识别。
        "data_status": "ok" if labor_hours > 0 else "insufficient_data",
        "suggested_headcount": round(labor_hours / shift_hours, 1) if labor_hours > 0 else None,
        "insufficient_data_reason": (
            "历史订单/任务样本为空或折算日均人时为 0，无法估计人力当量；"
            "suggested_headcount=null 表示不可判断，不得解读为不需要人"
            if labor_hours <= 0 else None
        ),
        "no_demand_note": (
            "历史工作量不足，未输出建议人力当量（suggested_headcount=null）；不得解读为不需要人"
            if labor_hours <= 0 else ""
        ),
        "headcount_note": (
            "此处为日均人力当量（可小于1），不是排班人数；实际排班需按班次向上取整"
            if labor_hours > 0 else ""
        ),
        "horizon_days": horizon,
        "efficiency_factor": efficiency_factor,
        # P2-5：量纲与 KPI 定义显式化，消除「人时/单」与「人数」的混淆。
        "kpi_definition": (
            f"weight_per_order={w_order:g} 人时/单，weight_per_task={w_task:g} 人时/任务，"
            f"weight_per_pick_line={w_line:g} 人时/拣货行；"
            f"日均人时 = 日订单×w_order + 日任务×w_task + 日拣货行×w_line（÷效率系数 {efficiency_factor:g}）；"
            f"suggested_headcount = 日均人时 / shift_hours({shift_hours:g} 小时/班) = 日均人力当量 FTE，"
            "不是排班人数，实际排班按班次向上取整"
        ),
        "assumptions": [
            "未考虑人员效率波动（新员工/疲劳/班次差异），可通过 efficiency_factor 注入现场系数",
            "未考虑技能矩阵（不同任务需不同技能）与订单结构变化（大单 vs 小单的人时差异）",
            "权重为业务经验值（人时/单），须现场用真实工时 OLS 校准",
        ],
        "weight_source": "config/algorithm_params.yaml（业务经验值，后续可 OLS 校准）",
        "pick_line_source": (
            "已接入真实拣选行字段" if w_line > 0 else "未接真实拣选行字段，本版不计入"
        ),
        "method": (
            f"历史日均订单×{w_order} + 任务×{w_task} + 拣选行×{w_line}（人时），"
            f"按班次 {shift_hours:g} 小时折算；"
            f"{'拣选行按真实字段统计' if w_line > 0 else '拣选行未接真实字段，本版不计入'}"
        ),
    }


def detect_anomalies(
    receipts: list[InboundReceipt],
    checks: list[CheckResult],
    tasks: list[TaskRecord],
    params: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    cfg = params or {}
    abnormal_statuses = {
        int(value)
        for value in cfg.get("task_abnormal_statuses", [5, 6, 7, 8, 9])
        if str(value).strip() != ""
    }
    inbound_cfg = cfg.get("inbound") if isinstance(cfg.get("inbound"), dict) else cfg
    transit_statuses = {
        int(value)
        for value in inbound_cfg.get("in_transit_statuses", [1, 2])
        if str(value).strip() != ""
    }
    known_statuses = {
        int(value)
        for value in cfg.get("known_inbound_statuses", [0, 1, 2, 3, 4, 9])
        if str(value).strip() != ""
    }
    # 已取消入库单不再产生短收/超收告警：业务上已作废，不能按应收数量追责。
    cancelled_statuses = {
        int(value)
        for value in cfg.get("cancelled_inbound_statuses", [0])
        if str(value).strip() != ""
    }
    high_severity_statuses = {
        int(value)
        for value in cfg.get("high_severity_statuses", [6, 7, 8, 9])
        if str(value).strip() != ""
    }
    severity_abs = _dec(cfg.get("severity_abs_threshold", 10))
    severity_ratio = _dec(cfg.get("severity_ratio_threshold", Decimal("0.05")))
    severity_ratio_min_abs = _dec(cfg.get("severity_ratio_min_abs", 2))

    def severity_of(delta: Decimal, baseline: Decimal | None) -> str:
        difference = abs(delta)
        # 小基数 100% 差异不能仅凭比例判高，必须同时达到绝对量门槛。
        if (
            baseline
            and baseline > 0
            and difference >= severity_ratio_min_abs
            and difference / abs(baseline) >= severity_ratio
        ):
            return "高"
        return "高" if difference > severity_abs else "中"

    findings: list[dict[str, Any]] = []
    for receipt in receipts:
        # 状态未知、在途或已取消时不判短收/超收；与在途扣减口径保持一致。
        if (
            receipt.order_status is None
            or receipt.order_status in transit_statuses
            or receipt.order_status in cancelled_statuses
            or receipt.order_status not in known_statuses
        ):
            continue
        delta = receipt.expect_qty - receipt.recv_qty
        if delta > 0:
            findings.append(
                {
                    "type": "入库短收",
                    "doc_no": receipt.order_no,
                    "sku_code": receipt.sku_code,
                    "delta_qty": str(delta),
                    "severity": severity_of(delta, receipt.expect_qty),
                    "clue": f"应收 {receipt.expect_qty}，实收 {receipt.recv_qty}，核对供应商送货单",
                }
            )
        elif delta < 0:
            over = -delta
            findings.append(
                {
                    "type": "入库超收",
                    "doc_no": receipt.order_no,
                    "sku_code": receipt.sku_code,
                    "delta_qty": str(over),
                    "severity": severity_of(over, receipt.expect_qty),
                    "clue": f"应收 {receipt.expect_qty}，实收 {receipt.recv_qty}，多收 {over}",
                }
            )
    for check in checks:
        if check.real_qty is not None:
            delta = check.book_qty - check.real_qty
            if delta != 0:
                direction = "盘亏" if delta > 0 else "盘盈"
                findings.append(
                    {
                        "type": f"盘点差异（{direction}）",
                        "direction": direction,
                        "doc_no": check.order_no,
                        "sku_code": check.sku_code,
                        "delta_qty": str(delta),
                        "severity": severity_of(delta, check.book_qty),
                        "clue": f"{direction}；账面 {check.book_qty}，实盘 {check.real_qty}，库位 {check.location_code}",
                    }
                )
        if check.item_count != check.input_count:
            findings.append(
                {
                    "type": "盘点录入缺失",
                    "doc_no": check.order_no,
                    "sku_code": check.sku_code,
                    "delta_qty": str(check.item_count - check.input_count),
                    "severity": "高",
                    "clue": f"应盘 {check.item_count} 项，已录 {check.input_count} 项",
                }
            )
    for task in tasks:
        if task.status in abnormal_statuses or task.abnormal_reason:
            findings.append(
                {
                    "type": "任务异常",
                    "doc_no": task.task_no,
                    "sku_code": task.abnormal_reason or "未注明",
                    "delta_qty": "0",
                    "severity": "高" if task.status in high_severity_statuses else "中",
                    "clue": f"任务状态 {task.status}，执行人 {task.executor_name or '未分配'}",
                }
            )
    # P2（可选增强）：统计基线异常——状态正常但耗时超历史 P95 的任务。
    # 状态枚举只能抓「状态不对」，抓不到「状态对但耗时异常」。仅当配置开启且有足够样本时计算。
    # 第 36 轮：mode=in_batch（默认，保持已验收基线）为同批内 P95 极端值标记，
    # 语义上最多检出 1 条，且 n=10/11 时 P95 落在最大值上会零检出；
    # mode=rolling 用前 N 条滚动留出算基线判后续任务，可检出多条且基线不含待判样本。
    baseline_cfg = cfg.get("statistical_baseline") or {}
    # P2-8：样本量足够时默认开启滚动留出统计基线（rolling，异常不入基线防污染）；
    # 显式 enabled=false 可关闭。severity_basis 随 finding 输出阈值来源。
    if isinstance(baseline_cfg, dict) and bool(baseline_cfg.get("enabled", True)):
        min_samples = max(5, int(baseline_cfg.get("min_samples", 30) or 30))
        percentile = float(baseline_cfg.get("duration_pct", 0.95) or 0.95)
        baseline_mode = str(baseline_cfg.get("mode", "rolling")).strip().lower()
        durations: list[tuple[TaskRecord, float]] = []
        for task in tasks:
            if task.status in abnormal_statuses or task.abnormal_reason:
                continue
            if task.created_at and task.finish_time:
                minutes = (task.finish_time - task.created_at).total_seconds() / 60.0
                if minutes >= 0:
                    durations.append((task, minutes))
        if len(durations) >= min_samples:
            if baseline_mode == "rolling":
                durations.sort(key=lambda pair: (pair[0].created_at or datetime.min, pair[0].id or 0))
                window = max(min_samples, int(baseline_cfg.get("baseline_window", 20) or 20))
                # 已判异常的点不纳入基线，避免单个极端值永久抬高 P95 导致后续异常漏检（SPC 常规做法）。
                baseline_values = [value for _task, value in durations[:window]]
                for task, minutes in durations[window:]:
                    train = sorted(baseline_values)
                    index = min(len(train) - 1, int(round(percentile * (len(train) - 1))))
                    threshold = train[index]
                    if minutes > threshold:
                        findings.append(
                            {
                                "type": "任务耗时异常（统计基线）",
                                "doc_no": task.task_no,
                                "sku_code": "耗时超基线",
                                "delta_qty": str(round(minutes - threshold, 2)),
                                "severity": "中",
                                "severity_basis": (
                                    f"滚动留出历史耗时 P{percentile * 100:.0f}={threshold:.1f} 分钟"
                                    f"（训练样本 {len(train)} 条，min_samples={min_samples}）；"
                                    "现场可用 scripts/calibrate_anomaly_thresholds.py 校准分位数"
                                ),
                                "clue": (
                                    f"任务耗时 {minutes:.1f} 分钟，超过滚动基线（{len(train)} 条正常样本 "
                                    f"P{percentile * 100:.0f}）{threshold:.1f} 分钟；"
                                    "基线不含本条及已判异常点，状态正常但耗时异常"
                                ),
                            }
                        )
                    else:
                        baseline_values.append(minutes)
                        if len(baseline_values) > window:
                            baseline_values.pop(0)
            else:
                ordered = sorted(value for _task, value in durations)
                index = min(len(ordered) - 1, int(round(percentile * (len(ordered) - 1))))
                threshold = ordered[index]
                for task, minutes in durations:
                    if minutes > threshold:
                        findings.append(
                            {
                                "type": "任务耗时异常（统计基线）",
                                "doc_no": task.task_no,
                                "sku_code": "耗时超基线",
                                "delta_qty": str(round(minutes - threshold, 2)),
                                "severity": "中",
                                "severity_basis": (
                                    f"同批历史耗时 P{percentile * 100:.0f}={threshold:.1f} 分钟"
                                    f"（样本 {len(ordered)} 条，min_samples={min_samples}）；"
                                    "同批基线含极端值，建议 mode=rolling；现场可用校准脚本重定分位数"
                                ),
                                "clue": (
                                    f"任务耗时 {minutes:.1f} 分钟，超过历史 P{percentile * 100:.0f}"
                                    f" 基线 {threshold:.1f} 分钟（同批内 {len(ordered)} 条，"
                                    "最多检出1条的极端值标记，状态正常但耗时异常）"
                                ),
                            }
                        )
    # 同一盘点单/任务在多张明细行上重复出现时，业务上只需要一条异常记录。
    # 这里按稳定业务字段去重，避免详情里出现几十条“看起来一样”的数据。
    unique_findings: list[dict[str, Any]] = []
    seen_findings: set[tuple[tuple[str, str], ...]] = set()
    for finding in findings:
        key = _dict_key(finding)
        if key in seen_findings:
            continue
        seen_findings.add(key)
        unique_findings.append(finding)
    # 不在算法层静默截断：由工具层统一分页并输出 total_count / truncated。
    return unique_findings


def predict_fulfillment_risk(
    orders: list[FulfillmentOrder], params: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    cfg = params or {}
    high_delay_hours = float(cfg.get("high_delay_hours", 24))
    cancel_statuses = {
        int(value)
        for value in cfg.get("cancel_statuses", [0])
        if str(value).strip() != ""
    }
    # 单据状态与任务状态必须分开判定：9=已出库是订单正常终态，不能当异常。
    # 兼容旧配置：新键缺失时回退 abnormal_statuses，且订单口径剔除终态 9。
    legacy = cfg.get("abnormal_statuses")
    order_raw = cfg.get("order_abnormal_statuses", legacy if legacy is not None else [5, 6, 8])
    task_raw = cfg.get("task_abnormal_statuses", legacy if legacy is not None else [5, 6, 7, 8, 9])
    order_abnormal_statuses = {
        int(value) for value in order_raw or [] if str(value).strip() != ""
    }
    task_abnormal_statuses = {
        int(value) for value in task_raw or [] if str(value).strip() != ""
    }
    # 双保险：订单侧永不把 9（已出库终态）计入异常，避免配置误填再次引入误报。
    order_abnormal_statuses.discard(9)
    active_orders = [
        order for order in orders if order.status not in cancel_statuses
    ]
    valid = [order for order in active_orders if order.plan_time]
    on_time = sum(
        1
        for order in valid
        if (order.ship_time or order.task_finish_time)
        and (order.ship_time or order.task_finish_time) <= order.plan_time
    )
    # 无历史时可算出货率时必须留空，不能冒充 100% 履约。
    on_time_rate = round(on_time / len(valid), 3) if valid else None
    # P2-9：按订单优先级分层延迟阈值与准时率（VIP 延迟1小时即可高风险，慢消可容忍24小时）。
    priority_override = cfg.get("priority_override") or {}
    if not isinstance(priority_override, dict):
        priority_override = {}
    priority_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "on_time": 0})
    for order in valid:
        pkey = "__none__" if order.priority is None else str(order.priority)
        stat_key = "default" if order.priority is None else pkey
        actual = order.ship_time or order.task_finish_time
        priority_stats[stat_key]["total"] += 1
        if actual and actual <= order.plan_time:
            priority_stats[stat_key]["on_time"] += 1
    on_time_rate_by_priority = {
        key: round(val["on_time"] / val["total"], 3) if val["total"] else None
        for key, val in sorted(priority_stats.items())
    }
    results: list[dict[str, Any]] = []
    for order in active_orders:
        if not order.plan_time:
            continue
        actual = order.ship_time or order.task_finish_time
        delay_hours = (
            (actual - order.plan_time).total_seconds() / 3600 if actual else 0.0
        )
        pkey = "__none__" if order.priority is None else str(order.priority)
        # P2-B：__default__ 为显式全局兜底键，避免真实优先级字面名 "default" 与 None 兜底冲突。
        # 未配置 __default__ 时保留旧行为（"default" 同时作为 None 兜底键），向后兼容。
        fallback_threshold = float(priority_override.get("__default__", high_delay_hours))
        if pkey in priority_override:
            threshold = float(priority_override[pkey])
            threshold_source = "priority_override"
        elif order.priority is None and "__default__" not in priority_override and "default" in priority_override:
            threshold = float(priority_override["default"])
            threshold_source = "priority_override_compat_default"
        else:
            threshold = fallback_threshold
            threshold_source = "global_default" if "__default__" in priority_override else "global"
        if (
            order.status in order_abnormal_statuses
            or order.task_status in task_abnormal_statuses
            or order.abnormal_reason
        ):
            risk = "高"
            escalation = "立即通知主管，核查任务异常并改派"
        elif delay_hours > 0:
            risk = "高" if delay_hours > threshold else "中"
            escalation = "重新承诺交期并优先安排复核发货"
        elif actual is None:
            risk = "中"
            escalation = "未发货且无完成时间，检查任务排队"
        else:
            risk = "低"
            escalation = "按计划履约，无需升级"
        results.append(
            {
                "order_no": order.order_no,
                "warehouse_code": order.warehouse_code,
                "plan_time": order.plan_time.isoformat(),
                "actual_time": actual.isoformat() if actual else None,
                "delay_hours": round(delay_hours, 1),
                "risk_level": risk,
                "priority": order.priority,
                "delay_threshold_hours": threshold,
                "threshold_source": threshold_source,
                "historical_on_time_rate": on_time_rate,
                "on_time_rate_by_priority": on_time_rate_by_priority,
                "escalation": escalation,
            }
        )
    risk_order = {"高": 0, "中": 1, "低": 2}
    results.sort(
        key=lambda item: (
            -item["delay_hours"],
            risk_order.get(item["risk_level"], 3),
            str(item["order_no"]),
        )
    )
    return results


def predict_maintenance(
    devices: list[Device],
    records: list[MaintenanceRecord],
    as_of: datetime | None = None,
    params: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    cfg = params or {}
    high_ratio = float(cfg.get("high_risk_interval_ratio", 1.2))
    medium_ratio = float(cfg.get("medium_risk_cycle_ratio", 0.8))
    by_device: dict[int, list[MaintenanceRecord]] = defaultdict(list)
    for record in records:
        by_device[record.device_id].append(record)
    results: list[dict[str, Any]] = []
    for device in devices:
        items = by_device.get(device.id, [])
        if not items:
            continue
        # 无 report_time 的记录不参与排序、间隔、“近 N 次”文案和平均值，单独披露。
        dated_items = [record for record in items if record.report_time]
        # P2-6 / P2-A：重复 report_time 会产生 0 天间隔拉低均值，先按时间去重。
        # 默认保留 id 最大（视为最后录入）；现场可用 duplicate_timestamp_policy 参数化：
        # max_id（默认）/ min_id / keep_last（输入顺序末条）/ keep_first（首条）。
        dedup_policy = str(cfg.get("duplicate_timestamp_policy", "max_id")).strip().lower()
        if dedup_policy not in {"max_id", "min_id", "keep_last", "keep_first"}:
            dedup_policy = "max_id"
        by_time: dict[Any, MaintenanceRecord] = {}
        for record in dated_items:
            key = record.report_time
            prev = by_time.get(key)
            if prev is None:
                by_time[key] = record
            elif dedup_policy == "max_id" and (record.id or 0) >= (prev.id or 0):
                by_time[key] = record
            elif dedup_policy == "min_id" and (record.id or 0) < (prev.id or 0):
                by_time[key] = record
            elif dedup_policy == "keep_last":
                by_time[key] = record
        duplicate_time_count = len(dated_items) - len(by_time)
        timed_items = sorted(by_time.values(), key=lambda record: record.report_time)
        # 全部记录都没有时间时，平均值只能退化为对全部记录统计，并明确披露。
        base_items = timed_items or items
        intervals = [
            (timed_items[index].report_time - timed_items[index - 1].report_time).days
            for index in range(1, len(timed_items))
        ]
        interval = sum(intervals) / len(intervals) if intervals else float(device.maintain_cycle or 30)
        last = timed_items[-1].report_time if timed_items else None
        next_window = last + timedelta(days=max(1, int(interval))) if last else None
        elapsed = ((as_of or datetime.now()) - last).days if last else 0
        cycle = device.maintain_cycle or 30
        # 风险判定口径（评审 P1-3）：
        # - 没有任何上报时间，或有效带时间记录 < 2 次时，interval 退化为配置周期
        #   （不是真实平均间隔），此时不得用假数据出真结论——risk 强制“未知”。
        # - 有效记录 >= 2 时 interval 是真实平均间隔，作为唯一风险基准；
        #   cycle 仅作展示/参考，不再用另一套阈值混判，避免两套基准互相矛盾。
        if len(timed_items) < 2:
            risk = "未知"
        elif len(timed_items) == 2:
            # P2-6：仅 1 个间隔，样本可靠性不足，禁止给出高/中/低确定性分级。
            risk = "样本不足"
        else:
            risk = "高" if elapsed > interval * high_ratio else ("中" if elapsed > interval * medium_ratio else "低")
        # P2-6：设备关键性权重（关键堆垛机 vs 非关键输送线）；默认 1.0 保持基线。
        crit_map = cfg.get("device_criticality_by_device") or {}
        try:
            criticality = float(crit_map.get(device.code, 1.0))
        except (TypeError, ValueError):
            criticality = 1.0
        criticality = min(max(criticality, 0.5), 3.0)
        if criticality >= 1.5 and risk == "中":
            risk = "高"
        # 适配器已把空值归一为 0；这里再兜底，保证纯函数被其他调用方传入 None 时不崩。
        # 平均值基数与 sample_records/reason 统一，避免间隔用有效记录、成本用全部记录。
        # 与 avg_cost 一样走 Decimal，避免脏数据里的 float/Decimal 分钟被 int() 截断。
        avg_labor = float(
            sum((_dec(record.labor_minutes or 0) for record in base_items), Decimal("0"))
            / len(base_items) / 60
        )
        avg_cost = sum((_dec(record.total_cost) for record in base_items), Decimal("0")) / len(base_items)
        warnings: list[str] = []
        if not device.maintain_cycle:
            warnings.append("设备未配置维护周期，按30天估算")
        missing_time = len(items) - len(dated_items)
        if missing_time:
            warnings.append(f"{missing_time} 条维护记录缺少上报时间，未计入间隔与趋势统计")
        if duplicate_time_count:
            warnings.append(
                f"{duplicate_time_count} 条维护记录上报时间重复，已按 "
                f"duplicate_timestamp_policy={dedup_policy} 去重避免 0 天间隔拉低均值"
            )
        if len(timed_items) < 2:
            warnings.append("有上报时间的维护记录不足2次，间隔按规则周期估算，不是真实平均间隔")
        elif len(timed_items) == 2:
            warnings.append("仅2次有效记录（1个间隔），风险标为样本不足，须补充历史维护记录")
        latest_record = timed_items[-1] if timed_items else items[-1]
        # 风险基准可追溯：真实间隔才参与判定，退化周期只作展示（评审 P1-3）。
        risk_basis = (
            "真实平均间隔(>=2次带时间记录)"
            + ("，仅1个间隔，样本不足" if len(timed_items) == 2 else "")
            if len(timed_items) >= 2 else "不足2次有效记录，风险未知"
        )
        if len(timed_items) >= 2:
            reason = (
                f"近{len(timed_items)}次有上报时间的维护记录平均间隔 "
                f"{interval:.1f} 天，已过 {elapsed} 天，规则周期 {cycle} 天（仅展示，不参与判定）"
            )
        elif timed_items:
            reason = (
                f"仅{len(timed_items)}次有上报时间的维护记录，间隔按规则周期 "
                f"{cycle} 天估算，已过 {elapsed} 天，不是真实平均间隔；风险判为未知"
            )
        else:
            reason = f"共{len(items)}次维护记录均无上报时间，间隔按规则周期 {cycle} 天估算；风险判为未知"
        results.append(
            {
                "device_code": device.code,
                "device_name": device.name,
                "maintenance_type": latest_record.maintenance_type,
                "sample_records": len(base_items),
                "total_records": len(items),
                "dated_records": len(dated_items),
                "avg_interval_days": round(interval, 1),
                "last_report_time": last.isoformat() if last else None,
                "next_maintenance_window": next_window.isoformat() if next_window else None,
                "elapsed_days": elapsed,
                "risk_level": risk,
                "risk_basis": risk_basis,
                "avg_labor_hours": round(avg_labor, 2),
                "avg_cost": str(avg_cost.quantize(Decimal("0.01"))),
                "device_criticality": criticality,
                "duplicate_report_time_count": duplicate_time_count,
                "data_warning": "；".join(warnings),
                "reason": reason,
            }
        )
    risk_order = {"高": 0, "中": 1, "低": 2, "未知": 3}
    results.sort(
        key=lambda item: (
            risk_order.get(item["risk_level"], 4),
            str(item["device_code"]),
        )
    )
    return results


def _pick_zone_anchor(locations: list[Location]) -> tuple[tuple[float, float], str]:
    """Prefer the pick-zone centroid; never invent a dock coordinate."""
    picking = [
        location
        for location in locations
        if location.zone_type == 2
        and location.row_no is not None
        and location.col_no is not None
    ]
    if picking:
        return (
            (
                sum(float(location.row_no) for location in picking) / len(picking),
                sum(float(location.col_no) for location in picking) / len(picking),
            ),
            "拣货区库区中心作为拣货口近似锚点",
        )
    return (0.0, 0.0), "拣货口锚点缺失，取仓库坐标原点(0,0)近似"


def suggest_pick_path(
    wave_no: str | None,
    locations: list[Location],
    pick_codes: list[str],
    tasks: list[TaskRecord],
    devices: list[Device] | None = None,
    routing_strategy: str = "NEAREST",
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cfg = params or {}
    active_filter_note = ""
    raw_active = cfg.get("active_task_statuses")
    if raw_active is not None:
        active_statuses: set[int] = set()
        for value in raw_active or []:
            try:
                active_statuses.add(int(value))
            except (TypeError, ValueError):
                continue
        filtered = [task for task in tasks if task.status in active_statuses]
        if not filtered:
            active_filter_note = "当前快照无活跃任务，拥堵系数不作为耗时依据"
        tasks = filtered
    coords = {
        location.code: (float(location.row_no), float(location.col_no))
        for location in locations
        if location.row_no is not None and location.col_no is not None
    }
    if not coords:
        return {
            "wave_no": wave_no or "全部待拣任务",
            "routing_strategy": str(routing_strategy or "NEAREST").upper(),
            "ordered_locations": [],
            "stop_count": 0,
            "estimated_distance": {"value": None, "unit": "坐标格", "note": "无可用库位坐标，距离不可用（不是0）"},
            "estimated_minutes": {"value": None, "unit": "分钟", "note": "无可用库位坐标，耗时不可用"},
            "congestion_factor": "无库位坐标，未估算",
            "device_availability": "无库位坐标，未估算",
            "method": "无可用库位坐标，未生成路径",
        }

    # 部分无效库位不得静默丢弃：单独记录并在结果中预警。
    dropped_codes = [code for code in dict.fromkeys(pick_codes) if code not in coords]
    points = [code for code in dict.fromkeys(pick_codes) if code in coords]
    if not points:
        # 空拣货库位时禁止 fallback 到 sorted(coords)[:5]：虚构路径与耗时会污染
        # 下游仿真 makespan/利用率，并让「无真实拣货任务」被误读成有效路径。
        error = (
            f"指定的 {len(pick_codes)} 个拣货库位均无可用坐标，未生成路径；请核对库位编码或坐标维护"
            if pick_codes else
            "未提供可定位的真实拣货库位（或库位占用为空），未生成路径与耗时；"
            "请先建立库存占用或生成拣货任务，禁止按库位编码排序虚构路径"
        )
        return {
            "ok": False,
            "error": error,
            "wave_no": wave_no or "全部待拣任务",
            "routing_strategy": str(routing_strategy or "NEAREST").upper(),
            "ordered_locations": [],
            "stop_count": 0,
        }
    anchor, anchor_note = _pick_zone_anchor(locations)
    strategy = str(routing_strategy or "NEAREST").upper()
    if strategy not in {"NEAREST", "S_SHAPE", "RETURN", "OPTIMIZED"}:
        strategy = "NEAREST"

    aisle_axis = str(cfg.get("aisle_axis", "col")).strip().lower()
    if aisle_axis not in {"row", "col"}:
        aisle_axis = "col"
    if strategy == "NEAREST":
        ordered, total_distance = _nearest_route(points, coords, anchor)
        method_note = (
            "启发式就近取货，未强制巷道单向遍历，可能存在局部回头路，"
            "建议结合前置区复核；拥堵和设备状态按配置权重处理"
        )
    elif strategy == "OPTIMIZED":
        max_iter = max(1, min(int(cfg.get("two_opt_max_iter", 100) or 100), 1000))
        ordered, total_distance = _optimized_route(points, coords, anchor, max_iter)
        method_note = (
            f"NEAREST 初始解 + 2-opt 局部改进（最多 {max_iter} 轮，启发式非全局最优，"
            "不强制巷道单向遍历）；拥堵和设备状态按配置权重处理"
        )
    else:
        ordered, total_distance = _aisle_route(
            points, coords, strategy, anchor=anchor, aisle_axis=aisle_axis
        )
        method_note = (
            f"布局感知巷道遍历（按{aisle_axis}分组巷道，组内顺序或蛇形前进），"
            "减少跨巷道回头；与 NEAREST 统一从锚点起算且全段采用欧氏距离；"
            "拥堵和设备状态按配置权重处理"
        )

    meters_per_grid = max(0.0, float(_dec(cfg.get("meters_per_grid", 0))))
    walk_speed = float(_dec(cfg.get("walk_speed_m_per_min", 60)))
    if walk_speed <= 0:
        walk_speed = 60.0
    pick_minutes_per_stop = max(0.0, float(_dec(cfg.get("pick_minutes_per_stop", 2))))
    congestion_weight = max(0.0, float(_dec(cfg.get("congestion_weight_per_task", 0))))
    congestion_max_extra = max(0.0, float(_dec(cfg.get("congestion_max_extra", 0.5))))
    idle_device_delay = max(0.0, float(_dec(cfg.get("idle_device_delay_minutes", 0))))

    density = defaultdict(int)
    for task in tasks:
        if task.target_location_id:
            density[task.target_location_id] += 1
    busy = sum(density.values())
    idle_devices = [device for device in (devices or []) if device.status != 1]

    congestion_multiplier = 1.0 + min(congestion_max_extra, busy * congestion_weight)
    device_delay_minutes = len(idle_devices) * idle_device_delay

    distance_info: dict[str, Any] = {
        "value": round(total_distance, 2),
        "unit": "坐标格",
        "note": "按库位行列格数计算的相对距离；未配置现场格距时为相对值，不是物理米数",
    }
    if meters_per_grid > 0:
        distance_m = total_distance * meters_per_grid
        distance_info["meters"] = {"value": round(distance_m, 2), "unit": "米"}
        distance_info["note"] = "按算法参数配置的实际格距换算，需现场标定"
        base_minutes = distance_m / walk_speed + len(ordered) * pick_minutes_per_stop
        time_basis = (
            f"距离(米)/步行速度{walk_speed:g} + 停留点数×{pick_minutes_per_stop:g}分钟"
        )
    else:
        # 未标定格距时的兜底系数配置化（评审 P1-4）：默认值保留 1.5/2 以兼容既有验收，
        # 现场可按格距/步速实测调整；仍明确标注为相对估算，不得冒充物理分钟。
        grid_minutes = max(0.0, float(_dec(cfg.get("uncalibrated_grid_minutes", 1.5))))
        stop_minutes = max(0.0, float(_dec(cfg.get("uncalibrated_pick_minutes_per_stop", 2))))
        base_minutes = total_distance * grid_minutes + len(ordered) * stop_minutes
        time_basis = (
            f"距离(坐标格)×{grid_minutes:g} + 停留点数×{stop_minutes:g}分钟；"
            "未标定格距，仅供相对比较"
        )

    estimated_minutes = base_minutes * congestion_multiplier + device_delay_minutes
    method_note += (
        f"；耗时公式：({time_basis})×拥堵系数{congestion_multiplier:.2f}"
        f"+非运行设备预占缓冲{device_delay_minutes:.1f}分钟"
        f"；{anchor_note}"
    )
    if active_filter_note:
        method_note += f"；{active_filter_note}"
    drop_warning = ""
    if dropped_codes:
        drop_warning = (
            f"{len(dropped_codes)} 个拣货库位不存在于库位表或无坐标，已从路径中剔除："
            f"{dropped_codes[:5]}{'…' if len(dropped_codes) > 5 else ''}"
        )
        method_note += f"；{drop_warning}"

    congestion_text = (
        f"当前任务快照 {busy} 条/当前快照；已按每任务 {congestion_weight:g} 计入耗时，"
        f"当前拥堵系数 {congestion_multiplier:.2f}"
        if congestion_weight > 0
        else f"当前任务快照 {busy} 条/当前快照；未配置时间权重，仅作风险提示，未计入耗时"
    )
    device_text = (
        f"非运行设备 {len(idle_devices)} 台；已按每台 {idle_device_delay:g} 分钟计入预占/绕行缓冲"
        "（保守假设：不代表等待所有设备恢复）"
        if idle_device_delay > 0
        else f"非运行设备 {len(idle_devices)} 台；未配置缓冲权重，仅作风险提示，未计入耗时"
    )

    return {
        "wave_no": wave_no or "全部待拣任务",
        "routing_strategy": strategy,
        "aisle_axis": aisle_axis,
        "ordered_locations": ordered,
        "stop_count": len(ordered),
        "estimated_distance": distance_info,
        "estimated_minutes": {"value": round(estimated_minutes, 1), "unit": "分钟"},
        "congestion_factor": congestion_text,
        "device_availability": device_text,
        "dropped_locations": dropped_codes,
        "warnings": [drop_warning] if drop_warning else [],
        "method": method_note,
    }


def _route_distance(
    ordered: list[str],
    coords: dict[str, tuple[float, float]],
    anchor: tuple[float, float],
) -> float:
    total = 0.0
    current = anchor
    for code in ordered:
        point = coords[code]
        total += hypot(point[0] - current[0], point[1] - current[1])
        current = point
    return total


def _optimized_route(
    points: list[str],
    coords: dict[str, tuple[float, float]],
    anchor: tuple[float, float],
    max_iter: int = 100,
) -> tuple[list[str], float]:
    """P2-1：NEAREST 初始解 + 2-opt 局部改进（欧氏同口径，启发式非全局最优）。"""
    ordered, total = _nearest_route(points, coords, anchor)
    count = len(ordered)
    if count < 4:
        return ordered, total
    for _ in range(max_iter):
        improved = False
        for i in range(count - 2):
            for j in range(i + 2, count):
                candidate = ordered[:i + 1] + ordered[i + 1:j + 1][::-1] + ordered[j + 1:]
                cand_total = _route_distance(candidate, coords, anchor)
                if cand_total + 1e-9 < total:
                    ordered, total = candidate, cand_total
                    improved = True
        if not improved:
            break
    return ordered, total


def _nearest_route(
    points: list[str],
    coords: dict[str, tuple[float, float]],
    anchor: tuple[float, float],
) -> tuple[list[str], float]:
    remaining = list(points)
    ordered: list[str] = []
    current = anchor
    total = 0.0
    while remaining:
        next_code = min(
            remaining,
            key=lambda code: hypot(coords[code][0] - current[0], coords[code][1] - current[1]),
        )
        step = hypot(coords[next_code][0] - current[0], coords[next_code][1] - current[1])
        total += step
        ordered.append(next_code)
        current = coords[next_code]
        remaining.remove(next_code)
    return ordered, total


def _aisle_route(
    points: list[str],
    coords: dict[str, tuple[float, float]],
    strategy: str,
    anchor: tuple[float, float] = (0.0, 0.0),
    aisle_axis: str = "col",
) -> tuple[list[str], float]:
    """巷道遍历路径（第 36 轮口径统一）。

    旧版三处失真：①未计入锚点到首点距离，使 S_SHAPE/RETURN 与 NEAREST 的总距离
    不可比（实测可虚减 53%）；②组内曼哈顿、巷道间欧氏混用；③巷道轴默认与
    wave._physical_diagnostics 的 row 轴相反。现统一从 anchor 起算、全段欧氏、
    巷道轴可由 aisle_axis 配置（row/col）。
    """
    lane_first = str(aisle_axis or "col").strip().lower() != "row"

    def to_local(point: tuple[float, float]) -> tuple[float, float]:
        row, col = point
        return (row, col) if lane_first else (col, row)

    aisles: dict[float, list[tuple[float, str]]] = defaultdict(list)
    for code in points:
        lane, aisle = to_local(coords[code])
        aisles[aisle].append((lane, code))
    ordered: list[str] = []
    total = 0.0
    current = to_local(anchor)
    for index, aisle in enumerate(sorted(aisles)):
        members = sorted(aisles[aisle], key=lambda item: item[0])
        if strategy == "S_SHAPE" and index % 2 == 1:
            members.reverse()

        first_lane, first_code = members[0]
        total += hypot(first_lane - current[0], aisle - current[1])
        ordered.append(first_code)

        for position in range(1, len(members)):
            prev_lane, _ = members[position - 1]
            lane, code = members[position]
            total += hypot(lane - prev_lane, 0.0)
            ordered.append(code)

        if strategy == "RETURN":
            total += hypot(members[0][0] - members[-1][0], 0.0)
        current = (members[-1][0], aisle) if strategy == "S_SHAPE" else (members[0][0], aisle)
    return ordered, total

