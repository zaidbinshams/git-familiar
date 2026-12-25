import asyncio
from types import SimpleNamespace

import httpx2
import pytest
from google.genai import errors

from core.answers.models import NewSearch
from core.providers.base import DailyQuotaReached, ProviderBusy, ProviderError
from core.providers.gemini_chat import SKIP_SECONDS, GeminiChat
from tests.test_gemini import limit_reached

GOOD = '{"search_text": "login"}'
OVERLOADED = errors.ServerError(503, {"error": {"message": "overloaded"}})


class FakeGemini:
    """Every model gives one fixed answer, or raises an error."""

    def __init__(self, **answers: str | Exception):
        self.aio = SimpleNamespace(models=self)
        self.answers = answers
        self.asked: list[str] = []

    async def generate_content(self, model, contents, config):
        self.asked.append(model)
        answer = self.answers[model]
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(text=answer)


def ask(chat: GeminiChat) -> NewSearch:
    return asyncio.run(chat.generate("rules", "content", NewSearch))


@pytest.mark.parametrize(
    "problem",
    [
        OVERLOADED,
        limit_reached("PerMinute"),
        limit_reached("PerDay"),
        httpx2.ReadTimeout("slow"),
        "not JSON",
        '{"wrong": "structure"}',
        "",
    ],
)
def test_the_next_model_helps_out(problem):
    gemini = FakeGemini(a=problem, b=GOOD)

    assert ask(GeminiChat("", ["a", "b"], gemini)).search_text == "login"
    assert gemini.asked == ["a", "b"]


def test_a_model_without_quota_is_left_out_for_a_while():
    now = [0.0]
    gemini = FakeGemini(a=limit_reached("PerDay"), b=GOOD)
    chat = GeminiChat("", ["a", "b"], gemini, clock=lambda: now[0])

    ask(chat)
    ask(chat)
    assert gemini.asked == ["a", "b", "b"]

    now[0] = SKIP_SECONDS + 1
    ask(chat)
    assert gemini.asked[3:] == ["a", "b"]


def test_explains_when_no_model_has_quota_left():
    gemini = FakeGemini(a=limit_reached("PerDay"), b=limit_reached("PerDay"))
    chat = GeminiChat("", ["a", "b"], gemini)

    for _ in range(2):  # The second time, no model is asked at all
        with pytest.raises(DailyQuotaReached):
            ask(chat)
    assert gemini.asked == ["a", "b"]


def test_explains_when_all_models_are_busy():
    chat = GeminiChat("", ["a", "b"], FakeGemini(a=OVERLOADED, b=limit_reached("PerDay")))

    with pytest.raises(ProviderBusy):
        ask(chat)


def test_a_wrong_key_is_not_tried_with_every_model():
    gemini = FakeGemini(a=errors.ClientError(400, {"error": {"message": "bad key"}}))

    with pytest.raises(ProviderError, match="refused"):
        ask(GeminiChat("", ["a", "b"], gemini))


def test_a_missing_key_is_explained():
    with pytest.raises(ProviderError, match="GEMINI_API_KEY"):
        ask(GeminiChat("", ["a"]))
