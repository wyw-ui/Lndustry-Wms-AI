"""行为分布偏移监控（路径四的统计比较器）：滑动窗口 vs 历史基线 Pearson 卡方检验。

- 与固定权重启发式评分分离：本模块只回答「当前工具类别分布是否显著偏离历史基线」。
- 粒度真源：tool_call（工具调用级）。observe(names) 接收一次请求的完整工具调用列表，
  逐个工具追加类别；一次请求调用 N 个工具就追加 N 个样本，而非只按请求主导类别记 1 个样本。
  因此零假设是「工具调用类别分布与冻结基线一致」，对「每请求工具调用量结构性上升」敏感。
- 类别真源：config/intent_examples.yaml 的 29 个已注册工具；未登记工具归入 unclassified，
  只计数与披露、不纳入卡方检验，绝不猜测类别或伪造统计结论。
- 监控层自指盲区：卡方检验只能发现「已知四类」比例变化，对「第五类工具出现」不敏感；
  因此每次检验均显式披露 coverage_status / blind_spots / unclassified_tools_in_request，
  长期计数另披露 unclassified_by_tool 与 classified_call_coverage，不把盲区伪装成 NO_SHIFT。
- 冷启动 vs 稳定期：长期计数 < BASELINE_MIN_SAMPLES 时只报冷启动，不做显著性判定；
  首次达阈值时冻结参考基线（避免自适应基线把漂移学成新常态），长期计数继续独立披露，
  需显式调用 rebaseline() 才会重新学习参考分布。
- 任一类期望频数 < MIN_EXPECTED_FREQUENCY 时降级 UNAVAILABLE，不伪称检验通过。
- 只读披露：不阻断执行、不是身份授权、不改 release_allowed 与 G-1~G-5。
"""
from __future__ import annotations

import threading
import time
from collections import Counter, deque
from typing import Any, Iterable

# 类别真源对应 config/intent_examples.yaml 的全部已注册工具
TOOL_CATEGORIES: tuple[str, ...] = ("query", "suggestion", "simulation", "verification")
_CATEGORY_MAP: dict[str, str] = {
    # 查询类
    "query_inventory": "query",
    "inventory_summary": "query",
    "stock_movements": "query",
    "list_records": "query",
    "opcua_device_status": "query",
    "opcua_browse_nodes": "query",
    # 建议/预测类
    "suggest_waves": "suggestion",
    "optimize_wave_assignment": "suggestion",
    "suggest_locations": "suggestion",
    "suggest_reslot": "suggestion",
    "suggest_pick_path": "suggestion",
    "suggest_replenishment": "suggestion",
    "suggest_transfer": "suggestion",
    "forecast_demand": "suggestion",
    "calibrate_forecast_interval": "suggestion",
    "predict_stockout": "suggestion",
    "forecast_labor": "suggestion",
    "detect_anomalies": "suggestion",
    "predict_fulfillment_risk": "suggestion",
    "predict_maintenance": "suggestion",
    "wms_recommend_putaway": "suggestion",
    "wms_recommend_pick": "suggestion",
    # 仿真类
    "run_simulation": "simulation",
    "plan_mapf": "simulation",
    "solve_jobasrp": "simulation",
    # 核查类
    "check_blind_input": "verification",
    "check_recheck": "verification",
    "trace_reconcile": "verification",
    "rollback_checklist": "verification",
}

BASELINE_MIN_SAMPLES = 50
WINDOW_SIZE = 30  # 四类均匀基线冻结时每类期望 ≈7.5，留出卡方近似 ≥5 的余量
MIN_EXPECTED_FREQUENCY = 5.0
CHI2_ALPHA = 0.01
CHI2_CRITICAL_DF3_ALPHA_001 = 11.345  # Pearson 卡方，df=|categories|-1=3, α=0.01
_GRANULARITY = "tool_call"
_DISCLOSURE = (
    "分布偏移检验仅作只读披露：按工具调用级粒度（tool_call）以滚动窗口类别比例对比"
    "冻结基线做 Pearson 卡方检验；冷启动期或期望频数不足时显式不可用，不伪装成通过，"
    "不阻断执行、不是身份授权。监控盲区：未登记类别真源的工具被排除出卡方零假设，"
    "NO_SHIFT 仅代表「已知四类无显著偏移」，不代表新工具引入已被检出。"
)
_BLIND_SPOT_UNCLASSIFIED = "UNCLASSIFIED_TOOLS_EXCLUDED_FROM_CHI2"


