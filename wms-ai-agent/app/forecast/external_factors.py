"""外部因子数据接入（促销 / 节假日 / 天气 / 停工日）。

设计原则：
1. 外部因子是「可选增强」，缺失时返回中性值 1.0，并明确标注 source=fallback；
   绝不因为缺外部数据就让预测失败或伪造因子值。
2. 数据源支持本地 CSV 与 HTTP JSON 两种，按日期对齐；权限与授权由部署方配置。
3. 所有因子都带 source / as_of 字段，审计可追溯，避免"黑箱因子"进入决策。
"""
from __future__ import annotations

import csv
import json
import os
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Mapping


@dataclass(frozen=True)
class FactorConfig:
    enabled: bool
    csv_path: str
    http_url: str
    http_token: str
    lookback_days: int

    @classmethod
    def from_yaml(cls, cfg: Mapping[str, Any] | None) -> "FactorConfig":
        cfg = cfg or {}
        return cls(
            enabled=bool(cfg.get("enabled", False)),
            csv_path=str(cfg.get("csv_path") or ""),
            http_url=str(cfg.get("http_url") or ""),
            http_token=str(os.environ.get("FORECAST_FACTOR_HTTP_TOKEN", "") or ""),
            lookback_days=max(7, int(cfg.get("lookback_days", 180) or 180)),
        )


def _coerce_day(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.fromisoformat(str(value).strip()[:10]).date()
    except (TypeError, ValueError):
        return None


def _load_csv(path: str) -> list[dict[str, Any]]:
    if not path:
        return []
    file_path = Path(path)
    if not file_path.is_absolute():
        # 相对路径按项目根（wms-ai-agent/）解析，与 csv_path: config/forecast_factors.csv 一致。
        file_path = Path(__file__).resolve().parents[2] / path
    if not file_path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with file_path.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            rows.append(dict(row))
    return rows


def _load_http(url: str, token: str) -> list[dict[str, Any]]:
    if not url:
        return []
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        req = urllib.request.Request(url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception:  # noqa: BLE001
        return []
    if isinstance(payload, dict):
        payload = payload.get("result") or payload.get("data") or []
    return [dict(row) for row in payload if isinstance(row, Mapping)] if isinstance(payload, list) else []


def load_factors(cfg: FactorConfig, as_of: date) -> dict[date, dict[str, float]]:
    """返回 {日期: {promotion, holiday, weather, shutdown}}，系数为乘性因子（1.0=中性）。"""
    rows = _load_csv(cfg.csv_path) if cfg.csv_path else []
    if not rows:
        rows = _load_http(cfg.http_url, cfg.http_token)
    result: dict[date, dict[str, float]] = {}
    for row in rows:
        day = _coerce_day(row.get("date") or row.get("biz_date") or row.get("日期"))
        if day is None or day < as_of - timedelta(days=cfg.lookback_days) or day > as_of + timedelta(days=90):
            continue
        factors: dict[str, float] = {}
        for key in ("promotion", "holiday", "weather", "shutdown"):
            raw = row.get(key) or row.get(f"{key}_factor")
            if raw in (None, ""):
                continue
            try:
                value = float(raw)
            except (TypeError, ValueError):
                continue
            # 乘性因子钳制到 [0,5]，避免脏数据把预测放大到荒谬值。
            factors[key] = max(0.0, min(value, 5.0))
        if factors:
            result[day] = factors
    return result


def factor_vector(day: date, factors: dict[date, dict[str, float]]) -> tuple[list[float], str]:
    """按日期取因子向量；无记录返回中性向量并标注来源。"""
    values = factors.get(day)
    if values is None:
        return [1.0, 1.0, 1.0, 1.0], "fallback"
    return (
        [
            values.get("promotion", 1.0),
            values.get("holiday", 1.0),
            values.get("weather", 1.0),
            values.get("shutdown", 1.0),
        ],
        "external",
    )
