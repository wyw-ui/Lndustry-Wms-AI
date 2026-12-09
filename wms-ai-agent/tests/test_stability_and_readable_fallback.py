"""Ollama 瞬态重试与兜底可读化回归。"""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from app.agent.ollama_client import OllamaClient
from app.agent.render import (
    extract_numbers,
    has_hallucinated_number,
    render_executed_fallback,
)


class FakeResponse:
    def __init__(self, payload: dict | None = None) -> None:
        self.payload = payload or {"message": {"content": "ok"}}
        self.status_code = 200

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self.payload


class FakeAsyncClient:
    calls: list[dict] = []
    side_effects: list[object] = []

    def __init__(self, timeout: float | None = None) -> None:
        self.timeout = timeout

    async def __aenter__(self) -> "FakeAsyncClient":
        return self

    async def __aexit__(self, *_args) -> None:
        return None

    async def post(self, url: str, json: dict) -> object:
        FakeAsyncClient.calls.append({"url": url, "json": json})
        effect = FakeAsyncClient.side_effects.pop(0)
        if isinstance(effect, Exception):
            raise effect
        return effect


def _reset(monkeypatch, effects: list[object]) -> OllamaClient:
    FakeAsyncClient.calls = []
    FakeAsyncClient.side_effects = list(effects)
    monkeypatch.setattr("app.agent.ollama_client.httpx.AsyncClient", FakeAsyncClient)
    return OllamaClient(
        "http://127.0.0.1:11435", "qwen2.5:3b", max_retries=2, retry_backoff=0
    )


def test_transient_error_is_retried(monkeypatch):
    client = _reset(
        monkeypatch, [httpx.ConnectError("connection reset"), FakeResponse()]
    )
    result = asyncio.run(client.chat([{"role": "user", "content": "hi"}]))
    assert result == {"message": {"content": "ok"}}
    assert len(FakeAsyncClient.calls) == 2


def test_4xx_is_not_retried(monkeypatch):
    bad = httpx.Response(
        400,
        request=httpx.Request("POST", "http://127.0.0.1:11435/api/chat"),
        json={"error": "bad request"},
    )
    client = _reset(monkeypatch, [bad, FakeResponse()])
    with pytest.raises(httpx.HTTPStatusError) as exc:
        asyncio.run(client.chat([{"role": "user", "content": "hi"}]))
    assert exc.value.response.status_code == 400
    assert len(FakeAsyncClient.calls) == 1


def test_all_retries_fail_with_nonempty_typed_error(monkeypatch):
    client = _reset(
        monkeypatch, [httpx.ConnectError("boom") for _ in range(3)]
    )
    with pytest.raises(RuntimeError) as exc:
        asyncio.run(client.chat([{"role": "user", "content": "hi"}]))
    message = str(exc.value)
    assert "重试 2 次" in message
    assert "ConnectError" in message and "boom" in message
    assert len(FakeAsyncClient.calls) == 3


EXECUTED = [
    {
        "name": "detect_anomalies",
        "result": {
            "ok": True,
            "tool": "detect_anomalies",
            "count": 1,
            "data": [
                {
                    "type": "入库短收",
                    "doc_no": "R1",
                    "sku_code": "sku1",
                    "delta_qty": "10.0000",
                    "severity": "高",
                    "clue": "应收 100.0000，实收 90.0000，核对供应商送货单",
                }
            ],
            "meta": {"requires_confirmation": True},
        },
    }
]


def test_readable_fallback_numbers_stay_in_whitelist():
    hallucinated = "差异量 393，总库存 862，均需复核"
    assert has_hallucinated_number(hallucinated, EXECUTED) is True
    fallback = render_executed_fallback(EXECUTED)
    assert has_hallucinated_number(fallback, EXECUTED) is False
    assert extract_numbers(fallback) <= extract_numbers(
        json.dumps(EXECUTED, ensure_ascii=False)
    )


def test_readable_fallback_is_chinese_not_json_dump():
    fallback = render_executed_fallback(EXECUTED)
    assert "工具返回结果（数字逐字照抄，未经模型改写）：" in fallback
    assert "工具：detect_anomalies" in fallback
    assert "执行结果：True" in fallback
    assert "类型：入库短收" in fallback
    assert "单号：R1" in fallback
    assert "线索：" in fallback
    assert "• " in fallback
    assert '"ok": true' not in fallback
    assert '\n  "' not in fallback
