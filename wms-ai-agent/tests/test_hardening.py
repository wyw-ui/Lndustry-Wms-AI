import sys
from pathlib import Path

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
