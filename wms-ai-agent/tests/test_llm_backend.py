"""Ollama / vLLM 双后端切换回归测试。

重点验证 orchestrator 的多轮 function calling 在 OpenAI 协议下不会因为
assistant.tool_calls / role=tool 消息格式差异而 400。
"""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import httpx

from app.agent.llm_client import (
    OpenAiCompatibleClient,
    create_llm_client,
    normalize_openai_response,
    to_openai_messages,
)
from app.agent.ollama_client import OllamaClient


def _settings(**overrides: object) -> SimpleNamespace:
    base: dict[str, object] = {
        "llm_backend": "ollama",
        "llm_base_url": "",
        "llm_model": "",
        "llm_api_key": "",
        "ollama_base_url": "http://127.0.0.1:11435",
        "ollama_model": "qwen2.5:3b",
        "ollama_timeout_seconds": 180.0,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def test_assistant_tool_calls_and_tool_message_are_openai_valid():
    messages = [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_1",
                    "function": {
                        "name": "query_inventory",
                        "arguments": {"warehouse_code": "WH1"},
                    },
                }
            ],
        },
        {"role": "tool", "content": '{"ok": true}'},
    ]
    converted = to_openai_messages(messages)

    assistant = converted[0]
    call = assistant["tool_calls"][0]
    assert call["type"] == "function"
    assert call["id"] == "call_1"
    assert isinstance(call["function"]["arguments"], str)
    assert json.loads(call["function"]["arguments"]) == {"warehouse_code": "WH1"}

    tool = converted[1]
    assert tool["tool_call_id"] == "call_1"
    assert tool["content"] == '{"ok": true}'

    # 原消息不被修改，Ollama 路径可继续使用
    assert isinstance(messages[0]["tool_calls"][0]["function"]["arguments"], dict)
    assert "tool_call_id" not in messages[1]


def test_openai_response_normalized_to_ollama_shape():
    response = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_9",
                            "type": "function",
                            "function": {
                                "name": "suggest_waves",
                                "arguments": '{"max_orders_per_wave": 5}',
                            },
                        }
                    ],
                }
            }
        ]
    }
    normalized = normalize_openai_response(response)
    message = normalized["message"]
    assert message["content"] == ""
    assert message["tool_calls"][0]["function"]["name"] == "suggest_waves"
    assert message["tool_calls"][0]["function"]["arguments"] == {"max_orders_per_wave": 5}


def test_round_trip_preserves_call_id_and_arguments():
    openai_response = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call_7",
                            "type": "function",
                            "function": {
                                "name": "inventory_summary",
                                "arguments": '{"warehouse_code": "WH1"}',
                            },
                        }
                    ],
                }
            }
        ]
    }
    ollama_style = normalize_openai_response(openai_response)
    replay = to_openai_messages(
        [ollama_style["message"], {"role": "tool", "content": "{}"}]
    )
    assert replay[0]["tool_calls"][0]["id"] == "call_7"
    assert replay[1]["tool_call_id"] == "call_7"
    assert json.loads(replay[0]["tool_calls"][0]["function"]["arguments"]) == {
        "warehouse_code": "WH1"
    }


def test_default_backend_is_ollama_and_keeps_legacy_config():
    client = create_llm_client(_settings())
    assert isinstance(client, OllamaClient)
    assert client.base_url == "http://127.0.0.1:11435"
    assert client.model == "qwen2.5:3b"


def test_vllm_backend_builds_openai_compatible_client():
    client = create_llm_client(
        _settings(
            llm_backend="vllm",
            llm_base_url="http://127.0.0.1:8000/",
            llm_model="Qwen2.5-14B-Instruct",
            llm_api_key="test-key",
        )
    )
    assert isinstance(client, OpenAiCompatibleClient)
    assert client.base_url == "http://127.0.0.1:8000/v1"
    assert client.model == "Qwen2.5-14B-Instruct"
    assert client._headers()["Authorization"] == "Bearer test-key"


def test_vllm_base_url_with_v1_suffix_is_not_duplicated():
    client = create_llm_client(
        _settings(llm_backend="vllm", llm_base_url="http://127.0.0.1:8000/v1")
    )
    assert client.base_url == "http://127.0.0.1:8000/v1"


def test_chat_sends_real_openai_compatible_payload(monkeypatch):
    """不经真实 vLLM，用 MockTransport 检查实际发出的 HTTP 请求报文。"""
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("Authorization")
        captured["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"role": "assistant", "content": "已完成"}}
                ]
            },
        )

    transport = httpx.MockTransport(handler)
    original_client = httpx.AsyncClient

    def client_factory(*args: object, **kwargs: object) -> httpx.AsyncClient:
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client_factory)
    client = OpenAiCompatibleClient(
        "http://127.0.0.1:8000", "Qwen2.5-14B-Instruct", api_key="k"
    )

    result = asyncio.run(
        client.chat(
            [
                {"role": "user", "content": "库存"},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "function": {
                                "name": "query_inventory",
                                "arguments": {},
                            },
                        }
                    ],
                },
                {"role": "tool", "content": "{}"},
            ],
            tools=[{"type": "function", "function": {"name": "query_inventory"}}],
            options={"temperature": 0, "num_predict": 512},
        )
    )

    assert captured["url"] == "http://127.0.0.1:8000/v1/chat/completions"
    assert captured["auth"] == "Bearer k"
    payload = captured["payload"]
    assert payload["model"] == "Qwen2.5-14B-Instruct"
    assert payload["tool_choice"] == "auto"
    assert payload["max_tokens"] == 512
    assert payload["temperature"] == 0
    assert payload["messages"][1]["tool_calls"][0]["type"] == "function"
    assert payload["messages"][2]["tool_call_id"] == "call_1"
    assert result["message"]["content"] == "已完成"
