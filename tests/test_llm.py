from types import SimpleNamespace

import pytest

from rfp_engine.synthesis.llm import litellm_chat


@pytest.fixture
def captured(monkeypatch):
    monkeypatch.setenv("LITELLM_LOCAL_MODEL_COST_MAP", "True")  # pas d'accès réseau à l'import
    litellm = pytest.importorskip("litellm")
    seen: dict = {}

    def fake_completion(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="{}"))])

    monkeypatch.setattr(litellm, "completion", fake_completion)
    return seen


def test_local_json_calls_are_bounded_and_get_a_large_window(captured):
    reply = litellm_chat("ollama/llama3.1:8b", api_base="http://ollama:11434", json_mode=True)(
        [{"role": "user", "content": "x"}]
    )
    assert reply == "{}"
    assert captured["response_format"] == {"type": "json_object"}
    assert captured["num_ctx"] == 8192 and captured["api_base"] == "http://ollama:11434"
    assert captured["max_tokens"] <= 1000


def test_api_models_get_no_ollama_options(captured):
    litellm_chat("mistral/mistral-large-latest", api_base="http://ollama:11434")([{"role": "user", "content": "x"}])
    assert "num_ctx" not in captured and "api_base" not in captured
    assert captured["max_tokens"] <= 1000
