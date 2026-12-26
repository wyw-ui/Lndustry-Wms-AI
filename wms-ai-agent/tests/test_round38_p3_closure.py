"""第 38 轮 P3 架构与工程改进闭环回归测试。

覆盖 P3-4/5/7/8/10/11/12/13/14/15 与 P1-8 CI 门禁的代码侧闭环。
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from app.analytics.significance import analyze_baseline_significance, paired_ab_test
from app.audit.rollback import rollback_capability
from app.audit.staleness import STALE_PREFIX, StalePolicy, load_policy, load_rules
from app.audit.state import RetryExhausted
from app.audit.store import load_retry_policy
from app.calibration import (
    load_calibration, save_calibration_update, validate_calibration_update,
)
from app.config import BASE_DIR
from app.config_validation import validate_startup_configs
from app.main import (
    _chat_session_context, _sse_error_frame, _stale_info, app,
    build_context_window, estimate_tokens,
)
from app.observability import METRICS


class FakeStore:
    def __init__(self, row: dict | None = None) -> None:
        self.row = row or {"id": 1, "status": "rejected", "reject_reason": ""}
        self.snapshots: list[dict] = []
        self.logs: list[dict] = []

    def get(self, sid: int) -> dict:
        return dict(self.row, id=sid)

    def list_snapshots(self, sid: int) -> list[dict]:
        return list(self.snapshots)

    def record_operation_log(self, actor, execution_type, external_id, external_no, detail):
        self.logs.append({"actor": actor, "detail": detail})
        return {"recorded": True}


# ---------------------------------------------------------------------------
# P3-4 多轮上下文预算与指代边界
# ---------------------------------------------------------------------------
def test_p3_4_context_window_budget_and_entity_ttl(monkeypatch):
    history = [
        {"q": f"第{i}轮问题" + "物料" * 20, "a": "回答" * 200}
        for i in range(12)
    ]
    selected, summary, truncated = build_context_window(history, token_budget=300, recent_turns=6)
    assert 1 <= len(selected) < 6
    assert truncated is True
    assert estimate_tokens("物料") == 2
    assert estimate_tokens("ab") == 1
    with TestClient(app):
        app.state.chat_sessions.clear()
        app.state.chat_session_touched.clear()
        app.state.chat_entities.clear()
        app.state.chat_entity_turns.clear()
        app.state.chat_sessions["s1"] = history
        app.state.chat_session_touched["s1"] = 1e12
        app.state.chat_entities["s1"] = {"sku_code": "SKU-OLD"}
        app.state.chat_entity_turns["s1"] = 0
        sid, _h, entities, meta = _chat_session_context(
            type("Req", (), {
                "session_id": "s1", "message": "它还有多少库存？",
                "warehouse_codes": [], "user_id": "",
            })()
        )
    assert sid == "s1"
    assert "sku_code" not in entities  # 超过 10 轮实体锚点失效，禁止继续指代
    assert meta["reference_unresolved"] is True
    assert meta["token_budget"] > 0
    assert "跨工具调用参数" in meta["reference_boundary"]


# ---------------------------------------------------------------------------
# P3-5 SSE 标准错误帧
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("exc,code,recoverable", [
    (TimeoutError("LLM 超时"), "AGENT_TIMEOUT", True),
    (ValueError("参数非法"), "AGENT_BAD_REQUEST", False),
    (RuntimeError("未知故障"), "AGENT_INTERNAL_ERROR", True),
    (PermissionError("无权限"), "AGENT_FORBIDDEN", False),
])
def test_p3_5_sse_error_frame(exc, code, recoverable):
    frame = _sse_error_frame(exc)
    assert frame["stage"] == "error"
    assert frame["code"] == code
    assert frame["recoverable"] is recoverable
    assert frame["message"] == frame["text"]


def test_p3_5_sse_stream_emits_named_error_event(monkeypatch):
    from app.main import chat_stream
    from app.main import ChatRequest

    class BrokenOrchestrator:
        async def answer(self, *_args, **_kwargs):
            raise RuntimeError("模拟后端故障")

    with TestClient(app, raise_server_exceptions=False) as client:
        monkeypatch.setattr(app.state, "orchestrator", BrokenOrchestrator(), raising=False)
        resp = client.post("/chat/stream", json={"message": "查库存"})
    assert resp.status_code == 200
    assert "event: error" in resp.text
    frames = [
        json.loads(line[len("data: "):])
        for line in resp.text.splitlines() if line.startswith("data: ")
    ]
    assert frames[-1]["stage"] == "error"
    assert frames[-1]["code"] == "AGENT_INTERNAL_ERROR"
    assert frames[-1]["recoverable"] is True


# ---------------------------------------------------------------------------
# P3-8 指标字典与逐层拦截
# ---------------------------------------------------------------------------
def test_p3_8_metrics_catalog_endpoint():
    with TestClient(app) as client:
        resp = client.get("/metrics/catalog")
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] >= 25
    names = {item["name"] for item in body["items"]}
    for required in (
        "wms_ai_tool_success_rate", "wms_ai_llm_p95", "wms_ai_quality_llm_cache_hits",
        "wms_ai_quality_hallucination_layer1_number",
        "wms_ai_quality_hallucination_layer4_binding",
        "wms_ai_quality_known_tool_disagreement",
        "wms_ai_quality_intent_injection_suspected",
        "wms_ai_suggestions_execution_success_rate",
        "wms_ai_approval_p95",
    ):
        assert required in names
    snap = METRICS.snapshot()
    assert "approval" in snap and "retry_exhausted" in snap["approval"]


# ---------------------------------------------------------------------------
# P3-10 过期建议闭环
# ---------------------------------------------------------------------------
def test_p3_10_staleness_policy_and_approve_block(monkeypatch):
    policy = load_policy()
    assert policy.on_stale == "reject"
    assert policy.display == "mark_red"
    assert policy.hide_from_confirm is True
    assert policy.execute_expired == "block"
    assert policy.recalculation == "manual_regenerate"
    assert STALE_PREFIX == policy.stale_prefix
    rules = load_rules()
    assert "suggest_waves" in rules and "suggest_movement" in rules

    reason = f"{STALE_PREFIX}订单已加波次"
    assert _stale_info({"reject_reason": reason})["recalculation_required"] is True
    assert _stale_info({"reject_reason": "人工驳回"}) is None

    with TestClient(app, raise_server_exceptions=False) as client:
        monkeypatch.setattr(
            app.state, "store",
            FakeStore({"id": 9, "status": "rejected", "reject_reason": reason}),
            raising=False,
        )
        resp = client.post("/suggestions/9/approve", json={"approver": "张三"})
        get_resp = client.get("/suggestions/9")
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "SUGGESTION_EXPIRED"
    assert resp.json()["detail"]["recalculation_required"] is True
    assert get_resp.json()["stale"]["display"] == "mark_red"


def test_p3_10_sweeper_reject_reason_has_expired_prefix_and_guidance(monkeypatch):
    from app.audit import staleness
    from tests.test_staleness import FakeAdapter, FakeConnection, _suggestion
    from tests.test_staleness import FakeStore as StaleFakeStore

    rows = [{"order_no": "SO001", "status": 3, "wave_id": 879168791658565}]
    monkeypatch.setattr(
        staleness.pymysql, "connect", lambda **kwargs: FakeConnection([], rows)
    )
    store = StaleFakeStore([_suggestion(11, ["SO001"])])
    sweeper = staleness.StalenessSweeper(store, FakeAdapter(), rules=load_rules())
    result = sweeper.sweep_once()
    assert result["stale"] == 1
    assert store.rejected[0][2].startswith(STALE_PREFIX)
    assert "已加波次" in store.rejected[0][2]
    assert result["policy"]["display"] == "mark_red"
    assert result["details"][0]["recalculation_required"] is True


# ---------------------------------------------------------------------------
# P3-11 回滚能力矩阵
# ---------------------------------------------------------------------------
def test_p3_11_rollback_capability_matrix():
    audit_only = rollback_capability({"id": 1, "status": "executed", "execution_mode": "audit_only"})
    assert audit_only["available"] is False
    assert audit_only["strategy"] == "not_applicable"
    assert len(audit_only["matrix"]) >= 4

    executed = {"id": 2, "status": "executed", "execution_mode": "api",
                "execution_result": {"detail": {"business_write": True}}}
    no_snapshot = rollback_capability(executed)
    assert no_snapshot["available"] is False
    assert no_snapshot["strategy"] == "manual_only"
    assert no_snapshot["manual_compensation_required"] is True

    with_snapshot = rollback_capability(executed, snapshot_count=1)
    assert with_snapshot["available"] is True
    assert with_snapshot["strategy"] == "snapshot_update"
    assert rollback_capability(executed, snapshot_count=1, snapshot_has_new_rows=True)["strategy"] == "manual_only"
    assert rollback_capability({"id": 3, "status": "pending"})["strategy"] == "not_applicable"


def test_p3_11_rollback_capability_endpoint(monkeypatch):
    with TestClient(app) as client:
        monkeypatch.setattr(app.state, "store", FakeStore({
            "id": 5, "status": "executed", "execution_mode": "api",
            "execution_result": {"detail": {"business_write": True}},
        }), raising=False)
        resp = client.get("/suggestions/5/rollback-capability")
    assert resp.status_code == 200
    assert resp.json()["strategy"] == "manual_only"


# ---------------------------------------------------------------------------
# P3-12 审批重试上限与退避
# ---------------------------------------------------------------------------
def test_p3_12_retry_policy_config():
    policy = load_retry_policy()
    assert policy["max_retries"] == 3
    assert policy["backoff_base_seconds"] == 30
    assert policy["backoff_max_seconds"] == 600


def test_p3_12_store_retry_enforces_cap_and_backoff(monkeypatch):
    from app.audit.store import AuditStore

    class Cursor:
        def __init__(self, retry_count=0, last_fail=None):
            self.retry_count = retry_count
            self.last_fail = last_fail
            self.rowcount = 0
            self.lastrowid = 1
            self.logs: list[dict] = []
            self.sqls: list[str] = []

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def execute(self, sql, params=None):
            self.sqls.append(sql)
            if "FOR UPDATE" in sql:
                return
            if "INSERT INTO" in sql:
                self.logs.append(params)
                return
            if "approval_log" in sql and "created_at" in sql:
                rows = [{"action": "retry", "created_at": datetime.now()} for _ in range(self.retry_count)]
                if self.last_fail:
                    rows.append({"action": "execute", "created_at": self.last_fail})
                self._rows = rows
                return
            if "SELECT" in sql:
                self._rows = [{"id": 1, "status": "failed"}]
                return
            if "UPDATE" in sql:
                self.rowcount = 1
                return

        def fetchone(self):
            return getattr(self, "_rows", [{"id": 1, "status": "failed"}])[0]

        def fetchall(self):
            return getattr(self, "_rows", [])

    class Conn:
        def __init__(self, cursor):
            self.cursor_obj = cursor

        def cursor(self):
            return self.cursor_obj

        def commit(self):
            pass

        def rollback(self):
            pass

        def close(self):
            pass

    store = AuditStore(type("Schema", (), {"database": "db", "table": lambda _s, k: k,
                                           "column": lambda _s, t, c: c,
                                           "columns_map": lambda _s, t: {}})())
    monkeypatch.setattr(store, "_root_kwargs", lambda _db: {})
    import app.audit.store as store_mod
    monkeypatch.setattr(store_mod.pymysql, "connect", lambda **_kw: Conn(Cursor()))

    # 退避期内禁止重试
    cur = Cursor(retry_count=0, last_fail=datetime.now())
    monkeypatch.setattr(store_mod.pymysql, "connect", lambda **_kw: Conn(cur))
    with pytest.raises(RetryExhausted, match="退避期内"):
        store.retry(1, "ops")

    # 超过上限禁止重试
    cur = Cursor(retry_count=3, last_fail=datetime.now() - timedelta(hours=1))
    monkeypatch.setattr(store_mod.pymysql, "connect", lambda **_kw: Conn(cur))
    with pytest.raises(RetryExhausted, match="已达上限"):
        store.retry(1, "ops")

    # 满足上限与退避时允许重试并写 retry_count 留痕
    cur = Cursor(retry_count=1, last_fail=datetime.now() - timedelta(hours=1))
    monkeypatch.setattr(store_mod.pymysql, "connect", lambda **_kw: Conn(cur))
    store.retry(1, "ops")
    assert any("retry_count" in str(log) for log in cur.logs)


# ---------------------------------------------------------------------------
# P3-13 OCR 人工降级入口
# ---------------------------------------------------------------------------
def test_p3_13_ocr_manual_fallback(monkeypatch):
    class FakeOcr:
        @staticmethod
        def reconcile_documents(*_args, **_kwargs):
            return {"ok": False, "error": "receipt 图片识别失败：文件损坏"}

    monkeypatch.setattr("app.main.reconcile_documents", FakeOcr.reconcile_documents)
    with TestClient(app) as client:
        strict = client.post("/ocr/reconcile", json={"receipt": {"image_path": "bad.png"}})
        degraded = client.post(
            "/ocr/reconcile",
            json={"receipt": {"image_path": "bad.png"}, "manual_fallback": True},
        )
    assert strict.status_code == 400
    assert strict.json()["detail"]["manual_entry_required"] is True
    assert degraded.status_code == 200
    body = degraded.json()
    assert body["degraded"] is True
    assert body["code"] == "OCR_MANUAL_ENTRY_REQUIRED"
    assert body["business_write"] is False
    assert set(body["manual_entry_template"]) == {"receipt", "shipment", "invoice"}


# ---------------------------------------------------------------------------
# P3-14 标定 SOP 与落库
# ---------------------------------------------------------------------------
def test_p3_14_calibration_validation_and_persistence(monkeypatch, tmp_path):
    import app.calibration as cal
    values_file = tmp_path / "calibration_values.yaml"
    values_file.write_text("version: 1\nvalues: {}\n", encoding="utf-8")
    monkeypatch.setattr(cal, "VALUES_PATH", values_file)
    cal.load_calibration.cache_clear()

    with pytest.raises(ValueError, match="超过物理合理上限"):
        validate_calibration_update({"meters_per_grid": 999.0})
    with pytest.raises(ValueError, match="未知标定参数"):
        validate_calibration_update({"not_a_param": 1.0})

    result = save_calibration_update({"meters_per_grid": 1.2, "dock_capacity": 4}, "现场工程师")
    assert result["parameters"]["meters_per_grid"]["calibrated"] is True
    assert result["parameters"]["meters_per_grid"]["source"] == "site_calibration"
    assert result["parameters"]["vertical_weight"]["calibrated"] is False
    assert "20 条真实" in result["sop"]["acceptance_rule"]
    assert result["saved_by"] == "现场工程师"
    reloaded = yaml.safe_load(values_file.read_text(encoding="utf-8"))
    assert reloaded["values"]["dock_capacity"] == 4


def test_p3_14_calibration_endpoints(monkeypatch, tmp_path):
    import app.calibration as cal
    values_file = tmp_path / "calibration_values.yaml"
    values_file.write_text("version: 1\nvalues: {}\n", encoding="utf-8")
    monkeypatch.setattr(cal, "VALUES_PATH", values_file)
    cal.load_calibration.cache_clear()
    with TestClient(app) as client:
        get_resp = client.get("/calibration")
        bad = client.post("/calibration", json={"values": {"meters_per_grid": -1}})
        ok = client.post("/calibration", json={"values": {"meters_per_grid": 1.5}, "evidence": "卷尺10组均值"})
    assert get_resp.status_code == 200 and "sop" in get_resp.json()
    assert bad.status_code == 400
    assert ok.status_code == 200
    assert ok.json()["parameters"]["meters_per_grid"]["value"] == 1.5


# ---------------------------------------------------------------------------
# P3-15 A/B 回测统计显著性
# ---------------------------------------------------------------------------
def test_p3_15_paired_ab_significance():
    base = [100.0 + i * 0.5 for i in range(30)]
    cand = [b - 10.0 for b in base]
    res = paired_ab_test(base, cand, higher_is_better=False)
    assert res["sample_size"] == 30
    assert res["significant"] is True
    assert res["p_value"] < 0.001
    assert res["ci95_mean_diff"][0] < -10 < res["ci95_mean_diff"][1] or abs(res["mean_diff"] + 10) < 1e-6
    assert res["statistical_conclusion_allowed"] is True

    small = paired_ab_test([100, 95], [90, 85], min_samples=10)
    assert small["statistical_conclusion_allowed"] is False
    assert small["significant"] is False

    grouped = analyze_baseline_significance([
        {"metric": "pick_path_distance", "source": "real_execution", "before_value": 100, "after_value": 90},
        {"metric": "pick_path_distance", "source": "simulation", "before_value": 100, "after_value": 80},
    ])
    sources = {item["source"] for item in grouped["results"]}
    assert sources == {"real_execution", "simulation"}
    assert all(not item["significant"] for item in grouped["results"])


# ---------------------------------------------------------------------------
# P1-8 CI 门禁 & P3-7 覆盖度量化 & P3-6 配置校验
# ---------------------------------------------------------------------------
def test_p1_8_endpoint_classification_gate():
    from scripts.check_executor_endpoints import check_executor_endpoints
    outcome = check_executor_endpoints()
    assert outcome["ok"] is True
    assert outcome["checked_count"] >= 9
    assert "wmsInventory.refreshTotal" in outcome["forbidden_refs"]


def test_p3_6_startup_config_validation_includes_calibration_and_gate():
    outcome = validate_startup_configs()
    assert outcome["ok"] is True
    assert outcome["errors"] == []
    assert outcome["checked_count"] >= 21
    assert "calibration.yaml" in outcome["checked_files"]


def test_p3_7_coverage_report_classifies_all_collected():
    from scripts.test_coverage_report import build_report
    report = build_report()
    c = report["collection"]
    assert c["total_collected"] >= 500
    assert sum(v["count"] for v in c["by_category"].values()) == c["total_collected"]
    assert c["chaos_cases"]["count"] > 50
    h = report["hallucination_layers"]
    assert h["adversarial_total"] >= 46
    assert all(count >= 10 for count in h["adversarial_cases_by_layer"].values())
