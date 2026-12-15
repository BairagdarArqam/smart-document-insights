"""GroqLLM without calling Groq: a fake client records what would be sent."""

import pytest

from app.errors import LLMUnavailableError
from app.services.llm import GroqLLM


class FakeCompletions:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    def create(self, **kwargs):
        self.sent.append(kwargs)
        message = type("Message", (), {"content": "{}"})()
        choice = type("Choice", (), {"message": message})()
        return type("Response", (), {"choices": [choice]})()


def llm_with_fake_client(model: str) -> tuple[GroqLLM, FakeCompletions]:
    llm = GroqLLM(api_key="test-key", model=model)
    completions = FakeCompletions()
    llm._client = type("Client", (), {"chat": type("Chat", (), {"completions": completions})()})()
    return llm, completions


def test_json_calls_on_gpt_oss_use_low_reasoning_and_a_bigger_budget():
    llm, completions = llm_with_fake_client("openai/gpt-oss-20b")
    llm.complete("system", "user", json_mode=True)
    sent = completions.sent[0]
    assert sent["response_format"] == {"type": "json_object"}
    assert sent["reasoning_effort"] == "low"
    assert sent["max_completion_tokens"] == 4096


def test_plain_answers_keep_the_default_reasoning():
    llm, completions = llm_with_fake_client("openai/gpt-oss-120b")
    llm.complete("system", "user")
    assert "reasoning_effort" not in completions.sent[0]
    assert "response_format" not in completions.sent[0]


def test_other_models_get_no_reasoning_setting():
    llm, completions = llm_with_fake_client("qwen/qwen3.8-27b")
    llm.complete("system", "user", json_mode=True)
    assert "reasoning_effort" not in completions.sent[0]


def test_no_key_gives_a_friendly_error():
    with pytest.raises(LLMUnavailableError, match="GROQ_API_KEY"):
        GroqLLM(api_key="").complete("system", "user")
