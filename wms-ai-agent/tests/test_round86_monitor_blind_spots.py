"""第 86 轮：监控层自指盲区披露真值表（未分类工具、冷启动 novel 维度、near_miss 质量构成）。

底线：只读披露，不阻断执行、不是身份授权、不改默认 shadow 与 release_allowed、G-1~G-5 未签。
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.agent import sop_enforcement as se
from app.agent.behavior_drift import DRIFT_MONITOR
from app.agent.behavior_risk import TOOL_FREQUENCY, assess_behavior_risk
from app.observability import METRICS


class _ToolDef:
    def __init__(self, side_effect_free: bool = True) -> None:
        self.side_effect_free = side_effect_free


class _Registry:
    def __init__(self, names: list[str] | None = None) -> None:
        self._names = names or []

    def get(self, name: str) -> _ToolDef:
        return _ToolDef(side_effect_free=True)

    def names(self) -> list[str]:
        return list(self._names)


def test_unclassified_tools_disclosed_as_monitoring_blind_spot():
    DRIFT_MONITOR.reset()
    before = METRICS.snapshot()["quality"]["behavior_unclassified_tool_calls"]

    result = DRIFT_MONITOR.observe(["query_inventory", "brand_new_tool"])
    assert result["granularity"] == "tool_call"
    assert result["calls_in_current_request"] == 1
    assert result["unclassified_calls_in_request"] == 1
    assert result["unclassified_tools_in_request"] == ["brand_new_tool"]
    assert result["coverage_status"] == "PARTIAL_COVERAGE_UNCLASSIFIED_EXCLUDED"
    assert result["blind_spots"] == ["UNCLASSIFIED_TOOLS_EXCLUDED_FROM_CHI2"]
    assert result["classified_call_coverage"] == 0.5
    assert "NO_SHIFT 仅代表" in result["disclosure"]
    assert METRICS.snapshot()["quality"]["behavior_unclassified_tool_calls"] == before + 1

    # 未分类工具不进入卡方零假设：冻结均匀基线后，仅注入未分类工具不产生显著偏移
    for _ in range(15):
        for name in ("query_inventory", "suggest_waves", "run_simulation", "check_recheck"):
            DRIFT_MONITOR.observe([name])
    assert DRIFT_MONITOR.reference and sum(DRIFT_MONITOR.reference.values()) >= 50
    last = DRIFT_MONITOR.observe(["brand_new_tool"])
    assert last["unclassified_tools_in_request"] == ["brand_new_tool"]
    # 卡方零假设只覆盖已知四类：第五类工具出现时仍报 NO_SHIFT，必须由 blind_spots 显式披露盲区
    assert last["status"] == "NO_SHIFT"
    assert last["significant"] is False
    assert last["blind_spots"] == ["UNCLASSIFIED_TOOLS_EXCLUDED_FROM_CHI2"]
    assert last["coverage_status"] == "PARTIAL_COVERAGE_UNCLASSIFIED_EXCLUDED"
    snap = DRIFT_MONITOR.snapshot()
    assert snap["unclassified_by_tool"] == {"brand_new_tool": 2}
    assert snap["unclassified_requests"] == 2
    assert snap["unclassified_count"] == 2
    assert 0 < snap["classified_call_coverage"] < 1
    assert "UNCLASSIFIED_TOOLS_EXCLUDED_FROM_CHI2" in snap["blind_spots"]

    # 顶层行为风险响应区分「潜在覆盖缺口（注册表有但类别真源未覆盖）」与「本次检验实际盲区」
    TOOL_FREQUENCY.reset()
    DRIFT_MONITOR.reset()
    risk = assess_behavior_risk(
        "查一下库存", ["query_inventory"],
        registry=_Registry(["query_inventory", "brand_new_tool"]),
    )
    assert "brand_new_tool" in risk["dimension_coverage"]["registry_unclassified_tools"]
    assert risk["dimension_coverage"]["unclassified_excluded_from_chi2"] is False
    assert "UNCLASSIFIED_TOOLS_EXCLUDED_FROM_CHI2" not in risk["monitoring_blind_spots"]
    risk_unc = assess_behavior_risk(
        "查一下库存", ["query_inventory", "brand_new_tool"],
        registry=_Registry(["query_inventory", "brand_new_tool"]),
    )
    assert "UNCLASSIFIED_TOOLS_EXCLUDED_FROM_CHI2" in risk_unc["monitoring_blind_spots"]
    assert risk_unc["dimension_coverage"]["unclassified_excluded_from_chi2"] is True
    assert risk_unc["distribution_drift"]["unclassified_tools_in_request"] == ["brand_new_tool"]


def test_cold_start_novel_dimension_coverage_quantified():
    reg = _Registry()
    TOOL_FREQUENCY.reset()
    DRIFT_MONITOR.reset()
    now = 2_000_000.0
    before = METRICS.snapshot()["quality"]["behavior_cold_start_novel_suppressed"]

    cold1 = assess_behavior_risk(
        "查一下库存", ["query_inventory"], registry=reg, session_id="s1", now=now
    )
    cold2 = assess_behavior_risk(
        "查一下波次", ["suggest_waves"], registry=reg, session_id="s2", now=now
    )
    assert cold1["dimension_coverage"]["novel_dimension"] == "disabled_cold_start"
    assert cold1["dimension_coverage"]["distribution_chi2_dimension"] == "disabled_cold_start"
    assert cold1["dimension_coverage"]["cold_start_assessments"] == 1
    assert cold1["dimension_coverage"]["novel_suppressed_assessments"] == 1
    assert cold2["dimension_coverage"]["novel_suppressed_assessments"] == 2
    assert cold2["dimension_coverage"]["novel_dimension_active_ratio"] == 0.0
    assert "系统性低估" in cold2["dimension_coverage"]["early_sample_risk_note"]
    assert "COLD_START_NOVEL_DIMENSION_DISABLED" in cold2["monitoring_blind_spots"]
    assert METRICS.snapshot()["quality"]["behavior_cold_start_novel_suppressed"] == before + 2
    # 抑制评分语义不变
    assert cold2["novel_score_contribution"] == 0.0 and cold2["score"] == 0.0

    for _ in range(60):
        TOOL_FREQUENCY.observe(["query_inventory"], now=now + 1)
        DRIFT_MONITOR.observe(["query_inventory"])
    stable = assess_behavior_risk(
        "查一下波次", ["suggest_waves"], registry=reg, session_id="s1", now=now + 1000
    )
    assert stable["dimension_coverage"]["novel_dimension"] == "active"
    assert stable["dimension_coverage"]["distribution_chi2_dimension"] == "active"
    assert stable["dimension_coverage"]["novel_evaluated_assessments"] == 1
    assert stable["dimension_coverage"]["novel_dimension_active_ratio"] > 0
    assert "COLD_START_NOVEL_DIMENSION_DISABLED" not in stable["monitoring_blind_spots"]
    assert stable["novel_score_contribution"] == 0.2


def test_near_miss_quality_breakdown_and_upper_bound_semantics(monkeypatch):
    stats = se._ShadowStats()
    monkeypatch.setattr(se, "SHADOW_STATS", stats)

    # 真实 SOP 图下：意图工具在范围内但触发词未命中 → near_miss 负样本带质量明细
    cov1 = se.probe_match_coverage("SKU-1 建议订多少", "suggest_replenishment")
    assert cov1["trigger_hit_source"] == "intent_tool_match_only"
    assert len(cov1["unmatched_near_miss"]) == 1
    cov2 = se.probe_match_coverage("给我排一下拣货任务", "suggest_waves")
    assert len(cov2["unmatched_near_miss"]) == 1

    snap = stats.snapshot()
    assert snap["near_miss"] == 2
    assert snap["near_miss_by_sop"] == {
        "SHORTAGE_TO_REPLENISHMENT": 1, "WAVE_TO_TWIN_CHECK": 1
    }
    assert snap["near_miss_by_intent_tool"] == {
        "suggest_replenishment": 1, "suggest_waves": 1
    }
    assert snap["near_miss_by_tool_category"] == {"suggestion": 2}

    est = se.shadow_report()["match_coverage"]["coverage_bias_estimate"]
    quality = est["near_miss_quality_breakdown"]
    assert est["potential_hit_increment_upper_bound"] == 2
    assert quality["by_sop"] == snap["near_miss_by_sop"]
    assert quality["by_intent_tool"] == snap["near_miss_by_intent_tool"]
    assert quality["by_tool_category"] == {"suggestion": 2}
    assert quality["query_like_share"] == 0.0
    assert "不是质量上限" in quality["quality_note"]
    assert "不是质量上限" in est["note"]
    assert se.shadow_report()["upgrade_readiness"]["ready"] is False

    # 若后续 SOP 规则变化使查询类 near_miss 出现，query_like_share 必须如实反映
    stats.near_miss_by_tool_category["query"] = 3
    ratio = se.shadow_report()["match_coverage"]["coverage_bias_estimate"][
        "near_miss_quality_breakdown"
    ]["query_like_share"]
    assert ratio == 0.6
    stats2 = se._ShadowStats()
    monkeypatch.setattr(se, "SHADOW_STATS", stats2)
    assert se.shadow_report()["match_coverage"]["coverage_bias_estimate"][
        "near_miss_quality_breakdown"
    ]["query_like_share"] is None


def test_endpoints_disclose_blind_spots_and_four_bottom_lines(monkeypatch):
    from app.main import app as fastapi_app

    async def fake_answer(question, **kwargs):
        return {
            "answer": "只读测试回答",
            "mode": "deterministic",
            "tool_calls": [],
            "warnings": [],
            "intent_tool": None,
            "irrelevant": False,
        }

    with TestClient(fastapi_app) as client:
        monkeypatch.setattr(fastapi_app.state.orchestrator, "answer", fake_answer)
        graphs = client.get("/sop/graphs").json()
        est = graphs["shadow_report"]["match_coverage"]["coverage_bias_estimate"]
        assert "near_miss_quality_breakdown" in est
        assert "quality_note" in est["near_miss_quality_breakdown"]
        assert graphs["shadow_report"]["upgrade_readiness"]["ready"] is False

        summary = client.get("/metrics/summary").json()["quality"]
        assert "behavior_unclassified_tool_calls" in summary
        assert "behavior_cold_start_novel_suppressed" in summary
        catalog_names = {
            item["name"] for item in client.get("/metrics/catalog").json()["items"]
        }
        assert "wms_ai_quality_behavior_unclassified_tool_calls" in catalog_names
        assert "wms_ai_quality_behavior_cold_start_novel_suppressed" in catalog_names

        chat = client.post("/chat", json={"message": "查一下库存"}).json()
        assert "monitoring_blind_spots" in chat["behavior_risk"]
        assert "dimension_coverage" in chat["behavior_risk"]
        assert "sop_match_coverage" in chat

        gate = client.get("/release-gate").json()
        assert gate["release_allowed"] is False
        assert {"G-1", "G-2", "G-3", "G-4", "G-5"}.issubset(set(gate["blockers"]))
