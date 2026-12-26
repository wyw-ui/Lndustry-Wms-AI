"""Proactive staleness sweep for pending AI suggestions.

Background (real race found on 2026-12-09):
    WmsWaveAutoJob scans approved-but-unwaved outbound orders every minute.
    The AI wave suggestion also requires status=2 when its confirm button is
    pressed. When the background job wins, the user sees a confirmable card
    that cannot actually execute.

The sweeper checks the business object behind every pending suggestion:
    - a suggestion is stale as soon as its object left the actionable status;
    - stale suggestions are rejected through AuditStore.reject (state machine
      plus row lock), and a reject audit row is written;
    - the business database is read-only here; only the AI audit DB is written.

Rules (statuses and key paths) live in config/staleness_rules.yaml; physical
table and column names come from the active adapter YAML.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from typing import Any, Mapping

import pymysql
import yaml
from pymysql.cursors import DictCursor

from ..config import BASE_DIR

logger = logging.getLogger(__name__)

ACTOR = "ai-staleness-sweeper"
ACTIONABLE_STATUS = 2
STALE_PREFIX = "[已过期·需重新生成]"
RULES_PATH = BASE_DIR / "config" / "staleness_rules.yaml"
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
STATUS_LABELS = {
    0: "已作废",
    1: "待审核",
    2: "已审核",
    3: "已加波次",
    4: "拣货中",
    5: "待复核",
    6: "出库任务已创建",
    9: "已出库",
}


def _ident(name: str) -> str:
    value = str(name or "")
    if not _IDENT_RE.fullmatch(value):
        raise ValueError(f"非法 SQL 标识符: {value!r}")
    return f"`{value}`"


@dataclass(frozen=True)
class SweepConfig:
    enabled: bool = True
    interval_seconds: float = 60.0
    lookback_limit: int = 200
    actionable_status: int = ACTIONABLE_STATUS

    @classmethod
    def from_env(cls) -> "SweepConfig":
        def flag(name: str, default: bool) -> bool:
            raw = os.environ.get(name)
            if raw is None or raw == "":
                return default
            return raw.strip().lower() in ("1", "true", "yes", "on")

        def number(name: str, default: float) -> float:
            raw = os.environ.get(name)
            if not raw:
                return default
            try:
                return float(raw)
            except ValueError:
                return default

        return cls(
            enabled=flag("SUGGESTION_SWEEP_ENABLED", True),
            interval_seconds=max(5.0, number("SUGGESTION_SWEEP_INTERVAL_SECONDS", 60.0)),
            lookback_limit=max(1, int(number("SUGGESTION_SWEEP_LOOKBACK", 200))),
            actionable_status=int(number("SUGGESTION_SWEEP_ACTIONABLE_STATUS", ACTIONABLE_STATUS)),
        )


@dataclass(frozen=True)
class StaleRule:
    label: str
    entity: str
    key_column: str
    key_paths: tuple[str, ...] = ()
    input_key_paths: tuple[str, ...] = ()
    allowed_status: tuple[int, ...] = ()
    require_empty: tuple[str, ...] = ()
    status_labels: Mapping[int, str] = field(default_factory=dict)

    @classmethod
    def from_mapping(cls, name: str, raw: Mapping[str, Any], labels: Mapping[str, Any]) -> "StaleRule":
        return cls(
            label=str(raw.get("label") or name),
            entity=str(raw.get("entity") or ""),
            key_column=str(raw.get("key_column") or "id"),
            key_paths=tuple(str(x) for x in (raw.get("key_paths") or [])),
            input_key_paths=tuple(str(x) for x in (raw.get("input_key_paths") or [])),
            allowed_status=tuple(int(x) for x in (raw.get("allowed_status") or [])),
            require_empty=tuple(str(x) for x in (raw.get("require_empty") or [])),
            status_labels={
                int(k): str(v)
                for k, v in (labels.get(str(raw.get("entity") or "")) or {}).items()
            },
        )


@dataclass(frozen=True)
class StalePolicy:
    """P3-10 过期建议展示与执行闭环口径。"""

    on_stale: str = "reject"
    display: str = "mark_red"
    hide_from_confirm: bool = True
    execute_expired: str = "block"
    recalculation: str = "manual_regenerate"
    stale_prefix: str = STALE_PREFIX
    user_guidance: str = "业务对象状态已变化，建议已失效并标红；请重新提问生成最新建议，勿直接执行旧建议。"

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any] | None) -> "StalePolicy":
        raw = raw or {}
        return cls(
            on_stale=str(raw.get("on_stale") or "reject"),
            display=str(raw.get("display") or "mark_red"),
            hide_from_confirm=bool(raw.get("hide_from_confirm", True)),
            execute_expired=str(raw.get("execute_expired") or "block"),
            recalculation=str(raw.get("recalculation") or "manual_regenerate"),
            stale_prefix=str(raw.get("stale_prefix") or STALE_PREFIX),
            user_guidance=str(raw.get("user_guidance") or cls.user_guidance),
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "on_stale": self.on_stale,
            "display": self.display,
            "hide_from_confirm": self.hide_from_confirm,
            "execute_expired": self.execute_expired,
            "recalculation": self.recalculation,
            "stale_prefix": self.stale_prefix,
            "user_guidance": self.user_guidance,
        }


@lru_cache(maxsize=1)
def load_policy() -> StalePolicy:
    data = yaml.safe_load(RULES_PATH.read_text(encoding="utf-8")) or {}
    return StalePolicy.from_mapping(data.get("policy"))


@lru_cache(maxsize=1)
def load_rules() -> dict[str, StaleRule]:
    data = yaml.safe_load(RULES_PATH.read_text(encoding="utf-8")) or {}
    labels = data.get("status_labels") or {}
    return {
        str(name): StaleRule.from_mapping(str(name), raw or {}, labels)
        for name, raw in (data.get("rules") or {}).items()
    }


def extract_order_numbers(content: Any) -> list[str]:
    """Extract order_numbers from a suggestion payload (data list / top-level / JSON text)."""
    numbers: list[str] = []
    if isinstance(content, str):
        try:
            content = json.loads(content)
        except (TypeError, ValueError):
            return numbers
    nodes: list[Any] = []
    if isinstance(content, Mapping):
        data = content.get("data")
        if isinstance(data, list):
            nodes.extend(data)
        else:
            nodes.append(content)
    elif isinstance(content, list):
        nodes.extend(content)
    for node in nodes:
        if not isinstance(node, Mapping):
            continue
        for key in ("order_numbers", "orderNumbers", "order_nos"):
            value = node.get(key)
            if isinstance(value, (list, tuple)):
                numbers.extend(str(x).strip() for x in value if str(x).strip())
            elif isinstance(value, str) and value.strip():
                numbers.append(value.strip())
    return list(dict.fromkeys(numbers))


def _content_nodes(content: Any) -> list[Mapping[str, Any]]:
    if isinstance(content, str):
        try:
            content = json.loads(content)
        except (TypeError, ValueError):
            return []
    if isinstance(content, list):
        return [node for node in content if isinstance(node, Mapping)]
    if not isinstance(content, Mapping):
        return []
    data = content.get("data")
    if isinstance(data, list):
        return [node for node in data if isinstance(node, Mapping)]
    return [content]


def extract_keys(suggestion: Mapping[str, Any], rule: StaleRule) -> list[str]:
    """Collect business keys from input_params first, then from the content payload."""
    values: list[str] = []

    def add(value: Any) -> None:
        if value is None or isinstance(value, (dict, bool)):
            return
        if isinstance(value, (list, tuple)):
            for item in value:
                add(item)
            return
        text = str(value).strip()
        if text:
            values.append(text)

    params = suggestion.get("input_params")
    sources: list[Mapping[str, Any]] = []
    if isinstance(params, Mapping):
        sources.append(params)
    sources.extend(_content_nodes(suggestion.get("content")))
    paths = (*rule.input_key_paths, *rule.key_paths)
    for source in sources:
        for path in paths:
            add(source.get(path))
    return list(dict.fromkeys(values))


def _status_text(rule: StaleRule, status: Any) -> str:
    if status is None or str(status).strip() == "":
        return "业务库查无此单"
    try:
        code = int(status)
    except (TypeError, ValueError):
        return f"状态{status}"
    return str(rule.status_labels.get(code) or STATUS_LABELS.get(code) or f"状态{code}")


def decide_stale_by_rule(
    rows: list[Mapping[str, Any]], rule: StaleRule
) -> tuple[bool, str]:
    """Decide whether any referenced object has already been processed."""
    actionable: list[str] = []
    blockers: list[str] = []
    for row in rows:
        key = str(row.get("business_key") or row.get("order_no") or row.get("id") or "")
        status = row.get("status")
        if status is None or str(status).strip() == "":
            blockers.append(f"{key}：{_status_text(rule, status)}")
            continue
        try:
            code = int(status)
        except (TypeError, ValueError):
            code = -1
        blocking = [column for column in rule.require_empty if row.get(column)]
        if code in rule.allowed_status and not blocking:
            actionable.append(key)
        else:
            reason = _status_text(rule, code)
            if blocking:
                reason += "（" + "、".join(f"{column}已生成" for column in blocking) + "）"
            blockers.append(f"{key}：{reason}")
    if blockers:
        return True, f"{rule.label}已失效：" + "；".join(blockers)
    if not actionable:
        return True, f"{rule.label}中的业务对象不存在，建议失效"
    return False, ""


def decide_stale(
    order_rows: list[Mapping[str, Any]], actionable_status: int = ACTIONABLE_STATUS
) -> tuple[bool, str]:
    """Backward-compatible helper for outbound wave orders."""
    rule = StaleRule(
        label="订单",
        entity="outbound_order",
        key_column="order_no",
        allowed_status=(actionable_status,),
        require_empty=("wave_id",),
        status_labels=dict(STATUS_LABELS),
    )
    return decide_stale_by_rule(order_rows, rule)


class StalenessSweeper:
    """Sweep pending suggestions and reject those whose business object moved on."""

    def __init__(
        self,
        store: Any,
        adapter: Any,
        config: SweepConfig | None = None,
        rules: Mapping[str, StaleRule] | None = None,
    ) -> None:
        self.store = store
        self.config = config or SweepConfig.from_env()
        self.rules = dict(rules if rules is not None else load_rules())
        cfg = getattr(adapter, "config", adapter)
        kwargs = getattr(adapter, "connection_kwargs", None)
        if callable(kwargs):
            kwargs = kwargs()
        if not isinstance(kwargs, Mapping) or not kwargs:
            kwargs = cfg.connection_kwargs()
        self.connection_kwargs = dict(kwargs)
        self.database = str(
            getattr(cfg, "database", "") or self.connection_kwargs.get("database") or ""
        )
        self.tables = dict(getattr(cfg, "tables", {}) or {})
        self.columns = dict(getattr(cfg, "columns", {}) or {})
        for rule in self.rules.values():
            table = self.tables.get(rule.entity)
            if table:
                _ident(str(table))
        if self.database:
            _ident(self.database)
        outbound_columns = self.columns.get("outbound_order", {}) or {}
        self.table = str(self.tables.get("outbound_order") or "")
        self.col_order_no = str(outbound_columns.get("order_no") or "order_no")
        self.col_status = str(outbound_columns.get("status") or "status")
        self.col_wave_id = str(outbound_columns.get("wave_id") or "wave_id")
        self.last_result: dict[str, Any] = {}
        self.last_swept_at: str | None = None

    def _query(self, keys: list[str], rule: StaleRule) -> list[dict[str, Any]]:
        if not keys:
            return []
        table = self.tables.get(rule.entity)
        entity_columns = self.columns.get(rule.entity, {}) or {}
        if not table:
            raise ValueError(f"适配器未映射实体 {rule.entity}")
        key_column = str(entity_columns.get(rule.key_column) or rule.key_column)
        status_column = str(entity_columns.get("status") or "status")
        select = [
            f"{_ident(key_column)} AS business_key",
            f"{_ident(status_column)} AS status",
        ]
        for column in rule.require_empty:
            physical = entity_columns.get(column, column)
            select.append(_ident(str(physical)))
        target = _ident(table)
        if self.database:
            target = f"{_ident(self.database)}.{target}"
        sql = (
            f"SELECT {', '.join(select)} FROM {target} "
            f"WHERE {_ident(key_column)} IN ({','.join(['%s'] * len(keys))})"
        )
        kwargs = {**self.connection_kwargs, "cursorclass": DictCursor, "autocommit": True}
        connection = pymysql.connect(**kwargs)
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql, tuple(keys))
                return [dict(row) for row in (cursor.fetchall() or [])]
        finally:
            connection.close()

    def sweep_once(self) -> dict[str, Any]:
        policy = load_policy()
        result: dict[str, Any] = {
            "checked": 0,
            "stale": 0,
            "rejected": 0,
            "errors": [],
            "details": [],
            "by_type": {},
            "policy": policy.as_dict(),
        }
        try:
            pending = self.store.list("pending", self.config.lookback_limit)
            candidates = [s for s in pending if s.get("suggestion_type") in self.rules]
            result["checked"] = len(candidates)
            for suggestion in candidates:
                sid = int(suggestion.get("id") or 0)
                suggestion_type = str(suggestion.get("suggestion_type") or "")
                rule = self.rules[suggestion_type]
                by_type = result["by_type"].setdefault(
                    suggestion_type, {"label": rule.label, "checked": 0, "rejected": 0}
                )
                by_type["checked"] += 1
                if not sid:
                    continue
                try:
                    keys = extract_keys(suggestion, rule)
                    if not keys:
                        continue
                    rows = self._query(keys, rule)
                    found = {
                        str(row.get("business_key") or row.get("order_no") or row.get("id") or "")
                        for row in rows
                    }
                    missing = [
                        {"business_key": key, "status": None} for key in keys if key not in found
                    ]
                    stale, reason = decide_stale_by_rule([*rows, *missing], rule)
                    if not stale:
                        continue
                    result["stale"] += 1
                    full_reason = (
                        reason if reason.startswith(policy.stale_prefix)
                        else f"{policy.stale_prefix}{reason}"
                    )
                    self.store.reject(sid, ACTOR, full_reason)
                    result["rejected"] += 1
                    by_type["rejected"] += 1
                    result["details"].append(
                        {
                            "id": sid,
                            "type": rule.label,
                            "reason": full_reason,
                            "keys": keys,
                            "display": policy.display,
                            "hide_from_confirm": policy.hide_from_confirm,
                            "recalculation_required": policy.recalculation == "manual_regenerate",
                            "user_guidance": policy.user_guidance,
                        }
                    )
                except Exception as exc:
                    result["errors"].append({"id": sid, "error": str(exc)})
                    logger.warning("巡检建议 #%s 失败：%s", sid, exc)
        except Exception as exc:
            result["errors"].append({"scope": "sweep", "error": str(exc)})
            logger.warning("建议时效巡检失败：%s", exc)
        self.last_result = result
        self.last_swept_at = datetime.now().isoformat(timespec="seconds")
        return result
