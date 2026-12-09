"""建议时效性巡检：主动发现"待确认建议对应业务对象已被后台改动"的情况。

背景（2026-12-09 真实发现的竞态）：
    后台 WmsWaveAutoJob 每分钟扫描"已审核未入波"订单自动成波。
    AI 的 suggest_waves 建议点"确认执行"时也要求订单 status=2（已审核未入波）。
    若后台先一步入波，订单变 status=3，前端"确认执行"会被后端拒绝——
    用户会看到"可确认却点不动"，且必须手动刷新才知道为什么。

本模块主动巡检 pending 建议的 content.data[].order_numbers，查业务订单当前状态：
    - 只要有一条订单不再是 status=2（已审核未入波），建议即判定为"已过期"；
    - 过期建议通过 store.reject 自动置为 rejected，并写审计日志（action=reject, actor=sweeper）；
    - 全程只读业务库，不改后台任何数据；只写 AI 审计库。

换 WMS 时只需改 config/adapters/*.yaml：业务表名、order_no/status/wave_id 列名
全部从适配器读取，Python 代码不出现物理表名；status 的"可成波"值可用
SUGGESTION_SWEEP_ACTIONABLE_STATUS 覆盖。
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping

import pymysql
from pymysql.cursors import DictCursor

logger = logging.getLogger(__name__)

ACTOR = "ai-staleness-sweeper"
ACTIONABLE_STATUS = 2  # WmsOutboundOrderStatusEnum.Approved（已审核未入波）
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
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _ident(name: str) -> str:
    """标识符白名单校验；防止配置错误/注入把 SQL 拼坏。"""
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


def extract_order_numbers(content: Any) -> list[str]:
    """从建议 content 中提取所有 order_numbers（兼容 data 列表 / 顶层列表 / JSON 字符串）。"""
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


def decide_stale(
    order_rows: list[Mapping[str, Any]], actionable_status: int = ACTIONABLE_STATUS
) -> tuple[bool, str]:
    """根据订单当前状态判断建议是否过期。

    order_rows 为按 order_no 查到的业务订单行（不存在的行由调用方补 status=None）。
    返回 (是否过期, 原因)。
    """
    actionable: list[str] = []
    blockers: list[str] = []
    for row in order_rows:
        no = str(row.get("order_no") or row.get("orderNo") or "")
        status = row.get("status")
        wave_id = row.get("wave_id") or row.get("waveId")
        if status is None or str(status).strip() == "":
            blockers.append(f"{no}：业务库查无此单")
            continue
        try:
            status_int = int(status)
        except (TypeError, ValueError):
            status_int = -1
        if status_int == actionable_status and not wave_id:
            actionable.append(no)
        else:
            state = STATUS_LABELS.get(status_int, f"状态{status_int}")
            blockers.append(f"{no}：{state}" + (f"（波次{wave_id}）" if wave_id else ""))
    if blockers:
        return True, "订单已被后台处理或不存在，建议失效：" + "；".join(blockers)
    if not actionable:
        return True, "建议中的订单号在业务库不存在，建议失效"
    return False, ""


class StalenessSweeper:
    """巡检器：查待确认建议 → 判定过期 → store.reject 写审计。

    adapter 只需提供 tables/columns/database/connection_kwargs()，
    与 app.config.AdapterConfig 的接口一致，便于纯单测用假对象注入。
    """

    def __init__(self, store: Any, adapter: Any, config: SweepConfig | None = None) -> None:
        self.store = store
        self.config = config or SweepConfig.from_env()
        # 兼容 AdapterConfig（connection_kwargs 是方法）与 SqlAdapter（是已解析的 dict）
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
        tables = getattr(cfg, "tables", {}) or {}
        columns = (getattr(cfg, "columns", {}) or {}).get("outbound_order", {}) or {}
        self.table = str(tables.get("outbound_order") or "")
        self.col_order_no = str(columns.get("order_no") or "order_no")
        self.col_status = str(columns.get("status") or "status")
        self.col_wave_id = str(columns.get("wave_id") or "wave_id")
        # 启动即校验，配置错了宁可巡检不可用，也不要拼出错误 SQL。
        for name in (self.table, self.col_order_no, self.col_status, self.col_wave_id):
            _ident(name)
        if self.database:
            _ident(self.database)
        self.last_result: dict[str, Any] = {}
        self.last_swept_at: str | None = None

    def _query_orders(self, order_numbers: list[str]) -> list[dict[str, Any]]:
        if not order_numbers:
            return []
        placeholders = ",".join(["%s"] * len(order_numbers))
        target = _ident(self.table)
        if self.database:
            target = f"{_ident(self.database)}.{target}"
        sql = (
            f"SELECT {_ident(self.col_order_no)} AS order_no, "
            f"{_ident(self.col_status)} AS status, "
            f"{_ident(self.col_wave_id)} AS wave_id "
            f"FROM {target} "
            f"WHERE {_ident(self.col_order_no)} IN ({placeholders})"
        )
        kwargs = {**self.connection_kwargs, "cursorclass": DictCursor, "autocommit": True}
        connection = pymysql.connect(**kwargs)
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql, tuple(order_numbers))
                return [dict(row) for row in (cursor.fetchall() or [])]
        finally:
            connection.close()

    def sweep_once(self) -> dict[str, Any]:
        """执行一次巡检，返回统计结果。异常被吞掉，保证不拖垮主服务。"""
        result: dict[str, Any] = {
            "checked": 0,
            "stale": 0,
            "rejected": 0,
            "errors": [],
            "details": [],
        }
        try:
            pending = self.store.list("pending", self.config.lookback_limit)
            # 只巡检波次建议：其它建议的 content 没有 order_numbers 语义
            candidates = [
                s for s in pending
                if s.get("suggestion_type") in ("suggest_waves",)
            ]
            result["checked"] = len(candidates)
            for suggestion in candidates:
                sid = int(suggestion.get("id") or 0)
                if not sid:
                    continue
                try:
                    numbers = extract_order_numbers(suggestion.get("content"))
                    if not numbers:
                        continue  # 没有订单号的建议不判定，避免误伤
                    rows = self._query_orders(numbers)
                    found = {
                        str(r.get("order_no") or r.get("orderNo") or "") for r in rows
                    }
                    missing = [
                        {"order_no": no, "status": None, "wave_id": None}
                        for no in numbers if no not in found
                    ]
                    stale, reason = decide_stale(
                        [*rows, *missing], self.config.actionable_status
                    )
                    if not stale:
                        continue
                    result["stale"] += 1
                    # 状态可能已被人工处理；reject 内部有 FOR UPDATE + 状态机校验，冲突会抛异常
                    self.store.reject(sid, ACTOR, reason)
                    result["rejected"] += 1
                    result["details"].append(
                        {"id": sid, "reason": reason, "order_numbers": numbers}
                    )
                except Exception as exc:  # 单条失败不影响其它
                    result["errors"].append({"id": sid, "error": str(exc)})
                    logger.warning("巡检建议 #%s 失败：%s", sid, exc)
        except Exception as exc:
            result["errors"].append({"scope": "sweep", "error": str(exc)})
            logger.warning("建议时效巡检失败：%s", exc)
        self.last_result = result
        self.last_swept_at = datetime.now().isoformat(timespec="seconds")
        return result
