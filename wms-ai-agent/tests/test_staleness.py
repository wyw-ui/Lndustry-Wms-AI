"""建议时效巡检纯逻辑测试：不真连库、不真 sleep、不修改真实审计库。"""
from __future__ import annotations

import json

import pytest

from app.audit import staleness
from app.audit.staleness import (
    ACTIONABLE_STATUS,
    StalenessSweeper,
    SweepConfig,
    decide_stale,
    decide_stale_by_rule,
    extract_keys,
    extract_order_numbers,
    load_rules,
)


class FakeAdapter:
    database = "biz_db"
    tables = {"outbound_order": "wms_outbound_order"}
    columns = {
        "outbound_order": {
            "order_no": "order_no",
            "status": "status",
            "wave_id": "wave_id",
        }
    }

    def connection_kwargs(self):
        return {"host": "h", "user": "u", "password": "p", "database": "biz_db"}


class FakeCursor:
    def __init__(self, recorder, rows):
        self.recorder = recorder
        self.rows = rows
        self.params: tuple = ()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        self.params = tuple(params or ())
        self.recorder.append({"sql": sql, "params": self.params})

    def fetchall(self):
        wanted = set(self.params)
        return [dict(row) for row in self.rows if row["order_no"] in wanted]


class FakeConnection:
    def __init__(self, recorder, rows):
        self.recorder = recorder
        self.rows = rows
        self.cursor_obj = FakeCursor(recorder, rows)

    def cursor(self):
        return self.cursor_obj

    def close(self):
        pass


class FakeStore:
    def __init__(self, pending):
        self.pending = pending
        self.rejected: list[tuple] = []
        self.fail_on: set[int] = set()

    def list(self, status, limit):
        assert status == "pending"
        return self.pending[:limit]

    def reject(self, sid, actor, reason):
        if sid in self.fail_on:
            raise RuntimeError(f"模拟拒绝失败 {sid}")
        self.rejected.append((sid, actor, reason))
        return {"id": sid, "status": "rejected"}


def _suggestion(sid, numbers, suggestion_type="suggest_waves", content=None):
    payload = content if content is not None else {
        "ok": True,
        "tool": "suggest_waves",
        "data": [{"order_numbers": numbers}] if numbers is not None else [{}],
    }
    return {
        "id": sid,
        "suggestion_type": suggestion_type,
        "content": payload,
    }


def test_extract_order_numbers_from_real_suggestion_shape():
    content = {
        "ok": True,
        "tool": "suggest_waves",
        "data": [
            {"order_numbers": ["AI-ORD-001"]},
            {"order_numbers": ["AI-ORD-002", "AI-ORD-003", "AI-ORD-001"]},
        ],
    }
    assert extract_order_numbers(content) == ["AI-ORD-001", "AI-ORD-002", "AI-ORD-003"]
    assert extract_order_numbers(json.dumps(content, ensure_ascii=False)) == [
        "AI-ORD-001", "AI-ORD-002", "AI-ORD-003",
    ]
    assert extract_order_numbers({"data": [{"orderNumbers": "AI-ORD-009"}]}) == ["AI-ORD-009"]
    assert extract_order_numbers("not json") == []
    assert extract_order_numbers({"ok": True}) == []


def test_decide_stale_actionable_and_blocked():
    fresh = [{"order_no": "A", "status": 2, "wave_id": None}]
    assert decide_stale(fresh) == (False, "")

    stale, reason = decide_stale([{"order_no": "A", "status": 3, "wave_id": 123}])
    assert stale is True and "已加波次" in reason and "A" in reason

    stale, reason = decide_stale([{"order_no": "B", "status": None, "wave_id": None}])
    assert stale is True and "查无此单" in reason

    stale, reason = decide_stale(
        [{"order_no": "A", "status": 2, "wave_id": None},
         {"order_no": "B", "status": 9, "wave_id": None}]
    )
    assert stale is True and "已出库" in reason

    # 换 WMS 后可用不同"可操作状态"值
    assert decide_stale([{"order_no": "A", "status": 5}], actionable_status=5) == (False, "")


