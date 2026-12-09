"""生产灰度 P1：/health 探活缓存测试（mock DB/Ollama，不连库、不发网络请求）。"""
from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest

from app.main import app

EXPECTED_KEYS = {
    "status",
    "adapter",
    "dialect",
    "database",
    "db",
    "llm",
    "ollama",
    "tools",
    "audit",
    "suggestion_sweep",
}


class FakeConfig:
    name = "admin_net_wms"
    dialect = "mysql"
    database = "admin_wms_biz"


class FakeAdapter:
    def __init__(self) -> None:
        self.config = FakeConfig()
        self.calls = 0
        self.ok = True

    def health_check(self) -> bool:
        self.calls += 1
        return self.ok


class FakeOllamaClient:
    def __init__(self) -> None:
        self.calls = 0
        self.result: dict[str, Any] = {"ok": True, "version": "0.0.0"}

    async def health(self) -> dict[str, Any]:
        self.calls += 1
        return dict(self.result)


class FakeRegistry:
    def __init__(self) -> None:
        self.names_value = ["query_stock", "suggest_waves"]

    def names(self) -> list[str]:
        return list(self.names_value)


class FakeSettings:
    llm_backend = "ollama"
    llm_model = "qwen2.5:14b"
    llm_base_url = "http://127.0.0.1:11434"
    ollama_model = ""
    ollama_base_url = ""


@pytest.fixture
def health_env(monkeypatch: pytest.MonkeyPatch) -> tuple[FakeAdapter, FakeOllamaClient, FakeRegistry]:
    adapter, client, registry = FakeAdapter(), FakeOllamaClient(), FakeRegistry()
    monkeypatch.setattr(app.state, "adapter", adapter, raising=False)
    monkeypatch.setattr(app.state, "settings", FakeSettings(), raising=False)
    monkeypatch.setattr(app.state, "client", client, raising=False)
    monkeypatch.setattr(app.state, "registry", registry, raising=False)
    monkeypatch.setattr(app.state, "store", object(), raising=False)
    monkeypatch.setattr(app.state, "audit_error", None, raising=False)
    monkeypatch.setattr(app.state, "execution_mode", "audit_only", raising=False)
    # 每个用例从空缓存开始，避免复用上一个用例的探活结果。
    monkeypatch.setattr(app.state, "health_cache", None, raising=False)
    return adapter, client, registry


async def _get_health() -> httpx.Response:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as http:
        return await http.get("/health")


def test_ttl_hit_does_not_repeat_db_or_ollama(
    health_env: tuple[FakeAdapter, FakeOllamaClient, FakeRegistry],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, client, _ = health_env
    monkeypatch.setenv("HEALTH_CACHE_TTL", "5")

    async def scenario() -> tuple[httpx.Response, httpx.Response]:
        return await _get_health(), await _get_health()

    first, second = asyncio.run(scenario())
    assert app.state.health_cache.ttl == 5.0
    assert adapter.calls == 1
    assert client.calls == 1
    assert first.json()["db"] == second.json()["db"] == {"ok": True, "error": None}
    assert second.json()["ollama"] == {"ok": True, "version": "0.0.0"}


def test_ttl_expiry_refreshes_probe(
    health_env: tuple[FakeAdapter, FakeOllamaClient, FakeRegistry],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, client, _ = health_env
    monkeypatch.setenv("HEALTH_CACHE_TTL", "5")

    async def scenario() -> tuple[httpx.Response, httpx.Response]:
        first = await _get_health()
        app.state.health_cache._expires_at = 0.0  # 模拟 TTL 到期
        return first, await _get_health()

    first, second = asyncio.run(scenario())
    assert adapter.calls == 2
    assert client.calls == 2
    assert first.json()["ollama"] == second.json()["ollama"]


def test_ttl_zero_disables_cache(
    health_env: tuple[FakeAdapter, FakeOllamaClient, FakeRegistry],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, client, _ = health_env
    monkeypatch.setenv("HEALTH_CACHE_TTL", "0")

    async def scenario() -> None:
        await _get_health()
        await _get_health()
        await _get_health()

    asyncio.run(scenario())
    assert app.state.health_cache.ttl == 0.0
    assert adapter.calls == 3
    assert client.calls == 3


def test_response_shape_is_unchanged(
    health_env: tuple[FakeAdapter, FakeOllamaClient, FakeRegistry],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, client, registry = health_env
    monkeypatch.setenv("HEALTH_CACHE_TTL", "5")

    body = asyncio.run(_get_health()).json()
    assert set(body) == EXPECTED_KEYS
    assert body["status"] == "ok"
    assert body["adapter"] == "admin_net_wms"
    assert body["dialect"] == "mysql"
    assert body["database"] == "admin_wms_biz"
    assert body["db"] == {"ok": True, "error": None}
    assert body["ollama"] == client.result
    assert body["tools"] == registry.names()
    assert body["audit"] == {"ok": True, "error": None, "mode": "audit_only"}
    assert set(body["suggestion_sweep"]) == {
        "enabled", "available", "interval_seconds", "lookback_limit",
        "last_swept_at", "last_result", "error",
    }
    assert adapter.calls == 1


def test_concurrent_burst_shares_single_probe(
    health_env: tuple[FakeAdapter, FakeOllamaClient, FakeRegistry],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, client, _ = health_env
    monkeypatch.setenv("HEALTH_CACHE_TTL", "5")

    async def scenario() -> list[httpx.Response]:
        return list(await asyncio.gather(*[_get_health() for _ in range(8)]))

    results = asyncio.run(scenario())
    assert [r.status_code for r in results] == [200] * 8
    assert adapter.calls == 1
    assert client.calls == 1


def test_lightweight_fields_stay_realtime_on_cache_hit(
    health_env: tuple[FakeAdapter, FakeOllamaClient, FakeRegistry],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    adapter, _, registry = health_env
    monkeypatch.setenv("HEALTH_CACHE_TTL", "5")

    async def scenario() -> tuple[httpx.Response, httpx.Response]:
        first = await _get_health()
        registry.names_value = ["new_tool"]
        app.state.audit_error = "审计库不可用"
        return first, await _get_health()

    first, second = asyncio.run(scenario())
    assert adapter.calls == 1
    assert first.json()["tools"] == ["query_stock", "suggest_waves"]
    assert second.json()["tools"] == ["new_tool"]
    assert first.json()["audit"]["ok"] is True
    assert second.json()["audit"] == {
        "ok": False,
        "error": "审计库不可用",
        "mode": "audit_only",
    }
