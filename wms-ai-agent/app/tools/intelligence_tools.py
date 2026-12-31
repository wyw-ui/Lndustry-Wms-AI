from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Sequence

from ..adapters.sql_adapter import SqlAdapter, _offline_sample_db_mode
from ..algorithms.params import (
    algorithm_meta,
    decision_time,
    page_meta,
    reason_code,
    section as algorithm_section,
)
from ..algorithms.forecast_quality import apply_degradation, evaluate_forecast_quality
from ..algorithms.intermittent import method_comparison_matrix
from ..forecast.cqr_aci_backend import cqr_aci_interval_backend
from ..optimization.solver_policy import load_solver_policy
from ..forecast.interval_calibration import calibrate_conformal_interval
from ..forecast.ml_forecast import backtest_and_forecast
from ..algorithms.intelligence import (
    _is_outbound,
    detect_anomalies,
    forecast_demand,
    forecast_labor,
    predict_fulfillment_risk,
    predict_maintenance,
    predict_stockout,
    suggest_pick_path,
    suggest_replenishment,
    suggest_transfer,
)
from ..domain.models import ToolResult
from .registry import ToolDefinition, ToolRegistry


def _movements(adapter: SqlAdapter, as_of: datetime, weeks: int = 8) -> list[Any]:
    return adapter.analysis_movements(since=as_of - timedelta(weeks=weeks))


def _ml_movements(
    adapter: SqlAdapter,
    as_of: datetime,
    ml_cfg: dict[str, Any],
    base_movements: list[Any],
    base_weeks: int = 8,
) -> list[Any]:
    """ML 对照模型按日历跨度判定样本量（训练+留出默认 45+14=59 天），
    超过基线 8 周窗口时单独拉长流水窗口，避免永远 insufficient。"""
    try:
        min_train = max(28, int(ml_cfg.get("min_train_days", 45) or 45))
        holdout = max(7, int(ml_cfg.get("holdout_days", 14) or 14))
    except (TypeError, ValueError):
        min_train, holdout = 45, 14
    required_weeks = (min_train + holdout + 7 + 6) // 7
    if required_weeks <= base_weeks:
        return base_movements
    return _movements(adapter, as_of, weeks=required_weeks)


def _intermittent_series(movements: list[Any], as_of: datetime) -> dict[str, list[float]]:
    """按 SKU 汇总含零出库日的日序列，供方法对比矩阵使用（工具层纯计算）。"""
    from collections import defaultdict

    from ..algorithms.intelligence import _is_outbound

    by_sku: dict[int, dict[Any, float]] = defaultdict(dict)
    codes: dict[int, str] = {}
    for movement in movements:
        if not _is_outbound(movement) or not movement.occurred_at:
            continue
        if movement.occurred_at.date() > as_of.date():
            continue
        code = movement.sku_code or movement.sku_name or str(movement.sku_id)
        codes.setdefault(movement.sku_id, code)
        day = movement.occurred_at.date()
        by_sku[movement.sku_id][day] = by_sku[movement.sku_id].get(day, 0.0) + abs(float(movement.quantity))
    result: dict[str, list[float]] = {}
    for sku_id, daily in by_sku.items():
        if not daily:
            continue
        ordered = sorted(daily.items())
        first, last = ordered[0][0], ordered[-1][0]
        span = (last - first).days + 1
        result[codes[sku_id]] = [daily.get(first + timedelta(days=offset), 0.0) for offset in range(span)]
    return result


