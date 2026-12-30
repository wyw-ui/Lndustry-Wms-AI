"""第 84 轮：真实分布偏移卡方检验、时间窗口/会话级 novel 与影子强制覆盖偏差真值表。

底线：只读披露，不阻断执行、不是身份授权、不改 release_allowed 与 G-1~G-5；
冷启动/期望频数不足显式不可用，不伪造显著性结论；负样本不放宽五条升级闸门。
"""
from __future__ import annotations

from app.agent.behavior_drift import (
    CHI2_CRITICAL_DF3_ALPHA_001,
    DRIFT_MONITOR,
    unclassified_tools,
)
from app.agent.behavior_risk import TOOL_FREQUENCY, assess_behavior_risk
from app.agent.sop_enforcement import (
    SHADOW_STATS,
    probe_match_coverage,
    probe_sop_enforcement,
    shadow_report,
)


class _ToolDef:
    def __init__(self, side_effect_free: bool = True) -> None:
        self.side_effect_free = side_effect_free


class _Registry:
    def __init__(self, writable: set[str] | None = None) -> None:
        self.writable = writable or set()
        self.names_list = [
            "query_inventory", "stock_movements", "forecast_demand",
            "suggest_replenishment", "opcua_device_status", "suggest_waves",
        ]

    def names(self) -> list[str]:
        return self.names_list

    def get(self, name: str) -> _ToolDef:
        if name not in self.names_list:
            raise KeyError(name)
        return _ToolDef(side_effect_free=name not in self.writable)


def _seed_baseline(each: int) -> None:
    DRIFT_MONITOR.reset()
    # 轮转混合灌入，避免冷启动阈值恰好落在按类别分批的偏斜点上
    for _ in range(each):
        for name in ("query_inventory", "suggest_waves", "run_simulation", "check_recheck"):
            DRIFT_MONITOR.observe([name])


def test_distribution_shift_chi2_truth_table():
    from app.observability import METRICS
    before = METRICS.snapshot()["quality"]["behavior_distribution_shift"]

    # 1) 冷启动：基线 < 50 不做显著性判定
    DRIFT_MONITOR.reset()
    cold = DRIFT_MONITOR.observe(["query_inventory"])
    assert cold["baseline_phase"] == "cold_start"
    assert cold["status"] == "COLD_START_BASELINE_INSUFFICIENT"
    assert cold["significant"] is False and cold["chi2_statistic"] is None

    # 2) 稳定期 + 类别分布显著倾斜 → DISTRIBUTION_SHIFT
    _seed_baseline(15)  # 60 条基线，四类各约 25%，冻结后窗口期望频数 ≈7.5
    assert sum(DRIFT_MONITOR.lifetime.values()) == 60
    assert DRIFT_MONITOR.window_size == 30
    last = {}
    for _ in range(30):
        last = DRIFT_MONITOR.observe(["query_inventory"])
    assert last["baseline_phase"] == "stable"
    assert last["status"] == "DISTRIBUTION_SHIFT"
    assert last["significant"] is True
    assert last["chi2_statistic"] > CHI2_CRITICAL_DF3_ALPHA_001
    assert last["degrees_of_freedom"] == 3 and last["chi2_alpha"] == 0.01
    assert METRICS.snapshot()["quality"]["behavior_distribution_shift"] > before

    # 3) 期望频数不足：基线极度倾斜，降级 UNAVAILABLE 而非伪称通过/偏离
    DRIFT_MONITOR.reset()
    for _ in range(100):
        DRIFT_MONITOR.observe(["query_inventory"])
    for name in ("suggest_waves", "run_simulation", "check_recheck"):
        DRIFT_MONITOR.observe([name])
    low = DRIFT_MONITOR.observe(["query_inventory"])
    assert low["baseline_phase"] == "stable"
    assert low["status"] == "CHI2_EXPECTED_FREQUENCY_TOO_LOW"
    assert low["significant"] is False and low["chi2_statistic"] is None

    # 4) 未分类工具显式披露，不纳入卡方类别
    DRIFT_MONITOR.reset()
    unc = DRIFT_MONITOR.observe(["totally_unknown_tool"])
    assert unc["unclassified_count"] == 1
    assert sum(DRIFT_MONITOR.lifetime.values()) == 0
    assert unclassified_tools(_Registry().names_list) == []


def test_novelty_rolling_window_and_session_not_process_lifetime():
    reg = _Registry()
    TOOL_FREQUENCY.reset()
    DRIFT_MONITOR.reset()
    now = 1_000_000.0

    first = assess_behavior_risk(
        "查一下库存", ["query_inventory"], registry=reg, session_id="s1", now=now
    )
    assert first["novel_tools"] == ["query_inventory"]
    assert first["novelty_scope"] == "rolling_900s+session"
    assert first["baseline_phase"] == "cold_start" and first["baseline_cold_start"] is True
    assert "process_age_seconds" in first and "total_observations" in first
    assert first["distribution_drift"]["status"] == "COLD_START_BASELINE_INSUFFICIENT"

    # 第 2 次与第 1000 次在窗口内同样不 novel
    for _ in range(998):
        second = assess_behavior_risk(
            "再查库存", ["query_inventory"], registry=reg, session_id="s1", now=now + 10
        )
    assert second["novel_tools"] == []
    assert second["total_observations"] == 999
    assert second["score"] == 0.0

    # 超过 900s 但同一会话内曾出现 → 会话级抑制，不误报
    after_window_same_session = assess_behavior_risk(
        "继续查库存", ["query_inventory"], registry=reg, session_id="s1", now=now + 901
    )
    assert after_window_same_session["novel_tools"] == []

    # 超过 900s 距上次调用且新会话首次出现 → novel
    new_session = assess_behavior_risk(
        "新会话查库存", ["query_inventory"], registry=reg, session_id="s2", now=now + 1802
    )
    assert new_session["novel_tools"] == ["query_inventory"]
    assert "NOVEL_TOOL_PATTERN" in "".join(new_session["signals"])

    # 无 session_id 时退化为时间窗口判定
    TOOL_FREQUENCY.reset()
    probe = assess_behavior_risk("查库存", ["query_inventory"], registry=reg, now=now)
    assert probe["novelty_scope"] == "rolling_900s"


