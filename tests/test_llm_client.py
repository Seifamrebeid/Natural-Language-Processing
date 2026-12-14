"""Tests for choosing the model provider and for the request limiter."""

from dataclasses import replace

import pytest

from src.config import load_settings
from src.llm.client import LLMError, get_llm
from src.llm.rate_limit import PerMinuteLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.waits: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds


def test_calls_under_the_limit_do_not_wait() -> None:
    clock = FakeClock()
    limiter = PerMinuteLimiter(3, clock=lambda: clock.now, sleep=clock.sleep)

    assert all(limiter.acquire() for _ in range(3))
    assert clock.waits == []


def test_the_next_call_waits_for_the_oldest_to_expire() -> None:
    clock = FakeClock()
    limiter = PerMinuteLimiter(2, clock=lambda: clock.now, sleep=clock.sleep)
    limiter.acquire()
    clock.now = 10.0
    limiter.acquire()

    assert limiter.acquire(blocking=False) is False
    assert limiter.acquire() is True
    assert clock.waits == [50.0]


def test_gemini_without_a_key_is_a_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = replace(load_settings(), llm_provider="gemini")  # loads .env first
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    with pytest.raises(LLMError, match="GOOGLE_API_KEY"):
        get_llm(settings)


def test_unknown_provider_is_rejected() -> None:
    with pytest.raises(ValueError, match="LLM_PROVIDER"):
        replace(load_settings(), llm_provider="other")


def test_ollama_is_the_provider_when_chosen() -> None:
    llm = get_llm(replace(load_settings(), llm_provider="ollama"))

    assert type(llm).__name__ == "ChatOllama"