def test_sweep_config_from_env(monkeypatch):
    monkeypatch.setenv("SUGGESTION_SWEEP_ENABLED", "false")
    monkeypatch.setenv("SUGGESTION_SWEEP_INTERVAL_SECONDS", "1")
    monkeypatch.setenv("SUGGESTION_SWEEP_LOOKBACK", "50")
    monkeypatch.setenv("SUGGESTION_SWEEP_ACTIONABLE_STATUS", "7")
    config = SweepConfig.from_env()
    assert config.enabled is False
    assert config.interval_seconds == 5.0  # 下限保护，防止误配刷屏
    assert config.lookback_limit == 50
    assert config.actionable_status == 7


def test_sweeper_rejects_only_stale_orders(monkeypatch):
    rows = [
        {"order_no": "AI-ORD-001", "status": 3, "wave_id": 879168791658565},
        {"order_no": "AI-ORD-002", "status": 2, "wave_id": None},
    ]
    recorder: list[dict] = []
    monkeypatch.setattr(
        staleness.pymysql,
        "connect",
        lambda **kwargs: FakeConnection(recorder, rows),
    )
    pending = [
        _suggestion(11, ["AI-ORD-001"]),
        _suggestion(12, ["AI-ORD-002"]),
        _suggestion(13, ["AI-ORD-404"]),  # 业务库查无此单，也应失效
        _suggestion(14, None),
        _suggestion(15, ["AI-ORD-001"], suggestion_type="forecast_demand"),
    ]
    store = FakeStore(pending)
    sweeper = StalenessSweeper(store, FakeAdapter(), SweepConfig())

    result = sweeper.sweep_once()

    assert result["checked"] == 4  # 只巡检 suggest_waves
    assert result["stale"] == 2 and result["rejected"] == 2
    assert result["errors"] == []
    assert [sid for sid, _, _ in store.rejected] == [11, 13]
    assert all(actor == staleness.ACTOR for _, actor, _ in store.rejected)
    assert "已加波次" in store.rejected[0][2]
    assert "查无此单" in store.rejected[1][2]
    assert sweeper.last_swept_at is not None

    # 表名/列名全部来自适配器；SQL 参数化，订单号不拼进 SQL
    sql = recorder[0]["sql"]
    assert "`biz_db`.`wms_outbound_order`" in sql
    assert "order_no" in sql and "status" in sql and "wave_id" in sql
    assert "AI-ORD-001" not in sql
    assert recorder[0]["params"] == ("AI-ORD-001",)


def test_sweeper_continues_after_single_failure(monkeypatch):
    rows = [{"order_no": "A", "status": 3, "wave_id": 1}]
    monkeypatch.setattr(
        staleness.pymysql,
        "connect",
        lambda **kwargs: FakeConnection([], rows),
    )
    store = FakeStore([_suggestion(21, ["A"]), _suggestion(22, ["A"])])
    store.fail_on.add(21)
    result = StalenessSweeper(store, FakeAdapter(), SweepConfig()).sweep_once()
    assert result["stale"] == 2 and result["rejected"] == 1
    assert result["errors"][0]["id"] == 21 and "模拟拒绝失败" in result["errors"][0]["error"]


def test_sweeper_accepts_sql_adapter_shape(monkeypatch):
    """main.py 里传入的是 SqlAdapter（.config + 已解析的 connection_kwargs）。"""
    class FakeSqlAdapter:
        config = FakeAdapter()
        connection_kwargs = FakeAdapter().connection_kwargs()

    monkeypatch.setattr(
        staleness.pymysql,
        "connect",
        lambda **kwargs: FakeConnection([], []),
    )
    sweeper = StalenessSweeper(FakeStore([]), FakeSqlAdapter(), SweepConfig())
    assert sweeper.table == "wms_outbound_order"
    assert sweeper.database == "biz_db"


def test_sweeper_rejects_invalid_sql_identifiers():
    class BadAdapter(FakeAdapter):
        tables = {"outbound_order": "wms_outbound_order; DROP TABLE x"}

    with pytest.raises(ValueError, match="非法 SQL 标识符"):
        StalenessSweeper(FakeStore([]), BadAdapter(), SweepConfig())


