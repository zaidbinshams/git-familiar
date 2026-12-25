"""Uses a fake Gemini, so these tests need no key and no internet."""

import asyncio
from types import SimpleNamespace

import httpx2
import numpy as np
import pytest
from google.genai import errors, types

from core.chunking import Chunk
from core.providers.base import DailyQuotaReached, ProviderBusy, ProviderError
from core.providers.gemini import DIMENSIONS, EmbeddingRate, GeminiEmbedder


class FakeGemini:
    """Answers with the given errors first, then with vectors."""

    def __init__(self, *problems: Exception, tokens: int = 10):
        self.aio = SimpleNamespace(models=self)
        self.problems = list(problems)
        self.tokens = tokens
        self.sent: list[list[str]] = []

    async def embed_content(self, model, contents, config):
        self.sent.append([content.parts[0].text for content in contents])
        if self.problems:
            raise self.problems.pop(0)
        return types.EmbedContentResponse(
            embeddings=[
                types.ContentEmbedding(values=[float(number)] * DIMENSIONS)
                for number in range(len(contents))
            ],
            usage_metadata=types.UsageMetadata(prompt_token_count=self.tokens),
        )


class FakeTime:
    """Time that only passes while someone sleeps."""

    def __init__(self):
        self.now = 1000.0
        self.pauses: list[float] = []

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.pauses.append(seconds)
        self.now += seconds


def limit_reached(period: str, delay: str = "16s") -> errors.ClientError:
    """What Gemini really answers, shortened."""
    quota = f"EmbedContentRequests{period}PerProjectPerModel-FreeTier"
    details = [{"violations": [{"quotaId": quota}]}, {"retryDelay": delay}]
    return errors.ClientError(429, {"error": {"message": "limit", "details": details}})


def make_embedder(gemini: FakeGemini, rate: EmbeddingRate = EmbeddingRate()):
    time = FakeTime()
    embedder = GeminiEmbedder(
        "", rate, client=gemini, sleep=time.sleep, clock=time.clock
    )
    return embedder, time


CHUNKS = [Chunk(f"src/{n}.py", "Python", 1, 2, f"code {n}") for n in range(2)]


def test_chunks_are_sent_with_their_path():
    gemini = FakeGemini()
    embedder, _ = make_embedder(gemini)

    vectors = asyncio.run(embedder.embed_chunks(CHUNKS))

    assert gemini.sent == [
        ["title: src/0.py | text: code 0", "title: src/1.py | text: code 1"]
    ]
    assert vectors.shape == (2, DIMENSIONS)
    assert vectors.dtype == np.float32
    assert vectors[1][0] == 1  # In the same order as the chunks


def test_a_question_is_sent_as_a_code_search():
    gemini = FakeGemini()
    embedder, _ = make_embedder(gemini)

    vectors = asyncio.run(embedder.embed_question("where is login?"))

    assert gemini.sent == [["task: code retrieval | query: where is login?"]]
    assert vectors.shape == (1, DIMENSIONS)


@pytest.mark.parametrize(
    ("rate", "pause"),
    [
        (EmbeddingRate(texts_per_minute=4, tokens_per_minute=1000), 30),
        (EmbeddingRate(texts_per_minute=1000, tokens_per_minute=20), 30),
    ],
)
def test_batches_are_spread_out_to_stay_within_the_limits(rate, pause):
    embedder, time = make_embedder(FakeGemini(tokens=10), rate)

    async def two_batches():
        await embedder.embed_chunks(CHUNKS)
        await embedder.embed_chunks(CHUNKS)

    asyncio.run(two_batches())

    assert time.pauses == [0, pause]


def test_waits_as_long_as_gemini_says():
    gemini = FakeGemini(limit_reached("PerMinute", "16s"))
    embedder, time = make_embedder(gemini)

    asyncio.run(embedder.embed_question("a"))

    assert time.pauses == [17]
    assert len(gemini.sent) == 2


def test_a_question_does_not_wait_long():
    embedder, time = make_embedder(FakeGemini(limit_reached("PerMinute", "50s")))

    with pytest.raises(ProviderBusy):
        asyncio.run(embedder.embed_question("a"))
    assert time.pauses == []


def test_gives_up_when_the_limit_never_clears():
    gemini = FakeGemini(*[limit_reached("PerMinute", "50s")] * 100)
    embedder, _ = make_embedder(gemini)

    with pytest.raises(ProviderBusy):
        asyncio.run(embedder.embed_chunks(CHUNKS))
    assert len(gemini.sent) == 4


def test_the_daily_limit_stops_at_once():
    gemini = FakeGemini(limit_reached("PerDay"))
    embedder, time = make_embedder(gemini)

    with pytest.raises(DailyQuotaReached):
        asyncio.run(embedder.embed_question("a"))
    assert len(gemini.sent) == 1
    assert time.pauses == []


@pytest.mark.parametrize(
    ("problem", "expected"),
    [
        (errors.ServerError(503, {"error": {"message": "overloaded"}}), ProviderBusy),
        (errors.ClientError(400, {"error": {"message": "bad key"}}), ProviderError),
        (httpx2.ConnectError("no internet"), ProviderBusy),
    ],
)
def test_other_problems_are_explained(problem, expected):
    embedder, _ = make_embedder(FakeGemini(problem))

    with pytest.raises(expected) as caught:
        asyncio.run(embedder.embed_question("a"))
    assert "bad key" not in str(caught.value)  # Details go to the log only


def test_a_missing_key_is_explained():
    embedder = GeminiEmbedder("")  # The app must be able to start without a key

    with pytest.raises(ProviderError, match="GEMINI_API_KEY"):
        asyncio.run(embedder.embed_question("a"))