def test_shadow_match_coverage_disclosure(monkeypatch):
    monkeypatch.setenv("WMS_SOP_ENFORCEMENT", "shadow")
    reg = _Registry()
    before = SHADOW_STATS.snapshot()

    # 1) 意图工具落在 SOP 范围内但触发词未命中 → 疑似漏命中负样本
    near = probe_match_coverage("SKU-1 建议订多少", "suggest_replenishment", record=True)
    assert near["trigger_hit_source"] == "intent_tool_match_only"
    assert near["matched_sop"] is None
    assert any(
        item["sop_id"] == "SHORTAGE_TO_REPLENISHMENT" and item["reason"] == "TRIGGER_NOT_HIT"
        for item in near["unmatched_near_miss"]
    )

    # 2) 触发词命中但意图工具不在范围内 → 宽触发词信号
    trigger_only = probe_match_coverage("缺货了怎么办", "query_inventory", record=True)
    assert trigger_only["trigger_hit_source"] == "explicit_keyword_only"
    assert any(
        item["sop_id"] == "SHORTAGE_TO_REPLENISHMENT"
        for item in trigger_only["trigger_only_sops"]
    )

    # 3) 高置信度命中：probe 内嵌 trigger_hit_source 与 unmatched_near_miss
    hit = probe_sop_enforcement(
        "帮我做缺货补货建议", ["query_inventory"],
        intent_tool="suggest_replenishment", registry=reg,
    )
    assert hit["trigger_hit_source"] == "explicit_keyword_and_intent_tool"
    assert hit["unmatched_near_miss"] == []
    assert hit["matched_sop"] == "SHORTAGE_TO_REPLENISHMENT"

    after = SHADOW_STATS.snapshot()
    assert after["near_miss"] == before["near_miss"] + 1
    assert after["trigger_only"] == before["trigger_only"] + 1
    assert after["coverage_observations"] == before["coverage_observations"] + 2
    assert after["by_trigger_source"]["intent_tool_match_only"] >= 1

    report = shadow_report()
    assert report["match_coverage"]["near_miss"] == after["near_miss"]
    assert report["match_coverage"]["trigger_only"] == after["trigger_only"]
    assert "intent_tool_match_only" in report["match_coverage"]["by_trigger_source"]
    # 负样本不进入 matched/would_block，也不放宽五条闸门
    assert report["upgrade_readiness"]["ready"] is False
    assert report["stats"]["would_block"] == before["would_block"]


def test_chat_disclosure_and_four_bottom_lines(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app as fastapi_app

    async def fake_answer(question, **kwargs):
        return {
            "answer": "只读测试回答",
            "mode": "deterministic",
            "tool_calls": [],
            "warnings": [],
            "intent_tool": "suggest_replenishment",
            "irrelevant": False,
        }

    with TestClient(fastapi_app) as client:
        monkeypatch.setattr(fastapi_app.state.orchestrator, "answer", fake_answer)
        near_resp = client.post("/chat", json={"message": "SKU-1 建议订多少"})
        assert near_resp.status_code == 200
        near_body = near_resp.json()
        cov = near_body["sop_match_coverage"]
        assert cov["trigger_hit_source"] == "intent_tool_match_only"
        assert any(x["reason"] == "TRIGGER_NOT_HIT" for x in cov["unmatched_near_miss"])
        assert "sop_enforcement_probe" not in near_body
        risk = near_body["behavior_risk"]
        assert risk["baseline_phase"] in {"cold_start", "stable"}
        assert "process_age_seconds" in risk and "total_observations" in risk
        assert "distribution_drift" in risk

        hit_resp = client.post("/chat", json={"message": "帮我做缺货补货建议"})
        assert hit_resp.status_code == 200
        hit_body = hit_resp.json()
        assert hit_body["sop_enforcement_probe"]["trigger_hit_source"] == (
            "explicit_keyword_and_intent_tool"
        )
        assert "unmatched_near_miss" in hit_body["sop_enforcement_probe"]

        graphs = client.get("/sop/graphs").json()
        assert "match_coverage" in graphs["shadow_report"]
        assert graphs["shadow_report"]["upgrade_readiness"]["ready"] is False
        summary = client.get("/metrics/summary").json()["quality"]
        assert "behavior_distribution_shift" in summary
        assert "sop_shadow_near_miss" in summary
        assert "sop_shadow_trigger_only" in summary
        prom = client.get("/metrics").text
        assert "wms_ai_quality_behavior_distribution_shift" in prom
        assert "wms_ai_quality_sop_shadow_near_miss" in prom
        gate = client.get("/release-gate").json()
        assert gate["release_allowed"] is False
        assert {"G-1", "G-2", "G-3", "G-4", "G-5"}.issubset(set(gate["blockers"]))
