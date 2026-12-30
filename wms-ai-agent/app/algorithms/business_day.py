"""第 57 轮 P1-J：业务日切/夜班跨日归属默认安全（unknown，不自动归日）。

业务规则未由客户书面定义前，任何按本机时区、自然日或猜测的夜班切分都会造成
跨日汇总错误。本模块提供单一真源纯函数：未显式配置业务日切点、夜班归属策略与
决策时区时，一律返回 status=unknown / business_day=None，拒绝自动归日。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

UNCONFIGURED_STATUS = "unknown"


def business_day_of(
    occurred_at: datetime | date | None,
    *,
    cutoff_hour: int | None = None,
    night_shift_policy: str | None = None,
    timezone_name: str | None = None,
) -> dict[str, Any]:
    """计算业务日归属；规则未显式配置时默认安全，不猜测、不自动归日。

    cutoff_hour: 业务日切点（0-23），如 8 表示 08:00 切日；None 表示未配置。
    night_shift_policy: 跨日归属策略，仅允许 "next_day" / "same_day"；None/unknown 表示未配置。
    timezone_name: 显式注入的决策时区（如 Asia/Shanghai）；None 表示未配置。
    """
    result: dict[str, Any] = {
        "status": UNCONFIGURED_STATUS,
        "business_day": None,
        "shift_attribution": "unknown",
        "configured": False,
        "reason": (
            "业务日切点/夜班跨日归属规则/决策时区未完整显式配置，"
            "默认 unknown，不自动归日、不按本机时区猜测（须客户业务规则签字后启用）"
        ),
    }
    if occurred_at is None:
        return result
    if cutoff_hour is None or not (0 <= int(cutoff_hour) <= 23):
        return result
    if night_shift_policy not in {"next_day", "same_day"}:
        return result
    tz_name = str(timezone_name or "").strip()
    if not tz_name:
        return result
    try:
        tz = ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        # 非法时区名 fail-closed：不静默按原始 UTC/本机小时归日
        result["reason"] = f"决策时区 {tz_name!r} 不可解析，拒绝自动归日"
        return result

    if isinstance(occurred_at, datetime):
        # aware 时间必须先转换到显式决策时区再取日/小时；
        # naive 时间按已处于该决策时区处理（不按本机时区猜测）。
        local = (
            occurred_at.astimezone(tz)
            if occurred_at.tzinfo is not None else occurred_at.replace(tzinfo=tz)
        )
        day = local.date()
        hour = local.hour
    else:
        day = occurred_at
        hour = 0
    is_after_cutoff = hour >= int(cutoff_hour)
    if is_after_cutoff and night_shift_policy == "next_day":
        target = day + timedelta(days=1)
    elif not is_after_cutoff and night_shift_policy == "next_day":
        target = day
    else:
        target = day
    result.update({
        "status": "configured",
        "business_day": target.isoformat(),
        "shift_attribution": night_shift_policy,
        "configured": True,
        "reason": "按显式配置的业务日切点与夜班归属策略计算",
    })
    return result
