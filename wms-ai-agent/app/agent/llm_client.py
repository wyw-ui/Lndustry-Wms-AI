"""统一 LLM 客户端工厂：Ollama（原生 /api/chat）与 vLLM（OpenAI 兼容 /v1）双后端。

设计原则（最小改动）：
- 上层 orchestrator / intent_router / render 只认 Ollama 风格响应：
      {"message": {"content": str, "tool_calls": [{"function": {"name": str, "arguments": dict}}]}}
- vLLM 的 OpenAI 响应在这里归一化成同一结构，上层代码零改动。
- 默认 ollama，不填新环境变量时行为与改造前完全一致。
- 真实部署切 14B：只改 .env 的 LLM_BACKEND / LLM_BASE_URL / LLM_MODEL，不改代码。
"""
from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx

from .ollama_client import OllamaClient


def to_openai_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ollama 风格消息 → OpenAI 消息，补齐 function calling 的协议差异。

    orchestrator 会把上一轮 Ollama 风格的 assistant_message 和 role=tool 消息
    原样传回。OpenAI 协议要求：
    - assistant.tool_calls[].type == "function"
    - assistant.tool_calls[].function.arguments 是 JSON 字符串而非 dict
    - role=tool 消息必须带 tool_call_id
    不做这层转换，vLLM 在建议类问答的第二轮请求会直接 400。
    """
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
            # 按顺序把 tool 结果挂回上一轮工具调用，满足 OpenAI 协议强校验。
            message["tool_call_id"] = pending_ids.pop(0)
        result.append(message)
    return result


class OpenAiCompatibleClient:
    """vLLM / OpenAI 兼容服务客户端，响应归一化成 Ollama 结构。"""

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
        # 允许填 http://host:8000 或 http://host:8000/v1，统一成 /v1 结尾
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
        # Ollama 的 options 是嵌套 dict；OpenAI 兼容接口用顶层采样参数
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
                # 4xx 是确定性参数/协议错误，重试无意义，与 OllamaClient 保持一致
                if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code < 500:
                    raise
                last_exc = exc
                if attempt >= attempts:
                    break
                await asyncio.sleep(self.retry_backoff * (2 ** (attempt - 1)))
        detail = f"{type(last_exc).__name__}: {last_exc}" if last_exc else "未知错误"
        raise RuntimeError(f"vLLM/OpenAI 调用失败（重试 {self.max_retries} 次）: {detail}")

    async def embed(self, texts: list[str], model: str) -> list[list[float]]:
        """vLLM /v1/embeddings；当前意图识别已改用 LLM 分类，此方法仅保留接口兼容。"""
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
    """OpenAI 响应 → Ollama 风格响应，供上层统一消费。

    关键差异：
    - OpenAI: choices[0].message；Ollama: message
    - OpenAI: function.arguments 是 JSON 字符串；Ollama: dict
    - OpenAI: content 可能为 null；Ollama: 空串
    """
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
    """按配置创建 LLM 客户端。

    环境变量（见 .env.example）：
    - LLM_BACKEND=ollama（默认）| vllm | openai
    - LLM_BASE_URL  服务地址；vLLM 可填 http://host:8000 或带 /v1
    - LLM_MODEL     模型名；真实部署填 14B 模型名
    - LLM_API_KEY   可选，vLLM 启用 --api-key 时填

    不填 LLM_* 时完全回退到现有 OLLAMA_BASE_URL / OLLAMA_MODEL，行为零变化。
    """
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
    )