def test_sweeper_survives_store_failure(monkeypatch):
    monkeypatch.setattr(
        staleness.pymysql,
        "connect",
        lambda **kwargs: FakeConnection([], []),
    )

    class BrokenStore:
        def list(self, status, limit):
            raise RuntimeError("审计库暂时不可用")

    result = StalenessSweeper(BrokenStore(), FakeAdapter(), SweepConfig()).sweep_once()
    assert result["checked"] == 0
    assert result["errors"][0]["scope"] == "sweep"


def test_actionable_status_constant_matches_config_default():
    assert ACTIONABLE_STATUS == 2 == SweepConfig().actionable_status


def test_rules_cover_all_six_business_domains():
    rules = load_rules()
    expected = {
        "suggest_waves": "outbound_order",
        "wms_recommend_pick": "outbound_order",
        "wms_recommend_putaway": "inbound_order",
        "suggest_locations": "inbound_order",
        "suggest_pick_path": "pick_task",
        "suggest_reslot": "task",
        "suggest_stocktake": "check_order",
        "suggest_movement": "movement_order",
    }
    for name, entity in expected.items():
        assert name in rules and rules[name].entity == entity
    assert rules["suggest_stocktake"].allowed_status == (1, 2)
    assert rules["suggest_movement"].allowed_status == (1, 2)
    assert rules["wms_recommend_putaway"].allowed_status == (1, 2)


def test_extract_keys_reads_input_params_and_content():
    rules = load_rules()
    putaway = {
        "input_params": {"inbound_order_id": 990000000000601},
        "content": {"data": [{"order_numbers": ["X"]}]},
    }
    assert extract_keys(putaway, rules["wms_recommend_putaway"]) == ["990000000000601"]
    waves = {
        "input_params": {},
        "content": {"data": [{"order_numbers": ["AI-ORD-001", "AI-ORD-002"]}]},
    }
    assert extract_keys(waves, rules["suggest_waves"]) == ["AI-ORD-001", "AI-ORD-002"]


def test_decide_stale_by_rule_for_check_and_movement():
    rules = load_rules()
    stale, reason = decide_stale_by_rule(
        [{"business_key": "PD-001", "status": 9}], rules["suggest_stocktake"]
    )
    assert stale is True and "已完成" in reason
    fresh, reason = decide_stale_by_rule(
        [{"business_key": "PD-002", "status": 2}], rules["suggest_stocktake"]
    )
    assert fresh is False and reason == ""
    stale, reason = decide_stale_by_rule(
        [{"business_key": "MV-001", "status": 2}], rules["suggest_movement"]
    )
    assert stale is False, reason


def test_sweeper_rejects_stocktake_and_movement_suggestions(monkeypatch):
    class MultiAdapter(FakeAdapter):
        tables = {
            "outbound_order": "wms_outbound_order",
            "check_order": "wms_check_order",
            "movement_order": "wms_movement_order",
        }
        columns = {
            "outbound_order": {"order_no": "order_no", "status": "status", "wave_id": "wave_id"},
            "check_order": {"id": "id", "status": "status"},
            "movement_order": {"id": "id", "status": "status"},
        }

    calls: list[tuple] = []

    class MultiConnection(FakeConnection):
        def cursor(self):
            return MultiCursor(self.recorder, self.rows)

    class MultiCursor(FakeCursor):
        def fetchall(self):
            calls.append(tuple(self.params))
            if "wms_check_order" in self.recorder[-1]["sql"]:
                return [{"business_key": "100", "status": 9}]
            return [{"business_key": "200", "status": 2}]

    monkeypatch.setattr(
        staleness.pymysql, "connect", lambda **kwargs: MultiConnection([], [])
    )
    pending = [
        {
            "id": 61,
            "suggestion_type": "suggest_stocktake",
            "content": {"data": [{"check_order_id": 100}]},
        },
        {
            "id": 62,
            "suggestion_type": "suggest_movement",
            "content": {"data": [{"movement_order_id": 200}]},
        },
    ]
    store = FakeStore(pending)
    result = StalenessSweeper(store, MultiAdapter(), SweepConfig()).sweep_once()
    assert result["checked"] == 2
    assert result["stale"] == 1 and result["rejected"] == 1
    assert [sid for sid, _, _ in store.rejected] == [61]
    assert "已完成" in store.rejected[0][2]
    assert set(calls) == {("100",), ("200",)}
