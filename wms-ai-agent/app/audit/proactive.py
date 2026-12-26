"""主动决策调度：定时生成只读 AI 建议，写入审计中心等待人工审批。

与"被动问答"互补：不等用户提问，按配置周期对缺货/异常/履约风险做巡检，
结果只写 AI 审计库（pending），不写业务库。建议身份去重，避免每分钟重复刷屏。

配置（环境变量）：
  AI_PROACTIVE_ENABLED=true
  AI_PROACTIVE_INTERVAL_SECONDS=900（默认15分钟）
  AI_PROACTIVE_TOOLS=predict_stockout,detect_anomalies,predict_fulfillment_risk
"""
from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass, field
from typing import Any

from .identity import identity_hash

logger = logging.getLogger(__name__)

DEFAULT_TOOLS = ("predict_stockout", "detect_anomalies", "predict_fulfillment_risk")


@dataclass(frozen=True)
class ProactiveConfig:
    enabled: bool
    interval_seconds: float
    tools: tuple[str, ...]

    @classmethod
    def from_env(cls) -> "ProactiveConfig":
        def flag(name: str, default: bool) -> bool:
            raw = os.environ.get(name)
            if raw is None or raw == "":
                return default
            return raw.strip().lower() in {"1", "true", "yes", "on"}

        raw_tools = os.environ.get("AI_PROACTIVE_TOOLS", ",".join(DEFAULT_TOOLS))
        tools = tuple(item.strip() for item in str(raw_tools).split(",") if item.strip())
        try:
            interval = max(60.0, float(os.environ.get("AI_PROACTIVE_INTERVAL_SECONDS", "900")))
        except ValueError:
            interval = 900.0
        return cls(enabled=flag("AI_PROACTIVE_ENABLED", False), interval_seconds=interval, tools=tools)


class ProactiveScheduler:
    def __init__(self, registry: Any, store: Any, adapter: Any, config: ProactiveConfig) -> None:
        self.registry = registry
        self.store = store
        self.adapter = adapter
        self.config = config
        self.last_run_at: str | None = None
        self.last_result: dict[str, Any] = {}
        self._task: asyncio.Task[Any] | None = None
        self._seen: set[str] = set()

    async def _load_seen(self) -> None:
        try:
            rows = await asyncio.to_thread(self.store.list, None, 500)
            self._seen = {
                str(row.get("identity_hash") or "")
                for row in rows if row.get("identity_hash")
            }
        except Exception:  # noqa: BLE001
            self._seen = set()

    async def run_once(self) -> dict[str, Any]:
        await self._load_seen()
        result: dict[str, Any] = {"checked": 0, "created": 0, "skipped": 0, "errors": [], "tools": {}}
        for name in self.config.tools:
            try:
                raw = await self.registry.call(name, {})
                result["checked"] += 1
                if not isinstance(raw, dict) or not raw.get("ok"):
                    result["errors"].append({"tool": name, "error": str(raw.get("error") if isinstance(raw, dict) else raw)})
                    continue
                content = {"tool": name, "data": raw.get("data") or [], "meta": raw.get("meta") or {}}
                fingerprint = identity_hash(name, content)
                result["tools"][name] = {"rows": len(content["data"]), "identity_hash": fingerprint}
                if fingerprint in self._seen or not content["data"]:
                    result["skipped"] += 1
                    continue
                await asyncio.to_thread(
                    self.store.create, name, self.adapter.config.name, "native",
                    getattr(self.adapter.config, "execution_mode", "audit_only") or "audit_only",
                    {}, content,
                )
                self._seen.add(fingerprint)
                result["created"] += 1
            except Exception as exc:  # noqa: BLE001
                result["errors"].append({"tool": name, "error": f"{type(exc).__name__}: {exc}"})
        self.last_run_at = __import__("datetime").datetime.now().isoformat(timespec="seconds")
        self.last_result = result
        logger.info("主动建议巡检完成：%s", result)
        return result

    async def _loop(self) -> None:
        await self._load_seen()
        while True:
            try:
                await asyncio.sleep(self.config.interval_seconds)
                await self.run_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning("主动建议巡检异常：%s", exc)

    def start(self) -> None:
        if self.config.enabled and self._task is None:
            self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    def snapshot(self) -> dict[str, Any]:
        return {
            "enabled": self.config.enabled,
            "interval_seconds": self.config.interval_seconds,
            "tools": list(self.config.tools),
            "last_run_at": self.last_run_at,
            "last_result": self.last_result,
        }
