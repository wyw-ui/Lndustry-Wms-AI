""
from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx

from .ollama_client import OllamaClient


def to_openai_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ""
    result: list[dict[str, Any]] = []
    pending_ids: list[str] = []
    for item in messages:
        message = {k: v for k, v in item.items() if k != "tool_calls"}
        role = str(item.get("role") or "")
        calls = item.get("tool_calls") or []
        if role == "assistant" and calls:
            openai_calls: list[dict[str, Any]] = []
            for index, call in enumerate(calls):
                function = call.get("function") or {}
                arguments = function.get("arguments") or {}
                if not isinstance(arguments, str):
                    arguments = json.dumps(arguments, ensure_ascii=False)
                call_id = str(call.get("id") or f"call_{index}")
                pending_ids.append(call_id)
                openai_calls.append(
                    {
                        "id": call_id,
                        "type": "function",
                        "function": {
                            "name": function.get("name"),
                            "arguments": arguments,
                        },
                    }
                )
            message["tool_calls"] = openai_calls
        elif role == "tool" and not message.get("tool_call_id") and pending_ids:
            
            message["tool_call_id"] = pending_ids.pop(0)
        result.append(message)
    return result


class OpenAiCompatibleClient:
    ""

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: float = 180.0,
        max_retries: int = 2,
        retry_backoff: float = 0.3,
        api_key: str | None = None,
    ) -> None:
        raw = base_url.rstrip("/")
        
        self.base_url = raw if raw.endswith("/v1") else f"{raw}/v1"
        self.model = model
        self.timeout = timeout
        self.max_retries = max(0, int(max_retries))
        self.retry_backoff = max(0.0, float(retry_backoff))
        self.api_key = api_key

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        response_format: str | None = None,
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": to_openai_messages(messages),
            "stream": False,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        if response_format:
            payload["response_format"] = {"type": "json_object"}
        
        opts = options or {}
        if "temperature" in opts:
            payload["temperature"] = opts["temperature"]
        if "top_p" in opts:
            payload["top_p"] = opts["top_p"]
        if "num_predict" in opts:
            payload["max_tokens"] = opts["num_predict"]

        last_exc: Exception | None = None
        attempts = self.max_retries + 1
        for attempt in range(1, attempts + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(
                        f"{self.base_url}/chat/completions",
                        json=payload,
                        headers=self._headers(),
                    )
                    response.raise_for_status()
                    return normalize_openai_response(response.json())
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                
                if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500:
                    raise
                last_exc = exc
                if attempt >= attempts:
                    break
                await asyncio.sleep(self.retry_backoff * (2 ** (attempt - 1)))
        detail = f"{type(last_exc).__name__}: {last_exc}" if last_exc else "未知错误"
        raise RuntimeError(f"vLLM/OpenAI 调用失败（重试 {self.max_retries} 次）: {detail}")

    async def embed(self, texts: list[str], model: str) -> list[list[float]]:
        ""
        if not texts:
            return []
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/embeddings",
                json={"model": model or self.model, "input": texts},
                headers=self._headers(),
            )
            response.raise_for_status()
            rows = response.json().get("data") or []
            rows = sorted(rows, key=lambda item: item.get("index", 0))
            return [[float(x) for x in row.get("embedding", [])] for row in rows]

    async def health(self) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    f"{self.base_url}/models", headers=self._headers()
                )
                response.raise_for_status()
                data = response.json().get("data") or []
                model_ids = [str(item.get("id") or "") for item in data if item.get("id")]
                return {"ok": bool(model_ids), "version": ", ".join(model_ids[:3])}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}


def normalize_openai_response(response: dict[str, Any]) -> dict[str, Any]:
    ""
    choices = response.get("choices") or []
    raw_message = (choices[0].get("message") if choices else None) or {}
    tool_calls: list[dict[str, Any]] = []
    for call in raw_message.get("tool_calls") or []:
        function = call.get("function") or {}
        arguments = function.get("arguments") or {}
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments) or {}
            except (ValueError, TypeError):
                arguments = {}
        if not isinstance(arguments, dict):
            arguments = {}
        tool_calls.append(
            {
                "id": call.get("id"),
                "function": {"name": function.get("name"), "arguments": arguments},
            }
        )
    content = raw_message.get("content")
    return {
        "message": {
            "role": "assistant",
            "content": "" if content is None else str(content),
            "tool_calls": tool_calls,
        }
    }


def create_llm_client(settings: Any) -> OllamaClient | OpenAiCompatibleClient:
    ""
    backend = str(getattr(settings, "llm_backend", "ollama") or "ollama").strip().lower()
    base_url = str(getattr(settings, "llm_base_url", "") or "").strip()
    model = str(getattr(settings, "llm_model", "") or "").strip()
    api_key = str(getattr(settings, "llm_api_key", "") or "").strip() or None
    timeout = float(
        getattr(settings, "ollama_timeout_seconds", 180.0) or 180.0
    )

    if backend in {"vllm", "openai", "openai-compatible"}:
        return OpenAiCompatibleClient(
            base_url or "http://127.0.0.1:8000",
            model or "Qwen2.5-14B-Instruct",
            timeout=timeout,
            api_key=api_key,
        )
    return OllamaClient(
        base_url or settings.ollama_base_url,
        model or settings.ollama_model,
        timeout,
        num_ctx=int(getattr(settings, "llm_num_ctx", 8192) or 8192),
    )
