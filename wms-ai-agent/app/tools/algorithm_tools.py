from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Mapping

import yaml

from ..adapters.sql_adapter import SqlAdapter
from ..algorithms.params import (
    algorithm_meta,
    asrs_distance_guard,
    decision_time,
    load_algorithm_params,
    page_meta,
    reason_code,
    section as algorithm_section,
)
from ..algorithms.reslot import suggest_reslot
from ..algorithms.slotting import suggest_locations
from ..algorithms.wave import PRODUCTION_WAVE_STRATEGIES, evaluate_savings_demotion, suggest_waves
from ..analytics.objective import compare_wave_strategies
from ..audit.strategy_health import strategy_health_guard
from ..optimization.wave_exact import solve_wave_assignment
from ..domain.models import ToolResult
from .registry import ToolRegistry, ToolDefinition


_PARAMS_ROOT = Path(__file__).resolve().parents[2]
_PARAMS_PATH = _PARAMS_ROOT / "config" / "algorithm_params.yaml"
_CONTRACT_PATH = _PARAMS_ROOT / "config" / "algorithm_contract.yaml"


def params_contract_hash(data: Mapping[str, Any]) -> str:
    """与 scripts/check_algorithm_contract.py 完全一致的规范化 SHA-256 算法。"""
    payload = json.dumps(dict(data), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_params_contract() -> str | None:
    """P1 输入契约快照：算法工具入口复算实际注入参数哈希。

    与 algorithm_contract.yaml::algorithm_params_hash 比对；漂移或存在路径覆盖时返回拒绝原因，
    调用方必须 fail-closed 拒绝执行，不得用错误参数静默产出结果。
    """
    override = os.environ.get("WMS_ALGORITHM_PARAMS", "").strip()
    if override:
        return "算法参数路径被环境变量覆盖，无法通过输入契约快照校验，拒绝执行"
    try:
        contract = yaml.safe_load(_CONTRACT_PATH.read_text(encoding="utf-8")) or {}
        actual = yaml.safe_load(_PARAMS_PATH.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001
        return f"算法契约/参数文件不可读（{type(exc).__name__}），fail-closed 拒绝执行"
    expected = str((contract.get("algorithm_params_hash") if isinstance(contract, dict) else {}) or "")
    if not expected or params_contract_hash(actual) != expected:
        return "算法参数契约快照漂移（algorithm_params_hash 不匹配），拒绝执行并上报"
    return None


def _anchor(locations: list[Any]) -> tuple[tuple[float, float], str]:
    picking = [
        location
        for location in locations
        if location.zone_type == 2
        and location.row_no is not None
        and location.col_no is not None
    ]
    if picking:
        anchor = (
            sum(float(location.row_no) for location in picking) / len(picking),
            sum(float(location.col_no) for location in picking) / len(picking),
        )
        return anchor, "拣货区库区中心作为拣货口锚点"
    return (0.0, 0.0), "拣货口锚点缺失，取仓库坐标原点(0,0)近似"


def _affinity_from_movements(movements: list[Any], sku_locations: dict[int, str]) -> dict[int, set[str]]:
    cooccurrence: dict[str, set[int]] = defaultdict(set)
    for movement in movements:
        if movement.biz_no:
            cooccurrence[movement.biz_no].add(movement.sku_id)
    related: dict[int, set[int]] = defaultdict(set)
    for sku_ids in cooccurrence.values():
        if len(sku_ids) < 2:
            continue
        for sku_id in sku_ids:
            related[sku_id].update(sku_ids - {sku_id})
    affinity: dict[int, set[str]] = defaultdict(set)
    for sku_id, related_ids in related.items():
        for related_id in related_ids:
            code = sku_locations.get(related_id)
            if code:
                affinity[sku_id].add(code)
    return dict(affinity)


def _frequency_from_movements(movements: list[Any], days: int = 56) -> dict[int, Decimal]:
    counts: dict[int, int] = defaultdict(int)
    for movement in movements:
        if (movement.movement_type == "SALES_OUT" or movement.direction in {2, -1}) and movement.quantity:
            counts[movement.sku_id] += 1
    span = max(1, days)
    return {sku_id: Decimal(count) / Decimal(span) for sku_id, count in counts.items()}


def _missing_layer_quality(locations: list[Any], cfg: Mapping[str, Any]) -> dict[str, Any]:
    """第 51 轮 §3.4：缺层号比例结构化先验检查；超阈值升级为 high（与 blocking 同级）。"""
    master = (load_algorithm_params().get("master_data") or {})
    threshold = float(
        cfg.get("missing_layer_high_severity_pct")
        or master.get("missing_layer_high_severity_pct", 20.0)
    )
    # 第 52 轮 §3.5：阈值来源与标定状态从参数真源读取，未标定时必须显式提示
    threshold_source = str(cfg.get("missing_layer_high_severity_pct_source")
                           or master.get("missing_layer_high_severity_pct_source", "expert_guess"))
    threshold_calibrated = bool(cfg.get("missing_layer_high_severity_pct_calibrated")
                                if cfg.get("missing_layer_high_severity_pct_calibrated") is not None
                                else master.get("missing_layer_high_severity_pct_calibrated", False))
    threshold_note = "" if threshold_calibrated else f"（{threshold}% 阈值未校准，source={threshold_source}，属经验值）"
    base = {
        "missing": 0, "total": len(locations or []), "missing_pct": 0.0,
        "threshold_pct": threshold, "threshold_source": threshold_source,
        "threshold_calibrated": threshold_calibrated, "threshold_note": threshold_note,
        "severity": "none", "advice": None,
    }
    if not locations:
        return base
    if str(cfg.get("distance_model") or "").strip().lower() != "asrs_3d":
        return base
    if str(cfg.get("asrs_missing_layer_policy", "fail_closed")).strip().lower() != "fail_closed":
        return base
    missing = sum(1 for loc in locations if getattr(loc, "layer_no", None) is None)
    if not missing:
        return base
    pct = round(missing / len(locations) * 100, 1)
    high = pct > threshold
    return {
        "missing": missing,
        "total": len(locations),
        "missing_pct": pct,
        "threshold_pct": threshold,
        "threshold_source": threshold_source,
        "threshold_calibrated": threshold_calibrated,
        "threshold_note": threshold_note,
        "severity": "high" if high else "warning",
        "advice": (
            f"缺层号比例 {pct}% > {threshold}%，建议先补齐层号主数据，不要开启 asrs_3d"
            "（候选骤减可能导致建议数从 5 条降为 0 条；与 blocking 同级提示，不得按 0 层乐观近似）"
            + threshold_note
            if high else
            "请在 G-3 现场标定回放前补齐层号主数据（不得按 0 层乐观近似）" + threshold_note
        ),
    }


def _missing_layer_warning(locations: list[Any], cfg: Mapping[str, Any]) -> str:
    """第 50 轮 4.2 / 第 51 轮 §3.4：asrs_3d 主数据质量先验巡检警告。"""
    quality = _missing_layer_quality(locations, cfg)
    if quality["severity"] == "none":
        return ""
    text = (
        f"主数据质量先验：检测到 {quality['missing']}/{quality['total']} 个库位"
        f"（{quality['missing_pct']}%）缺 layer_no，"
        "asrs_3d + asrs_missing_layer_policy=fail_closed 下这些库位将被排除候选；"
    )
    if quality["severity"] == "high":
        return text + f"【高危·与 blocking 同级】{quality['advice']}"
    return text + quality["advice"]


def register_algorithm_tools(registry: ToolRegistry, adapter: SqlAdapter) -> ToolRegistry:

    def suggest_waves_tool(
        warehouse_code: str | None = None,
        max_orders_per_wave: int | None = None,
        strategy: str = "AUTO",
        local_search_iterations: int = 0,
    ) -> dict[str, Any]:
        try:
            drift = verify_params_contract()
            if drift:
                return ToolResult(ok=False, tool="suggest_waves", error=drift).model_dump()
            effective_strategy = str(strategy or "AUTO").upper()
            # P1-1：SEED 已废弃，仅保留算法层等价性诊断入口，生产工具拒绝。
            if effective_strategy == "SEED":
                return ToolResult(
                    ok=False, tool="suggest_waves",
                    error="SEED 策略已废弃（与 AUTO 排序键等价），生产仅支持 AUTO/SKU/CATEGORY/PRIORITY；"
                          "如需算法等价性诊断请直接调用算法层 suggest_waves",
                ).model_dump()
            as_of = decision_time()
            requested = warehouse_code or None
            orders = adapter.pending_outbound_orders(warehouse_code=requested)
            warnings: list[str] = []
            if not orders and requested:
                orders = adapter.pending_outbound_orders(warehouse_code=None)
                warnings.append(f"仓库编码 {requested} 未匹配到待成波订单，已按全部仓库查询")
            locations = adapter.list_locations(warehouse_code=None)
            coords = {
                location.code: (float(location.row_no), float(location.col_no))
                for location in locations
                if location.row_no is not None and location.col_no is not None
            }
            capacity = algorithm_section("wave")
            skipped: list[dict[str, Any]] = []
            effective_strategy = str(strategy or "AUTO").upper()
            # 第 50 轮：AUTO 改为元策略，同批订单按收益函数在 AUTO/SKU/PRIORITY 中在线选优，
            # 并把「AUTO 基线 vs 最优候选」的差距输出至 meta，杜绝「推荐 AUTO=最优」的误读。
            auto_comparison: dict[str, Any] | None = None
            selected_strategy = effective_strategy
            if effective_strategy == "AUTO" and orders:
                auto_comparison = compare_wave_strategies(
                    orders,
                    location_coords=coords,
                    capacity=capacity,
                    max_orders_per_wave=max_orders_per_wave,
                    local_search_iterations=int(local_search_iterations or 0),
                )
                selected_strategy = str(auto_comparison.get("selected_strategy") or "AUTO")
                if auto_comparison.get("comparable") and selected_strategy != "AUTO":
                    warnings.append(
                        f"AUTO 为稳健元策略而非每批最优：本批按当前未校准收益函数"
                        f"选择 {selected_strategy}"
                        f"（AUTO 基线 score={auto_comparison.get('auto_score')}，"
                        f"最优 score={auto_comparison.get('best_score')}，"
                        f"差 {auto_comparison.get('auto_vs_best_alternative_delta_pct')}%）；"
                        "权重尚未业务标定，须人工确认"
                    )
            # 1.3 在线策略健康守卫：必须在 suggest_waves 生成之前执行；
            # 若放在生成之后仅改 effective_strategy/selected_strategy，会输出
            # 「标称 AUTO 实则 SAVINGS 波次」的失真结果。
            health = strategy_health_guard(effective_strategy)
            if (
                effective_strategy == "SAVINGS"
                and health.get("restored_by_manual_review")
                and not health["force_demote"]
            ):
                warnings.append(
                    "SAVINGS 已凭业务签字与真实回测经人工复核入口恢复评估：仅作建议输出，"
                    "仍禁止自动审批且不参与 AUTO 默认推荐；真实在线连续劣化仍将强制回退 AUTO。"
                )
            if health["force_demote"] and health["status"] == "DEMOTED_CONSECUTIVE_DEGRADATION":
                warnings.append(health["reason"] + "（已强制回退 AUTO）")
                effective_strategy = "AUTO"
                selected_strategy = "AUTO"
            suggestions = suggest_waves(
                orders,
                location_coords=coords,
                max_orders_per_wave=max_orders_per_wave,
                strategy=selected_strategy,
                capacity=capacity,
                local_search_iterations=int(local_search_iterations or 0),
                skipped_out=skipped,
            )
            if skipped:
                needs_split = any("人工拆单" in str(row.get("reason", "")) for row in skipped)
                suffix = "含单订单自身超容量，需人工拆单" if needs_split else "最终未进入任何波次，请核对容量参数"
                warnings.append(f"{len(skipped)} 条订单最终未能分波，{suffix}")
            # P0-3：SAVINGS 已被合成数据证伪，强制警告并禁止自动审批（须人工逐条确认）。
            score_comparison: dict[str, Any] | None = None
            if effective_strategy == "SAVINGS":
                demotion = evaluate_savings_demotion({
                    "60": -5.1, "150": 18.1, "300": 14.4, "500": 6.0,
                })
                warnings.append(
                    "SAVINGS 已自动降级为「仅诊断策略」（实验/仅诊断，与 SEED 同等待遇，"
                    "不参与默认推荐）：仅优化物理距离，合成大样本下综合 score 劣于 AUTO "
                    "（150 单 +18.1% / 300 单 +14.4% / 500 单 +6.0%），"
                    f"连续 {demotion['max_consecutive_batches_over_threshold']} 批超过 "
                    f"{demotion['threshold_pct']:g}% 降级阈值；禁止自动审批，建议改用 AUTO。"
                    "是否仅适用于「节约步行优先、允许拆单/延迟」场景须业务签字，"
                    "不得由算法默认替客户做价值判断。"
                )
                # P1-1：显式 SAVINGS 必须强制返回与 AUTO 的同样本对照，防止只看距离被误导。
                auto_ref = suggest_waves(
                    orders, location_coords=coords,
                    max_orders_per_wave=max_orders_per_wave,
                    strategy="AUTO", capacity=capacity,
                    local_search_iterations=int(local_search_iterations or 0),
                )
                score_comparison = {
                    "baseline": "AUTO",
                    "candidate": "SAVINGS",
                    "auto_wave_count": len(auto_ref),
                    "savings_wave_count": len(suggestions),
                    "auto_total_location_status": [
                        item.location_status for item in auto_ref
                    ],
                    "savings_total_location_status": [
                        item.location_status for item in suggestions
                    ],
                    "auto_blocking_waves": [
                        item.wave_index for item in auto_ref
                        if (item.physical_diagnostics or {}).get("blocking")
                    ],
                    "savings_blocking_waves": [
                        item.wave_index for item in suggestions
                        if (item.physical_diagnostics or {}).get("blocking")
                    ],
                    "savings_demotion": demotion,
                    "note": "同批订单与容量参数对照；SAVINGS 相对 AUTO 的综合得分劣化已由合成大样本证伪，"
                            "已自动降级为仅诊断策略，仅供距离优先诊断，不得据此自动审批",
                }
            # P0-3：物理约束超限/未标定的波次标 blocking 并排除出建议中心白名单。
            blocking_waves = [
                item.wave_index for item in suggestions
                if (item.physical_diagnostics or {}).get("blocking")
            ]
            if blocking_waves:
                warnings.append(
                    f"波次 {blocking_waves} 因立库物理约束超限或未标定被标 blocking=true，"
                    "已排除出建议中心白名单，须现场标定/人工拆分"
                )
            return ToolResult(
                ok=True,
                tool="suggest_waves",
                data=[item.model_dump(mode="json") for item in suggestions],
                count=len(suggestions),
                meta=page_meta(
                    len(suggestions), len(suggestions),
                    requires_confirmation=True,
                    note="只读建议草稿，需人工确认后才可在业务系统成波；AUTO 为稳健元策略，非业务成本最优",
                    orders_considered=len(orders),
                    strategy=effective_strategy,
                    selected_strategy=selected_strategy,
                    skipped_orders=skipped[:20],
                    warnings=warnings,
                    blocking_waves=blocking_waves,
                    production_strategies=list(PRODUCTION_WAVE_STRATEGIES),
                    score_comparison=score_comparison,
                    auto_vs_best_alternative=(
                        {k: v for k, v in auto_comparison.items() if k != "suggestions"}
                        if auto_comparison is not None else None
                    ),
                    # P1-2/P1-3/P1-4：权重口径可观测 + 禁止跨批比 score + 合成数据边界
                    objective_weights=(
                        auto_comparison.get("weights") if auto_comparison is not None else None
                    ),
                    cross_batch_score_comparison_forbidden=True,
                    synthetic_evidence_notice="合成数据只证明框架弹性，不是客户精度承诺",
                    # 语义限定：本字段仅表示「允许进入人工审批队列」，绝不是自动审批/自动执行授权；
                    # requires_confirmation=true 恒定，行为层 auto_approval_allowed 亦恒为 false。
                    # SAVINGS 被证伪或 blocking 波次时连审批队列也不进入。
                    auto_approve_allowed=effective_strategy != "SAVINGS" and not blocking_waves and not health["force_demote"],
                    strategy_health_guard=health,
                    as_of=as_of.isoformat(),
                    reason_code=reason_code(len(suggestions), no_data=not orders),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="suggest_waves", error=str(exc)).model_dump()

    def suggest_locations_tool(
        sku_code: str,
        quantity: int = 1,
        strategy: str = "AUTO",
        top_n: int = 5,
        warehouse_code: str | None = None,
    ) -> dict[str, Any]:
        try:
            drift = verify_params_contract()
            if drift:
                return ToolResult(ok=False, tool="suggest_locations", error=drift).model_dump()
            as_of = decision_time()
            skus = adapter.list_skus(sku_code=sku_code, limit=5)
            if not skus:
                return ToolResult(
                    ok=True,
                    tool="suggest_locations",
                    data=[],
                    count=0,
                    meta=algorithm_meta(
                        warning=f"未找到物料 {sku_code}",
                        as_of=as_of.isoformat(),
                        reason_code="no_data",
                    ),
                ).model_dump()
            sku = skus[0]
            locations = adapter.list_locations(warehouse_code=warehouse_code or None)
            occupancy = adapter.location_occupancy()
            all_skus = adapter.list_skus(limit=500)
            anchor, anchor_note = _anchor(locations)
            location_codes = {location.id: location.code for location in locations}
            sku_locations: dict[int, str] = {}
            for item in occupancy:
                code = location_codes.get(item.location_id)
                if code:
                    sku_locations.setdefault(item.sku_id, code)
            movements = adapter.analysis_movements(
                since=as_of - timedelta(weeks=8)
            )
            affinity = _affinity_from_movements(movements, sku_locations)
            frequency = _frequency_from_movements(movements)
            rejected: list[dict[str, Any]] = []
            guard = asrs_distance_guard(algorithm_section("slotting"), locations)
            suggestions = suggest_locations(
                sku,
                locations,
                occupancy,
                quantity=int(quantity or 1),
                strategy=str(strategy or "AUTO").upper(),
                top_n=int(top_n or 5),
                anchor=anchor,
                has_batch=adapter.batch_available(sku.code),
                sku_categories={item.id: item.category_id for item in all_skus},
                affinity_locations=affinity,
                order_frequency=frequency,
                params=algorithm_section("slotting"),
                rejected_out=rejected,
            )
            # P0-A：fail-closed 空列表不是「0 个可用库位」，必须显式携带诊断码与提示。
            fail_closed = bool(guard["fail_closed"])
            fail_closed_notice = (
                "未标定多层立库垂直代价，已拒绝输出库位建议（不是 0 个可用库位）；"
                "请先通过 POST /calibration 完成现场标定后重新提问"
                if fail_closed else ""
            )
            layer_section = algorithm_section("slotting")
            layer_warning = _missing_layer_warning(locations, layer_section)
            layer_quality = _missing_layer_quality(locations, layer_section)
            meta_warnings = (
                ([f"{len(rejected)} 个库位因超重/超容积/状态不可用被一票否决"] if rejected else [])
                + guard["warnings"]
                + ([fail_closed_notice] if fail_closed_notice else [])
                + ([layer_warning] if layer_warning else [])
            )
            # 第 58 轮 P0-C：显式 warn 回退时仍产出平面诊断参考，但逐条标 blocking，
            # 主链路据此排除出建议中心并触发前端红色阻断块，禁止审批执行。
            asrs_blocking = bool(guard.get("blocking"))
            rows = [item.model_dump(mode="json") for item in suggestions]
            if asrs_blocking:
                for row in rows:
                    row["physical_diagnostics"] = {
                        "blocking": True,
                        "suggestion_center_whitelisted": False,
                        "auto_approve_allowed": False,
                        "data_source": guard["data_source"],
                        "warnings": guard["warnings"],
                    }
            return ToolResult(
                ok=True,
                tool="suggest_locations",
                data=rows,
                count=len(suggestions),
                meta=page_meta(
                    len(suggestions), len(suggestions),
                    anchor_assumption=anchor_note,
                    requires_confirmation=True,
                    note="只读建议，不上架、不回写库位",
                    strategy=str(strategy or "AUTO").upper(),
                    rejected_locations=rejected[:20],
                    data_source=guard["data_source"],
                    distance_model=guard["effective_distance_model"],
                    fail_closed=fail_closed,
                    not_zero_candidates=fail_closed,
                    blocking=asrs_blocking,
                    suggestion_center_whitelisted=not asrs_blocking,
                    auto_approve_allowed=not asrs_blocking,
                    warnings=meta_warnings,
                    missing_layer_quality=(
                        layer_quality if layer_quality["severity"] != "none" else None
                    ),
                    as_of=as_of.isoformat(),
                    reason_code=(
                        "asrs_distance_uncalibrated" if fail_closed
                        else reason_code(
                            len(suggestions), no_data=not locations, all_zero=bool(rejected) and not suggestions
                        )
                    ),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="suggest_locations", error=str(exc)).model_dump()

    def suggest_reslot_tool(
        warehouse_code: str | None = None,
        top_n: int = 5,
        weeks: int = 8,
    ) -> dict[str, Any]:
        try:
            drift = verify_params_contract()
            if drift:
                return ToolResult(ok=False, tool="suggest_reslot", error=drift).model_dump()
            as_of = decision_time()
            since = as_of - timedelta(weeks=int(weeks or 8))
            movements = adapter.analysis_movements(since=since)
            
            locations = adapter.list_locations(warehouse_code=warehouse_code or None)
            if warehouse_code and not locations:
                locations = adapter.list_locations()
            skus = adapter.list_skus(limit=500)
            anchor, anchor_note = _anchor(locations)
            occupancy = adapter.location_occupancy()
            location_codes = {location.id: location.code for location in locations}
            sku_locations: dict[int, str] = {}
            for item in occupancy:
                code = location_codes.get(item.location_id)
                if code:
                    sku_locations.setdefault(item.sku_id, code)
            result = suggest_reslot(
                movements,
                skus,
                locations,
                top_n=int(top_n or 5),
                anchor=anchor,
                anchor_note=anchor_note,
                sku_locations=sku_locations,
                sku_categories={sku.id: sku.category_id for sku in skus},
                params=algorithm_section("reslot"),
            )
            layer_section = algorithm_section("reslot")
            layer_warning = _missing_layer_warning(locations, layer_section)
            layer_quality = _missing_layer_quality(locations, layer_section)
            asrs_guard = asrs_distance_guard(layer_section, locations)
            asrs_blocking = bool(asrs_guard.get("blocking"))
            payload = result.model_dump(mode="json")
            if asrs_blocking:
                for row in payload.get("suggestions") or []:
                    if isinstance(row, dict):
                        row["physical_diagnostics"] = {
                            "blocking": True,
                            "suggestion_center_whitelisted": False,
                            "auto_approve_allowed": False,
                            "data_source": asrs_guard["data_source"],
                            "warnings": asrs_guard["warnings"],
                        }
            return ToolResult(
                ok=True,
                tool="suggest_reslot",
                data=payload,
                meta=algorithm_meta(
                    requires_confirmation=True,
                    data_source=asrs_guard["data_source"],
                    blocking=asrs_blocking,
                    suggestion_center_whitelisted=not asrs_blocking,
                    auto_approve_allowed=not asrs_blocking,
                    note="只读建议，需人工复核后再移库",
                    warning=layer_warning or None,
                    missing_layer_quality=(
                        layer_quality if layer_quality["severity"] != "none" else None
                    ),
                    as_of=as_of.isoformat(),
                    reason_code=reason_code(1, no_data=not movements),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="suggest_reslot", error=str(exc)).model_dump()

    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="suggest_waves",
            description="为待成波出库订单生成波次组合建议（同仓、SKU重合、同类目、优先级、就近库位、容量硬约束）；生产支持 AUTO/SKU/CATEGORY/PRIORITY；SAVINGS 已自动降级为仅诊断策略（实验/仅诊断，强制 warning + AUTO 对照、禁止自动审批），SEED 已废弃仅后端兼容；输出 weights.max_urgent_count/uncovered_weight_mode/weight_floor_applied，禁止跨批直接比 score；只读草稿，需人工确认。",
            parameters={
                "type": "object",
                "properties": {
                    "warehouse_code": {"type": "string", "description": "真实仓库编码；未明确指定时不要填写，禁止编造"},
                    "max_orders_per_wave": {"type": "integer", "description": "每波最多订单数，默认5"},
                    "strategy": {"type": "string", "enum": ["AUTO", "SKU", "CATEGORY", "PRIORITY", "SAVINGS", "SEED"], "description": "生产策略：AUTO/SKU/CATEGORY/PRIORITY（默认AUTO）；SAVINGS 仅显式距离优先诊断并强制返回 AUTO 对照；SEED 已废弃不可用"},
                    "local_search_iterations": {"type": "integer", "description": "SEED策略的SHIFT局部搜索迭代次数，默认0"},
                },
                "required": [],
            },
        ),
        suggest_waves_tool,
    )
    def optimize_wave_assignment_tool(
        warehouse_code: str | None = None,
        time_limit_seconds: float | None = None,
        seed: int | None = None,
    ) -> dict[str, Any]:
        """第93轮：有界精确波次组合求解（可行解 + 下界 + gap + 约束违反审计），只读不自动成波。"""
        try:
            drift = verify_params_contract()
            if drift:
                return ToolResult(ok=False, tool="optimize_wave_assignment", error=drift).model_dump()
            orders = adapter.pending_outbound_orders(warehouse_code=warehouse_code or None)
            locations = adapter.list_locations(warehouse_code=None)
            coords_by_code = {
                location.code: (float(location.row_no), float(location.col_no))
                for location in locations
                if location.row_no is not None and location.col_no is not None
            }
            items: list[dict[str, Any]] = []
            for order in orders:
                lines = order.lines or []
                first_code = next((line.location_code for line in lines if line.location_code), None)
                items.append({
                    "order_no": order.order_no,
                    "quantity": sum((abs(line.quantity) for line in lines), Decimal("0")),
                    "volume_cm3": sum((abs(line.volume_cm3) for line in lines), Decimal("0")),
                    "weight_kg": sum((abs(line.weight_kg) for line in lines), Decimal("0")),
                    "skus": [str(line.sku_id) for line in lines if line.sku_id],
                    "coords": coords_by_code.get(first_code),
                })
            solution = solve_wave_assignment(
                items,
                algorithm_section("wave"),
                time_limit_seconds=time_limit_seconds,
                seed=seed,
                evidence_layer="L1",
            )
            warnings = [
                "L1 基准口径：仅给出可行解、可证明下界、最优性 gap 与约束违反审计；"
                "不构成现场精度或收益承诺，decision_usable 恒 false。",
            ]
            if not solution["optimality_claim"]:
                warnings.append(
                    f"未取得零 gap 证明（gap={solution['optimality_gap']}，"
                    f"backend={solution['solver_backend']}），只可按有界近似解披露，禁止宣称最优。"
                )
            if solution["constraint_violations"]:
                warnings.append(f"约束审计发现 {len(solution['constraint_violations'])} 项违反，禁止采纳该解")
            return ToolResult(
                ok=bool(solution["feasible"]),
                tool="optimize_wave_assignment",
                data=solution,
                meta=algorithm_meta(
                    requires_confirmation=True,
                    as_of=decision_time().isoformat(),
                    orders_considered=len(orders),
                    evidence_layer="L1",
                    decision_usable=False,
                    solver_backend=solution["solver_backend"],
                    optimality_claim=solution["optimality_claim"],
                    replay_attribution=solution["replay_attribution"],
                    warnings=warnings,
                    reason_code=reason_code(len(orders), no_data=not orders),
                ),
            ).model_dump()
        except Exception as exc:  # noqa: BLE001
            return ToolResult(ok=False, tool="optimize_wave_assignment", error=str(exc)).model_dump()

    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="optimize_wave_assignment",
            description="有界精确波次组合求解：输出可行解、可证明下界、最优性 gap、约束违反审计与求解器版本/参数归因；白名单固定版本 CP-SAT/MILP 可选，缺失显式降级纯标准库分支定界；L1 只读披露，需人工确认，不自动成波。",
            parameters={
                "type": "object",
                "properties": {
                    "warehouse_code": {"type": "string", "description": "真实仓库编码；未明确指定时不要填写，禁止编造"},
                    "time_limit_seconds": {"type": "number", "description": "求解时间上限秒，0.1~5，默认2", "soft_minimum": 0.1, "soft_maximum": 5.0},
                    "seed": {"type": "integer", "description": "固定随机种子，默认42"},
                },
                "required": [],
            },
        ),
        optimize_wave_assignment_tool,
    )
    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="suggest_locations",
            description="为指定物料推荐候选库位（NEAREST/COI、承重容积硬否决、同类聚集、关联规则；批次效期仅提示、未接入到期排序）；只读建议，不上架。",
            parameters={
                "type": "object",
                "properties": {
                    "sku_code": {"type": "string", "description": "物料编码或名称"},
                    "quantity": {"type": "integer", "description": "数量，默认1"},
                    "strategy": {"type": "string", "enum": ["AUTO", "NEAREST", "WEIGHT", "VOLUME", "CATEGORY", "COI"], "description": "策略：AUTO/NEAREST/WEIGHT/VOLUME/CATEGORY/COI，默认AUTO"},
                    "top_n": {"type": "integer", "description": "返回条数，默认5"},
                    "warehouse_code": {"type": "string", "description": "真实仓库编码；未明确指定时不要填写，禁止编造"},
                },
                "required": ["sku_code"],
            },
        ),
        suggest_locations_tool,
    )
    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="suggest_reslot",
            description="基于近8周流水做热度ABC与共现分析，给出货位调整建议及物理距离/综合得分双指标收益；只读。",
            parameters={
                "type": "object",
                "properties": {
                    "warehouse_code": {"type": "string", "description": "真实仓库编码；未明确指定时不要填写，禁止编造"},
                    "top_n": {"type": "integer", "description": "建议条数，默认5"},
                    "weeks": {"type": "integer", "description": "分析窗口周数，默认8"},
                },
                "required": [],
            },
        ),
        suggest_reslot_tool,
    )
    return registry
