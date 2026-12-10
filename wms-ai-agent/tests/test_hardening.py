import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_display_values_empty_file_keeps_last_good_cache(monkeypatch, tmp_path):
    from app.agent import render

    good = render._load_display_values()
    assert good.get("field_value_maps")

    empty = tmp_path / "display_values.yaml"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setattr(render, "_DISPLAY_VALUES_PATH", empty)

    got = render._load_display_values()
    assert got == good


def test_ollama_client_uses_configured_context_window():
    from app.agent.ollama_client import OllamaClient

    client = OllamaClient("http://127.0.0.1:11434", "qwen2.5:3b", num_ctx=16384)
    assert client.default_options["num_ctx"] == 16384


def test_max_tool_calls_is_bounded():
    from app.agent.orchestrator import MAX_TOOL_CALLS_PER_REQUEST

    assert MAX_TOOL_CALLS_PER_REQUEST == 3


def test_oversized_chat_request_is_rejected():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        response = client.post(
            "/chat",
            json={"message": "x" * (11 * 1024)},
            headers={"X-WMS-Token": ""},
        )
    assert response.status_code == 413
    assert "10KB" in response.json().get("detail", "")


def test_chat_stream_cancels_worker_when_client_disconnects():
    from app.main import ChatRequest, app, chat_stream

    class FakeRequest:
        headers = {"X-WMS-Token": ""}

    class FakeOrchestrator:
        def __init__(self) -> None:
            self.started = asyncio.Event()
            self.cancelled = False

        async def answer(self, question: str, on_progress=None) -> dict:
            if on_progress is not None:
                on_progress("intent", "test")
            self.started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                self.cancelled = True
                raise
            return {"answer": "", "tool_calls": [], "mode": "native"}

    async def scenario() -> None:
        fake = FakeOrchestrator()
        app.state.settings = SimpleNamespace(wms_backend_base_url="")
        app.state.orchestrator = fake
        app.state.client = SimpleNamespace()
        app.state.chat_sessions = {}
        app.state.chat_session_touched = {}
        app.state.adapter = SimpleNamespace(config=SimpleNamespace(name="test"))

        response = await chat_stream(
            ChatRequest(message="test", session_id="sid-1"), FakeRequest()
        )
        iterator = response.body_iterator
        first = await iterator.__anext__()
        assert '"stage": "intent"' in first
        await fake.started.wait()
        await iterator.aclose()
        assert fake.cancelled is True

    asyncio.run(scenario())


def test_compound_question_gets_friendly_guidance():
    from app.agent.orchestrator import Orchestrator

    orchestrator = Orchestrator(SimpleNamespace(), SimpleNamespace())
    result = asyncio.run(
        orchestrator.answer("查一下 AI-BATTERY-01 的库存，然后顺便帮我做个波次建议")
    )
    assert result.get("compound") is True
    assert result.get("tool_calls") == []
    assert "一次提了两项" in result.get("answer", "")
