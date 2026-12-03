from types import SimpleNamespace

import pytest

from rfp_engine.synthesis.llm import LLMError, litellm_chat, retry_after, with_retries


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


def test_json_rejected_by_the_provider_is_requested_again_without_format(monkeypatch):
    monkeypatch.setenv("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    litellm = pytest.importorskip("litellm")
    calls = []

    class BadRequestError(Exception):
        pass

    def fake_completion(**kwargs):
        calls.append("response_format" in kwargs)
        if "response_format" in kwargs:
            raise BadRequestError("Failed to validate JSON. Please adjust your prompt.")
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"a": 1}'))])

    monkeypatch.setattr(litellm, "completion", fake_completion)
    reply = litellm_chat("groq/openai/gpt-oss-120b", json_mode=True)([{"role": "user", "content": "x"}])
    assert reply == '{"a": 1}' and calls == [True, False]


def test_api_models_get_room_and_short_reasoning(captured):
    litellm_chat("groq/openai/gpt-oss-120b", api_base="http://ollama:11434", json_mode=True)(
        [{"role": "user", "content": "x"}]
    )
    assert "num_ctx" not in captured and "api_base" not in captured
    assert captured["max_tokens"] >= 2000 and captured["reasoning_effort"] == "low"
    assert captured["drop_params"] is True


def test_nemotron_on_openrouter_is_treated_as_a_reasoning_model(captured):
    litellm_chat("openrouter/nvidia/nemotron-3-ultra-550b-a55b", json_mode=True)([{"role": "user", "content": "x"}])
    assert captured["reasoning_effort"] == "low" and captured["max_tokens"] >= 4000


class RateLimitError(Exception):
    """Même nom que l'erreur de quota de LiteLLM."""


def test_transient_errors_are_retried_then_succeed():
    attempts = []

    def flaky():
        attempts.append(1)
        if len(attempts) < 2:
            raise RateLimitError("quota par minute atteint")
        return "ok"

    assert with_retries(flaky, delays=(0.0, 0.0)) == "ok" and len(attempts) == 2


def test_other_errors_fail_fast_with_a_readable_message():
    def broken():
        raise ValueError("clé invalide")

    with pytest.raises(LLMError, match="ValueError : clé invalide"):
        with_retries(broken, delays=(0.0,))


def test_retries_are_bounded():
    def always_limited():
        raise RateLimitError("toujours")

    with pytest.raises(LLMError, match="RateLimitError"):
        with_retries(always_limited, delays=(0.0, 0.0))


def test_provider_retry_delay_is_honoured():
    assert retry_after("Rate limit reached. Please try again in 7.66s.") == pytest.approx(8.16)
    assert retry_after("Please try again in 1m2.5s") == pytest.approx(60.0)  # plafonné
    assert retry_after("try again in 450ms") == pytest.approx(0.95)
    assert retry_after("quota dépassé") is None