def tool_category(name: str) -> str:
    return _CATEGORY_MAP.get(str(name).strip(), "unclassified")


def unclassified_tools(registered_tools: Iterable[str]) -> list[str]:
    """披露未在类别真源中的工具；不猜测类别。"""
    return sorted({str(n) for n in registered_tools if tool_category(n) == "unclassified"})


class _DistributionMonitor:
    """进程内基线/窗口；基线先于当前请求读取，避免当前样本污染自身检验。"""

    def __init__(
        self,
        *,
        baseline_min: int = BASELINE_MIN_SAMPLES,
        window_size: int = WINDOW_SIZE,
        chi2_critical: float = CHI2_CRITICAL_DF3_ALPHA_001,
    ) -> None:
        self.lock = threading.Lock()
        self.baseline_min = baseline_min
        self.window_size = window_size
        self.chi2_critical = chi2_critical
        self.reference: Counter[str] = Counter()  # 冻结参考基线
        self.lifetime: Counter[str] = Counter()   # 长期计数（只披露，不自动重训）
        self.window: deque[str] = deque(maxlen=window_size)
        self.unclassified_count = 0
        self.unclassified_names: Counter[str] = Counter()
        self.unclassified_requests = 0
        self.shift_count = 0
        self.requests_observed = 0
        self.started_at = time.monotonic()

    def reset(self) -> None:
        with self.lock:
            self.reference.clear()
            self.lifetime.clear()
            self.window.clear()
            self.unclassified_count = 0
            self.unclassified_names.clear()
            self.unclassified_requests = 0
            self.shift_count = 0
            self.requests_observed = 0
            self.started_at = time.monotonic()

    def rebaseline(self) -> bool:
        """显式重新学习参考基线；样本不足时返回 False，不伪造稳定期。"""
        with self.lock:
            total = sum(self.lifetime.values())
            if total < self.baseline_min:
                return False
            self.reference = self.lifetime.copy()
            return True

    def observe(self, names: Iterable[str], *, now: float | None = None) -> dict[str, Any]:
        """先用旧参考基线对当前窗口做检验，再把本次调用并入长期计数与窗口。

        result 中的 window_sample_size 是检验所用窗口（当前请求入窗前），
        window_sample_size_after_request 是本次请求入窗后的窗口长度。
        """
        del now  # 分布比较基于序列窗口而非时钟，保留参数以统一调用签名
        classified: list[str] = []
        unclassified_names: list[str] = []
        for name in names:
            clean = str(name).strip()
            category = tool_category(clean)
            if category == "unclassified":
                unclassified_names.append(clean)
            else:
                classified.append(category)
        unclassified = len(unclassified_names)
        with self.lock:
            self.requests_observed += 1
            self.unclassified_count += unclassified
            if unclassified:
                self.unclassified_requests += 1
                for name in unclassified_names:
                    self.unclassified_names[name] += 1
            result = self._compare_locked()
            result["calls_in_current_request"] = len(classified)
            result["unclassified_tools_in_request"] = sorted(set(unclassified_names))
            result["unclassified_calls_in_request"] = unclassified
            result["coverage_status"] = (
                "PARTIAL_COVERAGE_UNCLASSIFIED_EXCLUDED" if unclassified else "FULL_COVERAGE"
            )
            result["blind_spots"] = [_BLIND_SPOT_UNCLASSIFIED] if unclassified else []
            for category in classified:
                self.lifetime[category] += 1
                self.window.append(category)
            covered = sum(self.lifetime.values())
            total_calls = covered + self.unclassified_count
            result["classified_call_coverage"] = (
                round(covered / total_calls, 4) if total_calls else 1.0
            )
            result["window_sample_size_after_request"] = len(self.window)
            if unclassified:
                from ..observability import METRICS
                METRICS.inc("behavior_unclassified_tool_calls", unclassified)
            if result["status"] == "DISTRIBUTION_SHIFT":
                self.shift_count += 1
                from ..observability import METRICS
                METRICS.inc("behavior_distribution_shift")
            return result

    def _compare_locked(self) -> dict[str, Any]:
        lifetime_total = sum(self.lifetime.values())
        if not self.reference and lifetime_total >= self.baseline_min:
            self.reference = self.lifetime.copy()
        baseline_total = sum(self.reference.values())
        window_total = len(self.window)
        phase = "stable" if baseline_total >= self.baseline_min else "cold_start"
        base = {
            "granularity": _GRANULARITY,
            "requests_observed": self.requests_observed,
            "baseline_phase": phase,
            "baseline_frozen": bool(self.reference),
            "baseline_sample_size": baseline_total,
            "lifetime_sample_size": lifetime_total,
            "window_sample_size": window_total,
            "window_size": self.window_size,
            "baseline_min_samples": self.baseline_min,
            "chi2_alpha": CHI2_ALPHA,
            "chi2_critical": self.chi2_critical,
            "degrees_of_freedom": len(TOOL_CATEGORIES) - 1,
            "unclassified_count": self.unclassified_count,
            "unclassified_by_tool": dict(self.unclassified_names),
            "unclassified_requests": self.unclassified_requests,
            "blind_spots": [_BLIND_SPOT_UNCLASSIFIED] if self.unclassified_count else [],
            "disclosure": _DISCLOSURE,
        }
        if phase == "cold_start":
            return {
                **base,
                "status": "COLD_START_BASELINE_INSUFFICIENT",
                "significant": False,
                "baseline_distribution": {},
                "window_distribution": {},
                "chi2_statistic": None,
                "reason": "历史基线样本不足，冷启动期不做分布显著性判定",
            }
        if window_total < 2:
            return {
                **base,
                "status": "WINDOW_INSUFFICIENT",
                "significant": False,
                "baseline_distribution": {},
                "window_distribution": {},
                "chi2_statistic": None,
                "reason": "滚动窗口样本不足，不做分布显著性判定",
            }
        baseline_dist = {c: self.reference[c] / baseline_total for c in TOOL_CATEGORIES}
        window_counts = Counter(self.window)
        window_dist = {c: window_counts[c] / window_total for c in TOOL_CATEGORIES}
        expected = {c: baseline_dist[c] * window_total for c in TOOL_CATEGORIES}
        if any(value + 1e-9 < MIN_EXPECTED_FREQUENCY for value in expected.values()):
            return {
                **base,
                "status": "CHI2_EXPECTED_FREQUENCY_TOO_LOW",
                "significant": False,
                "baseline_distribution": {k: round(v, 4) for k, v in baseline_dist.items()},
                "window_distribution": {k: round(v, 4) for k, v in window_dist.items()},
                "chi2_statistic": None,
                "reason": "至少一个类别期望频数 < 5，卡方近似不可用，降级为 UNAVAILABLE",
            }
        chi2 = sum(
            (window_counts[c] - expected[c]) ** 2 / expected[c] for c in TOOL_CATEGORIES
        )
        significant = chi2 > self.chi2_critical
        return {
            **base,
            "status": "DISTRIBUTION_SHIFT" if significant else "NO_SHIFT",
            "significant": significant,
            "baseline_distribution": {k: round(v, 4) for k, v in baseline_dist.items()},
            "window_distribution": {k: round(v, 4) for k, v in window_dist.items()},
            "chi2_statistic": round(chi2, 4),
            "reason": (
                f"卡方统计量 {chi2:.4f} > 临界值 {self.chi2_critical}（α={CHI2_ALPHA}, df=3）"
                if significant
                else f"卡方统计量 {chi2:.4f} ≤ 临界值 {self.chi2_critical}（α={CHI2_ALPHA}, df=3）"
            ),
        }

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            lifetime_total = sum(self.lifetime.values())
            return {
                "granularity": _GRANULARITY,
                "requests_observed": self.requests_observed,
                "calls_per_request_avg": (
                    round(lifetime_total / self.requests_observed, 4)
                    if self.requests_observed
                    else 0.0
                ),
                "baseline_frozen": bool(self.reference),
                "baseline_sample_size": sum(self.reference.values()),
                "lifetime_sample_size": lifetime_total,
                "window_sample_size": len(self.window),
                "unclassified_count": self.unclassified_count,
                "unclassified_by_tool": dict(self.unclassified_names),
                "unclassified_requests": self.unclassified_requests,
                "classified_call_coverage": (
                    round(lifetime_total / (lifetime_total + self.unclassified_count), 4)
                    if (lifetime_total + self.unclassified_count)
                    else 1.0
                ),
                "blind_spots": [_BLIND_SPOT_UNCLASSIFIED] if self.unclassified_count else [],
                "shift_count": self.shift_count,
                "process_age_seconds": round(max(0.0, time.monotonic() - self.started_at), 3),
            }


DRIFT_MONITOR = _DistributionMonitor()
