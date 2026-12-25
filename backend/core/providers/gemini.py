"""Turns text into vectors with Google's Gemini API."""

import asyncio
import logging
import time
from dataclasses import dataclass

import httpx2
import numpy as np
from google import genai
from google.genai import errors, types

from core.chunking import Chunk
from core.providers.base import DailyQuotaReached, ProviderBusy, ProviderError

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = "gemini-embedding-2"

# How many numbers describe each text. The model can return 3072, but Google also
# recommends 768, which needs a quarter of the memory.
DIMENSIONS = 768

# How long to wait in total when Gemini says a limit per minute is reached.
MAX_WAIT_FOR_CHUNKS = 180
MAX_WAIT_FOR_QUESTION = 20

DAILY_QUOTA_MESSAGE = "Today's free AI quota is used up. Try again tomorrow."


@dataclass(frozen=True)
class EmbeddingRate:
    """How fast to embed chunks.

    The free tier allows 100 texts and about 30,000 tokens a minute. Every text counts,
    also when several are sent together. We stay below that, so that visitors can ask
    questions while a repo is being indexed.
    """

    texts_per_minute: int = 80
    tokens_per_minute: int = 25_000


class GeminiEmbedder:
    model = f"{EMBEDDING_MODEL}/{DIMENSIONS}"
    batch_size = 20

    def __init__(
        self,
        api_key: str,
        rate: EmbeddingRate = EmbeddingRate(),
        client: genai.Client | None = None,
        sleep=asyncio.sleep,
        clock=time.monotonic,
    ):
        """Tests pass their own `client`, `sleep` and `clock`.

        Without a key, this works until something has to be embedded.
        """
        self._client = client or (create_client(api_key) if api_key else None)
        self._rate = rate
        self._sleep = sleep
        self._clock = clock
        self._next_batch_at = 0.0

    async def embed_chunks(self, chunks: list[Chunk]) -> np.ndarray:
        # The path is useful too: "login" may only appear in the name of the file.
        texts = [f"title: {chunk.path} | text: {chunk.text}" for chunk in chunks]

        await self._sleep(max(0.0, self._next_batch_at - self._clock()))
        started = self._clock()
        vectors, tokens = await self._embed(texts, MAX_WAIT_FOR_CHUNKS)
        minutes = max(
            len(texts) / self._rate.texts_per_minute,
            tokens / self._rate.tokens_per_minute,
        )
        self._next_batch_at = started + minutes * 60
        return vectors

    async def embed_question(self, question: str) -> np.ndarray:
        # Google recommends this wording for finding code from a question.
        text = f"task: code retrieval | query: {question}"
        vectors, _ = await self._embed([text], MAX_WAIT_FOR_QUESTION)
        return vectors

    async def _embed(self, texts: list[str], max_wait: float) -> tuple[np.ndarray, int]:
        """Return the vectors and how many tokens they cost."""
        if self._client is None:
            raise ProviderError("The AI service is not set up: GEMINI_API_KEY is missing.")
        waited = 0.0
        while True:
            try:
                response = await self._client.aio.models.embed_content(
                    model=EMBEDDING_MODEL,
                    # Each text needs its own Content object. Otherwise this model
                    # mixes them all into a single vector.
                    contents=[
                        types.Content(parts=[types.Part.from_text(text=text)])
                        for text in texts
                    ],
                    config=types.EmbedContentConfig(output_dimensionality=DIMENSIONS),
                )
                return _read_vectors(response, len(texts))
            except errors.APIError as error:
                seconds = _seconds_to_wait(error)
                if waited + seconds > max_wait:
                    raise ProviderBusy(
                        "The AI service is busy. Try again in a minute."
                    ) from error
                logger.info("Gemini's limit per minute is reached, waiting %.0f s", seconds)
            except httpx2.HTTPError as error:
                raise ProviderBusy("The AI service could not be reached.") from error
            await self._sleep(seconds)
            waited += seconds


def create_client(api_key: str, attempts: int = 4) -> genai.Client:
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=30_000,  # Milliseconds
            # Gemini is sometimes overloaded for a moment. Error 429 (limit reached) is
            # left out on purpose, because we handle it ourselves.
            retry_options=types.HttpRetryOptions(
                attempts=attempts,
                initial_delay=1,
                exp_base=2,
                http_status_codes=[500, 502, 503, 504],
            ),
        ),
    )


def _read_vectors(
    response: types.EmbedContentResponse, count: int
) -> tuple[np.ndarray, int]:
    rows = [embedding.values for embedding in response.embeddings or []]
    vectors = np.array(rows, dtype="float32")
    if vectors.shape != (count, DIMENSIONS):
        raise ProviderError("The AI service gave an unexpected answer.")
    usage = response.usage_metadata
    return vectors, (usage.prompt_token_count or 0) if usage else 0


def _seconds_to_wait(error: errors.APIError) -> float:
    """Read from a "limit reached" answer when to try again.

    Raises an error if waiting is no use.
    """
    if error.code != 429:
        logger.error("Gemini answered with %s: %s", error.code, error.message)
        if error.code >= 500:
            raise ProviderBusy("The AI service has problems. Try again later.") from error
        raise ProviderError("The AI service refused the request.") from error

    if is_daily_limit(error):
        raise DailyQuotaReached(DAILY_QUOTA_MESSAGE) from error

    seconds = 30.0  # If Gemini doesn't say
    for detail in _error_details(error):
        if "retryDelay" in detail:
            seconds = float(detail["retryDelay"].removesuffix("s"))
    return seconds + 1  # The answer is rounded, so be on the safe side


def is_daily_limit(error: errors.APIError) -> bool:
    return any(
        "PerDay" in violation.get("quotaId", "")
        for detail in _error_details(error)
        for violation in detail.get("violations", [])
    )


def _error_details(error: errors.APIError) -> list[dict]:
    body = error.details if isinstance(error.details, dict) else {}
    return body.get("error", {}).get("details", [])