def _quality_gated_forecasts(
    movements: list[Any],
    selected: str | None,
    days: int,
    as_of: datetime,
    forecast_cfg: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """所有消费点预测的工具共用的质量关口。

    未通过留出回测或精度不达标时由 apply_degradation 降级为历史日均 + 波动提示，
    并逐行标 decision_usable=false；禁止未经质量判定的点预测进入补货/调拨/缺货建议。
    """
    result = forecast_demand(
        movements, selected, days=days, params=forecast_cfg, as_of=as_of
    )
    quality = evaluate_forecast_quality(movements, as_of, params=forecast_cfg)
    return apply_degradation(result, quality, movements, as_of), quality


def _pick_sku(adapter: SqlAdapter, sku_code: str | None, movements: list[Any]) -> str | None:
    if sku_code:
        return sku_code
    counts: dict[str, int] = {}
    for movement in movements:
        code = movement.sku_code or movement.sku_name
        if code:
            counts[code] = counts.get(code, 0) + 1
    return max(counts, key=counts.get) if counts else None


def _daily_outbound_series(
    movements: Sequence[Any],
    selected: str | None,
    as_of: datetime,
) -> list[float]:
    """按物料聚合成真实日出库序列（不补零、不虚构日期，供区间校准只读消费）。"""
    daily: dict[Any, float] = {}
    for movement in movements:
        if not _is_outbound(movement) or not movement.occurred_at:
            continue
        code = movement.sku_code or movement.sku_name or str(movement.sku_id)
        if selected is not None and str(code) != str(selected):
            continue
        day = movement.occurred_at.date()
        if day > as_of.date():
            continue
        daily[day] = daily.get(day, 0.0) + abs(float(movement.quantity))
    return [daily[day] for day in sorted(daily)]


def register_intelligence_tools(registry: ToolRegistry, adapter: SqlAdapter) -> ToolRegistry:
    def forecast_demand_tool(sku_code: str | None = None, days: int = 7) -> dict[str, Any]:
        try:
            as_of = decision_time()
            movements = _movements(adapter, as_of)
            selected = _pick_sku(adapter, sku_code, movements)
            forecast_cfg = algorithm_section("forecast")
            result, quality = _quality_gated_forecasts(
                movements, selected, int(days if days is not None else 7), as_of, forecast_cfg
            )

            # ML 对照模型（默认启用）：与基线并列输出，现场按 MAPE 选择主模型。
            ml_results: dict[str, Any] = {}
            ml_cfg = forecast_cfg.get("ml") or {}
            if bool(ml_cfg.get("enabled", True)) and result:
                ml_movements = _ml_movements(adapter, as_of, ml_cfg, movements)
                for row in result[:10]:
                    try:
                        ml = backtest_and_forecast(
                            ml_movements, int(row["sku_id"]), as_of,
                            horizon_days=int(row.get("horizon_days") or days or 7),
                            factor_cfg=forecast_cfg.get("external_factors"),
                            model_cfg=ml_cfg,
                        )
                        ml_results[str(row.get("sku_code") or row["sku_id"])] = ml
                    except Exception as exc:  # noqa: BLE001
                        ml_results[str(row.get("sku_code") or row["sku_id"])] = {
                            "status": "error", "error": str(exc)
                        }
            # 第 49 轮：留出期有真实出库但无预测行的 SKU 必须显式输出 unpredicted 行，
            # 不得静默丢（否则覆盖率缺口只存在于报告文字，契约消费方看不到）。
            # 前置而不是追加在尾部：否则 result[:10] 会把全部 unpredicted 行截掉，
            # 造成「count 含缺口、data 却看不到缺口」的口径分叉。
            gap_rows: list[dict[str, Any]] = []
            for gap in (quality.get("unpredicted_skus") or []):
                gap_rows.append({
                    "sku_id": gap.get("sku_id"),
                    "sku_code": gap.get("sku_code"),
                    "horizon_days": gap.get("horizon_days"),
                    "forecast_qty": None,
                    "actual_holdout_qty": gap.get("actual_holdout_qty"),
                    "confidence": "low",
                    "decision_usable": False,
                    "degraded": True,
                    "unpredicted": True,
                    "reason": gap.get("reason"),
                    "method_display": (
                        f"留出验证期有真实出库但训练期信号不足，未生成预测行（{gap.get('reason')}）；"
                        "显式标 unpredicted=true、decision_usable=false，不得按 0 需求静默处理。"
                    ),
                })
            result = gap_rows + result
            returned = min(len(result), 10)
            # P0-2（可选增强）：间歇需求方法对比矩阵，仅当 forecast.intermittent_matrix.enabled
            # 开启时计算，输出到 meta 供现场按 SKU 档位选方法；不改变主预测值。
            intermittent_matrix: dict[str, Any] | None = None
            im_cfg = forecast_cfg.get("intermittent_matrix") or {}
            if bool(im_cfg.get("enabled", False)):
                try:
                    intermittent_matrix = method_comparison_matrix(
                        _intermittent_series(movements, as_of), cfg=im_cfg
                    )
                except Exception as exc:  # noqa: BLE001
                    intermittent_matrix = {"status": "error", "error": str(exc)}
            # 第99轮：CQR+ACI 可选区间后端，默认关闭；仅在显式开启时另取 ≥16 周真实
            # 流水构建日观察序列，经统计功效与稀疏尺度门禁，结果只进 meta 诊断，
            # 绝不覆盖主预测区间、decision_usable 或 split conformal 契约。
            solver_policy = load_solver_policy()
            cqr_cfg = solver_policy.get("cqr_aci_interval_backend") or {}
            if bool(cqr_cfg.get("enabled", False)):
                try:
                    long_movements = adapter.analysis_movements(since=as_of - timedelta(weeks=16))
                    origin = "offline_sample" if _offline_sample_db_mode() else "real_execution"
                    cqr_backend = cqr_aci_interval_backend(
                        _daily_outbound_series(long_movements, selected, as_of),
                        enabled=True,
                        dataset_origin=origin,
                        policy=solver_policy,
                    )
                except Exception as exc:  # noqa: BLE001
                    cqr_backend = {
                        "backend_status": "error", "interval_usable": False,
                        "decision_usable": False, "error": str(exc),
                    }
            else:
                cqr_backend = cqr_aci_interval_backend([], enabled=False, dataset_origin="unknown")
            return ToolResult(
                ok=True,
                tool="forecast_demand",
                data=result[:10],
                count=len(result),
                meta=page_meta(
                    len(result), returned,
                    sku_filter=selected,
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    reason_code=reason_code(len(result), no_data=not movements),
                    forecast_quality=quality,
                    ml_baseline_comparison=ml_results,
                    intermittent_method_matrix=intermittent_matrix,
                    cqr_aci_interval_backend=cqr_backend,
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="forecast_demand", error=str(exc)).model_dump()

    def predict_stockout_tool(
        sku_code: str | None = None, horizon_days: int = 14
    ) -> dict[str, Any]:
        try:
            as_of = decision_time()
            movements = _movements(adapter, as_of)
            selected = _pick_sku(adapter, sku_code, movements)
            forecasts, quality = _quality_gated_forecasts(
                movements, selected, horizon_days, as_of, algorithm_section("forecast")
            )
            result = predict_stockout(
                forecasts,
                adapter.query_inventory(limit=200),
                adapter.stock_warnings(),
                horizon_days=int(horizon_days if horizon_days is not None else 14),
                receipts=adapter.inbound_receipts(),
                # 风险阈值（risk_high_days/risk_medium_days）在 forecast 段，在途参数在 inbound 段
                params={**algorithm_section("forecast"), **algorithm_section("inbound")},
                as_of=as_of,
            )
            returned = min(len(result), 10)
            return ToolResult(
                ok=True,
                tool="predict_stockout",
                data=result[:10],
                count=len(result),
                meta=page_meta(
                    len(result), returned,
                    sku_filter=selected,
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    source_inventory_limit=200,
                    basis="需求预测 + 可用库存 + 在途入库 + 预警阈值",
                    forecast_quality=quality,
                    decision_usable=bool(quality.get("decision_usable")),
                    reason_code=reason_code(len(result), no_data=not movements),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="predict_stockout", error=str(exc)).model_dump()

    def suggest_replenishment_tool(
        sku_code: str | None = None, warehouse_code: str | None = None
    ) -> dict[str, Any]:
        try:
            as_of = decision_time()
            movements = _movements(adapter, as_of)
            selected = _pick_sku(adapter, sku_code, movements)
            forecasts, quality = _quality_gated_forecasts(
                movements, selected, 14, as_of, algorithm_section("forecast")
            )
            inventory = adapter.query_inventory(
                warehouse_code=warehouse_code or None, limit=200
            )
            replenishment_cfg = algorithm_section("replenishment")
            # P0-3（可选增强）：注入统计学安全库存配置；如配置启用但未给 demand_stddev，
            # 从历史出库日序列按 SKU 分别计算标准差并注入（不能用跨 SKU 平均值，
            # 否则低销量 SKU 会套用高销量 SKU 的波动率）；无历史的 SKU 由算法内部用 CV 兜底并披露。
            ss_cfg = dict(replenishment_cfg.get("safety_stock") or {})
            if ss_cfg.get("enabled") and not ss_cfg.get("demand_stddev"):
                import statistics

                series = _intermittent_series(movements, as_of)
                sigma_by_sku = {
                    code: float(statistics.pstdev(values))
                    for code, values in series.items()
                    if len(values) >= 2
                }
                if sigma_by_sku:
                    ss_cfg["demand_stddev_by_sku"] = sigma_by_sku
            result = suggest_replenishment(
                forecasts,
                inventory,
                adapter.stock_warnings(),
                lead_time_days=int(
                    replenishment_cfg.get("lead_time_days", 3)
                ),
                receipts=adapter.inbound_receipts(),
                params={
                    **algorithm_section("inbound"),
                    "cross_warehouse_shortage_policy": replenishment_cfg.get(
                        "cross_warehouse_shortage_policy", "max_gap"
                    ),
                    "safety_stock": ss_cfg,
                },
                as_of=as_of,
            )
            returned = min(len(result), 10)
            all_zero = bool(result) and all(
                Decimal(str(row.get("suggested_qty", 0))) <= 0 for row in result
            )
            return ToolResult(
                ok=True,
                tool="suggest_replenishment",
                data=result[:10],
                count=len(result),
                meta=page_meta(
                    len(result), returned,
                    sku_filter=selected,
                    warehouse_filter=warehouse_code,
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    source_inventory_limit=200,
                    basis="需求预测 + 可用库存 + 同物料在途入库 + 预警阈值",
                    forecast_quality=quality,
                    decision_usable=bool(quality.get("decision_usable")),
                    reason_code=reason_code(
                        len(result), no_data=not movements, all_zero=all_zero
                    ),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="suggest_replenishment", error=str(exc)).model_dump()

    def suggest_transfer_tool(sku_code: str | None = None) -> dict[str, Any]:
        try:
            as_of = decision_time()
            movements = _movements(adapter, as_of)
            selected = _pick_sku(adapter, sku_code, movements)
            forecasts, quality = _quality_gated_forecasts(
                movements, selected, 14, as_of, algorithm_section("forecast")
            )
            result = suggest_transfer(
                adapter.query_inventory(limit=200),
                adapter.task_records(),
                adapter.stock_warnings(),
                sku_code=sku_code or None,
                forecasts=forecasts,
                params={
                    **algorithm_section("transfer"),
                    "inbound": algorithm_section("inbound"),
                },
                receipts=adapter.inbound_receipts(),
                as_of=as_of,
            )
            returned = min(len(result), 10)
            return ToolResult(
                ok=True,
                tool="suggest_transfer",
                data=result[:10],
                count=len(result),
                meta=page_meta(
                    len(result), returned,
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    source_inventory_limit=200,
                    basis="库存快照 + 同物料在途入库 + 未带物料任务提示",
                    forecast_quality=quality,
                    decision_usable=bool(quality.get("decision_usable")),
                    reason_code=reason_code(len(result), no_data=not movements),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="suggest_transfer", error=str(exc)).model_dump()

    def forecast_labor_tool(warehouse_code: str | None = None, days: int = 7) -> dict[str, Any]:
        try:
            as_of = decision_time()
            orders = adapter.fulfillment_orders(warehouse_code or None)
            tasks = adapter.task_records(warehouse_code or None)
            result = forecast_labor(
                orders,
                tasks,
                warehouse_code=warehouse_code or None,
                days=int(days if days is not None else 7),
                params=algorithm_section("labor"),
                as_of=as_of,
            )
            return ToolResult(
                ok=True,
                tool="forecast_labor",
                data=result,
                meta=algorithm_meta(
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    reason_code=reason_code(1, no_data=not orders and not tasks),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="forecast_labor", error=str(exc)).model_dump()

    def detect_anomalies_tool(warehouse_code: str | None = None) -> dict[str, Any]:
        try:
            as_of = decision_time()
            receipts = adapter.inbound_receipts()
            checks = adapter.check_results()
            tasks = adapter.task_records(warehouse_code or None)
            if warehouse_code:
                receipts = [r for r in receipts if r.warehouse_code == warehouse_code]
                checks = [c for c in checks if c.warehouse_code == warehouse_code]
            result = detect_anomalies(
                receipts, checks, tasks, params=algorithm_section("anomaly")
            )
            returned = min(len(result), 30)
            return ToolResult(
                ok=True,
                tool="detect_anomalies",
                data=result[:30],
                count=len(result),
                meta=page_meta(
                    len(result), returned,
                    warehouse_filter=warehouse_code,
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    reason_code=reason_code(
                        len(result), no_data=not (receipts or checks or tasks)
                    ),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="detect_anomalies", error=str(exc)).model_dump()

    def predict_fulfillment_risk_tool(
        order_no: str | None = None, warehouse_code: str | None = None
    ) -> dict[str, Any]:
        try:
            as_of = decision_time()
            orders = adapter.fulfillment_orders(warehouse_code or None)
            if order_no:
                matched = [order for order in orders if order.order_no == order_no]
                warnings: list[str] = []
                if not matched:
                    warnings.append(f"未找到订单 {order_no}，已按全部订单评估")
                    matched = orders
            else:
                matched = orders
                warnings = []
            result = predict_fulfillment_risk(
                matched, params=algorithm_section("fulfillment")
            )
            returned = min(len(result), 20)
            return ToolResult(
                ok=True,
                tool="predict_fulfillment_risk",
                data=result[:20],
                count=len(result),
                meta=page_meta(
                    len(result), returned,
                    warnings=warnings,
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    reason_code=reason_code(len(result), no_data=not orders),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="predict_fulfillment_risk", error=str(exc)).model_dump()

    def predict_maintenance_tool(device_id: str | None = None) -> dict[str, Any]:
        try:
            as_of = decision_time()
            devices = adapter.device_records()
            records = adapter.maintenance_records()
            if device_id:
                filtered = [
                    device
                    for device in devices
                    if str(device.id) == str(device_id) or device.code == device_id
                ]
                warnings: list[str] = []
                if not filtered:
                    warnings.append(f"未找到设备 {device_id}，已按全部设备评估")
                    filtered = devices
                devices = filtered
            else:
                warnings = []
            result = predict_maintenance(
                devices,
                records,
                as_of=as_of,
                params=algorithm_section("maintenance"),
            )
            returned = min(len(result), 10)
            return ToolResult(
                ok=True,
                tool="predict_maintenance",
                data=result[:10],
                count=len(result),
                meta=page_meta(
                    len(result), returned,
                    warnings=warnings,
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    reason_code=reason_code(
                        len(result), no_data=not devices or not records
                    ),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="predict_maintenance", error=str(exc)).model_dump()

    def suggest_pick_path_tool(
        wave_no: str | None = None,
        warehouse_code: str | None = None,
        routing_strategy: str = "NEAREST",
    ) -> dict[str, Any]:
        try:
            as_of = decision_time()
            locations = adapter.list_locations(warehouse_code or None)
            location_codes = {location.id: location.code for location in locations}
            if wave_no:
                wave_codes = adapter.wave_pick_locations(wave_no)
                known_codes = set(location_codes.values())
                pick_codes = [code for code in wave_codes if code in known_codes]
                if not pick_codes:
                    return ToolResult(
                        ok=False,
                        tool="suggest_pick_path",
                        error=f"未找到波次 {wave_no} 的拣货库位明细，请核对波次号，或未创建该波次出库任务",
                    ).model_dump()
                basis = "指定波次拣货库位 + 当前任务快照 + 设备状态"
            else:
                occupancy = adapter.location_occupancy()
                pick_codes = [
                    location_codes[item.location_id]
                    for item in occupancy
                    if item.location_id in location_codes
                ]
                basis = "全仓库位占用 + 当前任务快照 + 设备状态"
            result = suggest_pick_path(
                wave_no,
                locations,
                pick_codes,
                adapter.task_records(warehouse_code or None),
                adapter.device_records(),
                routing_strategy=str(routing_strategy or "NEAREST").upper(),
                params=algorithm_section("pick_path"),
            )
            if result.get("ok") is False:
                return ToolResult(
                    ok=False,
                    tool="suggest_pick_path",
                    error=str(result.get("error") or "拣货路径输入无效"),
                ).model_dump()
            stop_count = int(result.get("stop_count") or 0)
            return ToolResult(
                ok=True,
                tool="suggest_pick_path",
                data=result,
                meta=algorithm_meta(
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    basis=basis,
                    routing_strategy=result.get("routing_strategy"),
                    reason_code=reason_code(1, no_data=stop_count == 0),
                ),
            ).model_dump()
        except Exception as exc:
            return ToolResult(ok=False, tool="suggest_pick_path", error=str(exc)).model_dump()

    def calibrate_forecast_interval_tool(sku_code: str | None = None, horizon: int = 1) -> dict[str, Any]:
        """第93轮：滚动留出保形分位数区间校准；样本不足或 pinball 不优于零宽参照时拒绝输出可用区间。"""
        try:
            as_of = decision_time()
            movements = _movements(adapter, as_of)
            selected = _pick_sku(adapter, sku_code, movements)
            if not selected:
                return ToolResult(
                    ok=False, tool="calibrate_forecast_interval",
                    error="无可用于区间校准的历史出库物料",
                ).model_dump()
            series = _daily_outbound_series(movements, selected, as_of)
            result = calibrate_conformal_interval(series, horizon=max(1, int(horizon or 1)))
            return ToolResult(
                ok=True,
                tool="calibrate_forecast_interval",
                data={"sku_code": selected, **result},
                meta=algorithm_meta(
                    requires_confirmation=True,
                    as_of=as_of.isoformat(),
                    horizon_days=max(1, int(horizon or 1)),
                    daily_observations=len(series),
                    evidence_layer="L1",
                    decision_usable=False,
                    reason_code=reason_code(len(series), no_data=not series),
                ),
            ).model_dump()
        except Exception as exc:  # noqa: BLE001
            return ToolResult(ok=False, tool="calibrate_forecast_interval", error=str(exc)).model_dump()

    definitions = [
        (
            "forecast_demand",
            "基于近8周出库流水预测未来N天物料需求量、趋势与预估区间；返回具体数字。",
            {"sku_code": "物料编码或名称，可选，不填则自动取流水最活跃的物料", "days": "预测天数，默认7"},
            ["forecast_demand_tool", ("days", int)],
        ),
        (
            "predict_stockout",
            "结合预测需求、当前可用库存与预警阈值计算预计缺货天数和高中低风险等级。",
            {"sku_code": "物料编码或名称，可选", "horizon_days": "预测窗口天数，默认14"},
            ["predict_stockout_tool", ("horizon_days", int)],
        ),
        (
            "suggest_replenishment",
            "按预测需求×补货周期减可用库存计算动态补货量与触发原因，替代固定阈值。",
            {"sku_code": "物料编码或名称，可选", "warehouse_code": "真实仓库编码，可选，禁止编造"},
            ["suggest_replenishment_tool", None],
        ),
        (
            "suggest_transfer",
            "跨仓调拨建议：从有货仓调到缺货仓，数量、源/目标仓与在途口径说明。",
            {"sku_code": "物料编码或名称，可选"},
            ["suggest_transfer_tool", None],
        ),
        (
            "forecast_labor",
            "按历史订单、任务、拣选行预测未来N天人力需求（人时/人数 KPI 卡）。",
            {"warehouse_code": "真实仓库编码，可选，禁止编造", "days": "预测天数，默认7"},
            ["forecast_labor_tool", ("days", int)],
        ),
        (
            "detect_anomalies",
            "聚合入库短收、盘点差异、盘点录入缺失、任务异常，输出异常清单与根因线索。",
            {"warehouse_code": "真实仓库编码，可选，禁止编造"},
            ["detect_anomalies_tool", None],
        ),
        (
            "predict_fulfillment_risk",
            "按计划时间、任务进度与历史履约率识别延迟风险订单并给出升级建议。",
            {"order_no": "订单号，可选", "warehouse_code": "真实仓库编码，可选，禁止编造"},
            ["predict_fulfillment_risk_tool", None],
        ),
        (
            "predict_maintenance",
            "基于维护记录间隔、耗时与成本预测设备下次维护窗口和故障风险。",
            {"device_id": "设备ID或编码，可选"},
            ["predict_maintenance_tool", None],
        ),
        (
            "suggest_pick_path",
            "拣货路径规划，支持NEAREST最近邻/S_SHAPE蛇形/RETURN返回型巷道策略，含距离、耗时与拥堵/设备因子；只读建议。",
            {
                "wave_no": "波次号，可选",
                "warehouse_code": "真实仓库编码，可选，禁止编造",
                "routing_strategy": "路径策略：NEAREST/S_SHAPE/RETURN/OPTIMIZED(NEAREST+2-opt局部改进)，默认NEAREST",
            },
            ["suggest_pick_path_tool", None],
        ),
    ]
    handlers = {
        "forecast_demand_tool": forecast_demand_tool,
        "predict_stockout_tool": predict_stockout_tool,
        "suggest_replenishment_tool": suggest_replenishment_tool,
        "suggest_transfer_tool": suggest_transfer_tool,
        "forecast_labor_tool": forecast_labor_tool,
        "detect_anomalies_tool": detect_anomalies_tool,
        "predict_fulfillment_risk_tool": predict_fulfillment_risk_tool,
        "predict_maintenance_tool": predict_maintenance_tool,
        "suggest_pick_path_tool": suggest_pick_path_tool,
    }
    # P1-E：枚举参数声明式强校验，非法值直接拒绝并返回可选清单，不静默 fallback 到 AUTO。
    enum_schemas: dict[str, dict[str, list[str]]] = {
        "suggest_pick_path": {
            "routing_strategy": ["NEAREST", "S_SHAPE", "RETURN", "OPTIMIZED"],
        },
    }
    for name, description, properties, handler_spec in definitions:
        required: list[str] = []
        if name == "suggest_locations":
            required = ["sku_code"]
        enums = enum_schemas.get(name, {})
        registry.register(
            ToolDefinition(
                side_effect_free=True,
                name=name,
                description=description,
                parameters={
                    "type": "object",
                    "properties": {
                        key: {
                            "type": "integer" if key in {"days", "horizon_days"} else "string",
                            "description": value,
                            **({"enum": enums[key]} if key in enums else {}),
                        }
                        for key, value in properties.items()
                    },
                    "required": required,
                },
            ),
            handlers[handler_spec[0]],
        )
    registry.register(
        ToolDefinition(
            side_effect_free=True,
            name="calibrate_forecast_interval",
            description="按真实历史出库做滚动留出保形分位数区间校准（校准窗内点预测器选优 + 漂移诊断），输出低/高倍率、经验覆盖率、相对 pinball 比值与边际覆盖语义披露；交换性假设漂移、样本不足或 pinball 不优于零宽参照时 interval_usable=false；只读，decision_usable 恒 false。",
            parameters={
                "type": "object",
                "properties": {
                    "sku_code": {"type": "string", "description": "物料编码或名称，可选"},
                    "horizon": {"type": "integer", "description": "预测步长天数，默认1", "soft_minimum": 1, "soft_maximum": 14},
                },
                "required": [],
            },
        ),
        calibrate_forecast_interval_tool,
    )
    return registry
