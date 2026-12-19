""
from __future__ import annotations

import asyncio
from typing import Any

import httpx


class OllamaClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: float = 180.0,
        max_retries: int = 2,
        retry_backoff: float = 0.3,
        num_ctx: int = 8192,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.max_retries = max(0, int(max_retries))
        self.retry_backoff = max(0.0, float(retry_backoff))
        self.num_ctx = max(2048, int(num_ctx))
        self.default_options: dict[str, Any] = {"num_ctx": self.num_ctx}

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        response_format: str | None = None,
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools
        if response_format:
            payload["format"] = response_format
        merged_options = dict(self.default_options)
        if options:
            merged_options.update(options)
        payload["options"] = merged_options

        last_exc: Exception | None = None
        attempts = self.max_retries + 1
        for attempt in range(1, attempts + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(f"{self.base_url}/api/chat", json=payload)
                    response.raise_for_status()
                    return response.json()
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                
                if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500:
                    raise
                last_exc = exc
                if attempt >= attempts:
                    break
                await asyncio.sleep(self.retry_backoff * (2 ** (attempt - 1)))
        detail = f"{type(last_exc).__name__}: {last_exc}" if last_exc else "未知错误"
        raise RuntimeError(f"Ollama 调用失败（重试 {self.max_retries} 次）: {detail}")

    async def embed(self, texts: list[str], model: str) -> list[list[float]]:
        ""
        if not texts:
            return []
        last_exc: Exception | None = None
        attempts = self.max_retries + 1
        for attempt in range(1, attempts + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(
                        f"{self.base_url}/api/embed",
                        json={"model": model, "input": texts},
                    )
                    response.raise_for_status()
                    embeddings = response.json().get("embeddings") or []
                    return [[float(x) for x in vec] for vec in embeddings]
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500:
                    raise
                last_exc = exc
                if attempt >= attempts:
                    break
                await asyncio.sleep(self.retry_backoff * (2 ** (attempt - 1)))
        detail = f"{type(last_exc).__name__}: {last_exc}" if last_exc else "未知错误"
        raise RuntimeError(f"Ollama embed 调用失败（重试 {self.max_retries} 次）: {detail}")

    async def health(self) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(f"{self.base_url}/api/version")
                response.raise_for_status()
                return {"ok": True, "version": response.json().get("version")}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}


def message_content(response: Any) -> str:
    """Safely extract assistant text; malformed LLM payloads must not 500 the API."""
    if not isinstance(response, dict):
        return ""
    message = response.get("message")
    if not isinstance(message, dict):
        return ""
    return str(message.get("content") or "")
